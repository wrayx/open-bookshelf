"""SQLite store. Everything you type lives here; book files are only ever read."""
import json, os, sqlite3
from datetime import datetime
from pathlib import Path
from . import config

HOME = config.HOME
DATA = Path(os.environ.get("BOOKLIB_DATA") or HOME / "data")
STATUSES = ("want", "reading", "finished", "dropped")
EDITABLE = ("title", "author", "lang", "genre", "status", "rating", "finished_on", "comment", "kind", "progress", "read_on")

SCHEMA = """
CREATE TABLE IF NOT EXISTS books(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT, lang TEXT, genre TEXT, genre_src TEXT,
  kind TEXT DEFAULT 'book', status TEXT, rating REAL, finished_on TEXT, finished_src TEXT, comment TEXT,
  read_on TEXT, country TEXT, notion_id TEXT UNIQUE, desk TEXT, created TEXT, updated TEXT, cover TEXT, cover_src TEXT, progress TEXT, removed TEXT);
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY, book_id INTEGER REFERENCES books(id), path TEXT UNIQUE NOT NULL, source TEXT, format TEXT,
  size INTEGER, mtime REAL, sha TEXT, text_sha TEXT, text_len INTEGER, title TEXT, author TEXT, isbn TEXT,
  lang_tag TEXT, lang TEXT, cover INTEGER DEFAULT 0, issues TEXT, error TEXT, seen TEXT, missing INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sends(
  id INTEGER PRIMARY KEY, book_id INTEGER, file_id INTEGER, at TEXT, address TEXT, via TEXT, fixes TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY, book_id INTEGER, at TEXT, field TEXT, old TEXT, new TEXT, src TEXT);
-- Quotes, with the note written on each (highlights.py). src: kindle and reader (exports, of the Kindle app and the companion), user (typed on the shelf).
-- A row without text is a note on no passage. pos = its place when it has no location of its own; edited = the note was changed here, so an
-- import leaves it alone; gone = removed here, kept so that an import does not bring it back.
-- kind = liked, stuck or '' as set on the shelf; NULL = go by the colour (highlights.KINDS).
CREATE TABLE IF NOT EXISTS highlights(
  id INTEGER PRIMARY KEY, book_id INTEGER, src TEXT, text TEXT, note TEXT, color TEXT, chapter TEXT, page TEXT, loc INTEGER, added TEXT, pos REAL, edited TEXT, gone TEXT, kind TEXT);
-- Files (and Notion records, source 'notion') of books that were removed: left alone, never made into a book again.
CREATE TABLE IF NOT EXISTS forgotten(sha TEXT, source TEXT, PRIMARY KEY(sha, source));
CREATE TABLE IF NOT EXISTS known(sha TEXT PRIMARY KEY, book_id INTEGER);  -- file hashes from a restored backup
"""


def in_folder(path, kind):
    """Is the file in a folder that config.json lists under `folders`.`kind`?"""
    return any("/%s/" % n in path for n in config.C["folders"][kind])


def views():
    """`shown`: not removed, and no file in a hidden folder (the record is kept). `removed` = when it was taken off the shelf; it waits
    for the next sync (records.clear) and can be put back until then. `counted`: what the statistics count, so neither comics nor fan fiction."""
    def inside(kind):
        q = " OR ".join("instr(path,'/%s/')>0" % n.replace("'", "''") for n in config.C["folders"][kind]) or "0"
        return "SELECT book_id FROM files WHERE missing=0 AND book_id IS NOT NULL AND (%s)" % q
    return {"shown": "CREATE VIEW shown AS SELECT * FROM books WHERE removed IS NULL AND id NOT IN (%s)" % inside("hidden"),
            "counted": "CREATE VIEW counted AS SELECT * FROM shown WHERE kind='book' AND id NOT IN (%s)" % inside("fanfic")}


def now():
    return datetime.now().isoformat(timespec="seconds")


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DATA / "library.db"), timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    have = {r[1] for r in c.execute("PRAGMA table_info(books)")}
    for k in ("cover", "cover_src", "progress", "removed"):
        if k not in have: c.execute("ALTER TABLE books ADD COLUMN %s TEXT" % k)
    want = views()
    if {r[0]: r[1] for r in c.execute("SELECT name,sql FROM sqlite_master WHERE type='view'")} != want:      # new library, or other folder names
        c.executescript("BEGIN IMMEDIATE; DROP VIEW IF EXISTS counted; DROP VIEW IF EXISTS shown; %s; %s; COMMIT;" % (want["shown"], want["counted"]))
    return c


def clean(field, v):
    if isinstance(v, str):
        v = v.strip()
    if v in ("", None):
        if field == "title":
            raise ValueError("title cannot be empty")
        return None
    if field == "status" and v not in STATUSES:
        raise ValueError("unknown status")
    if field == "rating":
        v = float(v)
        if not 0 <= v <= 10:
            raise ValueError("rating is 0-10")
    if field == "finished_on":
        # a year, a month or a day: a half-remembered date stays half-remembered
        for f in ("%Y-%m-%d", "%Y-%m", "%Y"):
            try:
                datetime.strptime(v, f)
                break
            except ValueError:
                pass
        else:
            raise ValueError("date is YYYY, YYYY-MM or YYYY-MM-DD")
    return v


def update_book(c, book_id, changes, src="user"):
    """Apply edits and keep the old values in `history`. Finishing a book dates it today unless a date is given."""
    b = c.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
    if not b:
        raise KeyError(book_id)
    ch = {k: clean(k, v) for k, v in changes.items() if k in EDITABLE}
    if ch.get("status") == "finished" and b["status"] != "finished" and not b["finished_on"] and "finished_on" not in ch:
        ch["finished_on"] = datetime.now().strftime("%Y-%m-%d")
    if "finished_on" in ch:
        ch["finished_src"] = src if ch["finished_on"] else None
    if "genre" in ch:
        ch["genre_src"] = src
    for k, v in ch.items():
        if b[k] != v:
            c.execute("UPDATE books SET %s=?, updated=? WHERE id=?" % k, (v, now(), book_id))
            if k in EDITABLE: c.execute("INSERT INTO history(book_id,at,field,old,new,src) VALUES(?,?,?,?,?,?)",
                      (book_id, now(), k, None if b[k] is None else str(b[k]), None if v is None else str(v), src))
    c.commit()
    return dict(c.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone())


def issues(row):
    return json.loads(row["issues"] or "[]")
