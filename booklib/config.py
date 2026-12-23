"""Settings of one library. Everything personal lives in its home folder, never beside the code:

    ~/.booklib/            or the folder named by BOOKLIB_HOME
      config.json          where the books are, folder names, categories (all optional)
      authors.json         your own author spellings, added to the ones shipped here
      data/                database, covers, repaired copies
      records/             the reading records as text, if you want them in a private git repository
"""
import json, os
from pathlib import Path

HERE = Path(__file__).parent
HOME = Path(os.environ.get("BOOKLIB_HOME") or Path.home() / ".booklib").expanduser()
FILE = HOME / "config.json"
DEFAULTS = {
    "reader": "the reader",      # the name Claude uses for you
    "sources": [],               # [{"name": "books", "path": "~/Books", "manage": false}]
    "folders": {"skip": ["_removed"], "hidden": ["_hidden"], "fanfic": ["Fan fiction"], "comics": ["Comics"]},
    "trash": None,               # where files of removed books go; by default the folder `_removed` in their own source
    "port": 8792,
    "claude": True,              # false: never call the Claude API for this library, whatever key is stored
    "companion": None,           # {"path": "~/reading-desk", "url": "http://localhost:8790"}; see docs/companion.md
}


def read(path):
    if not path.exists(): return {}
    try: d = json.loads(path.read_text("utf-8"))
    except ValueError as e: raise SystemExit("bl: %s is not valid JSON: %s" % (path, e))
    if not isinstance(d, dict): raise SystemExit("bl: %s must hold a JSON object" % path)
    return d


def merged(user):
    d = dict(DEFAULTS, **user)
    d["folders"] = dict(DEFAULTS["folders"], **(user.get("folders") or {}))
    base = read(HERE / "categories.json")
    d["categories"] = user.get("categories") or base["categories"]
    d["genre_names"] = dict(base["genre_names"], **(user.get("genre_names") or {}))
    seen = set()
    for s in d["sources"]:
        if not s.get("name") or not s.get("path") or s["name"] in seen: raise SystemExit("bl: every source needs a path and a name of its own (%s)" % FILE)
        seen.add(s["name"])
    return d


C = merged(read(FILE))


def path(p): return Path(p).expanduser()


def roots():
    """[(name, folder)] to scan."""
    return [(s["name"], path(s["path"])) for s in C["sources"]]


def managed():
    """Sources whose files may be changed: a new cover is put into them, and a removed book's file is moved to the trash folder.
    A calibre library is never one of them; calibre keeps its own records of those files."""
    return {s["name"]: path(s["path"]) for s in C["sources"] if s.get("manage") is True and not (path(s["path"]) / "metadata.db").exists()}


def trash(source):
    return path(C["trash"]) if C["trash"] else managed()[source] / "_removed"


def skip():
    """Folder names never looked into: the user's, calibre's own, and the trash wherever it is."""
    return set(C["folders"]["skip"]) | {".caltrash", ".calnotes", "_removed"} | ({path(C["trash"]).name} if C["trash"] else set())


def public():
    """What the shelf page needs to know."""
    port = None
    if C["companion"]:
        from urllib.parse import urlparse
        port = urlparse(C["companion"].get("url") or "http://localhost:8790").port or 80
    return {"categories": C["categories"], "genreNames": C["genre_names"], "companionPort": port}


def init(folder, name=None, manage=False):
    """Add a folder of books to config.json."""
    folder = path(folder).resolve()
    if not folder.is_dir(): raise ValueError("no such folder: %s" % folder)
    user = read(FILE); src = user.setdefault("sources", []); name = name or folder.name
    if any(path(s["path"]).resolve() == folder for s in src): raise ValueError("%s is in the library already" % folder)
    if any(s["name"] == name for s in src): raise ValueError("there is a source named %s already; choose another with --name" % name)
    if manage and (folder / "metadata.db").exists(): raise ValueError("this is a calibre library; it can only be read")
    src.append({"name": name, "path": str(folder), "manage": manage})
    HOME.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(user, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return {"config": str(FILE), "sources": src}
