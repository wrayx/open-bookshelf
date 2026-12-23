# The close-reading companion

Off by default. It is for people who prepare books for close reading in a separate folder, with their own server for the pages. The shelf only reads that folder.

```json
"companion": {"path": "~/reading-desk", "url": "http://localhost:8790", "mark": "注釈版"}
```

- `books/<name>/<name>（注釈版）.epub`: an annotated edition, recognised by `mark` in the file name. It joins the same book and is the one sent to the Kindle.
- `books/<name>/desk/*.html`: reading pages. The shelf links to `<url>/books/<name>/desk/<file>`.
- `GET <url>/api/pos?book=<name>` may return the last place read, as `{"pos": {"<device>": {"file": "…", "title": "…", "pct": 50, "p": 7, "at": "…"}}}`. The shelf shows it as progress. Without an answer it does without.
