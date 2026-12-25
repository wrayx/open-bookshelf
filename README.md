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
git clone https://github.com/wrayx/open-bookshelf.git
cd open-bookshelf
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

`./service.sh` keeps the shelf running from login on, until you run `./service.sh uninstall`. With `--lan`, phones on your home network can open it too. **There is no password**, so use that only on a network you trust, and do not put the shelf on the internet.

## Let your AI assistant set it up
Any LLM assistant will do. One that can run commands on your Mac does the steps itself; one in a chat window tells you what to type. Copy this to it:

```text
Help me set up Open Bookshelf on my Mac: https://github.com/wrayx/open-bookshelf
Read its README first. If you can't open links, ask me to paste it, and docs/import.md for step 5.

If you can run commands on my Mac, do the steps yourself and say what each one is for.
If you can't, give me one command at a time and wait until I tell you what it printed.

1. Check that I have git and Python 3.9 or later. Ask me where to keep the code, then clone it.
2. Ask me which folders my ebooks are in. Add each one with ./bl init, then run ./bl scan.
3. Check that nothing uses port 8792 yet. If something does, leave it running and set another
   "port" in ~/.booklib/config.json. Then run ./bl serve and have me open the page: it should
   show as many books as the scan found.
4. Run ./bl todo and tell me in plain words what needs attention. Change nothing yet.
5. Ask me if I have reading records somewhere else: Goodreads, Notion, a spreadsheet. If I do,
   write a small script that turns my export into the format in docs/import.md on my Mac. You
   only need the column names and a few rows. Leave a field empty when my export doesn't say;
   never guess a date or a rating. Show me some entries before I import them, because importing
   again won't correct them. Then run ./bl todo again: a record without a file may be a book I
   have under another title. Ask me before you merge two entries.
6. Ask me if I want model readings, and explain what they send and what they may cost.
   Leave them off unless I say yes.
7. Ask me if the shelf should start by itself when I log in.

Rules:
- My ebooks are only to be read. Don't move, rename, change or delete any of them, and don't
  use --manage or --lan unless I ask for it.
- Never ask me for a password or an API key, and don't let me paste one here. When one is
  needed, I run ./bl llm-setup or ./bl kindle-setup in a terminal of my own.
- Keep my books, records and exports out of the code folder.
- When something fails, show me the message and say what you think it means before you try
  something else.
```

What you show an assistant goes to the company that runs it, unless it runs on your own computer. For the setup it needs folder names and what the commands print, which includes titles. In step 5 it also sees a few of your reading records; the script handles the rest on your Mac.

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
