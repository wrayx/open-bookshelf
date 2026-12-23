(function () {
"use strict";
// Plain DOM factories, no framework: the app runs on the Python standard library with script-src and style-src 'self'.
// Each function returns an element. Widths are set through CSSOM because the app's CSP blocks style attributes.
// Categories and genre names come from config.json through /settings.js. A genre recorded in another language is shown, counted and
// filtered under the name given there; the record keeps the word it was given.
const {categories: CATS, genreNames: GENRE_EN} = window.BooklibSettings;
const tint = id => "c-" + ((CATS.find(c => c.id === id) || {}).color || id);   // a category of your own can borrow the colour of a built-in one
const STATUS = {want: "Want to read", reading: "Reading", finished: "Finished", dropped: "Dropped"};
const UNMARKED = "No status";
const SECTION = {fanfic: "Fan fiction", comic: "Comics", removed: "Removed"};  // kept apart from the books: own entry in the side bar, never in the book counts
const sectionOf = b => SECTION[b.section] ? b.section : "book";
const LANG = {zh: "Chinese", ja: "Japanese", en: "English", ko: "Korean", other: "Other"};
const ICON = {search: "M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10M10.7 10.7 14 14", chevron: "m6 4 4 4-4 4", close: "m4 4 8 8M12 4l-8 8",
  gallery: "M2.5 2.5h4v11h-4zM9.5 2.5h4v11h-4z", list: "M2.5 4h11M2.5 8h11M2.5 12h11", board: "M2.5 2.5h3v11h-3zM6.5 2.5h3v7h-3zM10.5 2.5h3v9h-3z", shelves: "M3 2.5v11M6 2.5v11M9 4.5v9M11 4.8l2.2 8.6"};

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat(9).filter(x => x != null && x !== false && x !== ""));
  return e;
}
function icon(name) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("class", "i"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", ICON[name]); s.append(p); return s;
}
const plural = n => n + (n === 1 ? " book" : " books");
const genres = b => [...new Set((b.genre || "").split(/\s*,\s*/).filter(Boolean).map(g => GENRE_EN[g] || g))];
const OTHER = {id: "other", label: "Other", genres: []};  // genres missing from CATS, and books with none; shown only when it has books
const catOf = g => (CATS.find(c => c.genres.includes(g)) || OTHER).id;
const catsOf = b => genres(b).length ? [...new Set(genres(b).map(catOf))] : ["other"];
const langOf = b => LANG[b.lang] ? b.lang : "other";
const stateOf = b => b.status || "none";
const inCat = (b, v) => { const [c, g] = v.split("/"); return g ? genres(b).includes(g) : catsOf(b).includes(c); };
const spine = id => el("span", {class: "bl-spine " + tint(id), "aria-hidden": "true"});
const dot = s => el("span", {class: "bl-dot " + s, "aria-hidden": "true"});
const bar = pct => { const i = el("i"); i.style.width = Math.max(0, Math.min(100, pct)) + "%"; return el("span", {class: "bl-bar", "aria-hidden": "true"}, i); };
const num = n => el("span", {class: "bl-count"}, String(n));

const StatusLabel = ({status}) => STATUS[status] ? el("span", {class: "bl-status"}, dot(status), STATUS[status]) : null;
const GenreTag = ({genre}) => el("span", {class: "bl-tag " + tint(catOf(genre))}, genre);
const Tags = b => el("span", {class: "bl-tags"}, genres(b).map(g => GenreTag({genre: g})));
const Rating = ({value}) => value ? el("span", {class: "bl-rating"}, String(value), bar(value * 10)) : null;
const Progress = ({pct, text}) => el("span", {class: "bl-progress"}, bar(pct), text || pct + "%");

function BookCover(b) {
  if (b.cover) return el("span", {class: "bl-cover"}, el("img", {src: b.cover, alt: "", loading: "lazy"}));
  return el("span", {class: "bl-cover " + tint(catOf(genres(b)[0])), "aria-hidden": "true"}, el("span", {class: "bl-cloth", lang: b.lang}, el("b", null, b.title), el("span", null, b.author)));
}
const when = b => b.finished_on ? b.finished_on.slice(0, 7) : "";
function BookCard({book: b, onopen}) {
  const pct = b.progress && b.progress.pct;
  return el("button", {class: "bl-book", type: "button", "data-k": "book:" + b.id, onclick: () => onopen && onopen(b)}, BookCover(b), el("span", {class: "bl-t", lang: b.lang}, b.title), el("span", {class: "bl-a", lang: b.lang}, b.author || "Unknown author"),
    pct != null ? Progress({pct}) : el("span", {class: "bl-m"}, b.status ? el("span", {class: "bl-status"}, dot(b.status), b.status === "finished" && when(b) || STATUS[b.status]) : el("span"), b.rating && el("span", null, b.rating + "/10")));
}
function BookList({books, onopen}) {
  const H = [["Title", ""], ["Author", "w-a"], ["Rating", "w-r"], ["Status", "w-s"], ["Genre", "w-g"], ["Finished", "w-d"]];
  return el("table", {class: "bl-list"}, el("thead", null, el("tr", null, H.map(([t, c]) => el("th", {class: c, scope: "col"}, t)))),
    el("tbody", null, books.map(b => el("tr", null, el("td", null, el("button", {class: "bl-plain", type: "button", "data-k": "book:" + b.id, onclick: () => onopen && onopen(b)}, spine(catOf(genres(b)[0])), el("span", {class: "bl-t", lang: b.lang}, b.title))),
      el("td", {class: "w-a"}, el("span", {class: "bl-a", lang: b.lang}, b.author)), el("td", {class: "w-r"}, Rating({value: b.rating})), el("td", {class: "w-s"}, StatusLabel(b)), el("td", {class: "w-g"}, Tags(b)), el("td", {class: "w-d d"}, b.finished_on)))));
}
function Board({books, onopen, columns = ["want", "reading", "finished"]}) {
  return el("div", {class: "bl-board"}, columns.map(s => { const L = books.filter(b => stateOf(b) === s); return el("section", {class: "bl-col"}, el("h3", null, dot(s), STATUS[s] || UNMARKED, num(L.length)),
    L.map(b => el("button", {class: "bl-tick", type: "button", "data-k": "book:" + b.id, onclick: () => onopen && onopen(b)}, BookCover(b), el("span", null, el("span", {class: "bl-t", lang: b.lang}, b.title), el("span", {class: "bl-a", lang: b.lang}, b.author), b.progress && b.progress.pct != null ? Progress({pct: b.progress.pct}) : Tags(b))))); }));
}

/** groups: [{id, label, items: [{id, label, count, cat?, status?, children?}]}]; value: {[group]: id}; open: Set of expanded ids */
function SideNav({groups, value = {}, open = new Set(), onpick}) {
  const nav = el("nav", {class: "bl-nav", "aria-label": "Shelves"});
  const row = (g, it, kid) => {
    const on = (value[g.id] || "") === it.id, exp = open.has(it.id) || (value[g.id] || "").startsWith(it.id + "/");
    const kids = it.children && el("ul", {class: "bl-kids", hidden: !exp, "aria-label": it.label}, it.children.map(c => row(g, c, true)));
    const twist = it.children && el("button", {class: "bl-twist", type: "button", "aria-expanded": String(exp), "aria-label": "Genres in " + it.label, onclick: e => {
      const t = e.currentTarget, now = t.getAttribute("aria-expanded") !== "true"; t.setAttribute("aria-expanded", String(now)); kids.hidden = !now; now ? open.add(it.id) : open.delete(it.id); }}, icon("chevron"));
    return el("li", null, el("div", {class: "bl-row" + (on ? " on" : "") + (g.items.some(x => x.children) && !it.children ? " pad" : "")},
      el("button", {class: "bl-pick", type: "button", "data-k": g.id + ":" + it.id, "aria-current": on ? "true" : null, onclick: () => onpick && onpick(g.id, it.id)},
        !kid && (it.cat || it.status) && el("span", {class: "bl-slot"}, it.cat ? spine(it.cat) : dot(it.status)), el("span", {class: "n"}, it.label), it.count != null && num(it.count)), twist), kids);
  };
  nav.append(...groups.map(g => el("section", null, g.label && el("h2", null, g.label), el("ul", null, g.items.map(it => row(g, it))))));
  return nav;
}
function ShelfTile({cat, count, top = [], books = [], onopen}) {
  const c = CATS.find(x => x.id === cat) || OTHER;
  return el("button", {class: "bl-tile " + tint(cat), type: "button", onclick: () => onopen && onopen(cat)}, el("span", null, el("h3", null, c.label, num(count)), el("p", null, top.join(", "))),
    el("span", {class: "bl-fan"}, books.slice(0, 2).map(BookCover)));
}
const FilterToken = ({label, onremove}) => el("button", {class: "bl-token", type: "button", "aria-label": "Remove filter: " + label, onclick: onremove}, label, icon("close"));
const GenreChips = ({cat, items, value, onpick}) => el("div", {class: "bl-line " + tint(cat), role: "group", "aria-label": "Genres"}, items.map(([id, label, n]) => el("button", {class: "bl-chip", type: "button", "data-k": "chip:" + id, "aria-pressed": String(value === id), onclick: () => onpick && onpick(id)}, label, num(n))));
const VIEWS = {gallery: "Gallery", list: "List", board: "Board"};
const ViewTabs = ({value, onpick}) => el("div", {class: "bl-tabs", role: "group", "aria-label": "View"}, Object.entries(VIEWS).map(([v, n]) => el("button", {class: "bl-tab", type: "button", "data-k": "view:" + v, "aria-pressed": String(v === value), onclick: () => onpick && onpick(v)}, icon(v), n)));
const SearchField = ({value = "", placeholder = "Title, author or comment", oninput}) => { const i = el("input", {type: "search", placeholder, "aria-label": "Search", oninput: e => oninput && oninput(e.target.value)}); i.value = value; return el("label", {class: "bl-search"}, icon("search"), i); };
const Button = ({label, kind = "", type = "button", disabled, onclick}) => el("button", {class: "bl-btn " + kind, type, disabled, onclick: onclick || (() => {})}, label);
function Field({label, name, type = "text", value = "", options, rows, placeholder, wide}) {
  const n = options ? el("select", {name}, options.map(([v, t]) => el("option", {value: v, selected: v === value}, t))) : rows ? el("textarea", {name, rows, placeholder}) : el("input", Object.assign({name, type, placeholder}, type === "number" ? {min: 0, max: 10, step: 0.5} : {}));
  if (!options) n.value = value;
  return el("label", {class: "bl-field" + (wide ? " wide" : "")}, label, n);
}
function FileList({files, open}) {
  return el("details", {class: "bl-files", open}, el("summary", null, `Book files (${files.length})`), el("ul", null, files.map(f => el("li", null, el("small", null, [f.source, f.format, f.size].join(" · ")), el("span", null, f.name), f.issue && el("span", {class: f.bad ? "bl-bad" : "bl-hint"}, f.issue)))));
}
/** Paste a link, get a cover. onsubmit(text, button) */
function CoverForm({onsubmit}) {
  const f = Field({label: "Amazon link or ISBN", name: "source", placeholder: "https://www.amazon.co.uk/…/dp/…"}), go = Button({label: "Replace", type: "submit"});
  return el("details", {class: "bl-files"}, el("summary", null, "Change cover"), el("form", {class: "bl-cover-form", onsubmit: e => { e.preventDefault(); const v = f.lastChild.value.trim(); if (v) onsubmit(v, go); }}, f, go), el("p", {class: "bl-hint"}, "The shelf changes at once. The EPUB may wait for the next scan; the original file is kept."));
}
/** reader: {href, label, live, pages: [{title, href}]}, live = the place read is known, so it is not typed by hand; onplain: send the edition without annotations; hints: lines under the buttons; notes: reading notes as text; onsave gets the changed fields only and closes the dialog unless it returns false */
function BookDetail({book: b, files = [], hints = [], reader, sendLabel = "Send to Kindle", notes, canSend, onplain, filesOpen, onsave, onsend, oncover, onremove, onclose}) {
  const d = el("dialog", {class: "bl-detail", "aria-label": b.title});
  const status = Field({label: "Status", name: "status", value: b.status || "", options: [["", UNMARKED], ...Object.entries(STATUS)]}), done = Field({label: "Finished on", name: "finished_on", value: b.finished_on || "", placeholder: "2026 or 2026-12 is fine"});
  const comment = Field({label: "Comment", name: "comment", rows: 3, wide: true, value: b.comment || "", placeholder: "One line is enough. It helps most when you look back."});
  status.lastChild.addEventListener("change", e => { const f = done.lastChild; if (e.target.value === "finished" && !f.value) { const t = new Date(); f.value = [t.getFullYear(), t.getMonth() + 1, t.getDate()].map(x => String(x).padStart(2, "0")).join("-"); comment.lastChild.focus(); } });
  const save = Button({label: "Save", kind: "main", type: "submit"});
  const form = el("form", {onsubmit: async e => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(form)), ch = {};
    for (const k in v) if (v[k].trim() !== String(b[k] ?? "")) ch[k] = v[k].trim();
    save.disabled = true;
    if (Object.keys(ch).length && onsave && await onsave(ch) === false) { save.disabled = false; return; }
    d.close();
  }}, el("div", {class: "bl-form"}, status, done,
    Field({label: "Rating (0–10)", name: "rating", type: "number", value: b.rating ?? ""}), Field({label: "Genres, separated by commas", name: "genre", value: b.genre || ""}), !(reader && reader.live) && Field({label: "Read up to, such as 16% Chapter 3", name: "progress", wide: true, value: b.progress || ""}), comment,
    el("details", {class: "wide bl-more"}, el("summary", null, "Edit title and author"), el("div", {class: "bl-form"}, Field({label: "Title", name: "title", value: b.title}), Field({label: "Author", name: "author", value: b.author || ""})))),
    el("div", {class: "bl-acts"}, save, Button({label: sendLabel, disabled: !canSend, onclick: e => onsend && onsend(e.currentTarget)}), onplain && Button({label: "Send original", disabled: !canSend, onclick: e => onplain(e.currentTarget)}), reader && el("a", {class: "bl-link", href: reader.href}, reader.label), onremove && Button({label: b.removed ? "Put back" : "Remove", kind: "quiet end", onclick: onremove})), hints.map(h => el("p", {class: "bl-hint"}, h)));
  d.append(el("button", {class: "bl-x", type: "button", "aria-label": "Close", onclick: () => d.close()}, icon("close")), el("div", {class: "bl-dbody"}, BookCover(b), el("div", null, el("h2", {lang: b.lang}, b.title), el("p", {class: "bl-hint"}, [b.author, LANG[b.lang], b.read_on].filter(Boolean).join(" · ")), form,
    reader && el("details", {class: "bl-files"}, el("summary", null, `Close-reading chapters (${reader.pages.length})`), el("ul", null, reader.pages.map(x => el("li", null, el("a", {class: "bl-link", href: x.href, lang: b.lang}, x.title))))), oncover && CoverForm({onsubmit: oncover}), files.length > 0 && FileList({files, open: filesOpen}), notes && el("details", {class: "bl-files"}, el("summary", null, "Reading notes"), el("div", {class: "bl-notes"}, notes)))));
  let down; d.addEventListener("mousedown", e => { down = e.target; }); d.addEventListener("click", e => { if (e.target === d && down === d) d.close(); });
  d.addEventListener("close", () => onclose && onclose());
  return d;
}
const Toast = ({text, action, onaction}) => el("div", {class: "bl-toast", role: "status"}, text, action && el("button", {class: "bl-undo", type: "button", onclick: onaction}, action));
/** items: [{label, danger, onclick}]; at: {x, y} in the window. Closes on a choice, Esc, a click elsewhere, or scrolling. */
function ContextMenu({label, items, at, onclose}) {
  const back = document.activeElement, m = el("div", {class: "bl-ctx", role: "menu", "aria-label": label}, items.map(i => el("button", {type: "button", role: "menuitem", tabindex: -1, class: i.danger && "danger", onclick: () => { close(); i.onclick(); }}, i.label)));
  const B = [...m.children], out = e => { if (!m.contains(e.target)) close(); };
  function close(refocus) { if (!m.isConnected) return; m.remove(); removeEventListener("pointerdown", out, true); removeEventListener("scroll", close, true); removeEventListener("resize", close); if (refocus === true && back) back.focus({preventScroll: true}); onclose && onclose(); }
  m.addEventListener("keydown", e => {
    const d = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (d) { e.preventDefault(); B[(B.indexOf(document.activeElement) + d + B.length) % B.length].focus(); } else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); close(true); }
  });
  m.show = parent => { parent.append(m); m.style.left = Math.max(8, Math.min(at.x, innerWidth - m.offsetWidth - 8)) + "px"; m.style.top = Math.max(8, Math.min(at.y, innerHeight - m.offsetHeight - 8)) + "px"; B[0].focus({preventScroll: true});
    addEventListener("pointerdown", out, true); addEventListener("scroll", close, true); addEventListener("resize", close); };
  m.close = close; return m;
}
/** Resolves to true only on the action button. Cancel has the focus, so Enter alone removes nothing. */
function ConfirmDialog({title, lang, text = [], action}) {
  const d = el("dialog", {class: "bl-detail bl-confirm", "aria-label": action}); let yes = false;
  d.append(el("h2", {lang}, title), ...text.map(t => el("p", null, t)), el("div", {class: "bl-acts"}, el("button", {class: "bl-btn", type: "button", autofocus: true, onclick: () => d.close()}, "Cancel"), Button({label: action, kind: "danger", onclick: () => { yes = true; d.close(); }})));
  d.addEventListener("click", e => { if (e.target === d) d.close(); });
  d.ask = parent => new Promise(ok => { d.addEventListener("close", () => { d.remove(); ok(yes); }); parent.append(d); d.showModal(); });
  return d;
}
const EmptyState = ({title = "No books match", text = "Try another filter, or clear the search.", action, onaction}) => el("div", {class: "bl-empty"}, el("b", null, title), el("p", null, text), action && Button({label: action, onclick: onaction}));

/** A few covers that open their book. ids not on the shelf any more are left out. */
const BookRow = ({ids, find, onopen}) => { const B = ids.map(find).filter(Boolean); return B.length ? el("div", {class: "bl-refs"}, B.map(b => el("button", {class: "bl-ref", type: "button", "data-k": "ref:" + b.id, title: b.title, "aria-label": b.title, onclick: () => onopen(b)}, BookCover(b)))) : null; };
/** One pattern: a claim, the evidence in a paragraph, a line from the notes, the books. */
const Pattern = ({item, find, onopen}) => { const q = item.quote, b = q && find(q.book);
  return el("article", {class: "bl-pattern"}, item.title && el("h3", null, item.title), el("p", null, item.text), b && el("figure", {class: "bl-quote"}, el("blockquote", {lang: b.lang}, q.text), el("figcaption", null, q.whose === "you" ? "You, on " : "You copied this from ", el("span", {lang: b.lang}, b.title))), BookRow({ids: item.books || [], find, onopen})); };
const Question = ({text, onpick}) => el("button", {class: "bl-question", type: "button", onclick: () => onpick(text)}, el("span", null, text), el("b", null, "Discuss"));
const day = s => { const d = new Date(s); return d.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getMonth()] + (d.getFullYear() === new Date().getFullYear() ? "" : " " + d.getFullYear()); };
/** Under a model-written page: when, what changed, and a way to have it written again. */
const Freshness = ({at, changed, busy, error, onrefresh}) => el("p", {class: "bl-fresh"}, el("span", {role: "status"}, busy ? "The model is reading your records again." : [at && "Updated " + day(at) + ".", changed].filter(Boolean).join(" ")), error && !busy && el("span", {class: "bl-bad"}, "Not updated: " + error + "."), !busy && onrefresh && el("button", {class: "bl-textbtn", type: "button", "data-k": "refresh", onclick: onrefresh}, at ? "Read again" : "Read this shelf"));
/** The top of a category: the idea in a paragraph; the patterns behind it on request. */
function CategoryReading({reading: r, fallback, busy, error, open, ontoggle, find, onopen, onrefresh, ondiscuss}) {
  if (!r) return el("div", {class: "bl-reading"}, fallback && el("p", {class: "bl-summary"}, fallback), (busy || error || onrefresh) && Freshness({busy, error, onrefresh}));
  const d = el("details", {class: "bl-closer", open, ontoggle: e => ontoggle && ontoggle(e.target.open)}, el("summary", {"data-k": "closer"}, "Look closer"), el("div", {class: "bl-patterns"}, r.threads.map(item => Pattern({item, find, onopen})), el("div", {class: "bl-full"}, Pattern({item: Object.assign({title: "What does not fit"}, r.against), find, onopen}))),
    r.question && ondiscuss && Question({text: r.question, onpick: ondiscuss}),
    r.next.some(n => find(n.book)) && el("div", {class: "bl-next"}, el("h3", null, "Already on your shelf"), r.next.map(n => [find(n.book), n.why]).filter(x => x[0]).map(([b, why]) => el("button", {class: "bl-tick", type: "button", "data-k": "next:" + b.id, onclick: () => onopen(b)}, BookCover(b), el("span", null, el("span", {class: "bl-t", lang: b.lang}, b.title), el("span", {class: "bl-why"}, why))))));
  return el("div", {class: "bl-reading"}, el("p", {class: "bl-summary"}, r.summary), Freshness({at: r.at, changed: r.changed, busy, error, onrefresh}), d);
}
/** One discussion. onsay(text) with "" asks for the answer again. */
function Discussion({talk, busy, error, input, find, onopen, onsay, ondelete, open, ontoggle}) {
  const first = talk.turns.find(t => t.who === "you") || talk.turns[0], last = talk.turns[talk.turns.length - 1];
  return el("details", {class: "bl-talk", open, ontoggle: e => ontoggle(e.target.open)}, el("summary", {"data-k": "talk:" + talk.id}, el("span", {class: "n"}, (talk.turns[0].who !== "you" ? talk.turns[0] : first).text), el("span", {class: "bl-count"}, day(talk.updated))),
    el("div", {class: "bl-turns"}, talk.turns.map(t => el("div", {class: "bl-turn " + (t.who === "you" ? "you" : "assistant")}, el("b", null, t.who === "you" ? "You" : "Assistant"), t.text.split(/\n+/).map(p => el("p", null, p)), t.books && BookRow({ids: t.books, find, onopen})))),
    busy ? el("p", {class: "bl-hint", role: "status"}, "The model is going through your notes…") : last.who === "you" ? el("p", {class: "bl-hint"}, error ? "No answer: " + error + ". " : "Not answered yet. ", onsay && el("button", {class: "bl-textbtn", type: "button", onclick: () => onsay("")}, "Ask again")) : null,
    !busy && last.who !== "you" && input, !busy && el("button", {class: "bl-textbtn quiet", type: "button", onclick: ondelete}, "Delete discussion"));
}
/** Text box and button. The element is kept between redraws, so an update never takes away what is being typed. */
function Composer({label, placeholder, action = "Ask", onsend}) {
  const t = el("textarea", {rows: 3, "aria-label": label, placeholder, "data-k": "say:" + label}), b = Button({label: action, kind: "main", type: "submit"});
  const f = el("form", {class: "bl-composer", onsubmit: async e => { e.preventDefault(); const v = t.value.trim(); if (!v || b.disabled) return; b.disabled = true; if (await onsend(v) !== false) t.value = ""; b.disabled = false; }}, t, b);
  t.addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !e.isComposing) { e.preventDefault(); f.requestSubmit(); } }); f.box = t; return f;
}

/** The whole shelf. One choice per group; choices in different groups combine. `keepInUrl` puts them in the address, so Back works. The element has update(books). */
function LibraryPage({books: all, summaries = {}, analysis = null, value, view = "gallery", onopen, menu: itemsFor, keepInUrl, onrefresh, onsay, ondrop}) {
  let books = all, topic = null, closer = false;          // topic: the question being answered in Explore, {text, cat}
  const talking = new Set(), boxes = new Map(), find = id => all.find(b => b.id === id && sectionOf(b) !== "removed");
  const boxOf = (id, make) => { if (!boxes.has(id)) boxes.set(id, make()); return boxes.get(id); };
  const F = {home: "", status: "", cat: "", lang: "", q: "", sort: "finished", view}, open = new Set(), SORT = {finished: "Recently finished", title: "Title", author: "Author", rating: "Rating"};
  const side = el("div", {class: "bl-side"}), head = el("div"), body = el("div"), tabs = el("div"), dlg = el("div");
  const fold = s => (s || "").normalize("NFKC").toLowerCase(), cmp = new Intl.Collator("zh-CN", {numeric: true}).compare;
  const pass = (b, skip) => (skip === "status" || !F.status || stateOf(b) === F.status) && (skip === "cat" || !F.cat || inCat(b, F.cat)) && (skip === "lang" || !F.lang || langOf(b) === F.lang) && (!F.q.trim() || fold([b.title, b.author, b.also, b.comment].join(" ")).includes(fold(F.q.trim())));
  const count = (g, t) => books.filter(b => pass(b, g) && t(b)).length;
  const kidsOf = c => (c === OTHER ? [...new Set(books.flatMap(genres))].filter(g => catOf(g) === "other") : c.genres).map(g => [g, count("cat", b => genres(b).includes(g))]).filter(x => x[1]).sort((a, b) => b[1] - a[1]);
  const show = b => { if (onopen) return onopen(b); const d = BookDetail({book: b, hints: ["This is a sample. Nothing is saved or sent."]}); dlg.replaceChildren(d); d.showModal(); };
  const read = () => { const p = new URLSearchParams(keepInUrl ? location.hash.slice(1) : ""), g = k => p.get(k) || ""; Object.assign(F, {home: g("home"), status: g("status"), cat: g("cat").replace(/\/(.+)$/, (m, x) => "/" + (GENRE_EN[x] || x)), lang: g("lang"), q: g("q"), sort: SORT[g("sort")] ? g("sort") : "finished", view: VIEWS[g("view")] ? g("view") : view}); };
  const write = push => { if (!keepInUrl) return; const p = new URLSearchParams(Object.entries(F).filter(([k, v]) => v && !(k === "sort" && v === "finished") && !(k === "view" && v === view))), u = "#" + p; if (u !== (location.hash || "#")) history[push ? "pushState" : "replaceState"](null, "", u === "#" ? location.pathname : u); };
  const go = ch => { Object.assign(F, {home: SECTION[F.home] ? F.home : ""}, ch); side.classList.remove("open"); menu.setAttribute("aria-expanded", "false"); write(true); draw(); if (keepInUrl) scrollTo(0, 0); };
  const none = {status: "", cat: "", lang: "", q: ""};
  const pick = (g, id) => go(g === "home" ? Object.assign({}, none, {home: id === "all" ? "" : id}) : {[g]: F[g] === id ? "" : id});
  const search = SearchField({oninput: v => { F.q = v; if (F.home === "browse" || F.home === "explore") F.home = ""; write(false); draw(); }}), box = search.querySelector("input");
  const sorter = el("select", {class: "bl-sort", "aria-label": "Sort by", onchange: e => { F.sort = e.target.value; write(false); draw(); }}, Object.entries(SORT).map(([v, t]) => el("option", {value: v}, t)));
  const menu = Button({label: "Browse and filter", onclick: () => menu.setAttribute("aria-expanded", String(side.classList.toggle("open")))}); menu.classList.add("bl-menu"); menu.setAttribute("aria-expanded", "false");
  side.append(el("p", {class: "bl-brand"}, "Library"), menu, el("div"));
  const discuss = (text, cat) => { topic = {text, cat}; if (F.home !== "explore") go(Object.assign({}, none, {home: "explore"})); else draw(); const f = boxes.get("new"); f.scrollIntoView({block: "center"}); f.box.focus({preventScroll: true}); };
  function explorePage() {
    const C = analysis, r = C.readings.explore, is = k => C.busy.includes(k), item = i => Pattern({item: i, find, onopen: show});
    const ask = boxOf("new", () => Composer({label: "Ask about your reading", placeholder: "Why do I keep leaving biographies unfinished? Any language is fine.", onsend: async text => { const id = await onsay({text, about: topic && topic.text, cat: topic && topic.cat}); if (!id) return false; topic = null; talking.add(id); draw(); }}));
    return el("div", {class: "bl-explore"},
      r ? [el("div", {class: "bl-patterns"}, r.patterns.map(item)),
        r.pairs.length > 0 && el("section", null, el("h2", null, "Two books talking"), el("div", {class: "bl-pairs"}, r.pairs.map(p => el("article", {class: "bl-pair"}, BookRow({ids: [p.a, p.b], find, onopen: show}), el("div", null, el("h3", null, p.title), el("p", null, p.text)))))),
        el("section", null, el("h2", null, "Where you contradict yourself"), item(r.against))] : null,
      el("section", {class: "bl-discuss"}, el("h2", null, "Discuss"), C.ready && r && !topic && el("div", {class: "bl-questions"}, r.questions.map(q => Question({text: q, onpick: discuss}))),
        C.ready && topic && el("div", {class: "bl-topic"}, el("p", null, topic.text), el("button", {class: "bl-textbtn", type: "button", onclick: () => { topic = null; draw(); }}, "Ask something else")), C.ready && ask,
        C.talks.map(t => Discussion({talk: t, busy: is("talk:" + t.id), error: C.errors["talk:" + t.id], find, onopen: show, open: talking.has(t.id), ontoggle: o => o ? talking.add(t.id) : talking.delete(t.id), onsay: C.ready ? text => onsay({id: t.id, text}) : null, ondelete: () => ondrop(t.id),
          input: C.ready && boxOf(t.id, () => Composer({label: "Reply in discussion " + t.id, placeholder: "Reply", action: "Reply", onsend: async text => !!await onsay({id: t.id, text})}))}))),
      C.ready && el("p", {class: "bl-hint"}, "The model uses your ratings, comments and notes. Its readings can be wrong.",
        C.costIncomplete ? (C.spent ? ` Tracked costs this month: about $${C.spent.toFixed(2)}. See your provider for other charges.` : " Check your provider for any charges.") : C.spent > 0 && ` Estimated cost this month: $${C.spent.toFixed(2)}.`));
  }
  const root = el("div", {class: "bl bl-app"}, el("div", {class: "bl-shell"}, side, el("main", {class: "bl-main"}, head, el("div", {class: "bl-tools"}, tabs, search, sorter), body)), dlg);
  if (itemsFor) root.addEventListener("contextmenu", e => {      // right-click, or the menu key on a focused book
    const t = e.target.closest(".bl-list tbody tr, [data-k^='book:']"), k = t && (t.dataset.k || t.querySelector("[data-k]").dataset.k), b = all.find(x => "book:" + x.id === k); if (!b) return;
    e.preventDefault(); const r = t.getBoundingClientRect(), key = !e.clientX && !e.clientY;
    ContextMenu({label: b.title, items: itemsFor(b), at: key ? {x: r.left + 12, y: r.top + 12} : {x: e.clientX, y: e.clientY}}).show(root);
  });
  function draw() {
    const at = document.activeElement, had = at && root.contains(at) && at.dataset.k, top = side.lastChild.scrollTop;
    if (box.value !== F.q) box.value = F.q;
    sorter.value = F.sort;
    const sec = SECTION[F.home] ? F.home : "book"; books = all.filter(b => sectionOf(b) === sec);
    const explore = F.home === "explore" && !!analysis, browse = F.home === "browse" || F.home === "explore" && !analysis, any = F.status || F.cat || F.lang || F.q.trim(), cats = [...CATS.filter(c => c.id !== "comics" || books.some(b => catsOf(b).includes("comics"))), ...(books.some(b => catsOf(b).includes("other")) ? [OTHER] : [])];
    side.lastChild.replaceWith(SideNav({value: Object.assign({}, F, {home: explore || browse || sec !== "book" ? F.home : any ? "-" : "all"}), open, onpick: pick, groups: [
      {id: "home", items: [{id: "all", label: "All books", count: all.filter(b => sectionOf(b) === "book").length}, {id: "browse", label: "Browse categories"}, analysis && {id: "explore", label: "Explore"}].filter(Boolean)},
      {id: "home", label: "Set apart", items: Object.entries(SECTION).map(([id, label]) => ({id, label, count: all.filter(b => sectionOf(b) === id).length})).filter(x => x.count || F.home === x.id)},
      sec === "book" && {id: "cat", label: "Categories", items: cats.map(c => ({id: c.id, label: c.label, cat: c.id, count: count("cat", b => inCat(b, c.id)), children: kidsOf(c).map(([g, n]) => ({id: c.id + "/" + g, label: g, count: n}))}))},
      {id: "status", label: "Status", items: Object.entries(Object.assign({}, STATUS, {none: UNMARKED})).map(([id, label]) => ({id, label, status: id, count: count("status", b => stateOf(b) === id)}))},
      {id: "lang", label: "Language", items: Object.entries(LANG).map(([id, label]) => ({id, label, count: count("lang", b => langOf(b) === id)})).filter(x => x.count || F.lang === x.id)}].filter(g => g && g.items.length)}));
    side.lastChild.scrollTop = top;
    const cid = F.cat.split("/")[0], C = cats.find(c => c.id === cid), sname = STATUS[F.status] || F.status && UNMARKED;
    const L = books.filter(b => pass(b)).sort({title: (a, b) => cmp(a.title, b.title), author: (a, b) => cmp(a.author || "\uffff", b.author || "\uffff") || cmp(a.title, b.title), rating: (a, b) => (b.rating || 0) - (a.rating || 0) || cmp(a.title, b.title),
      finished: (a, b) => (b.finished_on || "").localeCompare(a.finished_on || "") || (b.status === "finished") - (a.status === "finished") || cmp(a.title, b.title)}[F.sort]);
    const cols = F.status ? [F.status] : ["want", "reading", "finished"], board = !browse && !explore && F.view === "board", on = board ? L.filter(b => cols.includes(stateOf(b))).length : L.length;
    const title = explore ? "Explore" : browse ? "Browse categories" : sec !== "book" ? SECTION[sec] : C ? C.label : F.status ? sname : F.lang ? LANG[F.lang] : F.q.trim() ? "Search results" : "All books";
    const tok = browse || explore ? [] : [(C || sec !== "book") && F.status && ["status", sname], (C || F.status || sec !== "book") && F.lang && ["lang", LANG[F.lang]]].filter(Boolean);
    head.replaceChildren(el("div", {class: "bl-head"}, el("h1", null, title), el("span", {class: "bl-count", role: "status"}, explore ? "" : browse ? `${cats.length} categories` : on < L.length ? `${on} of ${plural(L.length)} on the board` : plural(L.length)), tok.length > 0 && el("span", {class: "bl-line"}, tok.map(([g, t]) => FilterToken({label: t, onremove: () => pick(g, F[g])})))),
      ...(explore ? [el("div", {class: "bl-reading"}, el("p", {class: "bl-summary"}, analysis.readings.explore ? analysis.readings.explore.opening : analysis.ready ? "The model has yet to read the whole library." : analysis.setupError || "To turn on readings, choose a model in config.json. If your provider requires a key, run ./bl llm-setup."),
        (analysis.ready || analysis.readings.explore) && Freshness({at: (analysis.readings.explore || {}).at, changed: (analysis.readings.explore || {}).changed, busy: analysis.busy.includes("explore"), error: analysis.errors.explore, onrefresh: analysis.ready ? () => onrefresh("explore") : null}))] : []),
      ...(C && !browse && !explore && F.cat === cid && (summaries[cid] || analysis) ? [CategoryReading({reading: analysis && analysis.readings[cid], fallback: summaries[cid], busy: analysis && analysis.busy.includes(cid), error: analysis && analysis.errors[cid], open: closer, ontoggle: o => { closer = o; }, find, onopen: show, onrefresh: analysis && analysis.ready && C !== OTHER ? () => onrefresh(cid) : null, ondiscuss: analysis && analysis.ready ? q => discuss(q, cid) : null})] : []),
      ...(C && !browse && !explore ? [el("div", {class: "bl-sub"}, GenreChips({cat: cid, value: F.cat, items: [[cid, "All", count("cat", b => inCat(b, cid))], ...kidsOf(C).map(([g, n]) => [cid + "/" + g, g, n])], onpick: id => go({cat: id})}))] : []),
      ...(sec === "removed" ? [el("p", {class: "bl-hint"}, "At the next sync (./bl clear) their records are deleted, and files in managed folders move to the folder for removed books. Until then, open or right-click a book to put it back.")] : []));
    tabs.replaceChildren(ViewTabs({value: F.view, onpick: v => go({view: v})})); tabs.hidden = sorter.hidden = browse || explore; root.classList.toggle("exploring", explore);
    const covered = B => [...B].sort((a, b) => !!b.cover - !!a.cover);
    body.replaceChildren(explore ? explorePage() : browse ? el("div", {class: "bl-tiles"}, cats.map(c => ({c, B: books.filter(b => inCat(b, c.id))})).filter(x => x.B.length).map(({c, B}) => ShelfTile({cat: c.id, count: B.length, top: kidsOf(c).slice(0, 4).map(x => x[0]), books: covered(B), onopen: id => pick("cat", id)})))
      : !L.length ? EmptyState({action: "Clear filters", onaction: () => go(none)})
      : board && !on ? EmptyState({title: "None of these are on the board", text: "The board holds books you want to read, are reading or have finished.", action: "Open gallery", onaction: () => go({view: "gallery"})})
      : F.view === "list" ? BookList({books: L, onopen: show}) : board ? Board({books: L, onopen: show, columns: cols}) : el("div", {class: "bl-grid"}, L.map(b => BookCard({book: b, onopen: show}))));
    if (had) { const t = root.querySelector(`[data-k="${CSS.escape(had)}"]`); if (t) t.focus({preventScroll: true}); }
  }
  read(); Object.assign(F, value);
  if (keepInUrl) addEventListener("popstate", () => { read(); draw(); });
  root.update = (B, T, C) => { all = B; summaries = T || summaries; if (C !== undefined) analysis = C; draw(); };
  draw(); return root;
}
window.Booklib = {LibraryPage, SideNav, ShelfTile, GenreChips, FilterToken, ViewTabs, SearchField, BookCover, BookCard, BookList, Board, StatusLabel, GenreTag, Rating, Progress, Button, Field, CoverForm, FileList, BookDetail, Pattern, Question, CategoryReading, Discussion, Composer, ContextMenu, ConfirmDialog, Toast, EmptyState, CATS, STATUS, LANG};
})();

/* ---- The app: data, saving, sending. Everything above is the design system's bundle. ---- */
(function () {
"use strict";
const {LibraryPage, BookDetail, ConfirmDialog, Toast, EmptyState} = window.Booklib;
const ISSUE = {"no-language": "no language tag", "wrong-language": "wrong language tag", "missing-file": "lists a file that is not there", "bad-spine": "chapter order is broken", "no-chapters": "no text",
  "not-utf8": "not UTF-8", malformed: "broken chapter code", "dead-toc": "dead links in contents", "missing-image": "missing image", drm: "encrypted (DRM)"};
const COVER = [["paste an Amazon", "paste an Amazon link, an ISBN or an Amazon image address"], ["Amazon has no picture", "Amazon has no cover for this edition"], ["under 1000 high", "the picture is too small; try another edition"], ["shape of a book cover", "the picture is not shaped like a book cover"],
  ["encrypted", "this EPUB is encrypted and cannot be changed"], ["did not pass", "the new EPUB did not pass the check; the original is untouched"], ["HTTP Error", "the picture did not download"], ["urlopen", "the picture did not download"]];
const main = document.querySelector("#app"), STATUS = window.Booklib.STATUS;
let S = {books: []}, AI = null, page, dlg, tt, poll;

async function api(path, body) {
  const r = await fetch(path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  const j = await r.json().catch(() => ({error: "the server did not answer"}));
  if (!r.ok) throw new Error(j.error);
  return j;
}
function toast(text, action, onaction) {
  document.querySelectorAll(".bl-toast").forEach(x => x.remove()); clearTimeout(tt);
  const t = Toast({text, action, onaction: () => { t.remove(); onaction(); }}); (dlg && dlg.open ? dlg : main).append(t);  // an open dialog covers the page, toast included
  tt = setTimeout(() => t.remove(), action ? 8000 : 4500);
}
const marked = b => !!(b.status || b.rating || b.comment || b.notes || b.notes_md);
/** Off the shelf until the next sync, which may move the file away. Only a book with a reading record asks first. */
async function remove(b, back) {
  const sure = !back && marked(b);
  if (sure && !await ConfirmDialog({title: b.title, lang: b.lang, action: "Remove", text: ["This book has a reading record: " + [STATUS[b.status], b.finished_on, b.rating && b.rating + "/10", b.comment && "a comment", (b.notes || b.notes_md) && "notes"].filter(Boolean).join(", ") + ".",
    "At the next sync the record is deleted and it leaves your statistics. " + (b.moves ? "Its file moves to the folder for removed books." : "Its file stays where it is.") + " You can put it back until then."]}).ask(main)) return false;
  try { await api(`/api/book/${b.id}/remove`, back ? {back: true} : {sure}); } catch (e) { toast((back ? "Not put back: " : "Not removed: ") + e.message); return false; }
  await load(); back ? toast("Put back") : toast(`Removed “${b.title}”`, "Undo", () => remove(b, true)); return true;
}
const menuOf = b => [{label: "Open", onclick: () => show(b)}, b.section === "removed" ? {label: "Put back", onclick: () => remove(b, true)} : {label: marked(b) ? "Remove…" : "Remove", danger: true, onclick: () => remove(b)}];
/** YYYY, YYYY-MM or YYYY-MM-DD that exists on the calendar (no 2026-13, no 2026-02-30) */
function realDate(s) {
  const t = new Date((s + "-01-01").slice(0, 10) + "T00:00:00Z");
  return /^\d{4}(-\d{2}){0,2}$/.test(s) && !isNaN(t) && t.toISOString().startsWith(s);
}
function fileRow(f) {
  const n = {}; f.issues.forEach(i => { const k = (ISSUE[i[0]] || i[0]) + (i[2] ? "" : " (cannot be repaired automatically)"); n[k] = (n[k] || 0) + 1; });
  return {source: f.source + (f.annotated ? " · annotated" : ""), format: f.format.toUpperCase(), size: (f.size / 1e6).toFixed(1) + " MB", name: f.name, bad: !!f.error || f.issues.some(i => !i[2]),
    issue: f.error ? "Does not open; it may not be a real EPUB" : Object.entries(n).map(([k, c]) => c > 1 ? `${k} ×${c}` : k).join(", ")};
}
const DESK = `http://${location.hostname.includes(":") ? `[${location.hostname.replace(/[[\]]/g, "")}]` : location.hostname}:${window.BooklibSettings.companionPort}`;  // the optional companion, which holds the close-reading pages
async function show(s) {
  let b; try { b = await api("/api/book/" + s.id); } catch (e) { return toast(e.message); }
  const why = !b.files.length ? "Only a reading record, no book file." : !s.epub ? "No usable EPUB." : !S.mail ? "Mail is not set up. To send from this page, run ./bl kindle-setup once." : b.sends.length ? "Last sent: " + b.sends[0].at.replace("T", " ") : "";
  const p = s.progress, d = dlg = BookDetail({book: Object.assign({}, b, {cover: s.cover}), files: b.files.map(fileRow), notes: b.notes_md, canSend: !!(S.mail && s.epub),
    reader: b.reader && {label: b.reader.last ? `Continue reading: ${b.reader.last.title} ${b.reader.last.pct}%` : "Start close reading", href: DESK + (b.reader.last || b.reader.pages[0]).path, live: !!b.reader.last, pages: b.reader.pages.map(x => ({title: x.title, href: DESK + x.path}))},
    sendLabel: s.annotated ? "Send annotated to Kindle" : "Send to Kindle", onplain: s.annotated && b.plain ? btn => send(btn, b.plain, "original") : null,
    hints: [why, p && b.reader && b.reader.last && `Read up to: ${p.text}` + (p.pct != null ? ` (${p.pct}% of the book)` : ""),
      b.finished_src === "notion" && "The finish date is from Notion and may be the day it was ticked off.", b.finished_src === "post" && "The finish date is the month of a post, not an exact day."].filter(Boolean),
    onsave: async ch => {
      if (ch.title === "") { toast("Not saved: the title cannot be empty"); return false; }
      if (ch.finished_on && !realDate(ch.finished_on)) { toast("Not saved: use a real date, such as 2026, 2026-12 or 2026-12-22"); return false; }
      try { await api("/api/book/" + s.id, ch); } catch (e) { toast("Not saved: " + e.message); return false; }
      d.close(); await load(); toast("Saved");
    },
    onsend: btn => send(btn, null, s.annotated ? "annotated" : ""),
    oncover: async (source, btn) => {
      btn.disabled = true; btn.textContent = "Replacing…";
      const go = all => api(`/api/book/${s.id}/cover`, {source, all});
      try {
        let r;
        try { r = await go(false); } catch (e) {
          const n = (/this book has (\d+) EPUBs/.exec(e.message) || [])[1]; if (!n) throw e;
          if (!confirm(`This book has ${n} EPUBs. Put this cover in all of them?\nTo change only one, use ./bl cover ID LINK --file FILE.`)) { btn.disabled = false; btn.textContent = "Replace"; return; }
          r = await go(true);
        }
        d.close(); await load(); toast(`Cover replaced (${r.size})` + (r.epubs.length ? `, also in ${r.epubs.length} EPUB${r.epubs.length > 1 ? "s" : ""}` : r.waiting.length ? ". Run ./bl scan, and it goes into the EPUB too" : ""));
      } catch (e) { toast("Not replaced: " + (COVER.find(([k]) => e.message.includes(k)) || [0, e.message])[1]); btn.disabled = false; btn.textContent = "Replace"; }
    },
    onremove: async () => { d.close(); await remove(Object.assign({}, b, {cover: s.cover, moves: s.moves}), !!b.removed); },
    onclose: () => d.remove()});
  main.append(d); d.showModal();
  async function send(btn, file, edition) {
    if (!confirm(`Send ${edition && `the ${edition} edition of `}“${b.title}” to ${S.kindle}?`)) return;
    const was = btn.textContent; btn.disabled = true; btn.textContent = "Sending…";
    try { const r = await api(`/api/book/${s.id}/send`, file ? {file} : {}); d.close(); toast(r.fixes.length ? `Sent, with ${r.fixes.length} repair${r.fixes.length > 1 ? "s" : ""}` : "Sent"); load(); }
    catch (e) { toast("Not sent: " + e.message); btn.disabled = false; btn.textContent = was; }
  }
}
/** Poll more often while the model is working. */
async function readings() {
  let j; try { j = await api("/api/llm"); } catch (e) { j = AI; }
  const changed = JSON.stringify(j) !== JSON.stringify(AI); AI = j; clearTimeout(poll);
  if (j) poll = setTimeout(() => document.hidden ? readings.later = true : readings(), j.busy.length ? 4000 : 120000);
  if (changed && page) page.update(S.books, S.summaries, AI);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && readings.later) { readings.later = false; readings(); } });
const readingActions = {
  onrefresh: async key => { try { await api("/api/llm/refresh", {key}); } catch (e) { toast("Not started: " + e.message); } await readings(); },
  onsay: async msg => { try { const r = await api("/api/llm/say", msg); await readings(); return r.id; } catch (e) { toast("Not sent: " + e.message); return null; } },
  ondrop: async id => { if (!await ConfirmDialog({title: "Delete this discussion?", action: "Delete", text: ["What you wrote in it is deleted too. This cannot be undone."]}).ask(main)) return; try { await api("/api/llm/drop", {id}); } catch (e) { toast("Not deleted: " + e.message); } await readings(); }};
async function load() {
  try { S = await api("/api/shelf"); }
  catch (e) { if (page) toast("Cannot read the library: " + e.message); else main.replaceChildren(EmptyState({title: "Cannot read the library", text: e.message, action: "Try again", onaction: load})); return; }
  S.books.forEach(b => { b.cover = b.cover && "/cover/" + b.cover; });
  if (page) page.update(S.books, S.summaries); else main.replaceChildren(page = LibraryPage(Object.assign({books: S.books, summaries: S.summaries, analysis: AI, onopen: show, menu: menuOf, keepInUrl: true}, readingActions)));
}
readings().then(load);
})();
