"""Optional model readings, checked against the library before they reach the shelf."""
import hashlib, json, re, subprocess, threading, time, unicodedata, urllib.error, urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from . import config, db, highlights, records

ANTHROPIC_URL, LEGACY_MODEL = "https://api.anthropic.com/v1/messages", "claude-opus-5-6"
PRICE = {"input_tokens": 4.0, "cache_creation_input_tokens": 5.0, "cache_read_input_tokens": 0.2, "output_tokens": 20.0}  # USD per million tokens
SETUP = "configure a model in config.json and run ./bl llm-setup if it needs an API key"
DAILY = 40                    # calls a day, discussions included: a stop for a runaway loop, far above normal use
QUIET = 10 * 60               # an edit is followed by more edits; wait until none has come for this long
REST = {"explore": 72 * 3600}  # at least this long between two automatic updates of one page
REST_DEFAULT = 12 * 3600
RETRY = 6 * 3600              # after a failure, before trying again without being asked
FEW = 3                       # a category with fewer read books than this has no pattern to find
CAP, CAP_ALL, CAP_FULL = 4000, 2000, 20000  # characters of notes per book: on its category page, across the library, when a discussion names it

TABLES = """
CREATE TABLE IF NOT EXISTS readings(key TEXT PRIMARY KEY, body TEXT, sha TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS talks(id INTEGER PRIMARY KEY, cat TEXT, at TEXT, updated TEXT, turns TEXT);
CREATE TABLE IF NOT EXISTS claude_calls(id INTEGER PRIMARY KEY, at TEXT, what TEXT, stop TEXT, usd REAL);
"""
busy, errors, _failed, _guard = set(), {}, {}, threading.Lock()


# ---- key and calls ----

@dataclass(frozen=True)
class Backend:
    api: str
    url: str
    model: str
    needs_key: bool = True

    def keychain(self):
        if self.api == "anthropic":
            return "booklib-anthropic", "claude-api"
        return "booklib-llm", self.url


LEGACY = Backend("anthropic", ANTHROPIC_URL, LEGACY_MODEL)


def backend():
    settings = config.C.get("llm")
    if settings is None:
        return None if config.C.get("claude") is False else LEGACY
    if settings is False:
        return None
    if not isinstance(settings, dict):
        raise ValueError("llm must be an object or false in config.json")
    model = settings.get("model")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("set llm.model to the model ID in config.json")
    api = settings.get("api", "chat")
    if api == "anthropic":
        return Backend(api, ANTHROPIC_URL, model.strip())
    if api != "chat":
        raise ValueError('llm.api must be "chat" or "anthropic"')
    needs_key = settings.get("api_key", True)
    if not isinstance(needs_key, bool):
        raise ValueError("llm.api_key must be true or false. Store the key with ./bl llm-setup")
    base = settings.get("base_url")
    try:
        url = urlsplit(base) if isinstance(base, str) else None
        if (not url or not url.hostname or url.username is not None or url.query or url.fragment
                or url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError
        url.port  # validate the port
    except ValueError:
        raise ValueError("set llm.base_url to an HTTPS API base URL or a local HTTP URL")
    return Backend(api, base.rstrip("/") + "/chat/completions", model.strip(), needs_key)


def key(target):
    service, account = target.keychain()
    q = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service, "-a", account, "-w"], capture_output=True, text=True)
    return q.stdout.strip() if q.returncode == 0 else None


def ready(target):
    return target is not None and (not target.needs_key or bool(key(target)))


def setup(legacy=False):
    if not legacy and config.C.get("llm") is None:
        raise ValueError("add an llm object to config.json first. See the README for examples")
    target = LEGACY if legacy else backend()
    if target is None:
        raise ValueError("model readings are disabled for this library")
    if not target.needs_key:
        print("This model endpoint does not need an API key.")
        return
    service, account = target.keychain()
    print("Paste the API key for %s. It goes to the macOS keychain." % urlsplit(target.url).hostname)
    subprocess.run(["/usr/bin/security", "add-generic-password", "-U", "-s", service, "-a", account, "-w"], check=True)
    print("Saved. The shelf writes its first readings within a few minutes and updates them when your records change.")


def tables(c):
    c.executescript(TABLES); c.execute(records.NOTES)


def monthly_cost(c):
    amount, unknown = c.execute(
        "SELECT COALESCE(sum(usd),0), count(*) - count(usd) FROM claude_calls WHERE at>=?",
        (datetime.now().strftime("%Y-%m"),),
    ).fetchone()
    return round(amount, 2), bool(unknown)


def _post(body, k, target):
    r = urllib.request.Request(target.url, json.dumps(body, ensure_ascii=False).encode(), {"content-type": "application/json"})
    if target.api == "anthropic":
        r.add_header("anthropic-version", "2026-10-21")
        r.add_unredirected_header("x-api-key", k)
        if target.model == LEGACY_MODEL:
            r.add_header("anthropic-beta", "server-side-fallback-2026-07-01")
    elif k:
        r.add_unredirected_header("Authorization", "Bearer " + k)
    for n in range(3):
        try:
            with urllib.request.urlopen(r, timeout=600) as f: return json.loads(f.read())
        except urllib.error.HTTPError as e:
            with e:
                wait = e.headers.get("retry-after") or ""
            if e.code in (401, 403):
                raise ValueError("the API did not authorize the request. Check the model and API key")
            if e.code not in (408, 409, 429) and e.code < 500 or n == 2:
                raise ValueError("the model API returned HTTP %d" % e.code)
            time.sleep(min(int(wait), 60) if wait.isdigit() else 4 * (n + 1))
        except OSError as e:      # the request may have been answered and billed already
            raise ValueError("the model API could not be reached (%s)" % type(e).__name__)
        except ValueError:
            raise ValueError("the model API returned an invalid response")


def json_instruction(schema):
    return "Return one JSON object matching this schema, without extra text.\n" + json.dumps(schema, ensure_ascii=False)


def request(target, what, system, corpus, ask, schema):
    if target.api == "anthropic":
        context = {"type": "text", "text": corpus}
        if what == "talk":
            context["cache_control"] = {"type": "ephemeral"}
        body = {"model": target.model, "max_tokens": 16000, "system": system,
                "messages": [{"role": "user", "content": [context, {"type": "text", "text": ask}]}]}
        if target.model == LEGACY_MODEL:
            body["fallbacks"] = "default"
            body["output_config"] = {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}
        else:
            body["system"] += "\n\n" + json_instruction(schema)
        return body
    return {"model": target.model, "messages": [
        {"role": "system", "content": system + "\n\n" + json_instruction(schema)},
        {"role": "user", "content": corpus + "\n\n" + ask},
    ]}


def response(target, result):
    """Read the provider's reply as (stop reason, text, estimated dollars)."""
    if not isinstance(result, dict):
        raise ValueError("the model API returned an invalid response")
    if target.api == "anthropic":
        usage = result.get("usage")
        usd = None
        if result.get("model", target.model) == LEGACY_MODEL and isinstance(usage, dict) and "input_tokens" in usage and "output_tokens" in usage:
            usd = sum((usage.get(field) or 0) * rate for field, rate in PRICE.items()) / 1e6
        text = "".join(b["text"] for b in result.get("content", []) if b.get("type") == "text")
        stop = result.get("stop_reason")
        return "stop" if stop == "end_turn" else stop, text, usd
    choices = result.get("choices") or []
    if not choices:
        return None, None, None
    choice = choices[0]
    message = choice.get("message") or {}
    return "refusal" if message.get("refusal") else choice.get("finish_reason"), message.get("content"), None


def matches(value, schema):
    kind = schema["type"]
    if kind == "object":
        fields = schema["properties"]
        return isinstance(value, dict) and value.keys() == fields.keys() and all(matches(value[k], fields[k]) for k in fields)
    if kind == "array":
        return isinstance(value, list) and all(matches(item, schema["items"]) for item in value)
    if kind == "integer":
        return type(value) is int
    return isinstance(value, str) and ("enum" not in schema or value in schema["enum"])


def call(c, what, system, corpus, ask, schema, post=None):
    target = backend()
    if target is None:
        raise ValueError("model readings are disabled for this library")
    k = key(target) if target.needs_key else None
    if target.needs_key and not k:
        raise ValueError(SETUP)
    body = request(target, what, system, corpus, ask, schema)
    # Reserve a slot before making the request so concurrent jobs share the same limit.
    slot = c.execute("""INSERT INTO claude_calls(at,what)
        SELECT ?,? WHERE (SELECT count(*) FROM claude_calls WHERE at>=?) < ?""",
        (db.now(), what, datetime.now().strftime("%Y-%m-%d"), DAILY))
    c.commit()
    if not slot.rowcount:
        raise ValueError("the limit of %d calls a day is reached; it opens again tomorrow" % DAILY)
    result = post(body, k) if post else _post(body, k, target)
    try:
        stop, text, usd = response(target, result)
        if not isinstance(stop, str): stop = None
    except (AttributeError, KeyError, TypeError, ValueError):
        stop, text, usd = None, None, None
    c.execute("UPDATE claude_calls SET stop=?, usd=? WHERE id=?", (stop, usd, slot.lastrowid)); c.commit()
    if stop in ("refusal", "content_filter"):
        raise ValueError("the model declined this request")
    if stop in ("length", "max_tokens"):
        raise ValueError("the model answer was cut off")
    if stop != "stop" or not isinstance(text, str):
        raise ValueError("the model did not return a complete answer")
    text = re.sub(r"^```(?:json)?\s*\n(.*?)\n```$", r"\1", text.strip(), flags=re.S | re.I)
    try:
        page = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("the model did not return valid JSON")
    if not matches(page, schema):
        raise ValueError("the model answer did not match the requested format")
    return page


# ---- what the model reads ----

def cats():
    """({category: label}, {genre: category}, {genre as recorded: genre as shown})"""
    L = config.C["categories"]
    return {x["id"]: x["label"] for x in L}, {g: x["id"] for x in L for g in x["genres"]}, config.C["genre_names"]


def told(text):
    """An instruction with the reader's name in it."""
    return text.replace("{reader}", config.C["reader"])


def standing():
    """records/categories.json: summaries the reader has written or corrected by hand."""
    try: d = json.loads((db.HOME / "records/categories.json").read_text("utf-8"))
    except (OSError, ValueError): return {}
    return {k: v for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}


def excerpt(md, cap):
    """Whole when it fits. Else whole paragraphs: those not marked as quotations first, with the quotation above them, then evenly from the rest, in their order."""
    md = md.strip()
    if len(md) <= cap: return md
    P = [p for p in re.split(r"\n+", md) if p.strip()]
    quoted = lambda p: bool(re.match(r"\s*(-\s*)?[>「『“\"‘]", p))
    rest = [i for i, p in enumerate(P) if quoted(p)]; own = [i for i, p in enumerate(P) if not quoted(p)]
    spread = lambda L: [L[i] for s in range(8) for i in range(s, len(L), 8)]
    keep, n = set(), 0
    for i in spread(own) + spread(rest):
        for j in ([i - 1, i] if i - 1 in rest and i in own else [i]):      # a remark goes with the passage it answers
            t = min(len(P[j]), 600)
            if j in keep or n + t > cap: continue
            keep.add(j); n += t
    return "[excerpt: about %d of %d characters]\n" % (n, len(md)) + "\n".join(P[i][:600] + ("…" if len(P[i]) > 600 else "") for i in sorted(keep))


def evidence(c, cat=None, cap=CAP, only=None):
    """(text, {book id: everything written about it}, candidates). Only books with a sign of having been read."""
    names, home, en = cats(); notes = {}
    # reviews and posts are the reader's own words; Notion notes are mostly copied passages
    for n in c.execute("SELECT * FROM notes ORDER BY src='notion', src"): notes.setdefault(n["book_id"], []).append((n["src"], n["md"]))
    for i in [r[0] for r in c.execute("SELECT DISTINCT book_id FROM highlights")]:
        md = highlights.as_notes(highlights.of(c, i), "\n".join(m for _, m in notes.get(i, [])))
        if md: notes.setdefault(i, []).append(("quotes", md))
    out, said, new = [], {}, []
    for b in c.execute("SELECT * FROM counted ORDER BY COALESCE(finished_on,'0'), id"):
        g = [en.get(x.strip(), x.strip()) for x in (b["genre"] or "").split(",") if x.strip()]
        if only is not None and b["id"] not in only or cat and cat not in [home.get(x) for x in g]: continue
        head = "[%d] %s — %s" % (b["id"], b["title"], b["author"] or "unknown author")
        if b["status"] in (None, "want") and not (b["rating"] or b["comment"] or notes.get(b["id"])):
            new.append((b["id"], head + (" (on the to-read list)" if b["status"] else ""))); continue
        L = [head + " | " + " | ".join(x for x in (b["lang"], b["status"], b["finished_on"], b["rating"] and "%g/10" % b["rating"], ", ".join(g)) if x)]
        if b["comment"]: L.append("  %s's notes: %s" % (config.C["reader"], excerpt(b["comment"], cap)))
        for src, md in notes.get(b["id"], []): L.append("  notes (%s):\n%s" % (src, excerpt(md, cap)))
        said[b["id"]] = "\n".join([b["comment"] or ""] + [m for _, m in notes.get(b["id"], [])])
        out.append("\n".join(L))
    return "\n\n".join(out), said, new


def spoken(c, cat=None):
    """What the reader said in discussions, newest last."""
    t = [x["text"] for r in c.execute("SELECT * FROM talks WHERE ? IS NULL OR cat=? ORDER BY updated", (cat, cat)) for x in json.loads(r["turns"]) if x["who"] == "you"]
    return "\n---\n".join(t)[-6000:]


# ---- instructions ----

SYSTEM = """You read one person's library records and tell them what they have not noticed about how they read. The person is {reader}. You write to them, as "you".

About the records
- Each entry has an id in brackets, title, author, language read, status, finish date, a rating out of 10, genres, then {reader}'s notes, imported notes and quotes when there are any.
- "{reader}'s notes" are {reader}'s own words, though a line copied from the book turns up in them now and then. Under "quotes", every line beginning with > is a passage from the book (a chapter name when in brackets), and only a line beginning "{reader} wrote:" is {reader}'s. A line "({reader} marked this passage: …)" is how {reader} marked the passage above it.
- Imported notes mix voices: {reader}'s own thoughts, passages copied from the book, and in some a pasted summary or an AI assistant's answer (tidy, explanatory, often with headings or bullet points). Use the third kind for background only: never as {reader}'s view, and never as a quotation. Notes marked review or post are almost all {reader}'s own. Notion notes are mostly copied passages, with {reader}'s remarks between them. Work out who is speaking before you use a line; when you cannot tell, do not call it {reader}'s. A passage someone stops to copy is evidence of what held their attention, but never present the author's sentence as {reader}'s opinion.
- You see one shelf or shortened notes, not everything. Never say how often {reader} uses a word or saves a scene ("twice", "three times", "the only one"): exports from reading apps repeat the same highlight.
- Long notes are excerpts, marked as such. Do not conclude anything from what an excerpt lacks, or from how much of it is copied.
- Genres were assigned mechanically. Do not read taste into them.
- Many finish dates are only the day a box was ticked, and a missing rating or comment means nothing.
- The standing notes were read and corrected by {reader}. They hold facts the records do not show. Follow them unless a newer record contradicts them, but {reader} knows them already: go further than they do.

What to look for
- The mechanism under the choices: what a book has to do before {reader} gives in to it, and what makes them drift away. Subject and genre are the surface; look at how people are treated in the book, the distance of the narrator, pace, what is left unsaid, what {reader} argues with.
- The same thing turning up in books that look unrelated. A line in one note that answers a line in another.
- The odd one out: a high rating that breaks the rule, a book loved in the notes and marked down in the rating.
- What {reader} tends to copy down compared with what they say themselves.

What makes it worth reading
- Test every claim: would it be just as true of most people who read a lot? If so, drop it and look again.
- Rest each claim on particular books or on {reader}'s own words, and name them. Two good pieces of evidence beat a list of six.
- Commit to a reading, in plain words. Where the evidence is thin, say so in a few words. {reader} would rather disagree with you than be agreed with.
- No counts, averages, or "you have read N books": the page already shows those. No praise of their taste, no summary of plots.
- Never reveal turns or endings of books that are not marked finished; for an unread book, its premise is enough. Say nothing about the contents of a book you do not know well beyond what the records say.
- Speak about the reading, not about {reader}'s health, relationships or character. When a note touches a hard time, you may say what a book gave them then, briefly and kindly, and no more.

Style
- Plain, exact English with short sentences, like a well-read friend across the table. Keep titles and quotations in the language they are recorded in; do not translate titles.
- Quotations must be copied exactly from the records, one short continuous passage. `whose` is "you" for {reader}'s own words and "book" for a copied passage. When no line earns its place, leave the quotation text empty; `book` and `whose` are then ignored.
- `books` holds the ids of the books the passage rests on, the most telling first, four at most. Never write an id in the prose."""

CATEGORY = """Write the page for the category "%s".

- summary: two or three sentences at the top of the page, 60 words at most. The one idea that explains this shelf, not a list of likes.
- threads: two or three, each a different pattern. title: a short claim of its own, not a topic label. text: 40 to 80 words that show it at work in particular books.
- against: 30 to 60 words on the book or remark that does not fit what you just said, and what it might mean. This is where you test yourself.
- question: one question only {reader} can answer, growing out of a specific book or remark here, that would be interesting to think about for a day. Not "which did you prefer".
- next: one or two books from the unread list, with the reason they follow from the pattern in 25 words at most. Empty if none truly fits.
- changed: if there is an earlier version of this page, one sentence of 25 words at most on what the new records confirmed, bent or overturned, naming the book. Empty if nothing did, or if there is no earlier version. Keep what still holds from the earlier version, but find fresh evidence or a sharper wording rather than repeating it."""

EXPLORE = """Write the Explore page: what only shows when the whole library is seen at once. The categories have pages of their own, so every item here must cross at least two of them, or two languages, or two periods.

- opening: two sentences, 50 words at most. The most surprising true thing you found.
- patterns: three. title: a short claim. text: 50 to 90 words.
- pairs: two. Each puts two books that nobody would shelve together into conversation: what one says that the other answers, in {reader}'s reading of them. title: the subject they share, in a few words. text: 40 to 70 words. a and b: their ids.
- against: 40 to 70 words. The place where {reader}'s ratings, words and habits contradict each other, and the best explanation you can offer.
- questions: three to discuss, each from a different angle (for example a book they changed their mind about, a language, a book left unfinished, a line they copied). Each grows out of a specific record and can be answered from experience, not knowledge.
- changed: as one sentence of 25 words at most, what is different from the earlier version, naming the book. Empty if there is none."""

TALK = """{reader} is discussing their reading with you. Answer the last message.

- Answer in the language {reader} wrote in. Mixed Chinese and English is normal for them.
- Start with your actual view. Go to the records for evidence and bring in at least one book {reader} did not mention, if one truly bears on it. If the records do not settle the question, say what is missing.
- When {reader} says something the records contradict, say so and show the line. When they correct you, take the correction and say what it changes.
- answer: 80 to 200 words, in short paragraphs, longer only if the question needs it.
- back: one short question that moves the conversation on, or empty when the thread has come to a natural end."""

_S = {"type": "string"}
_I = {"type": "array", "items": {"type": "integer"}}


def _o(**p): return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


_Q = _o(book={"type": "integer"}, text=_S, whose={"type": "string", "enum": ["you", "book"]})
_T = {"type": "array", "items": _o(title=_S, text=_S, books=_I, quote=_Q)}
_A = _o(text=_S, books=_I)
SCHEMA = {"category": _o(summary=_S, threads=_T, against=_A, question=_S, next={"type": "array", "items": _o(book={"type": "integer"}, why=_S)}, changed=_S),
          "explore": _o(opening=_S, patterns=_T, pairs={"type": "array", "items": _o(title=_S, text=_S, a={"type": "integer"}, b={"type": "integer"})}, against=_A, questions={"type": "array", "items": _S}, changed=_S),
          "talk": _o(answer=_S, books=_I, back=_S)}


def check(r, said, new=()):
    """Nothing on the page may point at a book that is not there, or quote a line nobody wrote."""
    flat = lambda s: re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s)).lower()
    ids = lambda L: [i for i in dict.fromkeys(L) if i in said][:4]
    for t in r.get("threads", []) + r.get("patterns", []):
        t["books"], q = ids(t["books"]), t["quote"]
        if not flat(q["text"]) or flat(q["text"]) not in flat(said.get(q["book"], "")): t["quote"] = None
    if "against" in r: r["against"]["books"] = ids(r["against"]["books"])
    if "books" in r: r["books"] = ids(r["books"])
    if "pairs" in r: r["pairs"] = [p for p in r["pairs"] if p["a"] in said and p["b"] in said and p["a"] != p["b"]]
    if "next" in r: r["next"] = [n for n in r["next"] if n["book"] in new][:2]
    return r


# ---- pages ----

def prompt(c, k):
    """What a page is made from: (corpus, instruction, fingerprint of what it depends on, books, unread books), or None when there is too little to read."""
    cat = None if k == "explore" else k; label = cats()[0]
    if cat and cat not in label: raise KeyError(k)
    text, said, new = evidence(c, cat, CAP if cat else CAP_ALL)
    if len(said) < FEW: return None
    S = standing(); notes = S.get(cat, "") if cat else "\n".join("%s: %s" % (label.get(x, x), y) for x, y in S.items()); talk = spoken(c, cat)
    corpus = "<records>\n%s\n</records>\n\n<standing_notes>\n%s\n</standing_notes>" % (text, notes or "none") + ("\n\n<reader_in_discussions>\n%s\n</reader_in_discussions>" % talk if talk else "")
    sha = hashlib.sha256(corpus.encode()).hexdigest()[:24]
    old = c.execute("SELECT body FROM readings WHERE key=?", (k,)).fetchone()
    ask = (("<unread>\n%s\n</unread>\n\n" % "\n".join(x for _, x in new[:80]) if cat and new else "") + ("<earlier_version>\n%s\n</earlier_version>\n\n" % old["body"] if old else "") + told(CATEGORY % label[cat] if cat else EXPLORE))
    return corpus, ask, sha, said, {i for i, _ in new[:80]}


def write(c, k, post=None):
    p = prompt(c, k)
    if not p: raise ValueError("too few books read here to say anything yet")
    corpus, ask, sha, said, new = p
    r = check(call(c, k, told(SYSTEM), corpus, ask, SCHEMA["explore" if k == "explore" else "category"], post), said, new)
    c.execute("INSERT OR REPLACE INTO readings VALUES(?,?,?,?)", (k, json.dumps(r, ensure_ascii=False), sha, db.now())); c.commit()
    return r


def due(c, now=None):
    """Pages whose records changed, once the editing has stopped and the last version has had its time."""
    now = now or datetime.now(); ago = lambda s: (now - timedelta(seconds=s)).isoformat(timespec="seconds")
    last = max(c.execute("SELECT COALESCE(max(updated),'') FROM books").fetchone()[0], c.execute("SELECT COALESCE(max(updated),'') FROM talks").fetchone()[0])
    if last > ago(QUIET): return []
    have, out = {r["key"]: r for r in c.execute("SELECT * FROM readings")}, []
    for k in list(cats()[0]) + ["explore"]:
        r = have.get(k)
        if r and r["at"] > ago(REST.get(k, REST_DEFAULT)) or _failed.get(k, "") > ago(RETRY): continue
        p = prompt(c, k)
        if p and (not r or r["sha"] != p[2]): out.append(k)
    return out


def _work(name, job):
    """Run one job under its name; the page shows `busy` and `errors`. False when that job is already running."""
    with _guard:
        if name in busy: return False
        busy.add(name); errors.pop(name, None)
    c = db.connect()
    try: tables(c); job(c); _failed.pop(name, None)
    except Exception as e:
        errors[name] = str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, str(e)[:200]); _failed[name] = db.now()
    finally:
        c.close()
        with _guard: busy.discard(name)
    return True


def start(name, job): threading.Thread(target=_work, args=(name, job), daemon=True).start()


def watch(every=300):
    """Started by the server: keeps the pages up to date without anybody opening them."""
    while True:
        try:
            if ready(backend()):
                c = db.connect()
                try: tables(c); todo = due(c)
                finally: c.close()
                for k in todo: _work(k, lambda c, k=k: write(c, k))
        except Exception as e: print("llm:", type(e).__name__, str(e)[:200], flush=True)
        time.sleep(every)


def refresh(c, k):
    if k != "explore" and k not in cats()[0]: raise KeyError(k)
    if not ready(backend()): raise ValueError(SETUP)
    start(k, lambda c: write(c, k)); return {"started": k}


# ---- discussions ----

def named(c, text):
    """Books a message mentions by title: their notes are sent in full. One-character titles are left out."""
    f = lambda s: unicodedata.normalize("NFKC", s).lower(); t = f(text)
    return {b["id"] for b in c.execute("SELECT id,title FROM counted") for s in [f(re.split(r"\s*[(（:：]", b["title"])[0]).strip()] if len(s) > 1 and re.search((r"\b%s\b" if s.isascii() else "%s") % re.escape(s), t)}


def answer(c, i, post=None):
    r = c.execute("SELECT * FROM talks WHERE id=?", (i,)).fetchone()
    if not r: raise KeyError(i)
    turns = json.loads(r["turns"])
    if turns[-1]["who"] != "you": return turns
    text, said, _ = evidence(c, None, CAP_ALL)
    corpus = "<records>\n%s\n</records>\n\n<standing_notes>\n%s\n</standing_notes>" % (text, "\n".join(standing().values()) or "none")
    more = named(c, "\n".join(t["text"] for t in turns)); extra = ""
    if more: extra = "<full_notes>\n%s\n</full_notes>\n\n" % evidence(c, None, CAP_FULL, more)[0]
    a = check(call(c, "talk", told(SYSTEM), corpus, extra + "<discussion>\n%s\n</discussion>\n\n" % "\n\n".join(("Reader: " if t["who"] == "you" else "You: ") + t["text"] for t in turns) + told(TALK), SCHEMA["talk"], post), said)
    turns.append({"who": "assistant", "text": a["answer"].strip() + ("\n\n" + a["back"].strip() if a["back"].strip() else ""), "books": a["books"], "at": db.now()})
    n = c.execute("UPDATE talks SET turns=?, updated=? WHERE id=? AND turns=?", (json.dumps(turns, ensure_ascii=False), db.now(), i, r["turns"])).rowcount; c.commit()
    if not n: raise ValueError("the discussion changed while the model was answering; ask again")
    return turns


def say(c, J):
    """A message from the page. It is saved before the model is asked, so an error never loses what was typed. Without text: ask again."""
    text, i = str(J.get("text") or "").strip(), J.get("id")
    if len(text) > 8000: raise ValueError("that message is too long; 8000 characters at most")
    if i is None:
        if not text: raise ValueError("write something first")
        turns = [{"who": "assistant", "text": str(J["about"])[:1000], "books": [], "at": db.now()}] if J.get("about") else []
        turns.append({"who": "you", "text": text, "at": db.now()}); cat = J.get("cat") if J.get("cat") in cats()[0] else None
        i = c.execute("INSERT INTO talks(cat,at,updated,turns) VALUES(?,?,?,?)", (cat, db.now(), db.now(), json.dumps(turns, ensure_ascii=False))).lastrowid
    else:
        r = c.execute("SELECT * FROM talks WHERE id=?", (int(i),)).fetchone()
        if not r: raise KeyError(i)
        if "talk:%d" % r["id"] in busy: raise ValueError("The model is still answering")
        turns = json.loads(r["turns"])
        if text:
            turns.append({"who": "you", "text": text, "at": db.now()})
            c.execute("UPDATE talks SET turns=?, updated=? WHERE id=?", (json.dumps(turns, ensure_ascii=False), db.now(), r["id"]))
        i = r["id"]
    c.commit(); start("talk:%d" % i, lambda c: answer(c, i)); return {"id": i}


def drop(c, i):
    n = c.execute("DELETE FROM talks WHERE id=?", (int(i),)).rowcount; c.commit()
    if not n: raise KeyError(i)
    return {"deleted": int(i)}


def state(c):
    """For the page. `busy` holds page keys and talk:ID."""
    tables(c)
    setup_error = None
    try:
        available = ready(backend())
    except ValueError as e:
        available = False
        setup_error = str(e)
    spent, incomplete = monthly_cost(c)
    return {"ready": available, "setupError": setup_error,
            "readings": {r["key"]: dict(json.loads(r["body"]), at=r["at"]) for r in c.execute("SELECT * FROM readings")},
            "talks": [dict(r, turns=json.loads(r["turns"])) for r in c.execute("SELECT * FROM talks ORDER BY updated DESC")],
            "busy": sorted(busy), "errors": dict(errors), "spent": spent, "costIncomplete": incomplete}
