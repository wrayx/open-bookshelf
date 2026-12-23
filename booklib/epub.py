"""Read, audit and repair EPUBs. `repair` writes a new file; the source is never opened for writing."""
import collections, hashlib, html, os, posixpath, re, urllib.parse, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

OPF, DC, NCX = "{http://www.idpf.org/2007/opf}", "{http://purl.org/dc/elements/1.1/}", "{http://www.daisy.org/z3986/2005/ncx/}"
JUNK = re.compile(r"(^|/)(\.DS_Store|iTunesMetadata(-original)?\.plist|iTunesArtwork|Thumbs\.db)$|^META-INF/calibre_bookmarks\.txt$|^__MACOSX/|(^|/)\._")
XHTML = "application/xhtml+xml"
FONT_ONLY = {b"http://www.idpf.org/2008/embedding", b"http://ns.adobe.com/pdf/enc#RC"}   # scrambled fonts, not DRM
TAG = {"zh": "zh-CN", "ja": "ja", "en": "en", "ko": "ko"}


class Box:
    """The members of an EPUB, whether it is a zip or (Apple Books) an unpacked folder."""

    def __init__(self, path):
        self.path = Path(path)
        self.zip = None if self.path.is_dir() else zipfile.ZipFile(str(self.path))
        if self.zip:
            self.names = [i.filename for i in self.zip.infolist() if not i.is_dir()]
        else:
            self.names = sorted(p.relative_to(self.path).as_posix() for p in self.path.rglob("*") if p.is_file())
        self.set = set(self.names)

    def read(self, n):
        return self.zip.read(n) if self.zip else (self.path / n).read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()


def join(base, href):
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), urllib.parse.unquote(href)))


def parse(b):
    s = b.decode("utf-8-sig")
    s = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)(\w+);", lambda m: html.unescape(m[0]) if html.unescape(m[0]) != m[0] else " ", s)
    s = re.sub(r"<!DOCTYPE[^>\[]*(\[[^\]]*\])?[^>]*>", "", s, count=1)
    return ET.fromstring(s.encode("utf-8"))


# common words, to tell Latin-script languages apart
COMMON = {"en": "the and of to was that with he his it", "nl": "de het een van en dat niet zijn ik met", "de": "der die und das nicht ist ein ich mit den",
          "fr": "le la les et des est que une dans pas", "es": "el la los que de una por con se no", "it": "il che di la non un per una con è"}


def latin(text):
    """English unless another language is clearly more likely: a wrong guess here would rewrite a correct language tag."""
    w = re.findall(r"[^\W\d_]+", text.lower())
    n = collections.Counter(w)
    score = {k: sum(n[x] for x in v.split()) / max(1, len(w)) for k, v in COMMON.items()}
    best = max(score, key=score.get)
    return best if score[best] > 0.1 and score[best] > 1.5 * score["en"] else "en"


def detect(text):
    kana, han = len(re.findall(r"[\u3040-\u30ff]", text)), len(re.findall(r"[\u3400-\u9fff]", text))
    ko, lat = len(re.findall(r"[\uac00-\ud7af]", text)), len(re.findall(r"[A-Za-z]", text))
    if ko > 100 and ko > han: return "ko"
    if kana > 100 and kana > 0.15 * (kana + han): return "ja"
    if han > 50 and han * 3 > lat: return "zh"
    return latin(text) if lat > 200 else None


def base_lang(tag):
    t = (tag or "").strip().lower().replace("_", "-").split("-")[0]
    return {"zho": "zh", "chi": "zh", "jpn": "ja", "jp": "ja", "eng": "en", "cn": "zh", "kor": "ko"}.get(t, t)


class Book:
    def __init__(self, path):
        self.box = b = Box(path)
        m = re.search(rb'full-path\s*=\s*["\']([^"\']+)', b.read("META-INF/container.xml"))
        self.opf_name = urllib.parse.unquote(m[1].decode())
        self.opf = parse(b.read(self.opf_name))
        self.items = {}
        for i in self.opf.iter(OPF + "item"):
            self.items[i.get("id")] = (join(self.opf_name, i.get("href") or ""), i.get("media-type") or "", i.get("properties") or "")
        self.spine = [i.get("idref") for i in self.opf.iter(OPF + "itemref")]

    def dc(self, name):
        return [e.text.strip() for e in self.opf.iter(DC + name) if e.text and e.text.strip()]

    def isbn(self):
        for v in self.dc("identifier"):
            d = re.sub(r"[^0-9Xx]", "", v)
            if len(d) == 13 and d.startswith(("978", "979")):
                return d
        return None

    def chapters(self):
        return [self.items[i][0] for i in self.spine if i in self.items and self.items[i][0] in self.box.set]

    def text(self):
        out = []
        for n in self.chapters():
            s = self.box.read(n).decode("utf-8", "replace")
            s = re.sub(r"(?is)<(head|script|style|rt|rp)\b.*?</\1\s*>", "", s)
            out.append(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))))
        return " ".join(out)

    def cover(self):
        ids = [m.get("content") for m in self.opf.iter(OPF + "meta") if m.get("name") == "cover"]
        cand = [v[0] for v in self.items.values() if "cover-image" in v[2]] + [self.items[i][0] for i in ids if i in self.items]
        cand += [v[0] for v in self.items.values() if v[1].startswith("image/") and re.search(r"cover|封面", v[0], re.I)]
        for n in self.chapters()[:2]:
            for src in re.findall(rb'(?:src|xlink:href)\s*=\s*"([^"]+\.(?:jpe?g|png|gif|webp))"', self.box.read(n), re.I):
                cand.append(join(n, src.decode("utf-8", "replace")))
        for n in cand:
            if n in self.box.set and re.search(r"\.(jpe?g|png|gif|webp)$", n, re.I):
                return self.box.read(n)
        return None

    # --- audit -----------------------------------------------------------
    def audit(self, lang=None):
        """[(code, detail, fixable)]. `lang` = language found in the text."""
        b, out = self.box, []
        enc = b.read("META-INF/encryption.xml") if "META-INF/encryption.xml" in b.set else b""
        algos = set(re.findall(rb'Algorithm="([^"]+)"', enc))
        if "META-INF/rights.xml" in b.set or "META-INF/sinf.xml" in b.set or algos - FONT_ONLY:
            return [("drm", "encrypted", False)]
        tags = self.dc("language")
        if not tags: out.append(("no-language", TAG.get(lang, "?"), bool(lang)))
        elif lang and base_lang(tags[0]) != lang: out.append(("wrong-language", "%s -> %s" % (tags[0], TAG.get(lang, lang)), True))
        files = [v[0] for v in self.items.values()]
        for f in files:
            if f not in b.set: out.append(("missing-file", f, True))
        for s in self.spine:
            if s not in self.items: out.append(("bad-spine", s or "", True))
        if not self.chapters(): out.append(("no-chapters", "", False))
        for f, mt, props in self.items.values():
            if f not in b.set or not (mt == XHTML or "ncx" in mt): continue
            raw = b.read(f)
            try:
                s = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                out.append(("not-utf8", f, False)); continue
            try:
                parse(raw)
            except ET.ParseError as e:
                out.append(("malformed", "%s: %s" % (f, str(e)[:60]), False)); continue
            if "ncx" in mt or "nav" in props.split():
                for h in re.findall(r'<(?:\w+:)?(?:content|a)\b[^>]*?(?:src|href)\s*=\s*"([^"#]+)', s):
                    if not re.match(r"[a-z]+:", h, re.I) and join(f, html.unescape(h)) not in b.set: out.append(("dead-toc", h, True))
            for h in re.findall(r'<img\b[^>]*?\bsrc\s*=\s*"([^"]*)"', s):
                if not re.match(r"(https?|data):", h, re.I) and join(f, html.unescape(h)) not in b.set: out.append(("missing-image", "%s: %s" % (f, h), True))
        return out


def _toc_ncx(raw, name, names):
    ET.register_namespace("", NCX.strip("{}"))
    root = parse(raw)

    def walk(parent):
        for np in list(parent.findall(NCX + "navPoint")):
            walk(np)
            c = np.find(NCX + "content")
            if c is not None and join(name, (c.get("src") or "").split("#")[0]) not in names:
                kid = np.find(NCX + "navPoint")
                if kid is None: parent.remove(np)
                else: c.set("src", kid.find(NCX + "content").get("src"))
    walk(root.find(NCX + "navMap"))
    for n, np in enumerate(root.iter(NCX + "navPoint"), 1):
        np.set("playOrder", str(n))
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="utf-8")


def repair(src, dst, lang=None):
    """Write a checked copy of `src` to `dst`; return (fixes made, problems left)."""
    bk = Book(src)
    lang = lang or detect(bk.text())
    before = bk.audit(lang)
    codes = collections.Counter(c for c, _, ok in before if ok)
    names, box = {n for n in bk.box.names if not JUNK.search(n)}, bk.box
    dst = Path(dst)
    if dst.resolve() == Path(src).resolve(): raise ValueError("refusing to write over the original")
    dst.parent.mkdir(parents=True, exist_ok=True)
    kinds = {v[0]: (v[1], v[2]) for v in bk.items.values()}
    with zipfile.ZipFile(str(dst), "w") as z:
        z.writestr("mimetype", b"application/epub+zip", zipfile.ZIP_STORED)
        for n in box.names:
            if n == "mimetype" or n not in names: continue
            raw = box.read(n)
            if n == bk.opf_name:
                s = raw.decode("utf-8-sig")
                if codes["no-language"]:
                    s = re.sub(r"(<(?:\w+:)?metadata\b[^>]*>)", lambda m: m[1] + "\n    <dc:language xmlns:dc=\"%s\">%s</dc:language>" % (DC.strip("{}"), TAG.get(lang, lang)), s, count=1)
                elif codes["wrong-language"]:
                    s = re.sub(r"(<dc:language\b[^>]*>)[^<]*", lambda m: m[1] + TAG.get(lang, lang), s, count=1)
                gone = {i for i, v in bk.items.items() if v[0] not in names}
                if gone: s = re.sub(r"<(?:\w+:)?item\b[^>]*?>", lambda m: "" if (re.search(r'\bid\s*=\s*"([^"]*)"', m[0]) or [0, None])[1] in gone else m[0], s)
                bad = gone | {i for i in bk.spine if i not in bk.items}
                if bad: s = re.sub(r"<(?:\w+:)?itemref\b[^>]*?>", lambda m: "" if (re.search(r'\bidref\s*=\s*"([^"]*)"', m[0]) or [0, None])[1] in bad else m[0], s)
                raw = s.encode("utf-8")
            else:
                mt, props = kinds.get(n, ("", ""))
                if codes["dead-toc"] and "ncx" in mt: raw = _toc_ncx(raw, n, names)
                elif mt == XHTML and (codes["missing-image"] or codes["dead-toc"]):
                    try: s = raw.decode("utf-8")
                    except UnicodeDecodeError: s = None
                    if s is not None:
                        dead = lambda h: not re.match(r"[a-z]+:", h, re.I) and join(n, html.unescape(h).split("#")[0]) not in names
                        t = re.sub(r'<img\b[^>]*?\bsrc\s*=\s*"([^"]*)"[^>]*?>(?:\s*</img>)?', lambda m: "" if dead(m[1]) else m[0], s)
                        if "nav" in props.split():
                            t = re.sub(r'<li\b[^>]*>\s*<a\b[^>]*?href\s*=\s*"([^"#]+)[^"]*"[^>]*>(?:(?!</?li\b).)*?</a>\s*</li>', lambda m: "" if dead(m[1]) else m[0], t, flags=re.S)
                        if t != s: raw = t.encode("utf-8")
            z.writestr(n, raw, zipfile.ZIP_DEFLATED)
    box.close()
    nb = Book(dst)
    left = nb.audit(lang)
    nb.box.close()
    keep = collections.Counter((c, d) for c, d, _ in left)
    return [(c, d) for c, d, ok in before if ok and (c, d) not in keep], left


def sha_file(path):
    h = hashlib.sha256()
    p = Path(path)
    for f in (sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]):
        if p.is_dir(): h.update(f.relative_to(p).as_posix().encode())
        with open(str(f), "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()
