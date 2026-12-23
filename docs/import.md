# Importing reading records

`./bl import-notion FILE` reads a JSON array. It was written for a Notion database, but any source that can produce these fields works. Every key must be there; use `""` (or `null` for `finished`) when there is nothing.

```json
[{
  "id": "any-stable-id",
  "title": "Kokoro",
  "author": "夏目漱石",
  "status": "Done",
  "rating": "9",
  "finished": "2026-09",
  "genre": "Fiction, Classics",
  "comment": "One line",
  "read_on": "Kindle",
  "country": "Japan",
  "notes": "Longer notes, as Markdown"
}]
```

- `status`: `Done`, `In progress`, `Not started`, `Not Finished` or `""`.
- `rating`: 0 to 10. `finished`: `YYYY`, `YYYY-MM` or `YYYY-MM-DD`.
- A record is attached to a book on the shelf only when it can mean just one; otherwise a new entry is made. `./bl merge` joins two entries.
- `id` is what makes a second run safe: a record already imported is left alone, so your later edits win. Only its notes are refreshed.
