#!/usr/bin/env python3
"""Make the demo library: real titles in the public domain, everything else invented.

    ./bl demo                     make it and open the shelf on it
    python3 demo/make.py FOLDER   only make it

The EPUBs hold filler, not the books. The covers are drawn here. The reader, their dates, ratings and comments do not exist, and the pages
"written by Claude" are sample text typed for this file, so the demo needs no API key and never calls one."""
import html, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "library").expanduser().resolve()
MARK = OUT / ".booklib-demo"
if OUT.exists() and any(OUT.iterdir()) and not MARK.exists(): sys.exit("%s is not a demo library; choose an empty folder" % OUT)
if OUT.exists(): shutil.rmtree(str(OUT))
BOOKS = OUT / "Books"; BOOKS.mkdir(parents=True); MARK.write_text("Made by demo/make.py. It is deleted and made again each time.\n")
(OUT / "config.json").write_text(json.dumps({"reader": "Alex", "sources": [{"name": "books", "path": str(BOOKS), "manage": True}], "claude": False}, indent=2), "utf-8")
os.environ["BOOKLIB_HOME"] = str(OUT); os.environ.pop("BOOKLIB_DATA", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from booklib import backup, claude, db, scan  # noqa: E402

# key, title, author, language, genres, status, rating, finished, comment or progress, cover (pattern, background, ink, accent) or None for the shelf's own cloth cover
L = [
 ("pride", "Pride and Prejudice", "Jane Austen", "en", "Classics, Romance", "finished", 9, "2026-02-14", "Elizabeth is funniest when she is wrong. I believed Wickham too.", ("arcs", "#e9dcc3", "#5a2d3c", "#b8566b")),
 ("franken", "Frankenstein", "Mary Shelley", "en", "Horror, Sci-fi", "finished", 8.5, "2026-10-30", "The creature argues better than his maker. I wanted someone to answer him.", ("peaks", "#1d2b3a", "#e6e9e4", "#7fb0b8")),
 ("moby", "Moby-Dick", "Herman Melville", "en", "Classics, Adventure", "reading", None, None, "41% Chapter 54", ("waves", "#0f3b4c", "#f1ead8", "#d9e4df")),
 ("wuther", "Wuthering Heights", "Emily Brontë", "en", "Classics, Romance", "dropped", 5, None, "Nobody in this house will say a plain sentence to anybody. Stopped at the second Catherine.", None),
 ("holmes", "The Hound of the Baskervilles", "Arthur Conan Doyle", "en", "Detective", "finished", 8, "2025-11-08", "The moor does more work than Holmes does.", ("moon", "#23312b", "#f0e6c8", "#d8b65c")),
 ("moon", "The Moonstone", "Wilkie Collins", "en", "Detective, Mystery", "finished", 7.5, "2026-06", "Everyone tells the story and nobody notices themselves in it.", ("diamond", "#3a2350", "#f2e7d5", "#e7b84b")),
 ("time", "The Time Machine", "H. G. Wells", "en", "Sci-fi", "finished", 7, "2025", None, ("rings", "#c9542f", "#fff4e2", "#f3c06b")),
 ("worlds", "The War of the Worlds", "H. G. Wells", "en", "Sci-fi", "want", None, None, None, None),
 ("walden", "Walden", "Henry David Thoreau", "en", "Essays, Philosophy", "dropped", 4, None, "He keeps telling me how little he needs. I kept thinking about who did the laundry.", ("trees", "#dfe6d3", "#2f4a35", "#6f9160")),
 ("medit", "Meditations", "Marcus Aurelius", "en", "Philosophy", "finished", 8, "2026-04-02", "Notes to himself, never meant for me. That is why I trust them.", ("columns", "#ece7de", "#3b3a38", "#a5764a")),
 ("origin", "On the Origin of Species", "Charles Darwin", "en", "Science", "want", None, None, None, ("leaf", "#f2ead6", "#31492f", "#87a05a")),
 ("room", "Mrs Dalloway", "Virginia Woolf", "en", "Fiction, Classics", "finished", 9, "2026-05-19", "One day, one party, and everything she decided not to say.", ("window", "#d6e1e8", "#27435a", "#e2a03f")),
 ("sherl", "The Yellow Wallpaper", "Charlotte Perkins Gilman", "en", "Short Stories, Horror", "finished", 9, "2026-08-21", "Everyone around her is kind, and nobody listens. The kindness is the horror.", ("lattice", "#e3b93c", "#3d2f12", "#a87a16")),
 ("douglass", "Narrative of the Life of Frederick Douglass", "Frederick Douglass", "en", "Memoir, History", "finished", 9.5, "2026-01-25", "He leaves out how he escaped, and tells you why. The gap is the strongest page.", ("stripes", "#1f2a44", "#f5efe2", "#c8503c")),
 ("kokoro", "こころ", "夏目漱石", "ja", "Fiction, Classics", "finished", 9.5, "2026-09-12", "The letter arrives too late to be answered. 先生 only tells the truth when nobody can reply.", ("circle", "#b83a2b", "#fff6ea", "#f0d9b8")),
 ("neko", "吾輩は猫である", "夏目漱石", "ja", "Fiction, Classics", "reading", None, None, "23% 第三章", ("cat", "#f0d27a", "#2d2a26", "#2d2a26")),
 ("rashomon", "羅生門", "芥川龍之介", "ja", "Short Stories, Classics", "finished", 8, "2025-12-03", "Eight pages, and he changes his mind twice.", ("gate", "#2b2622", "#f2e8d9", "#b5402c")),
 ("ginga", "銀河鉄道の夜", "宮沢賢治", "ja", "Fantasy, Classics", "want", None, None, None, ("stars", "#152447", "#f4efe0", "#f1cf6a")),
 ("melos", "走れメロス", "太宰治", "ja", "Short Stories", "finished", 6.5, "2025-12", None, None),
 ("honglou", "红楼梦", "曹雪芹", "zh", "Classics, Family", "reading", None, None, "12% 第十五回", ("lattice", "#7c1f2a", "#f7e9d2", "#c98a4b")),
 ("nahan", "呐喊", "鲁迅", "zh", "Short Stories, Classics", "finished", 9, "2026-07-03", "孔乙己最难受的不是穷，是满屋子的人都在笑。", ("bars", "#8f1d1d", "#f8efe3", "#1c1a19")),
 ("xiyou", "西游记", "吴承恩", "zh", "Fantasy, Adventure", "finished", 8, "2024", "取经路上最讲道理的往往是妖怪。", ("clouds", "#e8b04a", "#4a1f16", "#fff1d0")),
 ("liaozhai", "聊斋志异", "蒲松龄", "zh", "Short Stories, Fantasy", "want", None, None, None, None),
 ("shiji", "史记", "司马迁", "zh", "History, Biography", None, None, None, None, ("columns", "#d9cbb0", "#33291d", "#8a3b2a")),
 ("alice", "Alice's Adventures in Wonderland", "Lewis Carroll", "en", "Fantasy", "finished", 7.5, "2025-07", "She is polite to everyone and it gets her nowhere.", ("checks", "#f5efe6", "#22303c", "#c4473a")),
 ("wealth", "The Souls of Black Folk", "W. E. B. Du Bois", "en", "Essays, Sociology", None, None, None, None, None),
]
FILLER = {"en": "This file belongs to the demo library and stands in for %s by %s. It holds no text of the book; the sentence is repeated so that the shelf can tell the language. ",
          "ja": "このファイルは見本の本棚のために作られたもので、%s（%s）の代わりに置かれています。本文は入っていません。言語を見分けるために同じ文をくり返しています。",
          "zh": "这个文件属于示例书库，用来代替《%s》（%s）。里面没有原书正文，重复同一句话只是为了让书架认出语言。"}


def art(kind, ink, hi):
    """The picture on a cover, drawn in a 600 × 900 frame below the title."""
    c = lambda x, y, r, f, o=1: '<circle cx="%g" cy="%g" r="%g" fill="%s" opacity="%g"/>' % (x, y, r, f, o)
    q = lambda x, y, w, h, f, o=1: '<rect x="%g" y="%g" width="%g" height="%g" fill="%s" opacity="%g"/>' % (x, y, w, h, f, o)
    ring = lambda x, y, r, f, w=6: '<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" stroke-width="%g"/>' % (x, y, r, f, w)
    d = lambda p, f="none", s=None, w=6, o=1: '<path d="%s" fill="%s" stroke="%s" stroke-width="%g" stroke-linejoin="round" opacity="%g"/>' % (p, f, s or "none", w, o)
    wave = lambda y, a: "M0 %g" % y + "".join(" q37.5 %g 75 0 t75 0" % -a for _ in range(4))
    return {
     "arcs": lambda: "".join(ring(210, 640, r, hi, 10) + ring(390, 640, r, ink, 10) for r in (60, 100, 140)),
     "peaks": lambda: d("M0 900 V700 L150 520 L260 650 L400 430 L600 690 V900 Z", hi, o=.55) + d("M0 900 V790 L180 650 L330 780 L470 640 L600 760 V900 Z", ink, o=.9) + d("M430 330 l-46 92 h40 l-30 86 l92 -112 h-44 l34 -66 z", ink),
     "waves": lambda: "".join(d(wave(y, 42), s=hi, w=7, o=.35 + i * .09) for i, y in enumerate(range(520, 880, 52))) + d("M395 640 c10 -90 60 -110 85 -150 c8 50 45 60 80 60 c-50 20 -70 40 -80 90 z", ink),
     "moon": lambda: c(410, 480, 110, hi) + d("M0 900 V740 Q150 650 300 730 T600 700 V900 Z", ink, o=.18) + d("M0 900 V810 Q180 730 330 800 T600 780 V900 Z", "#0f1713"),
     "diamond": lambda: d("M300 420 L480 580 L300 830 L120 580 Z", hi) + d("M120 580 H480 M300 420 L230 580 L300 830 L370 580 Z", s="#3a2350", w=7),
     "rings": lambda: "".join(ring(300, 630, r, ink if i % 2 else hi, 12) for i, r in enumerate(range(30, 240, 34))) + d("M300 630 L300 470 M300 630 L400 690", s=ink, w=14),
     "trees": lambda: "".join(q(x, y, 14, 900 - y, ink) + d("M%g %g l-62 150 h138 z" % (x + 7, y - 60), hi if i % 2 else ink) for i, (x, y) in enumerate(((90, 560), (200, 640), (310, 540), (420, 650), (510, 580)))) + q(0, 820, 600, 80, hi, .5),
     "columns": lambda: q(70, 470, 460, 26, ink) + "".join(q(x, 510, 52, 280, hi) + q(x - 8, 496, 68, 14, ink) + q(x - 8, 790, 68, 14, ink) for x in (92, 214, 336, 458)) + q(50, 804, 500, 26, ink),
     "leaf": lambda: d("M300 850 V430", s=ink, w=8) + "".join(d("M300 %g q%g -130 %g -120 q%g 100 %g 120 z" % (y, s * 70, s * 190, -s * 40, -s * 190), hi if s > 0 else ink, o=.85) for y in (560, 690, 820) for s in (1, -1)),
     "window": lambda: q(150, 430, 300, 390, hi) + d("M150 430 h300 v390 h-300 z M300 430 v390 M150 610 h300", s=ink, w=16) + d("M150 430 q-10 210 -90 390 h90 z M450 430 q10 210 90 390 h-90 z", ink, o=.35),
     "lattice": lambda: "".join(d("M%g %g l50 -50 l50 50 l-50 50 z" % (x, y), s=ink if (x // 100 + y // 100) % 2 else hi, w=8) for y in range(480, 900, 100) for x in range(0, 600, 100)),
     "stripes": lambda: "".join(q(0, y, 600, 22, hi if i % 2 else ink, .95) for i, y in enumerate(range(520, 860, 48))) + c(440, 500, 74, ink),
     "circle": lambda: c(300, 630, 180, ink) + c(300, 630, 180, hi, .35) + d("M205 600 q95 -90 190 0", s="#b83a2b", w=10),
     "cat": lambda: d("M150 860 q-10 -210 60 -260 l-6 -110 l74 62 q32 -8 64 0 l74 -62 l-6 110 q70 50 60 260 z", ink) + c(258, 610, 13, "#f0d27a") + c(352, 610, 13, "#f0d27a") + d("M470 860 q90 -60 40 -190", s=ink, w=30),
     "gate": lambda: d("M40 520 Q300 430 560 520 L530 560 H70 Z", hi) + q(110, 560, 46, 280, hi) + q(444, 560, 46, 280, hi) + q(90, 620, 420, 26, hi) + c(300, 740, 34, ink, .9),
     "stars": lambda: "".join(c((i * 137) % 600, 430 + (i * 89) % 330, 2 + i % 4, ink if i % 3 else hi) for i in range(60)) + d("M-20 850 Q300 690 620 610", s=hi, w=8) + "".join(q(150 + i * 88, 745 - i * 25, 74, 40, hi) for i in range(4)),
     "bars": lambda: "".join(q(60 + i * 100, 480 + (i * 67) % 150, 60, 420, hi if i % 2 else ink) for i in range(5)),
     "clouds": lambda: "".join(ring(x, y, r, ink if r % 40 else hi, 9) for x, y in ((150, 650), (330, 560), (470, 710), (250, 790)) for r in (30, 60, 90)),
     "checks": lambda: "".join(q(x * 75, 525 + y * 75, 75, 75, hi if (x + 3 * y) % 7 == 0 else ink) for y in range(5) for x in range(8) if (x + y) % 2 == 0),
    }[kind]()


def lines(s, lang):
    if lang != "en": return [s[i:i + 5] for i in range(0, len(s), 5)]
    out = [""]
    for w in s.split():
        if out[-1] and len(out[-1]) + len(w) > 13: out.append("")
        out[-1] = (out[-1] + " " + w).strip()
    return out


def cover(title, author, lang, look):
    """A JPEG through sips, or None where sips cannot read SVG; the shelf then shows its own cloth cover."""
    kind, bg, ink, hi = look; T = lines(title, lang); size = 78 if lang != "en" else 62 if len(T) < 4 else 52
    text = "".join('<text x="52" y="%g" font-family="%s" font-weight="600" font-size="%d" fill="%s">%s</text>' % (112 + i * size * 1.14, {"ja": "Hiragino Mincho ProN", "zh": "Songti SC"}.get(lang, "Iowan Old Style"), size, ink, html.escape(t)) for i, t in enumerate(T))
    text += '<text x="54" y="%g" font-family="%s" font-size="32" fill="%s" opacity=".85">%s</text>' % (112 + (len(T) - 1) * size * 1.14 + 58, {"ja": "Hiragino Sans", "zh": "PingFang SC"}.get(lang, "Helvetica Neue"), ink, html.escape(author))
    with tempfile.TemporaryDirectory() as t:
        s, j = Path(t) / "c.svg", Path(t) / "c.jpg"
        s.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1800" viewBox="0 0 600 900"><rect width="600" height="900" fill="%s"/>%s%s</svg>' % (bg, art(kind, ink, hi), text), "utf-8")
        subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", "85", str(s), "--out", str(j)], capture_output=True)
        return j.read_bytes() if j.exists() else None


def epub(path, title, author, lang, jpeg):
    e = html.escape; tag = {"zh": "zh-CN"}.get(lang, lang)
    with zipfile.ZipFile(str(path), "w") as z:
        z.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("content.opf", '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">booklib-demo-%s</dc:identifier><dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>%s</dc:language>%s</metadata><manifest><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>%s</manifest><spine toc="ncx"><itemref idref="c1"/></spine></package>'
                   % (path.stem, e(title), e(author), tag, '<meta name="cover" content="cover"/>' if jpeg else "", '<item id="cover" href="cover.jpg" media-type="image/jpeg"/>' if jpeg else ""))
        z.writestr("toc.ncx", '<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head/><docTitle><text>%s</text></docTitle><navMap><navPoint id="n1" playOrder="1"><navLabel><text>1</text></navLabel><content src="c1.xhtml"/></navPoint></navMap></ncx>' % e(title))
        z.writestr("c1.xhtml", '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title></head><body><p>%s</p></body></html>' % (e(title), e(FILLER[lang] % (title, author)) * 40))
        if jpeg: z.writestr("cover.jpg", jpeg, zipfile.ZIP_STORED)


for key, title, author, lang, *_, look in L: epub(BOOKS / (key + ".epub"), title, author, lang, look and cover(title, author, lang, look))
c = db.connect(); scan.scan(c, log=lambda *a: None); claude.tables(c)
ID = {Path(f["path"]).stem: f["book_id"] for f in c.execute("SELECT path,book_id FROM files")}
if len(set(ID.values())) != len(L): sys.exit("the demo books were not all kept apart")
for key, title, author, lang, genre, status, rating, finished, note, _ in L:
    ch = {"title": title, "author": author, "genre": genre, "status": status, "rating": rating, "progress" if status == "reading" else "comment": note}
    db.update_book(c, ID[key], {k: v for k, v in ch.items() if v})
    c.execute("UPDATE books SET finished_on=?, finished_src=? WHERE id=?", (finished, finished and "user", ID[key]))
c.execute("INSERT INTO notes VALUES(?,?,?)", (ID["kokoro"], "review", "Read in two sittings. The first half is a young man watching; the second half is a letter that makes the watching look foolish.\n\nI keep wondering whether 先生 would have written it to someone who could knock on his door."))

quote = lambda k, t: {"book": ID[k], "text": t, "whose": "you"}
ids = lambda *k: [ID[x] for x in k]
SAMPLE = "Sample text, typed for this demo."
PAGES = {
 "literature": {"summary": "You read for the moment when somebody finally says the true thing, or chooses not to. Plot comes second, and a book that never lets anyone speak plainly loses you.",
  "threads": [
   {"title": "Silence is where you mark books up", "text": "Your highest marks go to books built around something withheld. Mrs Dalloway hides it under a party; in こころ it waits inside a letter. You do not ask for the secret to be shocking. You ask that keeping it costs somebody something.", "books": ids("kokoro", "room"), "quote": quote("room", "One day, one party, and everything she decided not to say.")},
   {"title": "The crowd worries you more than the villain", "text": "In 呐喊 you looked past the poor man to the people laughing at him, and in The Yellow Wallpaper past the husband to the kindness of the whole house. What stays with you is what a room full of ordinary people allows.", "books": ids("nahan", "sherl"), "quote": quote("nahan", "孔乙己最难受的不是穷，是满屋子的人都在笑。")}],
  "against": {"text": "By this rule Wuthering Heights should have worked: everyone in it is hiding something. But you stopped halfway. Perhaps silence has to be chosen for you to respect it; there it is only a habit.", "books": ids("wuther")},
  "question": "先生 tells the truth only when nobody can reply. Is that honesty, or one more way of hiding?",
  "next": [{"book": ID["ginga"], "why": "Two boys on a train, and one of them knows something he does not say until the end."}], "changed": SAMPLE},
 "explore": {"opening": "You trust people who are not speaking to you. The books you rate highest are letters, private notes and testimony with a piece left out.",
  "patterns": [
   {"title": "You believe what was not meant for you", "text": "A Roman emperor's notebook and a Japanese teacher's last letter share almost nothing, and you praised both for the same reason: neither was written to please a reader. Walden, which addresses you on every page, is among your lowest marks.", "books": ids("medit", "kokoro", "walden"), "quote": quote("medit", "Notes to himself, never meant for me. That is why I trust them.")},
   {"title": "A gap counts as evidence", "text": "In Douglass's Narrative you singled out what he refuses to tell. In The Moonstone you noticed what each witness fails to see. Memoir or detective story, you read the hole in the account as the most honest part of it.", "books": ids("douglass", "moon"), "quote": quote("douglass", "The gap is the strongest page.")},
   {"title": "You side with whoever is refused an answer", "text": "The creature in Frankenstein and the demons in 西游记 get the same defence from you: they make the better argument and nobody replies. You hardly mention the heroes of either book.", "books": ids("franken", "xiyou"), "quote": quote("franken", "The creature argues better than his maker. I wanted someone to answer him.")}],
  "pairs": [
   {"title": "Being looked after", "text": "Everyone is gentle with the woman in The Yellow Wallpaper, and Alice is polite to everyone she meets. In your reading, neither kind of good manners gets anybody heard.", "a": ID["sherl"], "b": ID["alice"]},
   {"title": "Who does the work", "text": "You asked who washed Thoreau's clothes. Douglass answers a harder version of that question from the other side, and you gave him more than double the mark.", "a": ID["walden"], "b": ID["douglass"]}],
  "against": {"text": "You say you want plain speech, and stopped Wuthering Heights for the lack of it. Yet the books you love most are full of people who cannot say what they mean. The difference may be whether the author knows it.", "books": ids("wuther", "room")},
  "questions": ["You believed Wickham along with Elizabeth. Did it bother you to be fooled, or was that the pleasure?", "羅生門 changes its mind twice in eight pages. Has a long book ever done that to you?", "You left Walden over the laundry. What would he have had to admit for you to stay?"], "changed": SAMPLE}}
for k, body in PAGES.items(): c.execute("INSERT INTO readings VALUES(?,?,?,?)", (k, json.dumps(body, ensure_ascii=False), "demo", db.now()))
talk = [{"who": "you", "text": "Why did I like こころ more than Wuthering Heights? Both are miserable.", "at": db.now()},
        {"who": "claude", "text": "Because in こころ the misery is addressed to someone. You wrote that the letter arrives too late to be answered, so there was an answer you wanted to give. In Wuthering Heights you noted that nobody says a plain sentence, and there was no opening left for you.\n\nIs there a book where you did get to answer?", "books": ids("kokoro", "wuther"), "at": db.now()}]
c.execute("INSERT INTO talks(cat,at,updated,turns) VALUES(NULL,?,?,?)", (db.now(), db.now(), json.dumps(talk, ensure_ascii=False)))
c.commit()

# every quotation above has to pass the check a real page gets
said = claude.evidence(c)[1]
for k, body in PAGES.items():
    r = claude.check(json.loads(json.dumps(body)), said, {ID["ginga"]})
    if any(t["quote"] is None for t in r.get("threads", []) + r.get("patterns", [])): sys.exit("a quotation in the demo page %s is not in the records" % k)
backup.export(c); c.close()
print("demo library: %d books in %s" % (len(L), OUT))
