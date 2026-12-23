# Open Bookshelf
Read `README.md` first. Docs and code comments in English, in plain words.
- This repository is public. Nothing from anyone's library goes into it: no records, book files, covers, names, addresses, keys or home-folder paths. The library is in `BOOKLIB_HOME`. For examples and screenshots use `./bl demo`. The one exception is the two passages in `README.md` and `site/index.html`, which their reader chose to publish; do not add to them.
- Source books are only read, except in folders with `"manage": true`. Never move or change one without the user's explicit OK.
- Never handle the Gmail app password or the Claude API key; the user runs `./bl kindle-setup` and `./bl claude-setup`. A real `./bl claude PAGE` costs money and `./bl send` sends mail, so ask first.
- Standard library only, Python 3.9. No build step for the page.
- Run `python3 tests/test_all.py` after a change. For a change to the page, look at it with `./bl demo`.
