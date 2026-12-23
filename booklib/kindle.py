"""Send to Kindle: pick a file, repair a copy, hand it to Gmail. The original file is never changed.

Two ways out: your own mail (`bl prepare`, attach the file it names, then `bl sent`), or SMTP with an app password kept in the
macOS keychain (`bl kindle-setup`, then `bl send` or the button on the shelf).
"""
import json, re, smtplib, ssl, subprocess
from email.message import EmailMessage
from pathlib import Path
from . import cover, db, desk, epub, records

SERVICE = "book-library-smtp"
LIMIT = 18 * 1024 * 1024        # Gmail caps the encoded message at 25 MB; base64 adds a third
CONFIG = db.DATA / "kindle.json"


def config():
    return json.loads(CONFIG.read_text("utf-8")) if CONFIG.exists() else {}


def pick(c, q):
    hits = records.search(c, q)
    with_file = [b for b in hits if c.execute("SELECT 1 FROM files WHERE book_id=? AND missing=0", (b["id"],)).fetchone()]
    if len(with_file) == 1: return with_file[0]["id"]
    if not hits: raise ValueError("no book matches %r" % q)
    if not with_file: raise ValueError("no file for: " + ", ".join(b["title"] for b in hits[:5]))
    raise ValueError("which one? " + "; ".join("%d %s (%s)" % (b["id"], b["title"], b["lang"]) for b in with_file[:12]))


def choose(files):
    """EPUB first; the annotated edition before the plain one, the companion's own first; then the one with the fewest problems, then the longest text."""
    def rank(f):
        iss = db.issues(f)
        a = desk.annotated(f["path"])
        return (f["format"] != "epub", bool(f["error"]), not a, a and f["source"] != desk.SOURCE, sum(not i[2] for i in iss), -(f["text_len"] or 0) // 2000, len(iss), f["size"])
    return sorted(files, key=rank)[0]


def safe_name(s):
    return (re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", s).strip(" .") or "book")[:80]


def dress(b, p):
    """The annotated edition is built by the companion with the book's old cover; the copy to send gets the one chosen on the shelf."""
    pic = cover.FULL / ("%s.jpg" % b["cover"])
    if not b["cover"] or not pic.is_file(): return False
    t = p.with_suffix(".tmp")
    try: cover.replace(p, t, pic.read_bytes())
    except ValueError: return False
    t.replace(p); return True


def prepare(c, book_id, file_id=None):
    b = c.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
    fs = c.execute("SELECT * FROM files WHERE book_id=? AND missing=0", (book_id,)).fetchall()
    if file_id: fs = [f for f in fs if f["id"] == file_id]
    if not fs: raise ValueError("no such file for this book")
    f = choose(fs); notes = desk.annotated(f["path"])
    if f["format"] != "epub": raise ValueError("only a %s file: Send to Kindle needs an EPUB" % f["format"])
    dst = db.DATA / "outbox" / (safe_name(b["title"]) + ("（注釈版）" if notes else "") + ".epub")
    fixes, left = epub.repair(f["path"], dst, f["lang"] or b["lang"])
    dressed = notes and dress(b, dst)
    size, block = dst.stat().st_size, [i for i in left if not i[2]]
    r = {"book_id": book_id, "file_id": f["id"], "title": b["title"], "source": f["path"], "out": str(dst), "size_mb": round(size / 1e6, 1),
         "sha256": epub.sha_file(dst), "address": config().get("address"), "fixes": fixes, "left": left, "annotated": notes, "shelf_cover": dressed, "ok": not block and size <= LIMIT, "why_not": None}
    if block: r["why_not"] = "problems a machine should not patch: " + "; ".join("%s %s" % (x[0], x[1]) for x in block[:5])
    elif size > LIMIT: r["why_not"] = "%.0f MB is over what Gmail takes (18 MB before encoding); use amazon.com/sendtokindle" % (size / 1e6)
    return r


def log(c, book_id, file_id, via, fixes, result):
    c.execute("INSERT INTO sends(book_id,file_id,at,address,via,fixes,result) VALUES(?,?,?,?,?,?,?)",
              (book_id, file_id, db.now(), config().get("address"), via, json.dumps(fixes, ensure_ascii=False), result))
    c.commit()


def password(user):
    q = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", user, "-w"], capture_output=True, text=True)
    return q.stdout.strip() if q.returncode == 0 else None


def ready():
    k = config()
    return bool(k.get("address") and k.get("sender") and password(k["sender"]))


def setup():
    k = config()
    k["address"] = input("Kindle address [%s]: " % k.get("address", "")).strip() or k.get("address")
    k["sender"] = input("Gmail address to send from [%s]: " % k.get("sender", "")).strip() or k.get("sender")
    CONFIG.write_text(json.dumps(k, indent=1), "utf-8"); CONFIG.chmod(0o600)
    print("Now paste the Gmail *app password* (not the account password). It goes to the macOS keychain only.")
    subprocess.run(["/usr/bin/security", "add-generic-password", "-U", "-s", SERVICE, "-a", k["sender"], "-w"], check=True)


def send(c, book_id, file_id=None, smtp=smtplib.SMTP_SSL):
    k = config(); pw = password(k["sender"]) if k.get("sender") else None
    if not pw: raise ValueError("SMTP is not set up: run `./bl kindle-setup`")
    r = prepare(c, book_id, file_id)
    if not r["ok"]: raise ValueError(r["why_not"])
    m = EmailMessage(); m["From"], m["To"], m["Subject"] = k["sender"], k["address"], r["title"]; m.set_content(r["title"])
    with open(r["out"], "rb") as fh: m.add_attachment(fh.read(), maintype="application", subtype="epub+zip", filename=Path(r["out"]).name)
    try:
        with smtp("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
            s.login(k["sender"], pw); s.send_message(m)
    except (smtplib.SMTPException, OSError) as e:
        log(c, book_id, r["file_id"], "smtp", r["fixes"], "failed: %s" % type(e).__name__)
        raise ValueError("Gmail did not take it: %s" % type(e).__name__)
    log(c, book_id, r["file_id"], "smtp", r["fixes"], "sent")
    return r
