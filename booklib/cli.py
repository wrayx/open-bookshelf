import argparse, json, os, re, subprocess, sys
from pathlib import Path
from . import config, db


def main():
    ap = argparse.ArgumentParser(prog="bl", description="A bookshelf over your own folders of ebooks")
    s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("init", help="add a folder of books: bl init ~/Books"); p.add_argument("folder"); p.add_argument("--name")
    p.add_argument("--manage", action="store_true", help="let bl put new covers into these files and move removed books to _removed; without it they are only read")
    p = s.add_parser("demo", help="make a small library of invented records and open the shelf on it"); p.add_argument("--port", type=int, default=8793); p.add_argument("--no-serve", action="store_true")
    s.add_parser("scan", help="find new files in the folders of config.json")
    p = s.add_parser("import-notion", help="reading records from a JSON file; see docs/import.md"); p.add_argument("json")
    s.add_parser("desk", help="link books to their companion folder (scan does this by itself)")
    p = s.add_parser("find"); p.add_argument("query")
    p = s.add_parser("set", help="bl set 12 status=finished comment='…'"); p.add_argument("id", type=int); p.add_argument("pairs", nargs="+")
    p = s.add_parser("add", help="a book with no file"); p.add_argument("title"); p.add_argument("--author"); p.add_argument("--lang")
    p = s.add_parser("highlights", help="import notebooks exported from the Kindle app, or marks from the companion: bl highlights FILE|FOLDER …"); p.add_argument("paths", nargs="+")
    p.add_argument("--book", type=int, help="the book, when the title does not settle it (one file)"); p.add_argument("--dry", action="store_true", help="show which book each file goes to; saves nothing")
    p = s.add_parser("highlights-clear", help="delete the imported quotes of one book; quotes typed on the shelf stay"); p.add_argument("id", type=int)
    p = s.add_parser("merge", help="two entries for one book: bl merge KEEP DROP"); p.add_argument("keep", type=int); p.add_argument("drop", type=int)
    p = s.add_parser("forget", help="remove books from the records (their files stay): bl forget ID ID …"); p.add_argument("ids", type=int, nargs="+")
    p = s.add_parser("genres", help="fill empty genres from a TSV: id<TAB>genre"); p.add_argument("tsv")
    p = s.add_parser("prepare", help="check and repair a copy for Kindle; prints what to send"); p.add_argument("query"); p.add_argument("--file", type=int)
    p = s.add_parser("sent", help="log a send made outside bl"); p.add_argument("id", type=int); p.add_argument("result", nargs="?", default="sent")
    p = s.add_parser("send", help="prepare and mail over SMTP (needs `bl kindle-setup`)"); p.add_argument("query"); p.add_argument("--file", type=int)
    s.add_parser("kindle-setup", help="store the Gmail app password in the macOS keychain")
    s.add_parser("llm-setup", aliases=["claude-setup"], help="store a model API key in the macOS keychain")
    p = s.add_parser("llm", aliases=["claude"], help="write one page now: a category id, or explore"); p.add_argument("page"); p.add_argument("--dry", action="store_true", help="print the prompt and output schema without calling the model")
    p = s.add_parser("review", help="finished books of a period, as JSON"); p.add_argument("--since"); p.add_argument("--until")
    s.add_parser("todo", help="duplicates, problems and records to confirm")
    p = s.add_parser("cover", help="set one cover on the shelf and in the EPUB: bl cover ID AMAZON-LINK|ISBN|IMAGE"); p.add_argument("id", type=int); p.add_argument("source")
    p.add_argument("--file", type=int, help="only this EPUB of the book"); p.add_argument("--all", action="store_true", help="every EPUB of the book"); p.add_argument("--small", action="store_true", help="accept a small or odd-shaped picture")
    p = s.add_parser("cover-undo", help="put the original file and cover back"); p.add_argument("id", type=int)
    p = s.add_parser("covers", help="books whose cover is missing or not sharp"); p.add_argument("--all", action="store_true", help="unmarked and dropped books too")
    s.add_parser("clear", help="finish removing the books taken off the shelf: files in managed folders move to the trash folder, records go (export does this first)")
    s.add_parser("export", help="clear, then reading records as text into records/ of the library folder")
    s.add_parser("restore", help="fill an empty library from records/")
    p = s.add_parser("serve"); p.add_argument("--port", type=int, default=config.C["port"]); p.add_argument("--lan", action="store_true", help="also answer the home network")
    a = ap.parse_args()
    out = lambda x: print(json.dumps(x, ensure_ascii=False, indent=1))
    if a.cmd == "serve":
        from .serve import run
        return run(a.port, a.lan)
    if a.cmd == "init":
        try: out(config.init(a.folder, a.name, a.manage))
        except ValueError as e: sys.exit("bl: %s" % e)
        return print("Next: ./bl scan, then ./bl serve")
    if a.cmd == "demo":
        # Its own library, with model calls disabled.
        home = db.config.HERE.parent / "demo/library"; env = {k: v for k, v in os.environ.items() if k != "BOOKLIB_DATA"}
        subprocess.run([sys.executable, str(home.parent / "make.py"), str(home)], check=True, env=env)
        if a.no_serve: return
        try: return subprocess.call([sys.executable, sys.argv[0], "serve", "--port", str(a.port)], env=dict(env, BOOKLIB_HOME=str(home)))
        except KeyboardInterrupt: return
    c = db.connect()
    from . import desk, highlights, kindle, llm, records
    try:
        if a.cmd == "scan":
            from .scan import scan
            scan(c); desk.link(c)
            from . import cover
            r = cover.apply(c)
            if r["done"] or r["left"]: out({"covers put into EPUBs": r["done"], "not done": r["left"]})
        elif a.cmd == "import-notion": out(records.import_notion(c, json.load(open(a.json, encoding="utf-8"))))
        elif a.cmd == "desk": out(desk.link(c))
        elif a.cmd == "find": out([{k: b[k] for k in ("id", "title", "author", "lang", "status")} for b in records.search(c, a.query)])
        elif a.cmd == "set": out(db.update_book(c, a.id, dict(p.split("=", 1) for p in a.pairs)))
        elif a.cmd == "add": out({"id": records.add(c, a.title, a.author, a.lang)})
        elif a.cmd == "highlights":
            fs = [f for p in map(Path, a.paths) for f in (sorted(x for x in p.iterdir() if x.suffix.lower() in (".html", ".htm") or re.match(r"marks_.*\.json$", x.name)) if p.is_dir() else [p])]
            if a.book is not None and len(fs) != 1: raise ValueError("--book goes with one file")
            res = []
            for f in fs:
                try:
                    t = f.read_text(encoding="utf-8-sig")
                    if a.dry: x = highlights.read(t); r = dict(title=x["title"], found=len(x["items"]), notes=sum(bool(i["note"]) for i in x["items"]), bookmarks=x["bookmarks"], book=[dict(id=b["id"], title=b["title"]) for b in highlights.candidates(c, x["title"], x["author"])])
                    else: r = highlights.put(c, t, a.book, sure=True)
                except (OSError, ValueError) as e: r = {"error": str(e)}
                res.append(dict(file=f.name, **r))
            out(res)
        elif a.cmd == "highlights-clear": out(highlights.clear(c, a.id))
        elif a.cmd == "merge": out(records.merge(c, a.keep, a.drop))
        elif a.cmd == "clear": out(records.clear(c))
        elif a.cmd == "forget": out(records.forget(c, a.ids))
        elif a.cmd == "genres": out(records.genres(c, open(a.tsv, encoding="utf-8").read()))
        elif a.cmd == "prepare": out(kindle.prepare(c, kindle.pick(c, a.query), a.file))
        elif a.cmd == "sent": kindle.log(c, a.id, None, "by hand", [], a.result)
        elif a.cmd == "send": out(kindle.send(c, kindle.pick(c, a.query), a.file))
        elif a.cmd == "kindle-setup": kindle.setup()
        elif a.cmd in ("llm-setup", "claude-setup"): llm.setup(legacy=a.cmd == "claude-setup")
        elif a.cmd in ("llm", "claude"):
            llm.tables(c)
            if a.dry:
                p = llm.prompt(c, a.page)
                schema = llm.SCHEMA["explore" if a.page == "explore" else "category"]
                print("\n\n".join((llm.told(llm.SYSTEM),) + p[:2] + (llm.json_instruction(schema),)) if p else "too few books read here")
            else: out(llm.write(c, a.page))
        elif a.cmd == "review": out(records.review(c, a.since, a.until))
        elif a.cmd in ("export", "restore"):
            from . import backup
            if a.cmd == "export":
                r = records.clear(c)
                if r["removed"] or r["left"]: out(r)
            out(getattr(backup, a.cmd)(c))
        elif a.cmd in ("cover", "cover-undo", "covers"):
            from . import cover
            out(cover.put(c, a.id, a.source, a.file, a.all, a.small) if a.cmd == "cover" else cover.undo(c, a.id) if a.cmd == "cover-undo" else cover.weak(c, a.all))
        elif a.cmd == "todo": out(records.todo(c))
    except (ValueError, KeyError) as e:
        sys.exit("bl: %s" % e)
