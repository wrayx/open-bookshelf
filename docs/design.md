# Design system

The shelf should feel like a quiet room with good light: the covers carry the colour, everything else steps back. Tokens and components live in
[`style.css`](../booklib/web/style.css), the component functions in the first half of [`app.js`](../booklib/web/app.js). Change this page together with them.

## Principles
1. **Covers first.** The interface is neutral; one accent (`--accent`) marks what is selected or can be done.
2. **Colour means category.** Eight hues, used only for categories: spine mark, genre tag, tile and cloth cover. Status has its own dots, so colour is never the only sign.
3. **Serif for what is read, sans for what is used.** Page titles, dialog titles and model readings use serif. Labels, lists and buttons use sans serif.
4. **Say what is known.** Unknown dates stay empty, sources of a date are named, errors say what did not happen.
5. **Nothing irreversible in one click** when a reading record is involved. Otherwise act at once and offer Undo.

## Tokens
| Group | Names | Note |
|---|---|---|
| Surfaces | `--page` `--side` `--card` `--hover` | Each has a dark value |
| Text and lines | `--ink` `--muted` `--line` `--control-line` | |
| Action | `--accent` `--on-accent` `--accent-tint` `--warn` | |
| Status | `--status-want` `--status-reading` `--status-finished` `--status-dropped` | Want is dashed, dropped is a ring |
| Category | `--cat-<id>-mark` `-tint` `-ink` `-cover` | mark: spine; tint and ink: tag, tile; cover: cloth |
| Space | `--space-1` … `--space-12` | 4 px steps |
| Radius | `--radius-spine` 2, `-cover` 4, `-control` 7, `-dialog` 12, `-pill` | Grows with the size of the thing |
| Type | `--font-serif` `--font-sans`, and `-ja` for Japanese | Noto Serif and Noto Sans, served by the shelf; CJK faces follow the `lang` of the element |

## Components
| Component | Use |
|---|---|
| `SideNav` | One choice per group; choices in different groups combine |
| `BookCover` | The picture, or a cloth cover in the category's colour with title and author |
| `BookCard` `BookList` `Board` | The three views of the same books |
| `ShelfTile` `GenreChips` `FilterToken` | Category tile, genres inside it, a filter that can be taken off |
| `StatusLabel` `GenreTag` `Rating` `Progress` | Small facts about a book |
| `BookDetail` `ConfirmDialog` `ContextMenu` `Toast` | Edit; ask; right-click; say what happened, with Undo |
| `BookNotes` `NoteList` `HighlightList` `Highlight` | The page of one book: its notes, then its quotes by chapter. A thin bar beside a quote is its mark: green Liked, red Stuck |
| `Writer` `ImportHighlights` | Write in place, with Save and Cancel; choose exported files and say what became of each |
| `CategoryReading` `Pattern` `Question` `Discussion` `Composer` | Model readings with claims, evidence, excerpts and books |

Each is a function that returns an element: `Booklib.BookCard({book, onopen})`. There is no framework, and the content security policy allows no inline style or script; widths are set through `element.style`.

## Layout and access
- The page adapts to its container, not the window: under 760 px the side bar becomes a menu.
- Controls are at least 28 px high, focus is always visible, menus and dialogs work from the keyboard.
- Motion is limited to a small lift on covers and goes away with `prefers-reduced-motion`.
- Titles, authors, notes and quotes carry the language of the book, so that Chinese and Japanese get their own letterforms.
- In a read-only copy (`readOnly` in `settings.js`) every control stays in its place. What would change or send something is grey and disabled; what is written stays as easy to read as before. Pass a new control of that kind through `lock`.
