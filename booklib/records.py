"""Reading records: imports, search, period reviews, and the list of things only the reader can settle."""
import json, re, unicodedata
from pathlib import Path

from . import config, db, desk, names

NOTES = "CREATE TABLE IF NOT EXISTS notes(book_id INTEGER, src TEXT, md TEXT, PRIMARY KEY(book_id, src))"
STATUS = {"Done": "finished", "In progress": "reading", "Not started": "want", "": "want", "Not Finished": "dropped"}


def search(c, q):
    if str(q).isdigit():
        r = c.execute("SELECT * FROM books WHERE id=?", (int(q),)).fetchall()
        if r: return r
    k = names.key(str(q))
    rows = c.execute("SELECT * FROM books ORDER BY title").fetchall()
    exact = [b for b in rows if k in names.title_keys(b["title"])]
    return exact or [b for b in rows if k and (k in names.key(b["title"]) or k in names.key(b["author"]) or k in names.key(names.author_aliases(b["author"])))]


def match(c, title, author, taken=()):
    """The one book this record can only mean, else None. Ambiguity is left for the reader."""
    ks = names.title_keys(title)
    hits = [b for b in c.execute("SELECT * FROM books").fetchall()
            if b["id"] not in taken and b["kind"] == "book" and set(names.title_keys(b["title"])) & set(ks) and not names.authors_conflict(b["author"], author)]
    full = [b for b in hits if names.key(b["title"]) in ks or ks[0] in names.title_keys(b["title"])]
    hits = full or hits
    same = [b for b in hits if names.script(b["title"]) == names.script(title)]
    hits = same if len(same) == 1 else hits
    return hits[0] if len(hits) == 1 else None


def import_notion(c, rows):
    """Safe to run again: a record already linked is left alone, so later edits here win over Notion."""
    c.execute(NOTES)
    n = dict(linked=0, created=0, skipped=0)
    taken = {r[0] for r in c.execute("SELECT id FROM books WHERE notion_id IS NOT NULL")}
    gone = {r[0] for r in c.execute("SELECT sha FROM forgotten WHERE source='notion'")}
    for r in rows:
        if r["id"] in gone: n["skipped"] += 1; continue
        old = c.execute("SELECT id FROM books WHERE notion_id=?", (r["id"],)).fetchone()
        if old:
            if r["notes"]: c.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?)", (old[0], "notion", r["notes"]))
            n["skipped"] += 1; continue
        b = match(c, r["title"], r["author"], taken)
        if b: bid = b["id"]; n["linked"] += 1
        else:
            t = unicodedata.normalize("NFC", re.sub(r"\s+", " ", r["title"])).strip()
            lang = {"ja": "ja", "han": "zh", "latin": "en"}.get(names.script(t))
            if re.search(r"[\u4e00-\u9fff]", re.sub(r"[\u3040-\u30ff・ー]+", "", t)) and re.match(r"^[\u4e00-\u9fff]", t): lang = "zh"
            bid = c.execute("INSERT INTO books(title,author,lang,created) VALUES(?,?,?,?)", (t, r["author"] or None, lang, db.now())).lastrowid
            n["created"] += 1
        taken.add(bid)
        genre = ", ".join(x for x in dict.fromkeys(g.strip() for g in r["genre"].split(",")) if x)
        c.execute("""UPDATE books SET notion_id=?, status=?, rating=?, finished_on=?, finished_src=?, comment=?, read_on=?, country=?,
                     genre=COALESCE(NULLIF(?,''),genre), genre_src=CASE WHEN ?<>'' THEN 'notion' ELSE genre_src END, author=COALESCE(author,?), updated=? WHERE id=?""",
                  (r["id"], STATUS[r["status"]], float(r["rating"]) if r["rating"] else None, r["finished"], "notion" if r["finished"] else None,
                   r["comment"] or None, r["read_on"] or None, r["country"] or None, genre, genre, r["author"] or None, db.now(), bid))
        if r["notes"]: c.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?)", (bid, "notion", r["notes"]))
    c.commit()
    return n


def add(c, title, author=None, lang=None):
    i = c.execute("INSERT INTO books(title,author,lang,created) VALUES(?,?,?,?)", (db.clean("title", title), names.author(author), lang, db.now())).lastrowid
    c.commit()
    return i


def merge(c, keep, drop):
    """Two entries for one book. Files, notes and sends move to `keep`; what `keep` lacks is filled from `drop`."""
    a, b = (c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone() for i in (keep, drop))
    if not a or not b or keep == drop: raise ValueError("need two different books")
    if a["notion_id"] and b["notion_id"]: raise ValueError("both have a Notion record")
    c.execute(NOTES)
    for t in ("files", "sends", "known", "highlights"): c.execute("UPDATE %s SET book_id=? WHERE book_id=?" % t, (keep, drop))
    c.execute("UPDATE OR IGNORE notes SET book_id=? WHERE book_id=?", (keep, drop))
    c.execute("DELETE FROM books WHERE id=?", (drop,))
    for k in b.keys():
        if k != "id" and a[k] is None and b[k] is not None: c.execute("UPDATE books SET %s=? WHERE id=?" % k, (b[k], keep))
    c.execute("INSERT INTO history(book_id,at,field,old,new,src) VALUES(?,?,'merge',?,?,'user')", (keep, db.now(), json.dumps(dict(b), ensure_ascii=False), str(keep)))
    c.commit()
    return dict(c.execute("SELECT * FROM books WHERE id=?", (keep,)).fetchone())


def managed(c, i):
    """The files of a book that this program may change or move: those inside a folder with "manage": true."""
    m = config.managed()
    return [f for f in c.execute("SELECT * FROM files WHERE book_id=? AND missing=0 ORDER BY id", (i,)) if f["source"] in m and f["path"].startswith(str(m[f["source"]]) + "/")]


def forget(c, ids):
    """Remove books from the records. The files are not touched: copies in read-only folders are remembered, so that a
    scan does not bring the book back. The same book put into a managed folder later is a new book again."""
    c.execute(NOTES); out = []
    for i in ids:
        b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
        if not b: raise KeyError(i)
        if managed(c, i): raise ValueError("%d %s still has a file in a managed folder; remove the book on the shelf page instead" % (i, b["title"]))
        out.append(b["title"])
    with c:
        for i in ids:
            c.execute("INSERT OR IGNORE INTO forgotten SELECT sha, source FROM files WHERE book_id=? AND missing=0 AND sha IS NOT NULL", (i,))
            c.execute("INSERT OR IGNORE INTO forgotten SELECT notion_id, 'notion' FROM books WHERE id=? AND notion_id IS NOT NULL", (i,))
            c.execute("DELETE FROM files WHERE book_id=? AND missing=1", (i,)); c.execute("UPDATE files SET book_id=NULL WHERE book_id=?", (i,))
            for t in ("notes", "history", "sends", "known", "highlights"): c.execute("DELETE FROM %s WHERE book_id=?" % t, (i,))
            c.execute("DELETE FROM books WHERE id=?", (i,))
    return {"removed": out}


def remove(c, i, back=False, sure=False):
    """Take a book off the shelf until the next sync, or put it back. One with a status, rating, comment, notes or quotes needs `sure`."""
    c.execute(NOTES); b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
    if not b: raise KeyError(i)
    if not back and not sure and (any(b[k] for k in ("status", "rating", "comment")) or c.execute("SELECT 1 FROM notes WHERE book_id=? UNION SELECT 1 FROM highlights WHERE gone IS NULL AND book_id=?", (i, i)).fetchone()): raise ValueError("this book has a reading record; confirm first")
    c.execute("UPDATE books SET removed=? WHERE id=?", (None if back else b["removed"] or db.now(), i)); c.commit()
    return {"id": i, "removed": not back}


def clear(c, bin=None):
    """At a sync: files of removed books in managed folders move to the trash folder, which only the user empties, and the records go.
    Files in read-only folders stay where they are. A book whose files changed since it was removed is left waiting."""
    from . import scan
    done, moved, left = [], 0, []
    for b in c.execute("SELECT * FROM books WHERE removed IS NOT NULL ORDER BY id").fetchall():
        fs = managed(c, b["id"]); why = None
        for f in fs:
            p = Path(f["path"])
            try:
                if not p.exists(): why = "a file is no longer where it was; run bl scan"
                elif scan.stat(p) != (f["size"], f["mtime"]) or (f["seen"] or "") > b["removed"]: why = "a file is new or changed since the book was removed"
            except OSError as e: why = str(e)
        if why: left.append({"id": b["id"], "title": b["title"], "why": why}); continue
        try:
            for f in fs:
                p = Path(f["path"]); to = Path(bin or config.trash(f["source"])); to.mkdir(parents=True, exist_ok=True); t = to / p.name; n = 2
                while t.exists(): t = to / ("%s (%d)%s" % (p.stem, n, p.suffix)); n += 1
                p.rename(t); moved += 1
                c.execute("UPDATE files SET missing=1 WHERE id=?", (f["id"],)); c.commit()
        except OSError as e: left.append({"id": b["id"], "title": b["title"], "why": str(e)}); continue
        done += forget(c, [b["id"]])["removed"]
    return {"removed": done, "files moved": moved, "left": left}


def genres(c, tsv):
    n = 0
    for ln in tsv.splitlines():
        if "\t" not in ln: continue
        i, g = ln.split("\t")[:2]
        n += c.execute("UPDATE books SET genre=?, genre_src='claude' WHERE id=? AND (genre IS NULL OR genre_src='claude')", (g.strip(), int(i))).rowcount
    c.commit()
    return {"set": n}


def review(c, since=None, until=None):
    """Finished books of a period plus, separately, the ones with no date: they are never guessed into a period."""
    keep = ("title", "author", "lang", "genre", "country", "rating", "finished_on", "finished_src", "read_on", "comment")
    rows = [{k: b[k] for k in keep} for b in c.execute("SELECT * FROM counted WHERE status='finished' ORDER BY finished_on, id")]
    dated = [r for r in rows if r["finished_on"] and (not since or r["finished_on"] >= since[:len(r["finished_on"])]) and (not until or r["finished_on"] <= until)]
    other = [{k: b[k] for k in ("title", "author", "status", "genre", "rating")} for b in c.execute("SELECT * FROM counted WHERE status IN ('reading','dropped')")]
    return {"period": [since, until], "finished": dated, "finished_undated": [r for r in rows if not r["finished_on"]], "unfinished": other}


def todo(c):
    files = [dict(f) for f in c.execute("SELECT f.*, b.title AS book FROM files f JOIN shown b ON b.id=f.book_id WHERE missing=0 ORDER BY f.book_id") if not desk.annotated(f["path"])]
    by = {}
    for f in files: by.setdefault(f["book_id"], []).append(f)
    dup = []
    for bid, fs in by.items():
        if len(fs) < 2: continue
        shas, texts = {f["sha"] for f in fs}, {f["text_sha"] for f in fs}
        kind = "identical" if len(shas) == 1 else "same-text" if len(texts) == 1 and None not in texts else "same-title"
        dup.append({"book_id": bid, "title": fs[0]["book"], "kind": kind, "files": [{k: f[k] for k in ("id", "source", "format", "size", "text_len", "path")} for f in fs]})
    bad = [{"book_id": f["book_id"], "title": f["book"], "path": f["path"], "error": f["error"], "blocking": [i for i in db.issues(f) if not i[2]]}
           for f in files if f["error"] or any(not i[2] for i in db.issues(f))]
    q = lambda s: [dict(r) for r in c.execute(s)]
    return {"duplicates": dup, "bad_files": bad,
            "no_author": q("SELECT id,title FROM counted WHERE author IS NULL"),
            "stale_reading": q("SELECT id,title FROM counted WHERE status='reading' AND notion_id IS NOT NULL"),
            "dropped_from_notion": q("SELECT id,title FROM counted WHERE status='dropped' AND notion_id IS NOT NULL"),
            "finished_undated": q("SELECT id,title FROM counted WHERE status='finished' AND finished_on IS NULL"),
            "record_without_file": q("SELECT id,title,status FROM counted b WHERE status IS NOT NULL AND NOT EXISTS(SELECT 1 FROM files WHERE book_id=b.id AND missing=0)")}
