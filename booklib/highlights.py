"""Quotes: passages of a book and what you wrote on them. They come from the Kindle app (Share > Export notebook, an HTML file),
from the companion (a JSON file of marks, docs/companion.md) or are typed on the shelf.

The Kindle export is written in the language of the app. Nothing here depends on its words: a highlight has a colour, a note has none, and a
bookmark has no text. Bookmarks are counted and left out. The exported file is only read."""
import json, re, unicodedata
from html.parser import HTMLParser

from . import config, db, desk, names, records

MAX = 3000000               # characters in one exported file; a long book with 200 highlights has 75,000
# The two marks a quote can have, and the Kindle colours that stand for them. Yellow is a plain quote; orange keeps its name.
KINDS = {"pink": "stuck", "blue": "liked", "stuck": "stuck", "liked": "liked"}
WORD = 10                   # characters; a stuck mark shorter than this is a word to look up, not a quote
PARTS = ("bookTitle", "authors", "sectionHeading", "noteHeading", "noteText")


class _Export(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows, self.part, self.depth, self.text, self.color = [], None, 0, [], None

    def handle_starttag(self, tag, attrs):
        cls = (dict(attrs).get("class") or "").split()
        if self.part and tag == "span":
            for x in cls:
                m = re.match(r"(?:annotation|highlight)_(\w+)$", x)
                if m: self.color = m[1].lower()
        if tag == "br" and self.part: self.text.append("\n")
        if tag not in ("div", "h1", "h2", "h3"): return
        if self.part: self.depth += 1; return
        hit = [x for x in cls if x in PARTS]
        if hit: self.part, self.depth, self.text, self.color = hit[0], 1, [], None

    def handle_data(self, d):
        if self.part: self.text.append(re.sub(r"\s+", " ", d))

    def handle_endtag(self, tag):
        if not self.part or tag not in ("div", "h1", "h2", "h3"): return
        self.depth -= 1
        if not self.depth:
            self.rows.append((self.part, "\n".join(x.strip() for x in "".join(self.text).split("\n")).strip(), self.color)); self.part = None


def _where(head):
    """(sub-chapter, page, location) from the heading of one entry, such as "Highlight(yellow) - Chapter 4 > Page 49 · Location 918"."""
    s = re.split(r"\s[-–—]\s", unicodedata.normalize("NFC", head), maxsplit=1)[-1]; sub = None
    if ">" in s: sub, s = (x.strip() for x in s.rsplit(">", 1))
    page = loc = None
    for x in (x.strip() for x in re.split(r"[·・|]", s)):
        m = re.search(r"([\d,.]+|\b[ivxlcdm]+|(?<=[^\x00-\x7f])[ivxlcdm]+)\D{0,2}$", x, re.I)
        if not m: continue
        if re.search(r"loc|pos|位置|ubic|emplac|위치", x, re.I): loc = int(re.sub(r"\D", "", m[1]) or 0) or None
        else: page = m[1]
    return sub, page, loc


def parse(text):
    """{title, author, items, bookmarks}. An item has text, note, color, chapter, page, loc; a note stays with the passage it was written on."""
    p = _Export(); p.feed(text); p.close(); r = p.rows
    title = next((t for k, t, _ in r if k == "bookTitle"), "")
    if not title or not any(k == "noteHeading" for k, _, _ in r): raise ValueError("this is not a notebook exported from the Kindle app")
    items, marks, chapter = [], 0, None
    for n, (k, t, color) in enumerate(r):
        if k == "sectionHeading": chapter = t
        if k != "noteHeading": continue
        body = r[n + 1][1] if n + 1 < len(r) and r[n + 1][0] == "noteText" else ""
        if not body: marks += 1; continue
        sub, page, loc = _where(t); it = dict(text=body, note=None, color=color, chapter=" · ".join(x for x in (chapter, sub) if x) or None, page=page, loc=loc)
        if color is None:
            last = items[-1] if items else None
            # a note is listed right after its passage, at the place where the passage ends (a location is about 150 characters)
            if last and last["text"] and last["chapter"] == it["chapter"] and (loc is None or last["loc"] is None or 0 <= loc - last["loc"] <= len(last["text"]) // 100 + 2):
                last["note"] = "\n".join(x for x in (last["note"], body) if x); continue
            it["text"], it["note"] = None, body
        items.append(it)
    return dict(title=title, author=next((t for k, t, _ in r if k == "authors"), "") or None, items=items, bookmarks=marks)


def parse_marks(text):
    """The same from the companion: what was marked liked or stuck in one chapter, with the comment on it. Left out: words marked as stuck, a mark
    inside a longer one of the same kind, readings, questions, and `mine`, which holds answers by an AI. `color` keeps the mark."""
    try:
        J = json.loads(text); book, S = J["book"], [s for s in J["sents"] if s["kind"] in ("liked", "stuck")]
        n = int((re.findall(r"\d+", J.get("part") or J["chap"]) or [0])[-1]); items = []; words = 0
        for s in sorted(S, key=lambda s: (s["p"], s["s"], -s["e"])):
            t = re.sub(r"^[\s、。，．,.!?！？」』）)]+", "", s["text"]).strip(); w = (s.get("comment") or "").strip() or None
            if not w and any(o is not s and o["kind"] == s["kind"] and o["p"] == s["p"] and o["s"] <= s["s"] and s["e"] <= o["e"] for o in S): continue
            if not flat(t) or s["kind"] == "stuck" and len(flat(t)) < WORD and not w: words += 1; continue
            items.append(dict(text=t, note=w, color=s["kind"], chapter=J.get("title") or None, page=None, loc=None, pos=n * 1e5 + s["p"] + s["s"] / 1e4))
    except (KeyError, TypeError, ValueError, AttributeError): raise ValueError("this is not a file of marks from the companion")
    return dict(title=book, author=None, items=items, bookmarks=0, words=words, src="reader")


def read(text):
    """A file of either kind."""
    return parse_marks(text) if text.lstrip("\ufeff \r\n\t")[:1] == "{" else parse(text)


def flat(s): return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s or "")).lower()


def _row(r):
    h = dict(r)
    if h["kind"] is None: h["kind"] = KINDS.get(h["color"], "")
    return h


def of(c, i, gone=False): return [_row(r) for r in c.execute("SELECT * FROM highlights WHERE book_id=? AND (gone IS NULL OR ?) ORDER BY COALESCE(pos,loc,1e9), id", (i, gone))]


def candidates(c, title, author):
    """The one book an export can only mean, else those it may mean."""
    au = names.author(author)
    b = records.match(c, title, au) or records.match(c, re.sub(r"\s*[(（][^()（）]*[)）]\s*$", "", title), au)
    if b and not b["removed"]: return [b]
    ks = set(names.title_keys(title))
    return [b for b in c.execute("SELECT * FROM books WHERE removed IS NULL ORDER BY id").fetchall() if ks & set(names.title_keys(b["title"]))]


def save(c, i, items, src="kindle"):
    """Adds what is new and updates what changed. Nothing is deleted, except a passage whose highlight was made longer or shorter on the Kindle.
    A passage marked in the companion and also kept from elsewhere stays one quote: it only gets the mark and the note it lacks."""
    if not c.execute("SELECT 1 FROM books WHERE id=?", (i,)).fetchone(): raise KeyError(i)
    n = dict(added=0, changed=0, same=0); have = [dict(r) for r in c.execute("SELECT * FROM highlights WHERE book_id=? ORDER BY COALESCE(pos,loc,1e9), id", (i,))]; used = set()
    near = lambda a, b: a["loc"] is None or b["loc"] is None or abs(a["loc"] - b["loc"]) <= max(len(a["text"] or ""), len(b["text"] or "")) // 100 + 2
    with c:
        for it in items:
            t, w = flat(it["text"]), flat(it["note"])
            pool = [h for h in have if h["id"] not in used and near(h, it)]
            old = next((h for h in pool if flat(h["text"]) == t and (t or flat(h["note"]) == w)), None) \
                or next((h for h in pool if t and flat(h["text"]) and min(len(t), len(flat(h["text"]))) > 12 and (t in flat(h["text"]) or flat(h["text"]) in t)), None)
            v = dict({k: it.get(k) for k in ("text", "note", "color", "chapter", "page", "loc", "pos")})
            if not old:
                c.execute("INSERT INTO highlights(book_id,src,text,note,color,chapter,page,loc,pos,added) VALUES(?,?,?,?,?,?,?,?,?,?)", (i, src) + tuple(v.values()) + (db.now(),)); n["added"] += 1; continue
            used.add(old["id"])
            if old["gone"]: n["same"] += 1; continue
            if old["src"] != src and "reader" in (old["src"], src):
                v = dict(note=old["note"] or v["note"], kind=old["kind"] if old["kind"] is not None else KINDS.get(old["color"]) or KINDS.get(v["color"]))
            if old["edited"] or not v["note"]: v["note"] = old["note"]                 # what was written here wins; a note missing from a later export is kept
            if all(old[k] == x for k, x in v.items()): n["same"] += 1; continue
            c.execute("UPDATE highlights SET %s WHERE id=?" % ",".join(k + "=?" for k in v), tuple(v.values()) + (old["id"],)); n["changed"] += 1
        if n["added"] or n["changed"]: c.execute("UPDATE books SET updated=? WHERE id=?", (db.now(), i))
    return n


def put(c, text, book=None, sure=False):
    """One exported file into the library. Without `book` it goes to the one book it can mean. When that is not clear, or is another book than
    `book` and nobody is `sure`, nothing is saved and `choose` lists the books."""
    if len(text) > MAX: raise ValueError("that file is too large for a notebook export")
    x = read(text); src = x.get("src", "kindle"); out = dict(title=x["title"], author=x["author"], found=len(x["items"]), bookmarks=x["bookmarks"], words=x.get("words", 0))
    d = src == "reader" and desk.find(c, desk.nfc(x["title"])); C = [d] if d and not d["removed"] else candidates(c, x["title"], x["author"])
    if book is not None and not sure and len(C) == 1 and C[0]["id"] != int(book): C += c.execute("SELECT * FROM books WHERE id=?", (int(book),)).fetchall(); book = None
    if book is None and len(C) != 1: return dict(out, book=None, choose=[{k: b[k] for k in ("id", "title", "author")} for b in C[:8]])
    i = int(book) if book is not None else C[0]["id"]
    r = save(c, i, x["items"], src); b = c.execute("SELECT title FROM books WHERE id=?", (i,)).fetchone()
    return dict(out, book={"id": i, "title": b["title"]}, total=len(of(c, i)), **r)


def edit(c, i, ch):
    """Change the note or the kind of a quote, take the quote away or put it back. The words of an imported quote are the book's and stay as they are."""
    h = c.execute("SELECT * FROM highlights WHERE id=?", (i,)).fetchone()
    if not h: raise KeyError(i)
    v = {k: (str(ch[k] or "").strip() or None) for k in ("note", "text") if k in ch}
    if h["src"] in ("kindle", "reader"): v.pop("text", None)
    if not (v.get("text", h["text"]) or v.get("note", h["note"])): raise ValueError("a quote cannot be empty; remove it instead")
    if "kind" in ch:
        if ch["kind"] not in ("", *KINDS.values()): raise ValueError("a quote is liked, stuck or neither")
        v["kind"] = ch["kind"]
    if "gone" in ch: v["gone"] = db.now() if ch["gone"] else None
    if "note" in v and v["note"] != h["note"]: v["edited"] = db.now()
    if v: c.execute("UPDATE highlights SET %s WHERE id=?" % ",".join(k + "=?" for k in v), tuple(v.values()) + (i,)); c.execute("UPDATE books SET updated=? WHERE id=?", (db.now(), h["book_id"])); c.commit()
    return _row(c.execute("SELECT * FROM highlights WHERE id=?", (i,)).fetchone())


def add(c, book, text, note=None, page=None):
    if not c.execute("SELECT 1 FROM books WHERE id=?", (book,)).fetchone(): raise KeyError(book)
    text, note, page = (str(x or "").strip() or None for x in (text, note, page))
    if not text: raise ValueError("the quote is empty")
    i = c.execute("INSERT INTO highlights(book_id,src,text,note,page,added,edited) VALUES(?,'user',?,?,?,?,?)", (book, text, note, page, db.now(), db.now())).lastrowid
    c.execute("UPDATE books SET updated=? WHERE id=?", (db.now(), book)); c.commit()
    return _row(c.execute("SELECT * FROM highlights WHERE id=?", (i,)).fetchone())


def clear(c, i):
    """Only what an export brought in."""
    n = c.execute("DELETE FROM highlights WHERE src IN ('kindle','reader') AND book_id=?", (i,)).rowcount
    if n: c.execute("UPDATE books SET updated=? WHERE id=?", (db.now(), i))
    c.commit(); return {"deleted": n}


def as_notes(rows, known=""):
    """For the model: passages marked as quotations, the notes on them underneath. Passages already in the other notes of the book are left out."""
    k, L, ch, who = flat(known), [], None, config.C["reader"]
    for h in rows:
        t = flat(h["text"]); seen = bool(t) and t in k
        if seen and (not h["note"] or flat(h["note"]) in k): continue
        if h["chapter"] != ch and h["chapter"]: L.append("> (%s)" % h["chapter"]); ch = h["chapter"]
        if h["text"]: L.append("> " + h["text"].replace("\n", " "))
        if h["text"] and h.get("kind"): L.append("(%s marked this passage: %s)" % (who, {"liked": "liked it", "stuck": "did not understand it"}[h["kind"]]))
        if h["note"]: L.append(who + " wrote: " + h["note"].replace("\n", " "))
    return "\n".join(L)
