# The close-reading companion

Off by default. It is for people who prepare books for close reading in a separate folder, with their own server for the pages. The shelf only reads that folder.

```json
"companion": {"path": "~/reading-desk", "url": "http://localhost:8790", "mark": "注釈版"}
```

- `books/<name>/<name>（注釈版）.epub`: an annotated edition, recognised by `mark` in the file name. It joins the same book and is the one sent to the Kindle.
- `books/<name>/desk/*.html`: reading pages. The shelf links to `<url>/books/<name>/desk/<file>`.
- `GET <url>/api/pos?book=<name>` may return the last place read, as `{"pos": {"<device>": {"file": "…", "title": "…", "pct": 50, "p": 7, "at": "…"}}}`. The shelf shows it as progress. Without an answer it does without.
- Marks made while reading can be imported as quotes, under "Notes and quotes" or with `./bl highlights`. A file is named `marks_….json` and holds one chapter:

```json
{"book": "<name>", "part": "0012", "chap": "3", "title": "Chapter title",
 "sents": [{"p": 7, "s": 2, "e": 2, "kind": "liked", "text": "The passage.", "comment": "What you wrote on it."}]}
```

  `p` is the paragraph, `s` and `e` the first and last sentence in it. `kind` is `liked` or `stuck`; other kinds are left out, and so is a single word marked as stuck without a comment.
