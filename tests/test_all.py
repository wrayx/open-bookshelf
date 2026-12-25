import json, os, re, sys, tempfile, threading, unittest, urllib.error, urllib.request, zipfile
from unittest import mock
from pathlib import Path

TMP = tempfile.mkdtemp(); os.environ["BOOKLIB_HOME"] = TMP; os.environ.pop("BOOKLIB_DATA", None)      # never the library of whoever runs the tests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from booklib import config, cover, db, desk, epub, highlights, kindle, llm, names, records, scan, serve  # noqa: E402

ZH = "天地玄黄宇宙洪荒日月盈昃辰宿列张" * 200



def use(folder, manage=True, name="books"):
    """Make `folder` the only source of the library."""
    config.C["sources"] = [{"name": name, "path": str(folder), "manage": manage}]
    return config.roots()


def make(path, lang="zh-CN", title="测试", author="某人", toc=("c1.xhtml",), body=ZH, extra="", raw=None, files=None, enc=None):
    nav = "".join('<navPoint id="n%d" playOrder="%d"><navLabel><text>x</text></navLabel><content src="%s"/></navPoint>' % (i, i, t) if isinstance(t, str) else t[0] for i, t in enumerate(toc, 1))
    m = {"mimetype": "application/epub+zip",
         "META-INF/container.xml": '<container><rootfiles><rootfile full-path="O/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
         "O/content.opf": '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>%s</dc:creator>%s</metadata>'
                          '<manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>%s</manifest><spine toc="ncx"><itemref idref="c1"/></spine></package>'
                          % (title, author, "<dc:language>%s</dc:language>" % lang if lang else "", extra),
         "O/toc.ncx": '<?xml version="1.0"?><!DOCTYPE ncx PUBLIC "-//NISO//DTD ncx 2005-1//EN" "http://www.daisy.org/z3986/2005/ncx-2005-1.dtd"><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><navMap>%s</navMap></ncx>' % nav,
         "O/c1.xhtml": raw or '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title></head><body><p>&nbsp;%s</p></body></html>' % body}
    m.update(files or {})
    if enc: m["META-INF/encryption.xml"] = enc
    with zipfile.ZipFile(str(path), "w") as z:
        for k, v in m.items(): z.writestr(k, v)
    return path


def jpg(w, h, color=0):
    """A real JPEG through sips, from a hand-made BMP."""
    import struct, subprocess
    row = bytes([color, 90, 200]) * w; row += b"\0" * (-len(row) % 4); p = Path(tempfile.mkdtemp())
    (p / "a.bmp").write_bytes(b"BM" + struct.pack("<IHHIIiiHHIIiiII", 54 + len(row) * h, 0, 0, 54, 40, w, h, 1, 24, 0, len(row) * h, 2835, 2835, 0, 0) + row * h)
    subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", str(p / "a.bmp"), "--out", str(p / "a.jpg")], capture_output=True, check=True)
    return (p / "a.jpg").read_bytes()


class Covers(unittest.TestCase):
    def setUp(self): self.d = Path(tempfile.mkdtemp()); self.new = jpg(800, 1200)

    def swap(self, **k):
        make(self.d / "a.epub", **k); cover.replace(self.d / "a.epub", self.d / "b.epub", self.new)
        b = epub.Book(self.d / "b.epub"); self.assertEqual(b.cover(), self.new); return b

    def test_book_without_a_cover(self):
        b = self.swap(); self.assertIn(b'name="cover" content="bl-cover"', b.box.read(b.opf_name)); self.assertNotIn(b"properties", b.box.read(b.opf_name))

    def test_old_cover_and_its_page_go(self):
        old = jpg(300, 450, 9); pg = '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>c</title></head><body><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 300 450"><image width="300" height="450" xlink:href="old.jpg"/></svg></body></html>'
        import re
        make(self.d / "x.epub", extra='<item id="p" href="p.xhtml" media-type="application/xhtml+xml"/><item id="o" href="old.jpg" media-type="image/jpeg"/>', files={"O/old.jpg": old, "O/p.xhtml": pg})
        z = zipfile.ZipFile(str(self.d / "x.epub"))
        with zipfile.ZipFile(str(self.d / "a.epub"), "w") as o:
            for n in z.namelist():
                r = z.read(n)
                if n.endswith(".opf"): r = r.replace(b"</metadata>", b'<meta content="o" name="cover"/></metadata>').replace(b'<spine toc="ncx">', b'<spine toc="ncx"><itemref idref="p"/>')
                o.writestr(n, r)
        cover.replace(self.d / "a.epub", self.d / "b.epub", self.new); b = epub.Book(self.d / "b.epub")
        self.assertNotIn("O/old.jpg", b.box.set); self.assertIn(b"bl-cover.jpg", b.box.read("O/p.xhtml")); self.assertEqual(b.box.read(b.opf_name).count(b'name="cover"'), 1)
        cover.replace(self.d / "b.epub", self.d / "c.epub", jpg(900, 1300)); self.assertEqual(epub.Book(self.d / "c.epub").box.names.count("O/bl-cover.jpg"), 1)      # again

    def test_encrypted_is_left_alone(self):
        make(self.d / "a.epub", enc='<e><m Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></e>')
        with self.assertRaises(ValueError): cover.replace(self.d / "a.epub", self.d / "b.epub", self.new)
        self.assertFalse((self.d / "b.epub").exists())

    def test_ids_and_sizes(self):
        for s in ("https://www.amazon.co.uk/Who-Have-Never-Known-Men/dp/152911179X", "https://www.amazon.co.uk/dp/152911179X?ref=x", "9781529111798", "1-5291-1179-X"): self.assertEqual(cover.asin(s), "152911179X")
        self.assertIsNone(cover.asin("https://evil.example/dp/152911179X")); self.assertEqual(cover.size(self.new), (800, 1200))
        for s in ("https://evil.example/a.jpg", "http://localhost:8790/x.jpg", "/etc/passwd"):
            with self.assertRaises(ValueError): cover.fetch(s, web=True)

    def test_put_and_undo(self):
        (self.d / "n.jpg").write_bytes(self.new); make(self.d / "a.epub", title="封面测试"); h = epub.sha_file(self.d / "a.epub"); c = db.connect(); scan.scan(c, use(self.d), log=lambda *a: None)
        f = c.execute("SELECT * FROM files WHERE path=?", (str(self.d / "a.epub"),)).fetchone()
        (self.d / "s.jpg").write_bytes(jpg(200, 300))
        with self.assertRaises(ValueError): cover.put(c, f["book_id"], str(self.d / "s.jpg"))      # too small
        cover.put(c, f["book_id"], str(self.d / "n.jpg")); g = c.execute("SELECT * FROM files WHERE id=?", (f["id"],)).fetchone()
        self.assertEqual((g["book_id"], g["text_sha"], g["cover"]), (f["book_id"], f["text_sha"], 1)); self.assertNotEqual(g["sha"], h)
        cover.undo(c, f["book_id"]); real, cover.replace = cover.replace, lambda *a: (_ for _ in ()).throw(PermissionError("macOS"))
        r = cover.put(c, f["book_id"], str(self.d / "n.jpg")); cover.replace = real; self.assertEqual((r["epubs"], r["waiting"]), ([], ["a.epub"])); self.assertEqual(epub.sha_file(self.d / "a.epub"), h)
        self.assertEqual(cover.apply(c)["done"], ["a.epub"]); self.assertEqual(cover.apply(c)["done"], []); self.assertEqual(cover.size(epub.Book(self.d / "a.epub").cover()), (800, 1200))
        cover.undo(c, f["book_id"]); self.assertEqual(epub.sha_file(self.d / "a.epub"), h); c.execute("DELETE FROM files WHERE id=?", (f["id"],)); c.execute("DELETE FROM books WHERE id=?", (f["book_id"],)); c.commit(); c.close()


class Epub(unittest.TestCase):
    def setUp(self): self.d = Path(tempfile.mkdtemp())

    def fix(self, **k):
        src = make(self.d / "a.epub", **k); h = epub.sha_file(src)
        fixes, left = epub.repair(src, self.d / "o.epub")
        self.assertEqual(h, epub.sha_file(src))
        z = zipfile.ZipFile(str(self.d / "o.epub"))
        self.assertEqual((z.namelist()[0], z.infolist()[0].compress_type), ("mimetype", 0))
        return dict(fixes), left, z

    def test_clean_book_untouched(self):
        fixes, left, z = self.fix()
        a = zipfile.ZipFile(str(self.d / "a.epub"))
        self.assertEqual((fixes, left), ({}, []))
        self.assertTrue(all(a.read(n) == z.read(n) for n in a.namelist()))

    def test_missing_and_wrong_language(self):
        for lang in (None, "en"):
            fixes, left, z = self.fix(lang=lang)
            self.assertEqual(left, []); self.assertIn(b">zh-CN<", z.read("O/content.opf")); self.assertEqual(len(fixes), 1)

    def test_variant_tag_is_not_wrong(self):
        self.assertEqual(self.fix(lang="zh-TW")[0], {})

    def test_dead_toc_entry(self):
        fixes, left, z = self.fix(toc=("gone.xhtml", "c1.xhtml"))
        n = z.read("O/toc.ncx"); self.assertEqual((left, n.count(b"<navPoint")), ([], 1)); self.assertIn(b'playOrder="1"', n)

    def test_dead_parent_keeps_children(self):
        p = '<navPoint id="p" playOrder="1"><navLabel><text>P</text></navLabel><content src="gone.xhtml"/><navPoint id="k" playOrder="2"><navLabel><text>K</text></navLabel><content src="c1.xhtml"/></navPoint></navPoint>'
        fixes, left, z = self.fix(toc=((p,),))
        self.assertEqual((left, z.read("O/toc.ncx").count(b'src="c1.xhtml"')), ([], 2))

    def test_missing_image_and_file(self):
        raw = '<html xmlns="http://www.w3.org/1999/xhtml"><head><title/></head><body><p>%s</p><img alt="" src="no.jpg"/></body></html>' % ZH
        fixes, left, z = self.fix(raw=raw, extra='<item id="zz" href="zz.css" media-type="text/css"/>')
        self.assertEqual(left, []); self.assertNotIn(b"no.jpg", z.read("O/c1.xhtml")); self.assertNotIn(b"zz.css", z.read("O/content.opf")); self.assertIn("天地".encode(), z.read("O/c1.xhtml"))

    def test_unpatchable_is_reported(self):
        left = self.fix(raw="<html><body><p>%s</body></html>" % ZH)[1]
        self.assertEqual([(c, ok) for c, _, ok in left], [("malformed", False)])

    def test_drm(self):
        self.assertEqual(self.fix(enc='<e><m Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></e>')[1][0][0], "drm")

    def test_font_obfuscation_is_not_drm(self):
        self.assertEqual(self.fix(enc='<e><m Algorithm="http://www.idpf.org/2008/embedding"/></e>')[1], [])

    def test_folder_epub(self):
        d = self.d / "f.epub"; zipfile.ZipFile(str(make(self.d / "a.epub", lang=None))).extractall(str(d))
        fixes, left = epub.repair(d, self.d / "o.epub"); self.assertEqual((len(fixes), left), (1, []))

    def test_never_over_original(self):
        p = make(self.d / "a.epub")
        with self.assertRaises(ValueError): epub.repair(p, p)

    def test_detect(self):
        self.assertEqual(epub.detect("吾輩は猫である。名前はまだ無い。どこで生れたかとんと見当がつかぬ。" * 20), "ja")
        nl = "De man was in het huis en hij zag dat de vrouw niet met een boek van zijn broer kwam. " * 20
        self.assertEqual(epub.detect(nl), "nl"); self.assertEqual(self.fix(lang="nl", body=nl)[0], {})      # a correct Dutch tag stays
        self.assertEqual(epub.detect(ZH), "zh"); self.assertEqual(epub.detect("Call me Ishmael. " * 40), "en")


class Library(unittest.TestCase):
    def setUp(self):
        self.c = db.connect()
        for t in ("books", "files", "sends", "history", "forgotten", "known", "highlights"): self.c.execute("DELETE FROM " + t)
        self.c.execute(records.NOTES); self.c.execute("DELETE FROM notes"); self.c.commit()
        self.d = Path(tempfile.mkdtemp())

    def scan(self): scan.scan(self.c, use(self.d), log=lambda *a: None)

    def add(self, title, author=None, lang="zh"):
        i = self.c.execute("INSERT INTO books(title,author,lang) VALUES(?,?,?)", (title, author, lang)).lastrowid; self.c.commit(); return i

    def test_grouping(self):
        make(self.d / "白 (Z-Library).epub", title="白", author="韩江"); make(self.d / "白2.epub", title="白", author="韩江", body=ZH + "多")
        make(self.d / "x.epub", title="白", author="别人", body=ZH + "另")
        self.scan()
        self.assertEqual(sorted(r[0] for r in self.c.execute("SELECT count(*) FROM files GROUP BY book_id")), [1, 2])
        self.assertEqual(records.todo(self.c)["duplicates"][0]["kind"], "same-title")

    def test_rescan_keeps_edits_and_marks_missing(self):
        p = make(self.d / "a.epub"); self.scan(); i = self.c.execute("SELECT id FROM books").fetchone()[0]
        db.update_book(self.c, i, {"title": "改名", "comment": "好"}); self.scan()
        self.assertEqual(tuple(self.c.execute("SELECT count(*),title,comment FROM books").fetchone()), (1, "改名", "好"))
        (self.d / "_removed").mkdir(); p.rename(self.d / "_removed" / "a.epub"); self.scan()      # a skipped folder leaves the shelf
        self.assertEqual([tuple(r) for r in self.c.execute("SELECT missing FROM files")], [(1,)])

    def test_a_hidden_book_leaves_every_count_and_comes_back(self):
        p = make(self.d / "a.epub"); self.scan(); i = self.c.execute("SELECT id FROM books").fetchone()[0]
        db.update_book(self.c, i, {"status": "finished", "finished_on": "2025", "comment": "好"})
        seen = lambda: (len(serve.shelf(self.c)["books"]), len(records.review(self.c)["finished"]), len(records.todo(self.c)["record_without_file"]))
        self.assertEqual(seen(), (1, 1, 0)); (self.d / "_hidden").mkdir(); q = self.d / "_hidden" / "a.epub"; p.rename(q)
        self.scan(); self.assertEqual(seen(), (0, 0, 0))
        self.assertEqual([tuple(r) for r in self.c.execute("SELECT id,status,comment FROM books")], [(i, "finished", "好")])      # the record is kept
        q.rename(p); self.scan(); self.assertEqual(seen(), (1, 1, 0))

    def test_fan_fiction_and_comics_are_kept_apart(self):
        for n in ("Fan fiction", "Comics"): (self.d / n).mkdir()
        make(self.d / "a.epub", title="书"); make(self.d / "Fan fiction" / "b.epub", title="同人文", body="另一篇" * 400); make(self.d / "Comics" / "c.epub", title="漫画书", body="第三本" * 400); self.scan()
        for i in [r[0] for r in self.c.execute("SELECT id FROM books").fetchall()]: db.update_book(self.c, i, {"status": "finished", "finished_on": "2025"})
        self.assertEqual({b["title"]: b["section"] for b in serve.shelf(self.c)["books"]}, {"书": "book", "同人文": "fanfic", "漫画书": "comic"})
        self.assertEqual([b["title"] for b in records.review(self.c)["finished"]], ["书"])

    def test_forget(self):
        p = make(self.d / "a.epub", title="甲"); i = None
        def scan_as(manage): scan.scan(self.c, use(self.d, manage), log=lambda *a: None); return self.c.execute("SELECT count(*) FROM books").fetchone()[0]
        self.assertEqual(scan_as(True), 1); i = self.c.execute("SELECT id FROM books").fetchone()[0]
        with self.assertRaises(ValueError): records.forget(self.c, [i])                 # its file is still in a managed folder
        use(self.d, False); db.update_book(self.c, i, {"status": "dropped"})
        self.assertEqual(records.forget(self.c, [i])["removed"], ["甲"]); self.assertEqual(scan_as(False), 0); self.assertTrue(p.exists())
        q = self.d / "new"; q.mkdir(); (q / "a.epub").write_bytes(p.read_bytes()); scan.scan(self.c, use(q, name="new"), log=lambda *a: None)
        self.assertEqual(self.c.execute("SELECT count(*) FROM books").fetchone()[0], 1)   # put into a managed folder again: wanted again

    def test_removed_on_the_page_then_cleared_at_the_sync(self):
        src = self.d / "epub"; src.mkdir(); bin = src / "_removed"; names_ = lambda: sorted(p.name for p in bin.glob("*"))
        a, b = make(src / "a.epub", title="甲"), make(src / "b.epub", title="乙", body="另一篇" * 400)
        sc = lambda: scan.scan(self.c, use(src), log=lambda *x: None); ids = lambda: {r[1]: r[0] for r in self.c.execute("SELECT id,title FROM books")}
        sc(); i, j = ids()["甲"], ids()["乙"]; db.update_book(self.c, j, {"status": "finished", "finished_on": "2025"})
        with self.assertRaises(ValueError): records.remove(self.c, j)                    # has a record: must be confirmed
        records.remove(self.c, j, sure=True); self.assertEqual(records.review(self.c)["finished"], []); records.remove(self.c, j, back=True)
        self.assertEqual(len(records.review(self.c)["finished"]), 1)
        records.remove(self.c, i); self.assertEqual({x["title"]: x["section"] for x in serve.shelf(self.c)["books"]}, {"甲": "removed", "乙": "book"}); self.assertTrue(a.exists())
        bin.mkdir(); (bin / "a.epub").write_bytes(b"older"); r = records.clear(self.c)
        self.assertEqual((r["removed"], r["left"], a.exists(), b.exists(), names_()), (["甲"], [], False, True, ["a (2).epub", "a.epub"])); self.assertEqual((bin / "a.epub").read_bytes(), b"older")
        sc(); self.assertEqual(list(ids()), ["乙"])
        make(src / "a.epub", title="甲"); sc(); self.assertIn("甲", ids())                 # put into a managed folder again: wanted again

    def test_clear_leaves_read_only_files_and_changed_files(self):
        p = make(self.d / "a.epub", title="甲"); self.scan(); i = self.c.execute("SELECT id FROM books").fetchone()[0]; bin = self.d / "_removed"
        records.remove(self.c, i); make(p, title="甲", body="换过" * 900)
        self.assertEqual((len(records.clear(self.c, bin)["left"]), p.exists()), (1, True))
        use(self.d, False); self.assertEqual(records.clear(self.c, bin)["removed"], ["甲"]); self.assertTrue(p.exists()); self.assertFalse(bin.exists())

    def test_an_older_database_gets_the_new_views(self):
        self.c.executescript("DROP VIEW counted; DROP VIEW shown; CREATE VIEW shown AS SELECT * FROM books; CREATE VIEW counted AS SELECT * FROM shown;"); self.c.commit()
        i = self.add("书"); self.c.commit(); d = db.connect(); records.remove(d, i); self.assertEqual(d.execute("SELECT count(*) FROM counted").fetchone()[0], 0); d.close()

    def test_finish_dates_itself_and_history(self):
        i = self.add("书"); b = db.update_book(self.c, i, {"status": "finished"})
        self.assertEqual((len(b["finished_on"]), b["finished_src"]), (10, "user"))
        self.assertEqual(self.c.execute("SELECT count(*) FROM history").fetchone()[0], 2)
        self.assertEqual(db.update_book(self.c, i, {"finished_on": "2025"})["finished_on"], "2025")
        for bad in ({"status": "x"}, {"rating": 11}, {"finished_on": "昨天"}, {"title": " "}):
            with self.assertRaises(ValueError): db.update_book(self.c, i, bad)

    def test_tidy(self):
        t = names.tidy_title
        self.assertEqual(t("变形记（让无数作家无地自容的天才之作！卡夫卡凭《变形记》获誉）"), "变形记")
        self.assertEqual(t("King, Stephen - The Shining", "King, Stephen"), "The Shining")
        self.assertEqual(t("《呐喊》", "x"), "呐喊"); self.assertEqual(t("《药》作者：鲁迅", "鲁迅"), "药")
        self.assertEqual(t("书名（番外全）"), "书名（番外全）"); self.assertEqual(t("観察 - 卷01", "x"), "観察 - 卷01")
        self.assertEqual(t("嫌疑人（“系列（a）”多部被改编为电影，两度获“奖”"), "嫌疑人"); self.assertEqual(t("加缪作品精装版：鼠疫"), "鼠疫"); self.assertEqual(t("【短篇】熟"), "【短篇】熟")
        self.assertEqual(names.tidy_author("余华, ePUBw.COM"), "余华")

    def test_authors(self):
        for raw, want in (("(法)玛格丽特·杜拉斯 著；某人 译", "Marguerite Duras"), ("[日]某作家，某译者(译)", "某作家"), ("【挪威】尤·奈斯博；某人译", "Jo Nesbø"),
                          ("[日] 东野圭吾", "東野圭吾"), ("Haruki Murakami", "村上春樹"), ("[美] 某某某", "某某某"), ("Weir, Andy", "Andy Weir"), ("Kai Bird, Martin J. Sherwin", "Kai Bird, Martin J. Sherwin"), (None, None)):
            self.assertEqual(names.author(raw), want); self.assertEqual(names.author(names.author(raw)), want)
        make(self.d / "a.epub", title="罗生门", author="[日] 芥川龙之介"); i = self.add("恶意", "東野圭吾"); make(self.d / "b.epub", title="恶意", author="东野圭吾", body=ZH + "又"); self.scan()
        self.assertEqual([x[0] for x in self.c.execute("SELECT author FROM books ORDER BY author")], ["東野圭吾", "芥川龍之介"])
        self.assertEqual([b["id"] for b in records.search(self.c, "东野")], [i])

    def test_subtitle_grouping(self):
        make(self.d / "a.epub", title="Moby-Dick", author="H Melville", lang="en", body="Call me Ishmael. " * 90)
        make(self.d / "b.epub", title="Moby-Dick: The Whale", author="Melville, H", lang="en", body="Call me Ishmael! x " * 90)
        make(self.d / "c.epub", title="故事", author="某君"); make(self.d / "d.epub", title="故事：续篇", author="某君", body=ZH + "又")
        self.scan(); self.assertEqual(self.c.execute("SELECT count(*) FROM books").fetchone()[0], 3)

    def test_match(self):
        a = self.add("挪威的森林", "村上春树"); self.add("The Shining", "Stephen King", "en"); w = self.add("沒有女人的男人們（新版）")
        m = lambda *x: (records.match(self.c, *x) or {"id": None})["id"]
        self.assertEqual(m("挪威的森林", "Haruki Murakami"), a); self.assertEqual(m("没有女人的男人们", "Haruki Murakami"), w)
        self.assertIsNone(m("The Shining", "Someone Else")); self.assertIsNone(m("心", "夏目漱石"))
        self.add("挪威的森林", "另一位"); self.assertEqual(m("挪威的森林", "Haruki Murakami"), a)
        self.add("月", "甲某"); self.add("月", "乙某"); self.assertIsNone(m("月", "Nobody Known"))

    def test_merge(self):
        a, b = self.add("甲"), self.add("乙", "某"); db.update_book(self.c, b, {"comment": "好"})
        r = records.merge(self.c, a, b); self.assertEqual((r["title"], r["author"], r["comment"]), ("甲", "某", "好"))

    def test_annotated_edition_and_reader(self):
        jp = Path(tempfile.mkdtemp()); d = jp / "books/例の家2"; (d / "desk").mkdir(parents=True); old = desk.DIR; desk.DIR = jp; self.addCleanup(setattr, desk, "DIR", old)
        i = self.add("例の家2", "某氏", "ja"); JA = "これは本の文章です。" * 300
        make(self.d / "例の家2 - 某氏.epub", lang="ja", title="例の家２ ～副題～", author="某氏", body=JA); make(d / "例の家2.epub", lang="ja", title="例の家2", body=JA)
        make(d / "例の家2（注釈版）.epub", lang="ja", title="例の家２ ～副題～（注釈版）", author="某氏", body=JA + "注")
        (d / "desk/a.html").write_text('<title>一 · 例の家2</title>"toc": [{"file": "a.html", "n": 100}, {"file": "b.html", "n": 300}]', "utf-8"); (d / "desk/b.html").write_text("<title>二 · 例の家2</title>", "utf-8")
        scan.scan(self.c, [("companion", jp / "books")], log=lambda *a: None); desk.link(self.c)
        fs = self.c.execute("SELECT * FROM files").fetchall(); self.assertEqual([(f["book_id"], desk.annotated(f["path"])) for f in fs], [(i, True)])     # not the working copy
        self.scan(); o = [f["book_id"] for f in self.c.execute("SELECT * FROM files WHERE source='books'")]
        if o != [i]: records.merge(self.c, i, o[0])
        b = self.c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone(); self.assertEqual(b["desk"], "例の家2")
        r = kindle.prepare(self.c, i); self.assertTrue(r["annotated"] and r["ok"] and r["out"].endswith("（注釈版）.epub"))
        p = serve.detail(self.c, i)["plain"]; self.assertFalse(kindle.prepare(self.c, i, p)["annotated"]); self.assertEqual(records.todo(self.c)["duplicates"], [])
        P = desk.place; self.addCleanup(setattr, desk, "place", P); desk.place = lambda n: {"file": "b.html", "title": "二", "pct": 50, "p": 7}
        self.assertEqual(desk.progress(b), {"pct": 62, "text": "二 50%"}); r = desk.reader(b); self.assertEqual([x["title"] for x in r["pages"]], ["一", "二"]); self.assertTrue(r["last"]["path"].endswith("/b.html#p=7"))

    def test_progress_typed_by_hand(self):
        P = lambda t: desk.progress({"desk": None, "progress": t})
        self.assertEqual(P("16% 資料③"), {"pct": 16, "text": "資料③"}); self.assertEqual(P("第三章"), {"pct": None, "text": "第三章"}); self.assertIsNone(P(None))
        self.assertIsNone(desk.whole([("a", 100)], {"file": "gone", "pct": 50}))

    def test_backup_round_trip(self):
        from booklib import backup
        import sqlite3
        make(self.d / "a.epub", title="甲", author="某"); self.scan()
        i = self.c.execute("SELECT id FROM books").fetchone()[0]
        db.update_book(self.c, i, {"title": "改过的名字", "status": "finished", "finished_on": "2025-12", "comment": "好\u2028看"})
        self.c.execute(records.NOTES); self.c.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?)", (i, "post", "一\r\n二")); self.c.commit()
        out = Path(tempfile.mkdtemp()); backup.export(self.c, out)
        n = sqlite3.connect(":memory:"); n.row_factory = sqlite3.Row; n.executescript(db.SCHEMA); backup.restore(n, out)
        for t in ("books", "history", "notes"):
            q = "SELECT * FROM %s ORDER BY 1" % t
            self.assertEqual([tuple(r) for r in self.c.execute(q)], [tuple(r) for r in n.execute(q)])
        self.assertEqual(n.execute("SELECT book_id FROM known").fetchone()[0], i)
        self.assertRaises(ValueError, backup.restore, n, out)

    def test_notion_import_twice(self):
        i = self.add("罗生门"); row = dict(id="n1", title="罗生门", author="芥川龙之介", status="Done", rating="8", read_on="Kindle", genre="Crime", country="日本", comment="好", finished="2025-02-06", notes="# x")
        self.assertEqual(records.import_notion(self.c, [row])["linked"], 1); db.update_book(self.c, i, {"rating": 9})
        self.assertEqual(records.import_notion(self.c, [row])["skipped"], 1)
        self.assertEqual(tuple(self.c.execute("SELECT rating,status,author FROM books").fetchone()), (9, "finished", "芥川龙之介"))
        r = records.review(self.c, "2025-01", "2025-12-31"); self.assertEqual(len(r["finished"]), 1); self.assertEqual(records.review(self.c, "2026")["finished"], [])

    def test_send(self):
        make(self.d / "a.epub", lang=None, title="测试书"); self.scan(); i = kindle.pick(self.c, "测试书")
        sent = []
        class Fake:
            def __init__(s, *a, **k): pass
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def login(s, *a): pass
            def send_message(s, m): sent.append(m)
        kindle.CONFIG.write_text(json.dumps({"address": "k@kindle.com", "sender": "me@x.y"})); old, kindle.password = kindle.password, lambda u: "pw"
        try: r = kindle.send(self.c, i, smtp=Fake)
        finally: kindle.password = old; kindle.CONFIG.unlink()
        self.assertEqual((r["ok"], sent[0]["To"], next(sent[0].iter_attachments()).get_filename()), (True, "k@kindle.com", "测试书.epub"))
        self.assertEqual(self.c.execute("SELECT result FROM sends").fetchone()[0], "sent")
        with self.assertRaises(ValueError): kindle.pick(self.c, "没有这本")

    def test_blocking_problem_is_not_sent(self):
        make(self.d / "a.epub", title="坏", raw="<html><body><p>%s</body></html>" % ZH); self.scan()
        self.assertFalse(kindle.prepare(self.c, kindle.pick(self.c, "坏"))["ok"])


class Highlights(unittest.TestCase):
    HL, NOTE, MARK = 'ハイライト(<span class="annotation_yellow">イエロー</span>) - %s', "メモ - %s", 'ブックマーク(<span class="annotation_blue">青</span>) - %s'

    def setUp(self):
        config.C["reader"] = "the reader"
        self.c = db.connect(); llm.tables(self.c); self.addCleanup(self.c.close)
        for t in ("books", "files", "notes", "highlights", "forgotten"): self.c.execute("DELETE FROM " + t)
        for i, t, a in ((1, "Stoner", "John Williams"), (2, "Disgrace", "J. M. Coetzee"), (3, "Emma", "Jane Austen"), (4, "Emma", "Jane Austen")): self.c.execute("INSERT INTO books(id,title,author,status) VALUES(?,?,?,'finished')", (i, t, a))
        self.c.commit()

    def file(self, *rows, title="Stoner: A Novel (Vintage Classics) (English Edition)", author="Williams, John"):
        """rows: a chapter name, or (heading, text or None)"""
        d = lambda k, t: '<div class="%s">\n    %s\n</div>' % (k, t)
        return "<html><head><style>.noteText {}</style></head><body><div class='bodyContainer'>" + d("bookTitle", title) + d("authors", author) + d("citation", "") + "<hr />" + "".join(
            d("sectionHeading", r) if isinstance(r, str) else d("noteHeading", r[0]) + (d("noteText", r[1]) if r[1] else "") for r in rows) + "</div></body></html>"

    def test_parse(self):
        x = highlights.parse(self.file("Chapter 1", (self.HL % "ページ4 ·位置1,047", "One &amp; two<br/>three"), (self.NOTE % "ページ4 ·位置1047", "my note"), (self.MARK % "ページ5 ·位置1060", None), (self.NOTE % "ページ90 ·位置2000", "alone"),
                                       "Book Two", ('Highlight(<span class="annotation_pink">Pink</span>) - Chapter 4 > Page xv · Location 3000', "x - y")))
        a, b, d = x["items"]; self.assertEqual((x["bookmarks"], len(x["items"])), (1, 3))
        self.assertEqual(a, dict(text="One & two\nthree", note="my note", color="yellow", chapter="Chapter 1", page="4", loc=1047))
        self.assertEqual((b["text"], b["note"], b["loc"]), (None, "alone", 2000)); self.assertEqual((d["chapter"], d["page"], d["color"], d["text"]), ("Book Two · Chapter 4", "xv", "pink", "x - y"))
        self.assertIsNone(highlights.parse(self.file((self.HL % "位置12", "t")))["items"][0]["page"]); self.assertRaises(ValueError, highlights.parse, "<p>hello</p>")

    def test_import_again(self):
        P = lambda *r: {k: v for k, v in highlights.put(self.c, self.file("C", *r)).items() if k in ("added", "changed", "same", "total")}
        one, two = (self.HL % "Page 1 · Location 10", "The first passage here."), (self.HL % "Page 9 · Location 200", "The second passage here.")
        self.assertEqual(P(one, (self.NOTE % "Page 1 · Location 10", "mine")), dict(added=1, changed=0, same=0, total=1)); self.assertEqual(P(one, two), dict(added=1, changed=0, same=1, total=2))
        self.assertEqual(highlights.of(self.c, 1)[0]["note"], "mine")                                                  # a later export without the note does not lose it
        self.assertEqual(P((one[0], one[1] + " And more.")), dict(added=0, changed=1, same=0, total=2))                 # made longer on the Kindle
        self.assertEqual(P((self.HL % "Page 99 · Location 3000", one[1])), dict(added=1, changed=0, same=0, total=3))    # the same words elsewhere

    def test_which_book(self):
        f = lambda **k: self.file((self.HL % "Page 1 · Location 10", "A passage."), **k)
        for k in (dict(title="Emma", author="Austen, Jane"), dict(title="Unknown", author="Nobody, A")):
            r = highlights.put(self.c, f(**k)); self.assertIsNone(r["book"]); self.assertEqual([x["id"] for x in r["choose"]], [3, 4] if k["title"] == "Emma" else [])
        self.assertEqual([x["id"] for x in highlights.put(self.c, f(), 2)["choose"]], [1, 2]); self.assertEqual(self.c.execute("SELECT count(*) FROM highlights").fetchone()[0], 0)
        self.assertEqual(highlights.put(self.c, f(), 2, sure=True)["book"]["id"], 2); self.assertEqual(highlights.put(self.c, f(title="Unknown"), 3)["book"]["id"], 3); self.assertRaises(KeyError, highlights.put, self.c, f(), 99, True)

    def test_kept_moved_and_removed_with_the_book(self):
        from booklib import backup
        import sqlite3
        highlights.put(self.c, self.file((self.HL % "Page 1 · Location 10", "A passage."))); d = Path(tempfile.mkdtemp()); backup.export(self.c, d)
        n = sqlite3.connect(":memory:"); n.row_factory = sqlite3.Row; n.executescript(db.SCHEMA); backup.restore(n, d); self.assertEqual(highlights.of(n, 1), highlights.of(self.c, 1))
        self.c.execute("UPDATE books SET status=NULL WHERE id=1"); self.assertRaises(ValueError, records.remove, self.c, 1)
        records.merge(self.c, 2, 1); self.assertEqual(len(highlights.of(self.c, 2)), 1); records.forget(self.c, [2]); self.assertEqual(highlights.of(self.c, 2), [])

    def test_written_on_the_shelf(self):
        P = (self.HL % "Page 1 · Location 10", "The first passage here."), (self.HL % "Page 9 · Location 200", "The second passage here.")
        put = lambda *extra: highlights.put(self.c, self.file(*P, *extra)); put(); a, b = highlights.of(self.c, 1)
        r = highlights.edit(self.c, a["id"], {"note": " mine ", "text": "changed"}); self.assertEqual((r["note"], r["text"]), ("mine", a["text"]))      # the words of the book stay
        highlights.edit(self.c, b["id"], {"gone": True}); x = highlights.parse(self.file(P[0], (self.NOTE % "Page 1 · Location 10", "from the Kindle"), P[1]))
        self.assertEqual(highlights.save(self.c, 1, x["items"])["added"], 0); self.assertEqual([h["note"] for h in highlights.of(self.c, 1)], ["mine"])     # what was written here wins, a removed quote stays away
        highlights.edit(self.c, b["id"], {"gone": False}); self.assertEqual(len(highlights.of(self.c, 1)), 2); highlights.edit(self.c, a["id"], {"note": ""}); put(); self.assertIsNone(highlights.of(self.c, 1)[0]["note"])
        n = highlights.add(self.c, 1, "typed", "why"); self.assertEqual(highlights.of(self.c, 1)[-1]["id"], n["id"]); self.assertEqual(highlights.edit(self.c, n["id"], {"text": "typed again"})["text"], "typed again")
        self.assertRaises(ValueError, highlights.add, self.c, 1, " "); self.assertRaises(KeyError, highlights.add, self.c, 99, "x"); self.assertRaises(ValueError, highlights.edit, self.c, n["id"], {"text": "", "note": ""}); self.assertRaises(KeyError, highlights.edit, self.c, 999, {})
        highlights.clear(self.c, 1); self.assertEqual([h["src"] for h in highlights.of(self.c, 1)], ["user"])

    def marks(self, *sents, part="part0012", book="Stoner", title="Ch 12"):
        return json.dumps(dict(book=book, part=part, chap="text/%s.html" % part, title=title, marks=[], asked=[], mine=[dict(p=1, s=0, e=3, text="x", body="by an AI")],
                               sents=[dict(p=p, s=s, e=s + len(t), text=t, kind=k, comment=w) for p, s, k, t, w in sents]), ensure_ascii=False)

    def test_marks_from_the_companion(self):
        a, b = "。気のせいか彼の肌は艶々として見える。", "「痛いのか？」と私は訊ねた。"; S = [(9, 40, "stuck", a, ""), (9, 0, "liked", b, "好き"), (3, 0, "stuck", "戸惑っ", ""), (9, 41, "stuck", a[1:9], "")]
        r = highlights.put(self.c, self.marks(*S)); self.assertEqual((r["book"]["id"], r["added"], r["words"]), (1, 2, 1)); h = highlights.of(self.c, 1)
        self.assertEqual([(x["text"], x["kind"], x["note"], x["chapter"], x["src"]) for x in h], [(b, "liked", "好き", "Ch 12", "reader"), (a[1:], "stuck", None, "Ch 12", "reader")])
        self.assertEqual(highlights.put(self.c, self.marks(*S))["same"], 2); highlights.edit(self.c, h[1]["id"], {"note": "懂了", "kind": "", "text": "no"})
        highlights.put(self.c, self.marks(S[0], (9, 0, "stuck", b, ""), (1, 0, "liked", "前の章にある一文です。", ""), part="part0012")); h = highlights.of(self.c, 1)
        self.assertEqual([(x["kind"], x["note"]) for x in h], [("liked", None), ("stuck", "好き"), ("", "懂了")])                 # a mark changed in the companion comes over; one changed here stays
        highlights.put(self.c, self.marks((2, 0, "liked", "もっと前の部の文章です。", ""), part="part0004")); self.assertEqual(highlights.of(self.c, 1)[0]["text"], "もっと前の部の文章です。")
        for bad in ("{", "{}", '{"book":1}', '{"book":"x","part":"p1","sents":[{"kind":"liked"}]}', "[]"): self.assertRaises(ValueError, highlights.put, self.c, bad)

    def test_one_passage_from_two_places(self):
        t = "One passage that is long enough."; highlights.put(self.c, self.file((self.HL % "Page 1 · Location 10", t)))
        highlights.put(self.c, self.marks((5, 0, "liked", t, "yes"))); h = highlights.of(self.c, 1); self.assertEqual([(x["src"], x["kind"], x["note"], x["loc"]) for x in h], [("kindle", "liked", "yes", 10)])
        highlights.put(self.c, self.file((self.HL % "Page 1 · Location 10", t))); self.assertEqual(highlights.of(self.c, 1)[0]["kind"], "liked")
        highlights.edit(self.c, h[0]["id"], {"kind": ""}); highlights.put(self.c, self.marks((5, 0, "liked", t, "yes"))); self.assertEqual(highlights.of(self.c, 1)[0]["kind"], "")
        u = "Another passage, first in the companion."; highlights.put(self.c, self.marks((6, 0, "stuck", u, ""))); highlights.put(self.c, self.file((self.HL % "Page 3 · Location 40", u)))
        self.assertEqual([(x["src"], x["kind"]) for x in highlights.of(self.c, 1) if x["text"] == u], [("reader", "stuck")])

    def test_kinds(self):
        for x, col in (("one", "yellow"), ("two", "pink"), ("three", "blue"), ("four", "orange")): self.c.execute("INSERT INTO highlights(book_id,src,text,color) VALUES(1,'kindle',?,?)", (x, col))
        kinds = lambda: [h["kind"] for h in highlights.of(self.c, 1)]; ids = [h["id"] for h in highlights.of(self.c, 1)]
        self.assertEqual(kinds(), ["", "stuck", "liked", ""])
        self.assertEqual(highlights.edit(self.c, ids[0], {"kind": "liked"})["kind"], "liked"); highlights.edit(self.c, ids[1], {"kind": ""}); self.assertRaises(ValueError, highlights.edit, self.c, ids[0], {"kind": "odd"})
        highlights.save(self.c, 1, [dict(text="one", note=None, color="pink", loc=None), dict(text="two", note=None, color="pink", loc=None)]); self.assertEqual(kinds(), ["liked", "", "liked", ""])     # a mark set on the shelf wins over the colour
        s = highlights.as_notes(highlights.of(self.c, 1)); self.assertIn("> one\n(the reader marked this passage: liked it)", s); self.assertEqual(s.count("marked"), 2)

    def test_what_the_model_reads(self):
        db.update_book(self.c, 1, {"comment": "Loved it"})
        llm.tables(self.c); self.c.execute("UPDATE books SET genre='Fiction'"); self.c.execute("INSERT INTO notes VALUES(1,'notion','“Known already.” (Location 3)')")
        highlights.put(self.c, self.file("C", (self.HL % "Page 1 · Location 3", "Known already."), (self.HL % "Page 1 · Location 90", "A new passage."), (self.NOTE % "Page 1 · Location 90", "why?")))
        text, said, _ = llm.evidence(self.c, "literature"); self.assertEqual(text.count("Known already"), 1); self.assertIn("notes (quotes):\n> (C)\n> A new passage.\nthe reader wrote: why?", text); self.assertIn("A new passage.", said[1]); self.assertIn("the reader's notes: Loved it", text)


class ReadOnlyDemo(unittest.TestCase):
    """site/demo, the copy of the shelf made by demo/site.py."""
    D = Path(__file__).resolve().parents[1] / "site/demo"

    def test_it_is_complete_and_current(self):
        for n in ("app.js", "style.css"): self.assertEqual((self.D / n).read_bytes(), (serve.WEB / n).read_bytes(), "run python3 demo/site.py")
        settings = json.loads((self.D / "settings.js").read_text("utf-8").split("=", 1)[1].rstrip(" ;\n")); self.assertIs(settings["readOnly"], True)
        S = json.loads((self.D / "api/shelf.json").read_text("utf-8")); self.assertGreater(len(S["books"]), 20); self.assertTrue(json.loads((self.D / "api/llm.json").read_text("utf-8"))["ready"])
        for b in S["books"]:
            self.assertEqual(json.loads((self.D / ("api/book/%d.json" % b["id"])).read_text("utf-8"))["title"], b["title"])
            if b["cover"]: self.assertTrue((self.D / ("cover/%s.jpg" % b["cover"])).is_file())
            if b["highlights"]: self.assertEqual(len(json.loads((self.D / ("api/highlights/%d.json" % b["id"])).read_text("utf-8"))), b["highlights"])
        for f in re.findall(r'url\("([^"]+)"\)', (self.D / "fonts/fonts.css").read_text("utf-8")): self.assertTrue((self.D / "fonts" / f).is_file(), f)

    def test_nothing_of_this_computer_is_in_it(self):
        for f in self.D.rglob("*"):
            if f.suffix not in (".json", ".js", ".html", ".css"): continue
            t = f.read_text("utf-8")
            for bad in ("/Users/", "/private/", "/var/folders", str(Path.home())): self.assertNotIn(bad, t, f.name)
            self.assertIsNone(re.search(r"[\w.]+@(?:gmail|icloud|kindle)\.\w+", t), f.name)

    def test_a_read_only_page_never_writes(self):
        js = (serve.WEB / "app.js").read_text("utf-8")
        self.assertEqual(js.count("fetch("), 1)        # everything goes through api(), which refuses a body in a read-only copy
        self.assertIn("if (LOCKED && body) throw", js)


class Settings(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); m = mock.patch.dict(config.C); m.start(); self.addCleanup(m.stop)

    def test_init(self):
        h = self.d / "home"; b = self.d / "Books"; b.mkdir()
        with mock.patch.object(config, "HOME", h), mock.patch.object(config, "FILE", h / "config.json"):
            config.init(str(b)); self.assertEqual(json.loads((h / "config.json").read_text("utf-8"))["sources"], [{"name": "Books", "path": str(b.resolve()), "manage": False}])
            for bad in (str(b), str(self.d / "gone")): self.assertRaises(ValueError, config.init, bad)      # twice; not there
            (self.d / "cal").mkdir(); (self.d / "cal/metadata.db").write_bytes(b""); self.assertRaises(ValueError, config.init, str(self.d / "cal"), None, True)

    def test_read_only_unless_told(self):
        use(self.d, False); self.assertEqual(config.managed(), {})
        use(self.d); self.assertEqual(list(config.managed()), ["books"]); self.assertEqual(config.trash("books"), self.d / "_removed")
        (self.d / "metadata.db").write_bytes(b""); self.assertEqual(config.managed(), {})                   # calibre's, whatever the setting says

    def test_a_trash_folder_of_your_own_is_not_scanned(self):
        config.C["trash"] = str(self.d / "Bin"); use(self.d); (self.d / "Bin").mkdir(); make(self.d / "Bin/a.epub"); make(self.d / "b.epub")
        self.assertEqual([p.name for _, p in scan.find()], ["b.epub"])

    def test_nothing_to_scan(self):
        config.C["sources"] = []; c = db.connect(); self.addCleanup(c.close); self.assertRaises(ValueError, scan.scan, c)

    def test_folder_names_change_the_views(self):
        config.C["folders"] = dict(config.C["folders"], hidden=["it's private", "100%"]); c = db.connect(); c.execute("DELETE FROM books"); c.execute("DELETE FROM files")
        for i, p in enumerate(("/b/it's private/a.epub", "/b/100%/a.epub", "/b/100x/a.epub", "/b/_hidden/a.epub"), 1):
            c.execute("INSERT INTO books(id,title) VALUES(?,?)", (i, "t")); c.execute("INSERT INTO files(book_id,path) VALUES(?,?)", (i, p))
        c.commit(); self.assertEqual([r[0] for r in c.execute("SELECT id FROM shown ORDER BY id")], [3, 4])
        v = c.execute("PRAGMA schema_version").fetchone()[0]; c.close(); c = db.connect(); self.assertEqual(c.execute("PRAGMA schema_version").fetchone()[0], v)      # made once
        c.execute("DELETE FROM books"); c.execute("DELETE FROM files"); c.commit(); c.close()

    def test_categories_and_authors_of_your_own(self):
        C = config.merged({"categories": [{"id": "x", "label": "X", "genres": ["Y"]}], "genre_names": {"甲": "Y"}, "folders": {"hidden": []}})
        self.assertEqual((len(C["categories"]), C["genre_names"]["甲"], C["genre_names"]["历史"], C["folders"]["skip"]), (1, "Y", "History", ["_removed"]))
        self.assertRaises(SystemExit, config.merged, {"sources": [{"name": "a", "path": "x"}, {"name": "a", "path": "y"}]})

    def test_model_readings_can_be_turned_off(self):
        for settings in ({"claude": False}, {"llm": False}):
            with mock.patch.dict(config.C, settings), mock.patch.object(llm.subprocess, "run") as run:
                self.assertFalse(llm.ready(llm.backend()))
                run.assert_not_called()

    def test_no_name_left_in_the_instructions(self):
        config.C["reader"] = "Alex"
        for t in (llm.SYSTEM, llm.CATEGORY, llm.EXPLORE, llm.TALK): self.assertIn("Alex", llm.told(t)) if "{reader}" in t else None; self.assertNotIn("{", llm.told(t))


class Readings(unittest.TestCase):
    """Never calls the API: `post` is replaced, and the key with it."""
    def setUp(self):
        self.c = db.connect(); llm.tables(self.c); self.sent = []
        for t in ("books", "files", "notes", "highlights", "readings", "talks", "claude_calls", "history"): self.c.execute("DELETE FROM " + t)
        llm._failed.clear(); llm.errors.clear(); llm.busy.clear()
        k = mock.patch.object(llm, "key", lambda target: "sk-test"); k.start(); self.addCleanup(k.stop); self.addCleanup(self.c.close)
        old = "2020-01-01T00:00:00"
        for i, (t, g, st, com) in enumerate([("甲书", "Fiction", "finished", "我喜欢，这个人。"), ("Beta", "女性", "finished", None), ("丙书", "Fiction, Crime", "dropped", None), ("未读", "Fiction", None, None), ("Loner", "Crime", "finished", None)], 1):
            self.c.execute("INSERT INTO books(id,title,genre,status,comment,updated) VALUES(?,?,?,?,?,?)", (i, t, g, st, com, old))
        self.c.commit()

    def post(self, body, stop="end_turn"):
        def f(b, k): self.sent.append((b, k)); return {"stop_reason": stop, "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": json.dumps(body)}], "usage": {"input_tokens": 1000000, "output_tokens": 50000}}
        return f

    PAGE = {"summary": "s", "threads": [{"title": "t", "text": "x", "books": [1, 1, 99], "quote": {"book": 1, "text": "我喜欢 这个人", "whose": "you"}}, {"title": "u", "text": "x", "books": [2], "quote": {"book": 2, "text": "made up", "whose": "you"}}],
            "against": {"text": "a", "books": [3]}, "question": "q", "next": [{"book": 4, "why": "w"}, {"book": 2, "why": "read already"}], "changed": ""}

    def test_category_page(self):
        r = llm.write(self.c, "literature", self.post(self.PAGE)); b, k = self.sent[0]
        self.assertEqual(r["threads"][0]["books"], [1]); self.assertEqual(r["threads"][0]["quote"]["text"], "我喜欢 这个人")
        self.assertIsNone(r["threads"][1]["quote"]); self.assertEqual([n["book"] for n in r["next"]], [4])
        t = b["messages"][0]["content"][0]["text"]; self.assertIn("[2] Beta", t); self.assertIn("Women", t); self.assertNotIn("Loner", t); self.assertNotIn("未读", t)
        self.assertNotIn("sk-test", json.dumps(b)); self.assertEqual(llm.monthly_cost(self.c), (5.0, False))
        self.assertRaises(ValueError, llm.write, self.c, "romance", self.post(self.PAGE)); self.assertRaises(KeyError, llm.write, self.c, "nope", self.post(self.PAGE)); self.assertEqual(len(self.sent), 1)

    def test_bad_answers_keep_the_old_page(self):
        llm.write(self.c, "literature", self.post(self.PAGE))
        for stop in ("refusal", "max_tokens", "schema_enforcement_failed"): self.assertRaises(ValueError, llm.write, self.c, "literature", self.post(dict(self.PAGE, summary="new"), stop))
        self.assertEqual(llm.state(self.c)["readings"]["literature"]["summary"], "s")
        with mock.patch.object(llm, "DAILY", 4): self.assertRaises(ValueError, llm.write, self.c, "literature", self.post(self.PAGE))

    def test_chat_endpoint_uses_shared_reading_checks(self):
        from io import BytesIO

        settings = {"base_url": "http://localhost:11434/v1/", "model": "local-model", "api_key": False}

        def reply(page, stop="stop"):
            return BytesIO(json.dumps({"choices": [{
                "finish_reason": stop, "message": {"content": "```json\n" + json.dumps(page) + "\n```"},
            }]}).encode())

        with mock.patch.dict(config.C, {"llm": settings}), mock.patch.object(llm, "key") as key:
            self.assertTrue(llm.state(self.c)["ready"])
            with mock.patch.object(urllib.request, "urlopen", return_value=reply(self.PAGE)) as urlopen:
                r = llm.write(self.c, "literature")
                request = urlopen.call_args.args[0]
            key.assert_not_called()
            self.assertEqual(request.full_url, "http://localhost:11434/v1/chat/completions")
            self.assertIsNone(request.get_header("Authorization"))
            body = json.loads(request.data)
            self.assertEqual(set(body), {"model", "messages"})
            self.assertEqual(body["model"], "local-model")
            self.assertIn("JSON object", body["messages"][0]["content"])
            self.assertIn("[2] Beta", body["messages"][1]["content"])
            self.assertEqual(r["threads"][0]["books"], [1])
            self.assertIsNone(r["threads"][1]["quote"])
            self.assertEqual(llm.monthly_cost(self.c), (0, True))
            bad = (reply(dict(self.PAGE, summary=42)), reply(self.PAGE, "length"))
            for response in bad:
                with mock.patch.object(urllib.request, "urlopen", return_value=response):
                    with self.assertRaises(ValueError):
                        llm.write(self.c, "literature")
            self.assertEqual(llm.state(self.c)["readings"]["literature"]["summary"], "s")

    def test_hosted_chat_key_is_scoped_to_the_endpoint(self):
        settings = {"base_url": "https://example.com/v1", "model": "hosted-model"}
        with mock.patch.dict(config.C, {"llm": settings}):
            target = llm.backend()
            self.assertNotEqual(target.keychain(), llm.LEGACY.keychain())
            with mock.patch.object(urllib.request, "urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = b"{}"
                llm._post({}, "sk-test", target)
            request = urlopen.call_args.args[0]
            self.assertEqual(request.unredirected_hdrs["Authorization"], "Bearer sk-test")
            self.assertIsNone(request.get_header("X-api-key"))
            self.assertEqual(request.data, b"{}")

    def test_when_a_page_is_due(self):
        from datetime import datetime, timedelta
        self.assertEqual(llm.due(self.c), ["literature", "explore"])
        llm.write(self.c, "literature", self.post(self.PAGE)); self.assertEqual(llm.due(self.c), ["explore"])
        db.update_book(self.c, 3, {"rating": 4}); now = datetime.now(); after = lambda h: llm.due(self.c, now + timedelta(hours=h))
        self.assertEqual(after(0), []); self.assertEqual(after(1), ["explore"]); self.assertEqual(after(13), ["literature", "explore"])      # editing; resting; due
        self.c.execute("UPDATE books SET rating=NULL WHERE id=3"); self.assertEqual(after(13), ["explore"])                                 # nothing changed after all
        self.c.execute("INSERT INTO books(title,genre) VALUES('new file','Fiction')"); self.assertEqual(after(13), ["explore"])              # an unread book is no reason
        llm._failed["explore"] = db.now(); self.assertEqual(after(1), []); self.assertEqual(after(13), ["explore"])

    def test_discussion(self):
        with mock.patch.object(llm, "start") as go:
            i = llm.say(self.c, {"text": "为什么是甲书？", "about": "A question", "cat": "literature"})["id"]; go.assert_called_once()
            self.assertRaises(ValueError, llm.say, self.c, {"text": "  "}); self.assertRaises(KeyError, llm.say, self.c, {"id": 999, "text": "x"})
        self.assertRaises(ValueError, llm.answer, self.c, i, self.post({}, "refusal"))
        self.assertEqual([t["who"] for t in llm.state(self.c)["talks"][0]["turns"]], ["assistant", "you"])      # what was typed is still there
        T = llm.answer(self.c, i, self.post({"answer": "a", "books": [1, 77], "back": "b?"})); self.assertEqual((T[-1]["text"], T[-1]["books"]), ("a\n\nb?", [1]))
        ask = self.sent[-1][0]["messages"][0]["content"][1]["text"]; self.assertIn("<full_notes>\n[1] 甲书", ask); self.assertNotIn("[2]", ask)
        self.assertIn("为什么是甲书", llm.prompt(self.c, "literature")[0])                                          # and it feeds the next page
        llm.drop(self.c, i); self.assertEqual(llm.state(self.c)["talks"], []); self.assertRaises(KeyError, llm.drop, self.c, i)

    def test_excerpt(self):
        md = "\n".join(("> quoted %d " % i if i % 2 else "own %d " % i) + "x" * 90 for i in range(100)); e = llm.excerpt(md, 3000)
        self.assertLess(len(e), 3200); self.assertIn("quoted 1 ", e); self.assertIn("own 2 ", e); self.assertGreaterEqual(e.count("own"), e.count("quoted")); self.assertEqual(llm.excerpt("short", 10), "short")

    def test_api_errors(self):
        def err(code, **h): return lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError("u", code, "m", h, __import__("io").BytesIO(b'{"error":{"message":"why"}}')))
        for code, n, text in ((401, 1, "API key"), (400, 1, "400"), (529, 3, "529")):
            with mock.patch.object(urllib.request, "urlopen", side_effect=err(code)) as u, mock.patch.object(llm.time, "sleep"):
                with self.assertRaises(ValueError) as e: llm._post({}, "sk-test", llm.LEGACY)
            self.assertIn(text, str(e.exception)); self.assertEqual(u.call_count, n)

    def test_backup(self):
        from booklib import backup
        import sqlite3
        llm.write(self.c, "literature", self.post(self.PAGE)); self.c.execute("INSERT INTO talks(turns) VALUES('[]')"); d = Path(tempfile.mkdtemp()); backup.export(self.c, d)
        n = sqlite3.connect(":memory:"); n.row_factory = sqlite3.Row; n.executescript(db.SCHEMA); backup.restore(n, d)
        for t in ("readings", "talks"): self.assertEqual([tuple(r) for r in self.c.execute("SELECT * FROM " + t)], [tuple(r) for r in n.execute("SELECT * FROM " + t)])


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        from booklib.serve import H
        cls.s = ThreadingHTTPServer(("127.0.0.1", 0), H); cls.u = "http://127.0.0.1:%d" % cls.s.server_port
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls): cls.s.shutdown(); cls.s.server_close()

    def req(self, p, body=None, **h):
        r = urllib.request.Request(self.u + p, body and json.dumps(body).encode(), {k.replace("_", "-"): v for k, v in h.items()})
        try:
            with urllib.request.urlopen(r) as f: return f.status, f.read()
        except urllib.error.HTTPError as e:
            with e: return e.code, e.read()

    def test_a_page_of_covers_at_once(self):
        from booklib.serve import Dual, Server
        self.assertGreaterEqual(min(Server.request_queue_size, Dual.request_queue_size), 64)

    def test_a_port_in_use_is_refused(self):
        from booklib.serve import Server
        for first in (True, False):
            with serve.bind(0, first) as s:
                port = s.server_port
                for second in (True, False):
                    with self.subTest(first_lan=first, second_lan=second), self.assertRaisesRegex(SystemExit, "port %d is in use" % port): serve.bind(port, second)
                with mock.patch.object(serve.llm, "watch") as watch, mock.patch.object(Server, "serve_forever"), self.assertRaises(SystemExit): serve.run(port)
                watch.assert_not_called()       # two shelves on one library would pay for each reading twice
            serve.bind(port, first).server_close()       # free again at once, for a restart

    def test_a_large_request_gets_its_refusal(self):
        J = {"Content_Type": "application/json"}; big = {"text": "x" * 3000000}
        for _ in range(5):
            self.assertEqual([self.req("/api/highlights", big, Origin="http://evil.example", **J)[0], self.req("/api/book/1", big, **J)[0]], [403, 413])

    def test_routes_and_guards(self):
        c = db.connect(); i = c.execute("INSERT INTO books(title,status) VALUES('甲','want')").lastrowid; c.commit()
        self.assertEqual(self.req("/")[0], 200); self.assertIn("window.BooklibSettings = {", self.req("/settings.js")[1].decode()); self.assertIn("甲", self.req("/api/shelf")[1].decode())
        with mock.patch.object(db, "HOME", Path(self.id())): self.assertEqual(json.loads(self.req("/api/shelf")[1])["summaries"], {})      # no such file
        J = {"Content_Type": "application/json"}; p = "/api/book/%d" % i
        self.assertEqual(self.req(p, {"status": "reading"}, **J)[0], 200)
        self.assertEqual(self.req(p, {"rating": 99}, **J)[0], 400)
        self.assertEqual(self.req(p, {"status": "want"}, Content_Type="text/plain")[0], 403)
        self.assertEqual(self.req(p, {"status": "want"}, Origin="http://evil.example", **J)[0], 403)
        self.assertEqual([self.req(p + "/remove", x, **J)[0] for x in ({"x": 1}, {"sure": True}, {"back": True})], [400, 200, 200])
        with mock.patch.object(llm, "key", lambda target: None):
            self.assertIs(json.loads(self.req("/api/llm")[1])["ready"], False)
            self.assertEqual(self.req("/api/claude")[0], 200)
            self.assertEqual([self.req("/api/llm/" + a, b, **J)[0] for a, b in (("refresh", {"key": "explore"}), ("refresh", {"key": "x"}), ("say", {"text": ""}), ("drop", {"id": 9}), ("other", {"x": 1}))], [400, 404, 400, 404, 404])
        self.assertEqual(self.req("/api/claude/say", {"text": "x"}, Origin="http://evil.example", **J)[0], 403)
        x = '<div class="bookTitle">乙</div><div class="noteHeading">H(<span class="annotation_yellow">y</span>) - Page 1</div><div class="noteText">%s</div>' % ("长" * 60000)
        self.assertEqual(json.loads(self.req("/api/highlights", {"text": x, "book": i}, **J)[1])["added"], 1); self.assertEqual(json.loads(self.req("/api/highlights/%d" % i)[1])[0]["page"], "1")
        q = json.loads(self.req("/api/quote", {"book": i, "text": "一句", "note": "想法"}, **J)[1]); self.assertEqual(json.loads(self.req("/api/quote/%d" % q["id"], {"note": "改了"}, **J)[1])["note"], "改了")
        self.assertEqual([self.req("/api/quote/%d" % q["id"], {"gone": True}, **J)[0], self.req("/api/quote/9999", {"note": "x"}, **J)[0], self.req("/api/quote", {"book": i}, **J)[0], self.req("/api/quote", {"book": i, "text": "x"}, Origin="http://evil.example", **J)[0]], [200, 404, 400, 403])
        self.assertEqual([self.req("/api/highlights", {"text": "no", "book": i}, **J)[0], self.req("/api/highlights", {"text": x}, Origin="http://evil.example", **J)[0], self.req(p, {"comment": x}, **J)[0]], [400, 403, 413])
        self.assertEqual(self.req("/fonts/fonts.css")[0], 200); self.assertEqual(self.req("/fonts/noto-sans/latin.woff2")[1][:4], b"wOF2"); self.assertEqual(self.req("/fonts/../app.js")[0], 404)
        self.assertEqual(self.req("/api/shelf", Host="evil.example")[0], 403)
        self.assertEqual(self.req("/../library.db")[0], 404); self.assertEqual(self.req("/api/book/99999")[0], 404)


if __name__ == "__main__": unittest.main()
