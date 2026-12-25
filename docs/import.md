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
- A title in another language or script is not matched: *Kokoro* does not find こころ. After an import, `./bl todo` lists such entries under `record_without_file`, beside the books you really have no file of. `./bl merge KEEP DROP` joins two entries; keep the one with the file.

## From Goodreads
Export your library on the Goodreads website and turn the CSV into the format above:

| Goodreads | Here |
|---|---|
| Book Id | `id`, as `goodreads-` and the number |
| Title, Author | `title`, `author` |
| Exclusive Shelf | `status`: `read` is `Done`, `currently-reading` is `In progress`, `to-read` is `Not started`; `""` for a shelf of your own |
| My Rating | `rating`. 0 means not rated: use `""`. Its stars go to 5 and this shelf to 10, so you may want to double them |
| Date Read | `finished`, as `YYYY-MM-DD`; `null` when empty. Date Added is not a reading date |
| My Review | `notes`, with `<br/>` as a line break |

The other fields are `""`.
