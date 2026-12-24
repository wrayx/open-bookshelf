"""Find book files, read what they say about themselves, and attach each file to a book. Read-only on the files."""
import hashlib, json, os, re, sqlite3, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import config, db, desk, epub, names

EXTS = {".epub", ".mobi", ".azw3", ".azw"}


def sources():
    """The folders in config.json, and the companion's if there is one (of that only the annotated editions)."""
    return config.roots() + ([(desk.SOURCE, desk.DIR / "books")] if desk.DIR else [])


def find(where=None):
    skip = config.skip()
    for src, root in where or sources():
        for d, subs, files in os.walk(str(root)):
            subs.sort()      # the same order, so the same ids, on every computer
            for s in list(subs):
                if s in skip: subs.remove(s)
                elif s.lower().endswith(".epub"):      # Apple Books keeps some EPUBs unpacked
                    subs.remove(s); yield src, Path(d) / s
            for f in sorted(files):
                p = Path(d) / f
                if p.suffix.lower() in EXTS and not f.startswith(".") and (src != desk.SOURCE or desk.annotated(p)): yield src, p


def stat(p):
    if p.is_dir():
        st = [x.stat() for x in p.rglob("*") if x.is_file()]
        return sum(s.st_size for s in st), max([s.st_mtime for s in st] or [0])
    s = p.stat()
    return s.st_size, s.st_mtime


def inspect(src, p, covers):
    size, mtime = stat(p)
    r = dict(path=str(p), source=src, format=p.suffix[1:].lower(), size=size, mtime=mtime, title=None, author=None, isbn=None,
             lang_tag=None, lang=None, cover=0, issues="[]", error=None, text_sha=None, text_len=None)
    r["sha"] = epub.sha_file(p)
    if r["format"] != "epub": return r
    try:
        b = epub.Book(p)
        r["title"], r["author"] = (b.dc("title") or [None])[0], ", ".join(b.dc("creator")) or None
        r["isbn"], r["lang_tag"] = b.isbn(), (b.dc("language") or [None])[0]
        t = b.text()
        r["lang"], r["text_len"] = epub.detect(t), len(re.sub(r"\s+", "", t))
        if r["text_len"] > 2000: r["text_sha"] = hashlib.sha256(re.sub(r"[\W_]+", "", t).encode()).hexdigest()
        r["issues"] = json.dumps(b.audit(r["lang"]), ensure_ascii=False)
        img = b.cover()
        if img: r["cover"] = int(thumb(img, covers / (r["sha"][:24] + ".jpg")))
        b.box.close()
    except Exception as e:
        r["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    return r


def thumb(img, out):
    if out.exists(): return True
    with tempfile.NamedTemporaryFile(suffix=".img") as t:
        t.write(img); t.flush()
        q = subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", "70", "-Z", "480", t.name, "--out", str(out)], capture_output=True)
    return q.returncode == 0 and out.exists()


def scan(c, where=None, workers=6, log=print):
    if not (where or sources()): raise ValueError("no folder of books yet; add one with: ./bl init FOLDER")
    covers = db.DATA / "covers"; covers.mkdir(parents=True, exist_ok=True)
    known = {r["path"]: r for r in c.execute("SELECT * FROM files")}
    todo, seen = [], set()
    for src, p in find(where):
        seen.add(str(p)); k = known.get(str(p))
        if k and not k["error"] and (k["size"], k["mtime"]) == stat(p):
            if k["missing"]: c.execute("UPDATE files SET missing=0 WHERE id=?", (k["id"],))
            continue
        todo.append((src, p))
    log("found %d, to read %d" % (len(seen), len(todo)))
    with ThreadPoolExecutor(workers) as ex:
        fs = {ex.submit(inspect, s, p, covers): p for s, p in todo}
        for n, f in enumerate(fs, 1):       # in the order of the folders, not of the fastest file
            try: r = f.result()
            except Exception as e: log("cannot read %s: %s" % (fs[f], e)); continue
            r["seen"] = db.now(); r["missing"] = 0
            cols = list(r)
            c.execute("INSERT INTO files(%s) VALUES(%s) ON CONFLICT(path) DO UPDATE SET %s" % (
                ",".join(cols), ",".join("?" * len(cols)), ",".join("%s=excluded.%s" % (k, k) for k in cols if k != "path")), [r[k] for k in cols])
            c.commit()
            if n % 50 == 0: log("%d/%d" % (n, len(todo)))
    roots = [str(r) for _, r in (where or sources()) if Path(r).exists()]
    for path, k in known.items():
        if path not in seen and any(path.startswith(r + "/") for r in roots): c.execute("UPDATE files SET missing=1 WHERE id=?", (k["id"],))
    c.commit()
    attach(c, log)


def calibre_meta():
    """path -> (title, authors) as edited in calibre; its database is opened read-only."""
    out = {}
    for _, lib in config.roots():
        if not (lib / "metadata.db").exists(): continue
        q = sqlite3.connect((lib / "metadata.db").resolve().as_uri() + "?mode=ro", uri=True)
        for t, path, name, fmt, au in q.execute("""SELECT b.title,b.path,d.name,d.format,(SELECT group_concat(a.name,', ') FROM books_authors_link l
              JOIN authors a ON a.id=l.author WHERE l.book=b.id) FROM books b JOIN data d ON d.book=b.id"""):
            out[str(lib / path / (name + "." + fmt.lower()))] = (t, (au or "").replace("|", ","))
        q.close()
    return out


def good(s):
    return bool(s) and not names.JUNK.match(s.strip()) and names.key(s) != "" and "\ufffd" not in s


def best_title(f, cal):
    """calibre's title, else the file's own, else the file name. Site tags are dropped from what is shown."""
    stem = names.filename_title(Path(f["path"]).stem)
    if f["author"] and names.JUNK.match(f["author"].strip()) and f["path"] not in cal: return stem
    for t in ((cal.get(f["path"]) or (None,))[0], f["title"]):
        if good(t) and not re.match(r"^[\w-]+\.(docx?|txt|html?|indd)$", t, re.I): return names.SITE.sub(" ", t).strip() or stem
    return stem


def attach(c, log=print):
    """Files with the same bytes, the same text, or the same title and no conflicting author belong to one book."""
    cal = calibre_meta()
    def index():
        ix = {}
        for b in c.execute("SELECT * FROM books"):
            for k in names.title_keys(b["title"]): ix.setdefault(k, []).append(b["id"])
        return ix
    ix, made = index(), 0
    new = c.execute("SELECT * FROM files f WHERE book_id IS NULL AND NOT EXISTS(SELECT 1 FROM forgotten x WHERE x.sha=f.sha AND x.source=f.source) ORDER BY id").fetchall()
    for f in sorted(new, key=lambda f: f["path"] not in cal):      # calibre first: its titles were edited by hand
        title = best_title(f, cal)
        author = (cal.get(f["path"]) or (None, None))[1] or f["author"]
        author = names.tidy_author(author) if good(author) else None
        title, author = names.tidy_title(title, author), names.author(author)
        lang = f["lang"] or {"ja": "ja", "han": "zh", "latin": "en"}.get(names.script(title))
        kind = "comic" if db.in_folder(f["path"], "comics") or (f["format"] == "epub" and not f["error"] and f["size"] > 2e7 and (f["text_len"] or 0) < 8000) else "book"
        hit = c.execute("SELECT book_id FROM files WHERE book_id IS NOT NULL AND (sha=? OR (text_sha IS NOT NULL AND text_sha=?)) LIMIT 1", (f["sha"], f["text_sha"])).fetchone()
        hit = hit or c.execute("SELECT book_id FROM known JOIN books ON books.id=book_id WHERE sha=?", (f["sha"],)).fetchone()
        bid = hit[0] if hit else None
        if f["source"] == desk.SOURCE and not bid:       # the folder is named after the book
            title = desk.nfc(Path(f["path"]).parent.name); b = desk.find(c, title); bid = b["id"] if b else None
        if not bid:
            for k in names.full_keys(title):
                for i in ix.get(k, []) if k else []:
                    b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
                    if k in names.full_keys(b["title"]) and (not b["lang"] or not lang or b["lang"] == lang) and b["kind"] == kind and not names.authors_conflict(b["author"], author):
                        bid = i; break
                if bid: break
        if not bid and author and lang == "en" and kind == "book":      # "X" and "X: a subtitle" by the same author
            sub = lambda t: names.key(re.split(r"\s*:\s*", t)[0]) if ":" in t else None
            for i in ix.get(sub(title) or names.key(title), []):
                b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
                if b["lang"] == "en" and (":" in b["title"]) != (":" in title) and names.author_parts(names.author(b["author"])) & names.author_parts(author) \
                        and names.key(re.split(":", b["title"])[0]) == names.key(re.split(":", title)[0]):
                    bid = i; break
        if not bid:
            bid = c.execute("INSERT INTO books(title,author,lang,kind,created) VALUES(?,?,?,?,?)", (title, author, lang, kind, db.now())).lastrowid
            made += 1
            for k in names.title_keys(title): ix.setdefault(k, []).append(bid)
        else:
            c.execute("UPDATE books SET author=COALESCE(author,?), lang=COALESCE(lang,?) WHERE id=?", (author, lang, bid))
        c.execute("UPDATE files SET book_id=? WHERE id=?", (bid, f["id"]))
    c.commit()
    log("books: +%d, %d in all" % (made, c.execute("SELECT count(*) FROM books").fetchone()[0]))
