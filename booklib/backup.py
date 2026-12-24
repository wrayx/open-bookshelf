"""Reading records as text in `records/` of the library folder, for a private git repository. Never file paths or the Kindle address. The only words
from a book are the quotes you kept."""
import json
from . import llm, db, records

DIR = db.HOME / "records"


def _write(p, rows):
    tmp = p.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(p)


def export(c, d=None):
    d = d or DIR
    llm.tables(c)
    (d / "notes").mkdir(parents=True, exist_ok=True)
    books = []
    for b in c.execute("SELECT * FROM books ORDER BY id").fetchall():
        r = {k: b[k] for k in b.keys() if b[k] is not None}
        # hashes of the files, so that a scan on another computer finds the same book again
        r["files"] = sorted({x[0] for x in c.execute("SELECT sha FROM files WHERE book_id=? AND sha IS NOT NULL UNION SELECT sha FROM known WHERE book_id=?", (b["id"], b["id"]))})
        books.append(r)
    _write(d / "books.jsonl", books)
    _write(d / "history.jsonl", [dict(r) for r in c.execute("SELECT * FROM history ORDER BY id")])
    _write(d / "sends.jsonl", [dict(r) for r in c.execute("SELECT id,book_id,at,via,fixes,result FROM sends ORDER BY id")])
    _write(d / "forgotten.jsonl", [dict(r) for r in c.execute("SELECT * FROM forgotten ORDER BY 1,2")])
    _write(d / "talks.jsonl", [dict(r) for r in c.execute("SELECT * FROM talks ORDER BY id")])
    _write(d / "readings.jsonl", [dict(r) for r in c.execute("SELECT * FROM readings ORDER BY key")])
    _write(d / "highlights.jsonl", [dict(r) for r in c.execute("SELECT * FROM highlights ORDER BY book_id, COALESCE(pos,loc,1e9), id")])
    keep = set()
    for n in c.execute("SELECT * FROM notes").fetchall():
        p = d / "notes" / ("%d.%s.md" % (n["book_id"], n["src"]))
        p.write_bytes(n["md"].encode("utf-8")); keep.add(p.name)
    for p in (d / "notes").glob("*.*.md"):
        if p.name not in keep: p.unlink()
    return {"books": len(books), "notes": len(keep), "folder": str(d)}


def restore(c, d=None):
    """Into an empty library only. Run `bl scan` afterwards to link the files on this computer."""
    d = d or DIR
    if c.execute("SELECT count(*) FROM books").fetchone()[0]: raise ValueError("the library is not empty; restore only fills an empty one")
    llm.tables(c)
    rows = lambda n: [json.loads(x) for x in (d / n).read_text(encoding="utf-8").split("\n") if x]

    def put(table, r):
        cols = {x[1] for x in c.execute("PRAGMA table_info(%s)" % table)}
        r = {k: v for k, v in r.items() if k in cols}
        c.execute("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(r), ",".join("?" * len(r))), list(r.values()))
    n = 0
    with c:
        for b in rows("books.jsonl"):
            shas = b.pop("files", []); put("books", b); n += 1
            for s in shas: c.execute("INSERT OR IGNORE INTO known VALUES(?,?)", (s, b["id"]))
        for r in rows("history.jsonl"): put("history", r)
        for r in rows("sends.jsonl"): put("sends", r)
        if (d / "forgotten.jsonl").exists():
            for r in rows("forgotten.jsonl"): put("forgotten", r)
        for t in ("talks", "readings", "highlights"):
            if (d / (t + ".jsonl")).exists():
                for r in rows(t + ".jsonl"): put(t, r)
        for p in (d / "notes").glob("*.*.md"):
            i, src = p.name[:-3].split(".", 1)
            c.execute("INSERT INTO notes VALUES(?,?,?)", (int(i), src, p.read_bytes().decode("utf-8")))
    return {"books": n}
