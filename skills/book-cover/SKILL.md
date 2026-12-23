---
name: book-cover
description: Find and set clear, matching book covers in an Open Bookshelf library, on the shelf page and inside the EPUBs. Use when the user gives an Amazon link or ISBN for a cover, says a cover is blurry, wrong or missing, or asks to tidy covers in bulk.
---
# Book covers

| Command | Does |
|---|---|
| `./bl covers [--all]` | Read or wanted books whose cover is missing or under 1000 px high (`--all`: unmarked and dropped ones too), with the ISBN found in the file |
| `./bl cover ID LINK` | Set the cover: Amazon product link, ISBN / ASIN, image address or local file |
| `./bl cover ID LINK --file FILE_ID` | One EPUB only, when a book has several (`--all`: every one) |
| `./bl cover-undo ID` | Put the original EPUB and the old cover back |
| `./bl scan` | Also finishes covers picked on the shelf page that macOS kept out of a protected folder |

## Which edition
1. A link from the user is the choice. Use it as it is.
2. Otherwise the edition the user read (translator, publisher, language), then the cleanest picture. Never trust an ISBN from memory, and one found inside a file can belong to another edition: look at every picture before setting it.
3. No stickers, 3D mock-ups, photos of the object or white margins. A series uses one design throughout.
4. Upright and at least 1000 px high. Do not enlarge a small picture, and do not use `--small` without asking.

## In bulk
Collect candidates, show them next to the current covers, and set only what the user approved.

## What it changes
Only EPUBs in folders with `"manage": true`; for the others the cover changes on the shelf alone. The first original of each file is kept in `data/originals`.
A book already on the Kindle keeps its old cover until it is sent again; sending needs the user's request.
