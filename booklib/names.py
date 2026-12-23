"""Title / author normalising, for matching and for the names shown. Never used to rename a file."""
import json, re, unicodedata
from pathlib import Path
from . import config

T2S = str.maketrans(json.loads((Path(__file__).parent / "t2s.json").read_text("utf-8")))
SITE = re.compile(r"[\(\[（【]?\s*(?:z-?lib(?:rary)?(?:\.\w+)?|1lib(?:\.\w+)?|libgen[\w.]*|oceanofpdf[\w.]*)(?:\s*,\s*[\w.-]+)*\s*[\)\]）】]?", re.I)
PAREN = re.compile(r"[\(\[（【〔《][^\)\]）】〕》]*[\)\]）】〕》]")
JUNK = re.compile(r"^(unknown|未知|佚名|untitled|cover|calibre|admin(istrator)?|user|\d{1,2}|\W*)$", re.I)
BLURB = re.compile(r"豆瓣|获奖|奖|大师|出品|首发|力荐|推荐|盛赞|经典$|作品$|系列$|丛书|文库|精选集$|新版|年版|纪念|未读|套装|Introductions$|Classics$|International$|Edition$|Paperback", re.I)


def filename_title(stem):
    s = SITE.sub(" ", unicodedata.normalize("NFC", stem)).replace("_", " ")
    s = re.sub(r"\.kepub$", "", s)
    return re.sub(r"\s+", " ", s).strip(" -.") or stem


def key(s):
    s = unicodedata.normalize("NFKC", s or "").translate(T2S).lower()
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn" or ch in "\u3099\u309a")
    s = re.sub(r"^(the|a|an)\s+", "", unicodedata.normalize("NFC", s))
    return re.sub(r"[\W_]+", "", s)


def script(s):
    s = s or ""
    if re.search(r"[\u3040-\u30ff]", s): return "ja"
    if re.search(r"[\uac00-\ud7af]", s): return "ko"
    if re.search(r"[\u3400-\u9fff]", s): return "han"
    if re.search(r"[A-Za-z]", s): return "latin"
    return ""


def title_keys(t):
    """Every key a title may be known by: whole, without brackets, before a subtitle, each script of a bilingual title."""
    t = SITE.sub(" ", unicodedata.normalize("NFKC", t or ""))
    out = [t, PAREN.sub(" ", t)]
    bare = PAREN.sub(" ", t).strip()
    out.append(re.split(r"\s*[:：]\s*|\s+[-–—]\s*|\s*=\s*", bare)[0])
    for m in PAREN.findall(t):
        if script(m) == script(bare) == "han" and len(key(m)) >= 2 and len(key(m)) <= 6:
            out.append(m)
    lat = re.sub(r"[^\x00-\x7f’'é]+", " ", bare)
    if script(bare) != "latin" and len(key(lat)) >= 6:
        out.append(lat)
        out.append(re.sub(r"[A-Za-z'’.,&:]+", " ", bare))
    for part in re.split(r"\s+", bare):
        if script(bare) in ("ja", "ko", "han") and script(part) in ("ja", "ko", "han") and len(key(part)) >= 2 and len({script(x) for x in bare.split()}) > 1:
            out.append(part)
    out += [re.sub(r"(全集|合集|全本)$", "", x.strip()) for x in out[:3] if re.search(r".{2,}(全集|合集|全本)$", x.strip())]
    ks = []
    for x in out:
        k = key(x)
        if k and k not in ks:
            ks.append(k)
    return ks


def full_keys(t):
    """The title as a whole, with and without brackets. Never a part of it."""
    return [k for k in dict.fromkeys((key(t), key(PAREN.sub(" ", t or "")))) if k]


def author_parts(a):
    a = PAREN.sub(" ", unicodedata.normalize("NFKC", a or ""))
    return {k for k in (key(x) for x in re.split(r"[\s,;&/・•·、，]+", a)) if len(k) > 1 or script(k) == "han"}


def authors_conflict(a, b):
    """True only when both are known, in the same script in some spelling, and share nothing in any."""
    a, b = author(a), author(b)
    if not a or not b or a == b: return False
    pairs = [_clash(x, y) for x in [a] + _spellings(a) for y in [b] + _spellings(b)]
    return True in pairs and False not in pairs


def _clash(a, b):
    """None when the two cannot be compared."""
    x, y = author_parts(a), author_parts(b)
    if not x or not y or script(a) != script(b): return None
    return not (x & y or key(a) in key(b) or key(b) in key(a) or any(i in key(b) for i in x if len(i) > 2) or any(i in key(a) for i in y if len(i) > 2))


PAIRS = {"(": ")", "（": "）", "[": "]", "【": "】"}


def _drop_brackets(s):
    """Remove bracketed sales copy. Brackets nest, and a blurb is often cut off before its closing one."""
    out, i = "", 0
    while i < len(s):
        if s[i] not in PAIRS: out += s[i]; i += 1; continue
        depth, j = 0, i
        while j < len(s):
            depth += (s[j] in PAIRS) - (s[j] in PAIRS.values()); j += 1
            if not depth: break
        inner = s[i + 1:j - (not depth)].strip()
        out += " " if out.strip() and (len(inner) > 14 or depth or BLURB.search(inner)) else s[i:j]
        i = j
    return out


def tidy_title(t, author=None):
    """The name to show: no sales copy, no site tags, no author glued to the front. Short notes such as （番外全） stay."""
    s = re.sub(r"\s+", " ", SITE.sub(" ", unicodedata.normalize("NFC", t))).strip()
    s = re.sub(r"\s*作者[:：].*$", "", s)
    r = _drop_brackets(s)
    r = re.sub(r"^(?:.{2,5}作品(?:精装版|系列|集)?|作家榜经典)\s*[：:]\s*", "", r)
    m = re.match(r"^\s*(.{3,40}?)\s+(?:-|\|)\s+(.+)$", r)
    if m and author and author_parts(m[1]) and author_parts(m[1]) <= author_parts(author): r = m[2]
    m = re.match(r"^[《\[「](.+?)[》\]」]\s*(.*)$", r.strip())
    if m and not re.search(r"[《》]", m[2]) and not m[2].startswith(("·", "：", ":")): r = (m[1] + " " + m[2])
    r = re.sub(r"\s+", " ", r).strip(" -|:：")
    return r or s


def tidy_author(a):
    ps = [p.strip(" ;") for p in re.split(r"(?i),\s*(?=ePUBw|SoBooks|B站)|;\s*", a or "")]
    return "; ".join(p for p in ps if p and not JUNK.match(p) and not re.match(r"ePUBw|SoBooks|B站", p, re.I)) or None


# authors.json: the name to show -> other spellings. Japanese authors in Japanese, Chinese in Chinese, everyone else in Latin letters.
# Your own in the library folder come on top: an entry there replaces the one of the same name here.
AUTHORS = dict(config.read(config.HERE / "authors.json"), **config.read(config.HOME / "authors.json"))
_CANON = {key(x): k for k, v in AUTHORS.items() for x in [k] + v}
NATION = re.compile(r"^\s*[\[【（(［〔]\s*(?:[日美英法德韩韓俄奥意加挪丹瑞荷比波捷匈希西葡澳印爱中]|日本|美国|英国|法国|德国|韩国|俄罗斯|苏联|奥地利|意大利|加拿大|挪威|瑞典|丹麦|爱尔兰|澳大利亚|波兰|捷克|西班牙|阿根廷|哥伦比亚)\s*[\]】）)］〕]\s*")
TRANSLATOR = re.compile(r"(?:\s*[（(]\s*译\s*[)）]|\s*译者?)\s*$")


def author(a):
    """The one way to write an author: no nationality, no translator, no "Last, First", spellings from authors.json."""
    a = re.sub(r"\s+", " ", unicodedata.normalize("NFC", a or "")).strip()
    if key(a) in _CANON: return _CANON[key(a)]
    m = re.match(r"^([^\s,]+), ([^,]+)$", a)
    if m and script(a) == "latin": a = m[2] + " " + m[1]
    out = []
    for p in re.split(r"\s*[,，;；、]\s*", a):
        if TRANSLATOR.search(p): continue
        p = re.sub(r"\s+著$", "", NATION.sub("", p)).strip()
        p = _CANON.get(key(p), p)
        if p and p not in out: out.append(p)
    return ", ".join(out) or None


def _spellings(a):
    return [x for k, v in AUTHORS.items() if a and (k == a or k in a.split(", ")) for x in v]


def author_aliases(a):
    """Other spellings, so that a search for 卡夫卡 finds Franz Kafka."""
    return " ".join(_spellings(a))
