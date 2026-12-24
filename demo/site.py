#!/usr/bin/env python3
"""Make the read-only demo for the showcase: the shelf page and its data as plain files, for any web server.

    python3 demo/site.py [FOLDER]        site/demo by default; the folder is made again each time

It shows the library of demo/make.py and nothing else. Each answer the server would give is saved under the address the page asks for, so
the page is the real one. `readOnly` in settings.js disables what would change or send something (LOCKED in app.js)."""
import hashlib, json, os, re, runpy, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site/demo").expanduser().resolve()
AT = "2026-12-24T09:00:00"        # the time of every record, so that a second run changes no file
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Open Bookshelf: read-only demo</title>
<meta name="description" content="Look around Open Bookshelf in the browser: 26 public-domain titles, an invented reader, nothing to install.">
<link rel="icon" href="../icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="fonts/fonts.css"><link rel="stylesheet" href="style.css"><link rel="stylesheet" href="demo.css"></head>
<body>
<header class="demo"><p><b>Read-only demo.</b> The reader and their notes are invented; the readings are samples typed by hand.</p>
<nav aria-label="Demo"><a href="../">About the project</a><a href="https://github.com/wrayx/open-bookshelf">Source</a></nav></header>
<div id="app" class="bl"><noscript><p>This demo needs JavaScript.</p></noscript></div>
<script src="settings.js"></script>
<script src="app.js"></script>
</body></html>
"""
CSS = """/* The strip above the shelf. Everything else is the shelf's own style.css. */
.demo{display:flex;flex-wrap:wrap;gap:4px 24px;justify-content:space-between;padding:10px 24px;border-bottom:1px solid var(--line);background:var(--page);color:var(--ink);font:400 14px/22px var(--font-sans)}
.demo p{margin:0}
.demo nav{display:flex;gap:20px}
.demo a{color:var(--accent);text-underline-offset:3px}
.demo a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:760px){.demo{padding:10px 16px 0}.demo a{display:inline-block;padding:11px 0}}
@media (min-width:900px){.demo~.bl .bl-shell{min-height:calc(100vh - 43px)}}
"""


def fonts(text, to):
    """Only the pieces of the fonts that hold a character of `text`."""
    src = ROOT / "booklib/web/fonts"; chars = {ord(x) for x in text}; keep = []
    for face in re.findall(r"@font-face \{.*?\}", (src / "fonts.css").read_text("utf-8"), re.S):
        spans = [[int(x, 16) for x in r.split("-")] for r in re.findall(r"U\+([0-9A-Fa-f]+(?:-[0-9A-Fa-f]+)?)", face)]
        if any(s[0] <= x <= s[-1] for s in spans for x in chars): keep.append(face)
    for f in sorted({re.search(r'url\("([^"]+)"\)', x)[1] for x in keep}):
        (to / f).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(str(src / f), str(to / f))
    for f in src.glob("OFL-*.txt"): shutil.copyfile(str(f), str(to / f.name))
    (to / "fonts.css").write_text("\n".join(keep) + "\n", "utf-8")


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve() / "library"; os.environ["BOOKLIB_DEMO_AT"] = AT
    sys.argv = ["make.py", str(home)]; runpy.run_path(str(ROOT / "demo/make.py"))        # it writes the settings, then loads booklib with them
    from booklib import config, db, highlights, llm, serve
    if OUT.exists():
        if any(OUT.iterdir()) and not (OUT / "demo.css").exists(): sys.exit("%s is not a demo; choose an empty folder" % OUT)
        shutil.rmtree(str(OUT))
    c = db.connect(); S = serve.shelf(c); (OUT / "cover").mkdir(parents=True); said = []

    def save(p, x):
        t = json.dumps(x, ensure_ascii=False, indent=1) + "\n"; f = OUT / "api" / (p + ".json"); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(t, "utf-8"); said.append(t)
    for b in S["books"]:        # named after the picture, not after its EPUB, which holds the time it was made
        if not b["cover"]: continue
        jpeg = (db.DATA / "covers" / (b["cover"] + ".jpg")).read_bytes(); b["cover"] = hashlib.sha256(jpeg).hexdigest()[:24]; (OUT / "cover" / (b["cover"] + ".jpg")).write_bytes(jpeg)
    save("shelf", S); save("llm", dict(llm.state(c), ready=True, setupError=None))        # ready: shows the discussion, disabled
    for b in S["books"]:
        save("book/%d" % b["id"], dict(serve.detail(c, b["id"]), cover=b["cover"]))
        if b["highlights"]: save("highlights/%d" % b["id"], highlights.of(c, b["id"]))
    c.close()
    if any(str(Path.home()) in t or tmp in t for t in said): sys.exit("a path of this computer got into the demo")
    settings = json.dumps(dict(config.public(), readOnly=True), ensure_ascii=False)
    for n in ("app.js", "style.css"): shutil.copyfile(str(serve.WEB / n), str(OUT / n))
    (OUT / "settings.js").write_text("window.BooklibSettings = %s;\n" % settings, "utf-8"); (OUT / "index.html").write_text(PAGE, "utf-8"); (OUT / "demo.css").write_text(CSS, "utf-8")
    fonts("".join(said) + settings + PAGE + (OUT / "app.js").read_text("utf-8"), OUT / "fonts")
n = [f for f in OUT.rglob("*") if f.is_file()]
print("read-only demo: %d files, %.1f MB in %s" % (len(n), sum(f.stat().st_size for f in n) / 1e6, OUT))
