"""An optional companion folder for close reading, off unless config.json names one (docs/companion.md):
`books/<name>/<name>（注釈版）.epub` is an annotated edition, `books/<name>/desk/` holds reading pages that the companion's own
server shows. Only read from here. What is being read or finished is kept in the library alone; the companion knows just the place in the page."""
import json, os, re, unicodedata, urllib.parse, urllib.request
from pathlib import Path
from . import config, names

_C = config.C["companion"] or {}
DIR = config.path(_C["path"]) if _C.get("path") else None
URL = _C.get("url") or "http://localhost:8790"
SOURCE = _C.get("name") or "companion"
MARK = _C.get("mark") or "注釈版"      # what the file name of an annotated edition contains
nfc = lambda s: unicodedata.normalize("NFC", s)


def annotated(path):
    return bool(DIR) and MARK in nfc(os.path.basename(str(path)))


def find(c, name):
    """The book a companion folder belongs to."""
    b = c.execute("SELECT * FROM books WHERE desk=?", (name,)).fetchone()
    return b or next((x for x in c.execute("SELECT * FROM books WHERE lang='ja'").fetchall() if set(names.full_keys(x["title"])) & set(names.full_keys(name))), None)


def link(c):
    """Note on each book which companion folder it has, if that folder holds pages or an annotated edition."""
    n = 0
    if not DIR: return {"linked": 0}
    for d in sorted((DIR / "books").glob("*/")):
        if not (list((d / "desk").glob("*.html")) or any(annotated(p) for p in d.glob("*.epub"))): continue
        name = nfc(d.name); b = find(c, name)
        if b and b["desk"] != name: c.execute("UPDATE books SET desk=? WHERE id=?", (name, b["id"])); n += 1
    c.commit()
    return {"linked": n}


def pages(name):
    """The chapters that have a page: [{file, title, n}], in reading order; n = characters."""
    ps = sorted((DIR / "books" / name / "desk").glob("*.html")) if DIR and name else []
    if not ps: return []
    first = ps[0].read_text("utf-8", errors="ignore"); m = re.search(r'"toc":\s*(\[.*?\])', first)
    try: toc = {x["file"]: (i, x["n"]) for i, x in enumerate(json.loads(m[1]))} if m else {}
    except (ValueError, KeyError): toc = {}
    out = []
    for p in ps:
        with open(p, encoding="utf-8", errors="ignore") as f: t = re.search(r"<title>(.*?)</title>", f.read(4000))
        k = nfc(p.name); at, n = toc.get(p.name) or toc.get(k) or (len(toc), 0)
        out.append((at, {"file": k, "title": t[1].split(" · ")[0] if t else p.stem.split("_", 1)[-1], "n": n}))
    return [x for _, x in sorted(out, key=lambda x: (x[0], x[1]["file"]))]


def whole(chapters, pos):
    """Whole-book percentage by characters."""
    k, total = [f for f, _ in chapters], sum(n for _, n in chapters)
    if pos.get("file") not in k or not total: return None
    i = k.index(pos["file"])
    return round(100 * (sum(n for _, n in chapters[:i]) + chapters[i][1] * (pos.get("pct") or 0) / 100) / total)


def place(name):
    """The last place read on any device, from the companion; None when there is none or it does not answer."""
    try:
        with urllib.request.urlopen(URL + "/api/pos?book=" + urllib.parse.quote(name), timeout=2) as r: pos = list(json.load(r)["pos"].values())
        return max(pos, key=lambda x: x["at"]) if pos else None
    except (OSError, ValueError, KeyError): return None


def reader(b):
    """What the shelf needs to open a book in the companion: its pages and the last place; None without pages."""
    ps = pages(b["desk"]) if b["desk"] else []
    if not ps: return None
    p = place(b["desk"]); u = "/books/%s/desk/" % urllib.parse.quote(b["desk"])
    r = {"pages": [{"title": x["title"], "path": u + urllib.parse.quote(x["file"])} for x in ps], "last": None}
    if p and p.get("file"):
        r["last"] = {"title": p.get("title") or "", "pct": p.get("pct") or 0, "whole": whole([(x["file"], x["n"]) for x in ps], dict(p, file=nfc(p["file"]))),
                     "path": u + urllib.parse.quote(p["file"]) + "#p=%s" % (p.get("p") or 0)}
    return r


def progress(b):
    """{'pct', 'text'} of a book being read: the live place in the companion, else the `progress` typed on the shelf ("16% Chapter 3")."""
    r = reader(b)
    if r and r["last"]: return {"pct": r["last"]["whole"], "text": "%s %s%%" % (r["last"]["title"], r["last"]["pct"])}
    t = b["progress"]; m = re.search(r"(\d{1,3})(?:\.\d+)?\s*[%％]", t or "")
    return {"pct": min(100, int(m[1])) if m else None, "text": re.sub(r"^\s*\d{1,3}(?:\.\d+)?\s*[%％]\s*", "", t)} if t else None
