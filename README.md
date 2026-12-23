# Open Bookshelf

A bookshelf for the ebooks you already have. Point it at a folder; it groups the files into books, keeps your reading records, and
serves a shelf on your own computer.

**It puts words to how you read.** Most trackers count your books. With the optional LLM analysis, Claude reads what you wrote about them and shows you the pattern, and the contradiction, that you could feel but not name.

![The shelf](docs/images/shelf.jpg)

## Two real readings
Written by Claude about the author's own library, unedited:

> The books that sound most like your own life tend to get a six or a seven. Your tens went to an English butler, a Missouri professor and a planet of ice, as if you needed the distance before a book could reach you.

*I had assumed I love books close to my own life. My three tens say otherwise.*

> The books that go deepest with you are the ones that won't let you settle on a side. Being agreed with pleases you, and you say so warmly. But you give more to a book that leaves you holding two judgements at once, and you go looking for a theory because you can't put either down.

*I knew I was looking for an answer somewhere in these books. I hadn't noticed that I give more to the ones that refuse to provide it.*

These are interpretations, not statistics. Quotations and books are checked by the program; whether a reading is right is for you to say.

## What it does
- **Your folders, as they are.** EPUB, MOBI and AZW3 files, a calibre library included. Several files of one book become one entry. Files are only read unless you say otherwise.
- **Chinese, Japanese and English together.** Simplified and traditional titles match, and an author found as 卡夫卡 or Franz Kafka is one person.
- **Records that stay honest.** Status, rating, comment and finish date. A date can be a year or a month, and an unknown one stays empty.
- **Readings by Claude** (optional). Each category opens with a pattern, the evidence and the book that breaks it. Quotations that are not in your records word for word are dropped.
- **Send to Kindle** (optional). A copy is checked and repaired first; the original is not touched.

No account and no telemetry, and nothing to install beyond Python. It uses the network only for the optional parts: Claude, Kindle and looking up a cover.

## Try it
Needs macOS (it uses the built-in `sips` and keychain) and Python 3.9 or later, which comes with Apple's command line tools.

```bash
./bl demo
```

This makes a small library of public-domain titles with an invented reader and opens the shelf at http://localhost:8793/. It needs no API key and calls nothing.

## Use it with your books
```bash
./bl init ~/Books
./bl scan
./bl serve
```

The shelf is at http://localhost:8792/. Run `init` again for another folder and `scan` when there are new files. A folder is read-only unless added with `--manage`, which allows two things:
- a cover you choose is put into the EPUB (the first original is kept in `data/originals`);
- the file of a book you remove moves to `_removed` in that folder at the next `./bl clear`. Nothing is ever deleted; emptying that folder is up to you.

A calibre library is always read-only.

`./service.sh` keeps the shelf running from login on. With `--lan`, phones on your home network can open it too. **There is no password**, so use that only on a network you trust, and do not put the shelf on the internet.

## Where things are kept
Nothing personal goes into this folder. Your library lives in `~/.booklib`, or wherever `BOOKLIB_HOME` points:

| | |
|---|---|
| `config.json` | Folders, categories, names; see below |
| `authors.json` | Your own author spellings: `{"Franz Kafka": ["卡夫卡"]}` |
| `data/` | Database, covers, repaired copies |
| `records/` | Written by `./bl export`: your records as text, without file paths. Good for a **private** git repository; `./bl restore` reads it back |

`config.json`, every key optional:

```json
{
  "reader": "Alex",
  "sources": [
    {"name": "books", "path": "~/Books", "manage": true},
    {"name": "calibre", "path": "~/Calibre Library"}
  ],
  "folders": {"skip": ["_removed"], "hidden": ["_hidden"], "fanfic": ["Fan fiction"], "comics": ["Comics"]},
  "categories": [{"id": "cooking", "label": "Cooking", "color": "lives", "genres": ["Recipes"]}],
  "genre_names": {"菜谱": "Recipes"},
  "port": 8792,
  "claude": true
}
```

- `folders` are folder names. `skip` is never looked into; a book in `hidden` stays off the shelf but keeps its record; `fanfic` and `comics` have a place of their own, outside the counts.
- `categories` replaces the [built-in list](booklib/categories.json). `color` borrows the colour of a built-in category.

## Claude
```bash
./bl claude-setup
```

Asks for an API key from the [Claude Console](https://platform.claude.com/) and keeps it in the macOS keychain. **It costs money per page written**; the Explore page shows this month's total.

- **Sent to the API:** titles, authors, status, ratings, dates, comments, notes and your discussions. Never files, file paths or mail addresses.
- **When:** after your records changed and you have stopped editing, at most every 12 hours per category and every 3 days for Explore. Also when you press "Read again" or ask something. 40 calls a day at most.
- **Checked:** quotations against your records, and books against your shelf. The prose is not checked and can be wrong.
- `./bl claude explore --dry` prints what would be sent and sends nothing. `"claude": false` turns it off for a library.

![Explore](docs/images/explore.jpg)

## Commands
`./bl --help` lists them all.

| | |
|---|---|
| `./bl find QUERY`, `./bl set ID status=finished rating=8` | Look up and edit from the terminal |
| `./bl add TITLE`, `./bl merge KEEP DROP` | A book without a file; two entries for one book |
| `./bl todo` | Duplicates, broken files, missing data |
| `./bl review --since 2026-01 --until 2026-12` | Finished books of a period, as JSON |
| `./bl covers`, `./bl cover ID LINK`, `./bl cover-undo ID` | Weak covers; set one from an Amazon link, ISBN or picture; put the old one back |
| `./bl kindle-setup`, `./bl send QUERY` | Mail a book to your Kindle through Gmail |
| `./bl import-notion FILE` | Bring in reading records: [format](docs/import.md) |

## Development
Python standard library only, and plain HTML, CSS and JavaScript with no build step. `python3 tests/test_all.py` runs the tests on temporary data; it never opens your library or calls an API.
[docs/design.md](docs/design.md) describes the design system and [docs/companion.md](docs/companion.md) the optional close-reading companion.

`site/` is the showcase page: static files with relative links, so the folder can be copied to any path of a web server. Apart from two passages the author chose to publish, it shows only the demo library.

## License
[MIT](LICENSE). The demo contains no text from the books it names. `booklib/t2s.json` maps traditional to simplified characters and agrees with the `Hant-Hans` transform of [ICU](https://icu.unicode.org/).
