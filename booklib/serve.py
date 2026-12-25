"""The shelf: a small local web app over the library. Reads book files only to prepare a copy for Kindle."""
import errno, ipaddress, json, mimetypes, re, socket, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from . import config, cover, db, desk, highlights, kindle, llm, names, records

WEB = Path(__file__).parent / "web"
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def private(ip):
    try: a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError: return False
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_loopback or a.is_private or a.is_link_local or (a.version == 4 and a in ipaddress.ip_network("100.64.0.0/10"))


def host_ok(h):
    """Names this machine answers to. Anything else is a foreign page pointing its own domain here."""
    name = re.sub(r":\d+$", "", h or "").strip("[]").lower()
    return name == "localhost" or name.endswith(".local") or name.endswith(".ts.net") or private(name)


def shelf(c):
    files = {}
    for f in c.execute("SELECT id,book_id,path,source,format,size,sha,cover,error,issues,text_len FROM files WHERE missing=0"):
        files.setdefault(f["book_id"], []).append(f)
    sent = {r[0]: r[1] for r in c.execute("SELECT book_id,max(at) FROM sends WHERE result NOT LIKE 'failed%' GROUP BY 1")}
    c.execute(records.NOTES)
    noted = {r[0] for r in c.execute("SELECT book_id FROM notes")}
    marks = {r[0]: r[1] for r in c.execute("SELECT book_id,count(*) FROM highlights WHERE gone IS NULL GROUP BY 1")}
    have = {p.stem for p in (db.DATA / "covers").glob("*.jpg")}
    counted = {r[0] for r in c.execute("SELECT id FROM counted")}
    out, may = [], config.managed()
    for b in c.execute("SELECT * FROM shown UNION ALL SELECT * FROM books WHERE removed IS NOT NULL"):
        fs = files.get(b["id"], [])
        if not fs and not b["status"] and not b["removed"]: continue
        cov = b["cover"] if b["cover"] in have else next((f["sha"][:24] for f in fs if f["cover"]), None)
        d = {k: b[k] for k in ("id", "title", "author", "lang", "genre", "genre_src", "kind", "status", "rating", "finished_on", "finished_src", "comment", "read_on", "desk", "progress", "created")}
        d["moves"] = any(f["source"] in may for f in fs)       # removing it moves a file
        d["also"] = names.author_aliases(b["author"])
        d.update(section="removed" if b["removed"] else "book" if b["id"] in counted else "comic" if b["kind"] == "comic" else "fanfic", cover=cov, files=len(fs), epub=any(f["format"] == "epub" and not f["error"] for f in fs), sent=sent.get(b["id"]), annotated=any(desk.annotated(f["path"]) and not f["error"] for f in fs), notes=b["id"] in noted, highlights=marks.get(b["id"], 0))
        d["progress"] = desk.progress(b) if b["status"] == "reading" else None
        out.append(d)
    return {"books": out, "summaries": llm.standing(), "mail": kindle.ready(), "kindle": kindle.config().get("address")}


def detail(c, i):
    b = c.execute("SELECT * FROM books WHERE id=?", (i,)).fetchone()
    if not b: raise KeyError(i)
    c.execute(records.NOTES)
    fs = [dict(id=f["id"], name=Path(f["path"]).name, source=f["source"], format=f["format"], size=f["size"], error=f["error"], issues=db.issues(f), annotated=desk.annotated(f["path"]))
          for f in c.execute("SELECT * FROM files WHERE book_id=? AND missing=0 ORDER BY source, id", (i,))]
    plain = [f for f in c.execute("SELECT * FROM files WHERE book_id=? AND missing=0 AND format='epub' AND error IS NULL", (i,)) if not desk.annotated(f["path"])]
    return dict(b, highlights=c.execute("SELECT count(*) FROM highlights WHERE gone IS NULL AND book_id=?", (i,)).fetchone()[0], files=fs, reader=desk.reader(b), plain=kindle.choose(plain)["id"] if plain else None, sends=[dict(r) for r in c.execute("SELECT at,via,result FROM sends WHERE book_id=? ORDER BY id DESC LIMIT 5", (i,))],
                notes_md="\n\n".join(r[0] for r in c.execute("SELECT md FROM notes WHERE book_id=?", (i,))))


class H(BaseHTTPRequestHandler):
    server_version = "booklib"; sys_version = ""

    def log_message(self, *a): pass

    def out(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", cache), ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)

    def refuse(self, code, msg):
        """Takes in what is still being sent first; otherwise the sender may see a broken connection instead of the answer."""
        n = min(int(self.headers.get("Content-Length") or 0), 4 * highlights.MAX)
        while n > 0:
            b = self.rfile.read(min(n, 65536))
            if not b: break
            n -= len(b)
        self.out(code, {"error": msg})

    def guard(self):
        if private(self.client_address[0]) and host_ok(self.headers.get("Host")): return True
        self.out(403, {"error": "local network only"}); return False

    def do_GET(self):
        if not self.guard(): return
        p = urlparse(self.path).path
        if p.startswith("/api/"):
            c = db.connect()
            try:
                if p == "/api/shelf": return self.out(200, shelf(c))
                if p in ("/api/llm", "/api/claude"): return self.out(200, llm.state(c))
                if p == "/api/todo": return self.out(200, records.todo(c))
                m = re.match(r"^/api/book/(\d+)$", p)
                if m: return self.out(200, detail(c, int(m[1])))
                m = re.match(r"^/api/highlights/(\d+)$", p)
                if m: return self.out(200, highlights.of(c, int(m[1])))
            except KeyError: pass
            finally: c.close()
            return self.out(404, {"error": "not found"})
        if p == "/settings.js": return self.out(200, ("window.BooklibSettings = %s;\n" % json.dumps(config.public(), ensure_ascii=False)).encode(), "text/javascript; charset=utf-8", "no-cache")
        w = re.match(r"^/fonts/((?:[a-z-]+/)?[a-z0-9-]+\.(?:woff2|css))$", p)
        if w and (WEB / "fonts" / w[1]).is_file():      # kept by the browser for good: raise ?v= in index.html when fonts.css changes
            return self.out(200, (WEB / "fonts" / w[1]).read_bytes(), "font/woff2" if w[1].endswith("2") else "text/css; charset=utf-8", "max-age=31536000, immutable")
        m = re.match(r"^/cover/([0-9a-f]{24})$", p)
        f = db.DATA / "covers" / (m[1] + ".jpg") if m else {"/": WEB / "index.html", "/app.js": WEB / "app.js", "/style.css": WEB / "style.css"}.get(p)
        if not f or not f.is_file(): return self.out(404, {"error": "not found"})
        t = "image/jpeg" if m else mimetypes.guess_type(f.name)[0] + "; charset=utf-8"
        self.out(200, f.read_bytes(), t, "max-age=31536000, immutable" if m else "no-cache")

    do_HEAD = do_GET

    def do_POST(self):
        if not self.guard(): return
        o = self.headers.get("Origin")
        if (o and urlparse(o).netloc != self.headers.get("Host")) or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.refuse(403, "cross-site")
        n = int(self.headers.get("Content-Length") or 0)
        hl = urlparse(self.path).path == "/api/highlights"
        if n > (4 * highlights.MAX if hl else 100000): return self.refuse(413, "too large")
        try: J = json.loads(self.rfile.read(n) or b"{}")
        except ValueError: return self.out(400, {"error": "bad json"})
        q = re.match(r"^/api/(?:llm|claude)/(refresh|say|drop)$", urlparse(self.path).path)
        m = re.match(r"^/api/book/(\d+)(/send|/prepare|/cover|/remove)?$", urlparse(self.path).path)
        w = re.match(r"^/api/quote(?:/(\d+))?$", urlparse(self.path).path)
        if not (m or q or hl or w) or not isinstance(J, dict): return self.out(404, {"error": "not found"})
        c = db.connect()
        try:
            if q: llm.tables(c)
            i = int(m[1]) if m else None
            if hl: r = highlights.put(c, str(J.get("text") or ""), J.get("book"), J.get("sure") is True)
            elif w: r = highlights.edit(c, int(w[1]), J) if w[1] else highlights.add(c, int(J.get("book") or 0), J.get("text"), J.get("note"), J.get("page"))
            elif q: r = llm.refresh(c, str(J.get("key"))) if q[1] == "refresh" else llm.say(c, J) if q[1] == "say" else llm.drop(c, J.get("id") or 0)
            elif m[2] == "/send": r = kindle.send(c, i, J.get("file"))
            elif m[2] == "/prepare": r = kindle.prepare(c, i, J.get("file"))
            elif m[2] == "/cover": r = cover.put(c, i, str(J.get("source") or ""), J.get("file"), bool(J.get("all")), web=True)
            elif m[2] == "/remove": r = records.remove(c, i, J.get("back") is True, J.get("sure") is True)
            else: r = db.update_book(c, i, J)
            self.out(200, r)
        except KeyError: self.out(404, {"error": "not found"})
        except ValueError as e: self.out(400, {"error": str(e)})
        except Exception as e: self.out(500, {"error": "%s: %s" % (type(e).__name__, str(e)[:200])})
        finally: c.close()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128        # a page of covers arrives at once; with the default of 5 some connections are reset


class Dual(Server):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def taken(port):
    """Does a program answer on this port already? Binding does not tell: macOS lets a server on 127.0.0.1 start beside one
    on every address (--lan), and localhost then goes to the newer one."""
    for family, ip in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family) as s:
            s.settimeout(1)
            if s.connect_ex((ip, port)) == 0: return True
    return False


def bind(port, lan=False):
    busy = 'bl: port %d is in use already, maybe by a shelf: see http://localhost:%d/. To use another one, add --port NUMBER or set "port" in %s' % (port, port, config.FILE)
    if taken(port): raise SystemExit(busy)
    try: return Dual(("::", port), H) if lan else Server(("127.0.0.1", port), H)
    except OSError as e:
        if e.errno != errno.EADDRINUSE: raise
        raise SystemExit(busy)


def run(port, lan=False):
    s = bind(port, lan)
    db.connect().close()
    threading.Thread(target=llm.watch, daemon=True).start()     # after the port: a second shelf must not ask the model too
    print("http://localhost:%d/%s" % (port, "  (home network too)" if lan else ""), flush=True)
    s.serve_forever()
