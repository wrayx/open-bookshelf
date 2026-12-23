"""One clear cover per book: on the shelf and inside the EPUB, so the Kindle shows the same picture.

The picture comes from an Amazon link, an ASIN / ISBN, an image address or a local file. An EPUB is rebuilt aside, checked
(same text, no new problems, the new cover is the one readers will find) and only then put in place; the untouched
original goes to data/originals once, for `undo`. Only files in folders with "manage": true are changed."""
import collections, hashlib, html, json, os, re, shutil, struct, subprocess, tempfile, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urlparse
from . import db, epub, records

FULL, OLD = db.DATA / "covers/full", db.DATA / "originals"
AMAZON = re.compile(r"^(www\.|smile\.)?amazon\.(com|co\.uk|co\.jp|de|fr|it|es|ca|cn|nl|com\.au|in)$")
IMAGES = re.compile(r"^(m\.media-amazon\.com|images-[a-z]{2}\.ssl-images-amazon\.com|images-(na|eu|fe|cn)\.ssl-images-amazon\.com)$")
MIN = 1000      # pixels high; Kindle asks for 1000 at least
NAME = "bl-cover.jpg"
TODO = "CREATE TABLE IF NOT EXISTS cover_todo(file_id INTEGER PRIMARY KEY, sha TEXT)"


def size(b):
    """(width, height) of a JPEG, PNG or GIF."""
    if b[:8] == b"\x89PNG\r\n\x1a\n": return struct.unpack(">II", b[16:24])
    if b[:3] == b"GIF": return struct.unpack("<HH", b[6:10])
    i = 2
    while b[:2] == b"\xff\xd8" and i < len(b) - 9:
        m = b[i + 1]
        if b[i] != 0xFF or m == 0xFF: i += 1
        elif 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC): return struct.unpack(">HH", b[i + 5:i + 9])[::-1]
        elif m == 1 or 0xD0 <= m <= 0xD8: i += 2
        else: i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None


def asin(s):
    """The ten characters Amazon files a cover under: from a product link, an ASIN, an ISBN-10 or an ISBN-13."""
    s = s.strip(); u = urlparse(s)
    if u.scheme in ("http", "https"):
        m = AMAZON.match(u.hostname or "") and re.search(r"/(?:dp|gp/product|gp/aw/d|product)/([A-Z0-9]{10})(?=[/?]|$)", u.path + "/", re.I)
        return m[1].upper() if m else None
    d = re.sub(r"[\s-]", "", s).upper()
    if re.fullmatch(r"978\d{10}", d):
        n = d[3:12]; k = (11 - sum((10 - i) * int(x) for i, x in enumerate(n)) % 11) % 11
        return n + ("X" if k == 10 else str(k))
    return d if re.fullmatch(r"[A-Z0-9]{10}", d) else None


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        if urlparse(r.url).scheme not in ("http", "https"): raise ValueError("not a web address")
        b = r.read(30_000_001)
    if len(b) > 30_000_000: raise ValueError("the picture is over 30 MB")
    return b


def fetch(src, web=False):
    """(image bytes, where it came from). `web` = asked from the shelf page: Amazon only."""
    a = asin(src)
    if a:
        best = None
        for u in ("https://m.media-amazon.com/images/P/%s.01.MAIN._SCRM_.jpg", "https://images-na.ssl-images-amazon.com/images/P/%s.01._SCRM_SL2500_.jpg", "https://images-na.ssl-images-amazon.com/images/P/%s.09._SCRM_SL2500_.jpg"):
            try: b = get(u % a)
            except OSError: continue
            d = size(b)
            if d and d[1] > 50 and (not best or d[1] > best[1][1]): best = (b, d)
            if best and best[1][1] >= 1600: break
        if not best: raise ValueError("Amazon has no picture under %s" % a)
        return best[0], "amazon:" + a
    u = urlparse(src.strip())
    if u.scheme in ("http", "https"):
        if web and not (u.scheme == "https" and IMAGES.match(u.hostname or "")): raise ValueError("paste an Amazon product link, an ISBN or an Amazon image address")
        # "…/I/71abc._SY466_.jpg" is a small rendering; without the middle part it is the full picture
        s = re.sub(r"\._[^/]*_(?=\.\w+$)", "", src.strip()) if IMAGES.match(u.hostname or "") else src.strip()
        return get(s), s
    if web: raise ValueError("paste an Amazon product link, an ISBN or an Amazon image address")
    p = Path(src).expanduser()
    if not p.is_file(): raise ValueError("no such picture: %s" % src)
    return p.read_bytes(), "file"


def sips(b, high, q):
    with tempfile.TemporaryDirectory() as t:
        i, o = Path(t) / "i.img", Path(t) / "o.jpg"; i.write_bytes(b); d = size(b)
        if not d:      # WebP and others: ask sips, so that a small picture is not blown up
            m = re.findall(rb"pixel(?:Width|Height): (\d+)", subprocess.run(["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", str(i)], capture_output=True).stdout)
            if len(m) != 2: raise ValueError("cannot read that picture")
            d = int(m[0]), int(m[1])
        cmd = ["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", str(q)] + (["--resampleHeight", str(high)] if d[1] > high else [])
        r = subprocess.run(cmd + [str(i), "--out", str(o)], capture_output=True)
        if r.returncode or not o.exists(): raise ValueError("cannot read that picture")
        return o.read_bytes()


def page(title, src):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title><style type="text/css">body{margin:0;padding:0;text-align:center}img{max-width:100%%;max-height:100%%}</style></head>'
            '<body><div><img src="%s" alt="%s"/></div></body></html>' % (html.escape(title), src, html.escape(title))).encode()


def refs(b, doc):
    s = b.box.read(doc).decode("utf-8", "replace")
    return s, [epub.join(doc, html.unescape(x)) for x in re.findall(r'<(?:img|(?:\w+:)?image)\b[^>]*?\b(?:src|href)\s*=\s*["\']([^"\']+)', s)]


def replace(src, dst, jpeg):
    """Write `src` with a new cover to `dst`. The old picture goes too, unless some page still shows it."""
    b = epub.Book(src)
    if any(c == "drm" for c, _, _ in b.audit()): raise ValueError("encrypted book")
    ids = {m.get("content") for m in b.opf.iter(epub.OPF + "meta") if m.get("name") == "cover"}
    old = {v[0] for i, v in b.items.items() if (i in ids or "cover-image" in v[2].split()) and v[1].startswith("image/")}
    new = epub.join(b.opf_name, NAME); docs, front = b.chapters(), None
    for n, d in enumerate(docs[:2]):        # a leading page that is only a picture is the cover page
        s, r = refs(b, d)
        blank = not re.sub(r"\s|&#160;|&nbsp;|\xa0", "", re.sub(r"(?is)<(head|script|style)\b.*?</\1\s*>|<[^>]+>", "", s))
        d0 = size(b.box.read(r[0])) if n == 0 and r and r[0] in b.box.set else None      # a logo or a title strip is not a cover
        if blank and len(set(r)) == 1 and (r[0] in old or n == 0 and (not old or d0 and .55 < d0[0] / d0[1] < .85)): front = d; old.add(r[0]); break
    shown = {x for i, v in b.items.items() if v[0] in b.box.set and v[0] != front and v[1] in (epub.XHTML, "image/svg+xml") for x in refs(b, v[0])[1]}
    css = " ".join(b.box.read(v[0]).decode("utf-8", "replace") for v in b.items.values() if v[1] == "text/css" and v[0] in b.box.set)
    drop = {x for x in old if x not in shown and x.rsplit("/", 1)[-1] not in css} | {new}
    gone = {i for i, v in b.items.items() if v[0] in drop}
    s = b.box.read(b.opf_name).decode("utf-8-sig"); attr = lambda t, a: (re.search(r'\b%s\s*=\s*["\']([^"\']*)' % a, t) or [0, ""])[1]
    s = re.sub(r"<(?:\w+:)?meta\b[^>]*?(?:/>|>\s*</(?:\w+:)?meta>)", lambda m: "" if attr(m[0], "name") == "cover" else m[0], s)
    s = re.sub(r"<(?:\w+:)?item\b[^>]*?(?:/>|>\s*</(?:\w+:)?item>)", lambda m: "" if html.unescape(attr(m[0], "id")) in gone else re.sub(r'\s*\bproperties\s*=\s*"\s*"', "", re.sub(r'(\bproperties\s*=\s*"[^"]*?)\s*\bcover-image\b', r"\1", m[0])), s)
    three = re.search(r'<(?:\w+:)?package\b[^>]*\bversion\s*=\s*["\']3', s)
    s, n1 = re.subn(r"<((?:\w+:)?)manifest\b[^>]*>", lambda m: m[0] + '<%sitem id="bl-cover" href="%s" media-type="image/jpeg"%s/>' % (m[1], NAME, ' properties="cover-image"' if three else ""), s, count=1)
    pre = (re.search(r"<((?:\w+:)?)manifest\b", s) or [0, ""])[1]
    s, n2 = re.subn(r"</(?:\w+:)?metadata\s*>", lambda m: '<%smeta name="cover" content="bl-cover"/>' % pre + m[0], s, count=1)
    if not n1 or not n2: raise ValueError("unusual package file")
    with zipfile.ZipFile(str(dst), "w") as z:
        z.writestr("mimetype", b"application/epub+zip", zipfile.ZIP_STORED)
        for n in b.box.names:
            if n == "mimetype" or n in drop: continue
            raw = s.encode() if n == b.opf_name else page((b.dc("title") or ["Cover"])[0], os.path.relpath(new, os.path.dirname(front) or ".")) if n == front else b.box.read(n)
            z.writestr(n, raw, zipfile.ZIP_DEFLATED)
        z.writestr(new, jpeg, zipfile.ZIP_STORED)
    a = epub.Book(dst); lang = epub.detect(b.text()); flat = lambda k: re.sub(r"\s+", "", k.text())
    worse = collections.Counter((x[0], x[1]) for x in a.audit(lang)) - collections.Counter((x[0], x[1]) for x in b.audit(lang))
    ok = flat(a) == flat(b) and a.cover() == jpeg and not worse and len(a.spine) == len(b.spine)
    a.box.close(); b.box.close()
    if not ok: Path(dst).unlink(); raise ValueError("the rebuilt book did not pass its check, so nothing was changed")


def refresh(c, f):
    from . import scan
    r = scan.inspect(f["source"], Path(f["path"]), db.DATA / "covers"); r.update(seen=db.now(), missing=0)
    c.execute("UPDATE files SET %s WHERE id=?" % ",".join(k + "=?" for k in r), list(r.values()) + [f["id"]])


def masters(c, i):
    return [f for f in records.managed(c, i) if f["format"] == "epub" and not f["error"]]


def put(c, i, src, file=None, every=False, small=False, web=False):
    b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
    if not b: raise KeyError(i)
    fs = masters(c, i)
    if file: fs = [f for f in fs if f["id"] == file]
    elif len(fs) > 1 and not every: raise ValueError("this book has %d EPUBs; say --file ID or --all: %s" % (len(fs), "; ".join("%d %s" % (f["id"], Path(f["path"]).name) for f in fs)))
    if file and not fs: raise ValueError("no such file for this book")
    raw, where = fetch(src, web); d = size(raw)
    if not d: raw = sips(raw, 2560, 95); d = size(raw)
    if d and d[1] < MIN and not small: raise ValueError("only %dx%d, under %d high; use another edition (or --small)" % (d[0], d[1], MIN))
    jpeg = sips(raw, 2560, 88); d = size(jpeg)
    if not .5 <= d[0] / d[1] <= .95 and not small: raise ValueError("%dx%d is not the shape of a book cover (--small takes it anyway)" % d)
    k = hashlib.sha256(jpeg).hexdigest()[:24]; FULL.mkdir(parents=True, exist_ok=True); OLD.mkdir(parents=True, exist_ok=True)
    try: built = build(fs, jpeg); wait = []
    except PermissionError: built, wait = [], fs        # macOS keeps some background programs out of iCloud Drive; `apply` finishes the job
    (FULL / (k + ".jpg")).write_bytes(jpeg); (db.DATA / "covers" / (k + ".jpg")).write_bytes(sips(jpeg, 900, 85))
    place(c, built); c.execute(TODO)
    for f in fs: c.execute("DELETE FROM cover_todo WHERE file_id=?", (f["id"],))
    for f in wait: c.execute("INSERT INTO cover_todo VALUES(?,?)", (f["id"], k))
    c.execute("UPDATE books SET cover=?, cover_src=?, updated=? WHERE id=?", (k, where, db.now(), i)); c.commit()
    return {"id": i, "title": b["title"], "size": "%dx%d" % d, "from": where, "epubs": [Path(f["path"]).name for f, _ in built], "waiting": [Path(f["path"]).name for f in wait]}


def build(fs, jpeg):
    """Rebuild every file aside first, so that one that fails leaves all of them as they were."""
    built = []
    try:
        for f in fs:
            t = OLD / ("new-%d.epub" % f["id"]); replace(f["path"], t, jpeg); built.append((f, t))
    except Exception:
        for _, t in built: t.unlink()
        raise
    return built


def place(c, built):
    for f, t in built:
        keep = OLD / ("%d.epub" % f["id"])
        if not keep.exists(): shutil.copy2(f["path"], keep)
        os.replace(t, f["path"]); refresh(c, f)


def apply(c):
    """Put covers chosen on the shelf page into the EPUBs that page was not allowed to open."""
    c.execute(TODO); done, left = [], []
    for f in c.execute("SELECT f.*, t.sha AS want FROM cover_todo t JOIN files f ON f.id=t.file_id WHERE missing=0").fetchall():
        try: place(c, build([f], (FULL / (f["want"] + ".jpg")).read_bytes()))
        except (OSError, ValueError) as e: left.append("%s: %s" % (Path(f["path"]).name, e)); continue
        c.execute("DELETE FROM cover_todo WHERE file_id=?", (f["id"],)); c.commit(); done.append(Path(f["path"]).name)
    return {"done": done, "left": left}


def undo(c, i):
    n = []
    for f in masters(c, i):
        keep = OLD / ("%d.epub" % f["id"])
        if keep.exists(): shutil.copyfile(keep, f["path"]); refresh(c, f); keep.unlink(); n.append(Path(f["path"]).name)
    c.execute(TODO); c.execute("DELETE FROM cover_todo WHERE file_id IN (SELECT id FROM files WHERE book_id=?)", (i,))
    c.execute("UPDATE books SET cover=NULL, cover_src=NULL, updated=? WHERE id=?", (db.now(), i)); c.commit()
    return {"id": i, "restored": n}


def weak(c, every=False):
    """Books whose cover is missing or under MIN; those with a status first. Fan fiction and comics have no edition to look for."""
    out = []
    for b in c.execute("SELECT * FROM counted WHERE cover IS NULL AND coalesce(genre,'') NOT LIKE '%Fanfic%' ORDER BY status IS NULL, status, title").fetchall():
        if not every and b["status"] not in ("finished", "reading", "want"): continue
        fs = c.execute("SELECT * FROM files WHERE book_id=? AND missing=0 AND format='epub' AND error IS NULL", (b["id"],)).fetchall(); best = None
        if not fs and not b["status"]: continue
        for f in fs:
            k = epub.Book(f["path"]); im = k.cover(); k.box.close(); d = size(im) if im else None
            if d and (not best or d[1] > best[1]): best = d
        if not best or best[1] < MIN: out.append({"id": b["id"], "title": b["title"], "author": b["author"], "lang": b["lang"], "status": b["status"], "now": "%dx%d" % best if best else None, "isbn": next((f["isbn"] for f in fs if f["isbn"]), None), "epubs": len(fs)})
    return out
