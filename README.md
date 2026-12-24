# Open Bookshelf

A bookshelf for the ebooks you already have. Point it at a folder; it groups the files into books, keeps your reading records, and
serves a shelf on your own computer.

**It puts words to how you read.** Most trackers count your books. With optional LLM analysis, a model you choose reads what you wrote about them and looks for patterns and contradictions.

**[Try the read-only demo](https://wrayx.uk/open-bookshelf/demo/)** in the browser, with nothing to install.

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
- **Records that stay honest.** Status, rating, notes and finish date. A date can be a year or a month, and an unknown one stays empty.
- **Notes and quotes together.** Each book has a page with your notes and the passages you kept. Import them from the Kindle app, or type them in; mark one as Liked or Stuck and add a note to it.
- **Readings by a model of your choice** (optional). Each category opens with a pattern, the evidence and the book that breaks it. The shelf checks quotations against your records.
- **Send to Kindle** (optional). A copy is checked and repaired first; the original is not touched.

The shelf itself needs no account and has no telemetry. Hosted model readings, Kindle delivery and cover lookup are optional.

## Try it
Needs macOS (it uses the built-in `sips` and keychain) and Python 3.9 or later, which comes with Apple's command line tools.

```bash
./bl demo
```

This makes a small library of public-domain titles with an invented reader and opens the shelf at http://localhost:8793/. It needs no API key and calls nothing. It is the library of the online demo, but here you can change things.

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
  "llm": false
}
```

- `folders` are folder names. `skip` is never looked into; a book in `hidden` stays off the shelf but keeps its record; `fanfic` and `comics` have a place of their own, outside the counts.
- `categories` replaces the [built-in list](booklib/categories.json). `color` borrows the colour of a built-in category.

## Notes and quotes
![Notes and quotes of one book](docs/images/notes.jpg)

In the Kindle app, open a book, export its notebook and save the HTML file. Import it under "Notes and quotes", in the book's own window, or with `./bl highlights FILE`.

- Importing again adds only what is new. It never deletes, and a note you edited on the shelf stays as it is.
- The words of an imported quote cannot be changed, only its note and its mark. A removed quote does not come back.
- Blue highlights come in as Liked and pink ones as Stuck. A mark set on the shelf wins.
- When a title does not settle which book a file belongs to, the shelf asks.

## Model readings

Choose a hosted or local chat model. A larger, instruction-following model with a long context window is recommended, especially for Explore, which reads across the whole library. The model needs enough context for your notes and must be able to return JSON. Models served through an OpenAI-compatible Chat Completions API use the same setup. Native Claude is also supported.

Add an `llm` object to your library's `config.json`. Use a model ID from your provider or the exact name of a model installed locally.

| Service | `llm.base_url` |
|---|---|
| [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) | `https://api.openai.com/v1` |
| [Gemini](https://ai.google.dev/gemini-api/docs/openai) | `https://generativelanguage.googleapis.com/v1beta/openai` |
| [Local Ollama](https://docs.ollama.com/api/openai-chat-completions) | `http://localhost:11434/v1` |
| Other compatible server | Its API base URL, without `/chat/completions` |

For example, with an Ollama model installed and running locally:

```json
{
  "llm": {"model": "gpt-oss:20b", "base_url": "http://localhost:11434/v1", "api_key": false}
}
```

For servers that need authentication, omit `"api_key": false` and run:

```bash
./bl llm-setup
```

This stores the endpoint's API key in the macOS keychain. Restart `./bl serve` after changing `config.json`. For the native Claude API, use `"llm": {"api": "anthropic", "model": "YOUR_CLAUDE_MODEL_ID"}`. Existing Claude setups keep working with their saved key if you leave `llm` unset.

- **Sent to the configured endpoint:** titles, authors, status, ratings, dates, notes, quotes and your discussions. Never files, file paths or mail addresses.
- **When:** after your records changed and you have stopped editing, at most every 12 hours per category and every 3 days for Explore. Also when you press "Read again" or ask something. The shelf allows 40 generation requests per day, including discussions.
- **Cost:** hosted models may charge per request. Explore shows costs it can estimate. Check your provider for the full amount.
- **Checked:** quotations against your records, and books against your shelf. The prose is not checked and can be wrong.
- `./bl llm explore --dry` prints the prompt and output schema without contacting a model. Set `"llm": false` to turn readings off for a library.

![Explore](docs/images/explore.jpg)

## Commands
`./bl --help` lists them all.

| | |
|---|---|
| `./bl find QUERY`, `./bl set ID status=finished rating=8` | Look up and edit from the terminal |
| `./bl add TITLE`, `./bl merge KEEP DROP` | A book without a file; two entries for one book |
| `./bl highlights FILE…` | Import notebooks exported from the Kindle app; a folder works too. `--dry` only shows which book each goes to |
| `./bl highlights-clear ID` | Delete the imported quotes of one book; quotes typed on the shelf stay |
| `./bl todo` | Duplicates, broken files, missing data |
| `./bl review --since 2026-01 --until 2026-12` | Finished books of a period, as JSON |
| `./bl covers`, `./bl cover ID LINK`, `./bl cover-undo ID` | Weak covers; set one from an Amazon link, ISBN or picture; put the old one back |
| `./bl kindle-setup`, `./bl send QUERY` | Mail a book to your Kindle through Gmail |
| `./bl import-notion FILE` | Bring in reading records: [format](docs/import.md) |

## Development
Python standard library only, and plain HTML, CSS and JavaScript with no build step. `python3 tests/test_all.py` runs the tests on temporary data; it never opens your library or calls an API.
[docs/design.md](docs/design.md) describes the design system and [docs/companion.md](docs/companion.md) the optional close-reading companion.

`site/` is the showcase page: static files with relative links, so the folder can be copied to any path of a web server. Its frame and greys are shared with [wrayx.uk](https://wrayx.uk), and its fonts are in `site/fonts/` with their licences (SIL Open Font License). Apart from two passages the author chose to publish, it shows only the demo library.

`site/demo/` is the read-only demo, made by `python3 demo/site.py`: the real page, with the server's answers for the demo library saved as files. Run it again after a change to the page or to `demo/make.py`; a test fails while its script or styles are out of date.

## License
[MIT](LICENSE). The demo quotes a few short passages from books in the public domain, checked against the sources named in `demo/make.py`; its book files hold no text from the books they name. The Noto fonts in `booklib/web/fonts/` are under the SIL Open Font License, which is kept beside them. `booklib/t2s.json` maps traditional to simplified characters and agrees with the `Hant-Hans` transform of [ICU](https://icu.unicode.org/).
