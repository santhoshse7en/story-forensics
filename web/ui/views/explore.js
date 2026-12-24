// Explore: the published films as a poster wall, filtered by language and decade, or found by title.

import { h, icon, clear } from "../dom.js";
import { C } from "../copy.js";
import { wallSource, titleSearch, warmWorker, langName, yearText, manifest } from "../data.js";
import { poster, errorState, stateBlock, note } from "../components.js";
import { CASEBOOK } from "../casebook.js";

const FEATURED = CASEBOOK.flatMap((c) => [c.a, c.b]);
const letterFirst = (t) => /^\p{L}/u.test(String(t).replace(/^[^\p{L}\p{N}]+/u, ""));

const PAGE = 48;
const NO_LANG = "none"; // option value for films whose record has no language
const collator = new Intl.Collator("en", { sensitivity: "base", ignorePunctuation: true, numeric: true });

export default function explore() {
  const grid = h("ul", { class: "wall", "aria-label": "Films" });
  const count = h("p", { class: "small faint num", role: "status" });
  const more = h("button", { class: "btn btn-ghost", type: "button" }, C.loadMore);
  const langSel = h("select", { class: "select", id: "x-lang" }, h("option", { value: "all" }, C.filters.all));
  const decSel = h("select", { class: "select", id: "x-dec" }, h("option", { value: "all" }, C.filters.all));
  const sortSel = h("select", { class: "select", id: "x-sort" },
    h("option", { value: "featured" }, "Casebook first, then newest"), h("option", { value: "title" }, "Title A–Z"), h("option", { value: "newest" }, C.filters.newest), h("option", { value: "oldest" }, C.filters.oldest));
  const q = h("input", { class: "input", type: "search", id: "x-q", placeholder: C.titlePlaceholder, autocomplete: "off", spellcheck: "false" });
  const body = h("div", { class: "wall-wrap" }, h("div", { class: "skeleton", style: { height: "20rem" } }));
  const hint = h("div", { class: "title-hint", "aria-live": "polite" });
  let all = [], list = [], shown = 0, t = 0;
  // Labels wall (schema 2, backend.md 2.9): pages are labels shards, loaded one at a time; src.pages total.
  let src = null, nextPage = 0, searching = false;
  const morePages = () => src && src.kind === "labels" && nextPage < src.pages;

  const tile = (f) => h("li", {}, h("a", { class: "tile", href: `#/film/${f.id}` },
    poster(f, "md", "w185"),
    h("span", { class: "tile-t" }, f.t),
    f.ot && f.ot !== f.t ? h("span", { class: "tile-m small faint" }, f.ot) : null,
    // Title-index rows carry no language (f.l undefined): show the year only rather than "not recorded".
    // Labels rows carry the poster path (p string or null), so the tile needs no further file for it.
    h("span", { class: "tile-m small faint num" }, f.l === undefined ? yearText(f.y) : `${yearText(f.y)} · ${langName(f.l)}`)));

  function paint(reset) {
    if (reset) { clear(grid); shown = 0; }
    const next = list.slice(shown, shown + PAGE);
    next.forEach((f) => grid.append(tile(f)));
    shown += next.length;
    count.textContent = src && src.kind === "labels"
      ? C.exploreCountLoaded(list.length, all.length, src.poolTotal || 0)
      : C.exploreCount(list.length, all.length);
    more.hidden = searching || (shown >= list.length && !morePages());
    if (!list.length && !morePages()) grid.replaceChildren(h("li", { class: "wall-empty" }, stateBlock({ title: C.filteredEmpty })));
  }

  // Labels wall: read the next labels shard(s) until there is at least one new page of films to show.
  async function loadPages() {
    let added = 0;
    while (morePages() && added < PAGE) {
      const rows = await src.page(nextPage);
      nextPage++;
      all.push(...rows);
      added += rows.length;
    }
    addOptions(all);
  }

  const seenFilms = new Map();
  function addOptions(films) {
    // Options list what is loaded; counts are of the loaded films (labels wall) or of all films (cards).
    for (const f of films) if (!seenFilms.has(f.id)) seenFilms.set(f.id, f);
    const langs = new Map(), decs = new Set();
    for (const f of seenFilms.values()) { langs.set(f.l, (langs.get(f.l) || 0) + 1); if (f.y) decs.add(Math.floor(f.y / 10) * 10); }
    const keepL = langSel.value, keepD = decSel.value;
    langSel.replaceChildren(h("option", { value: "all" }, C.filters.all),
      ...[...langs.entries()].sort((a, b) => b[1] - a[1]).map(([l, n]) => h("option", { value: l || NO_LANG }, `${langName(l)} (${n.toLocaleString("en")})`)));
    decSel.replaceChildren(h("option", { value: "all" }, C.filters.all), ...[...decs].sort((a, b) => b - a).map((d) => h("option", { value: d }, `${d}s`)));
    langSel.value = [...langSel.options].some((o) => o.value === keepL) ? keepL : "all";
    decSel.value = [...decSel.options].some((o) => o.value === keepD) ? keepD : "all";
  }

  function apply() {
    hint.replaceChildren();
    const l = langSel.value, d = decSel.value, s = sortSel.value;
    list = all.filter((f) => (l === "all" || (f.l || NO_LANG) === l) && (d === "all" || (f.y && Math.floor(f.y / 10) * 10 === Number(d))));
    if (s === "featured") {
      const rank = (f) => { const i = FEATURED.indexOf(f.id); return i < 0 ? 999 : i; };
      list.sort((a, b) => (rank(a) - rank(b)) || ((b.y || 0) - (a.y || 0)));
    }
    if (s === "title") list.sort((a, b) => (letterFirst(b.t) - letterFirst(a.t)) || collator.compare(a.t, b.t));
    if (s === "newest") list.sort((a, b) => (b.y || 0) - (a.y || 0));
    if (s === "oldest") list.sort((a, b) => (a.y || 9999) - (b.y || 9999));
    paint(true);
  }

  q.addEventListener("input", () => {
    const my = ++t;
    const v = q.value.trim();
    searching = v.length >= 2;
    if (!searching) { apply(); return; }
    more.hidden = true; // it belongs to the wall, not to title results
    titleSearch(v).then((res) => {
      if (my !== t) return;
      if (res.tooShort) {
        list = [];
        clear(grid);
        grid.append(h("li", { class: "wall-empty" }, stateBlock({ title: C.titleTooShort(res.minChars) })));
        count.textContent = "";
        more.hidden = true;
        hint.replaceChildren();
        return;
      }
      list = res.rows;
      paint(true);
      count.textContent = C.titleCount(res.rows.length, res.total, res.partial);
      hint.replaceChildren();
      if (res.partial && res.rows.length) hint.append(note(C.titlePartial));
      if (!res.rows.length) grid.replaceChildren(h("li", { class: "wall-empty" }, stateBlock({ title: res.partial ? C.titlePartial : C.titleNoMatch })));
    }).catch((e) => { if (my === t) grid.replaceChildren(h("li", { class: "wall-empty" }, errorState(e))); });
  });
  for (const s of [langSel, decSel, sortSel]) s.addEventListener("change", () => { t++; q.value = ""; searching = false; apply(); });
  more.addEventListener("click", () => {
    if (shown < list.length) { paint(false); return; }
    if (!morePages()) return;
    more.disabled = true;
    const keep = shown;
    // A title typed in the meantime owns the grid: the new page waits in `all` until the search is cleared.
    loadPages().then(() => { if (searching) return; apply(); while (shown < Math.min(keep + PAGE, list.length)) paint(false); })
      .catch((e) => { if (!searching) grid.append(h("li", { class: "wall-empty" }, errorState(e))); })
      .finally(() => { more.disabled = false; });
  });

  const load = () => Promise.all([wallSource(), manifest()]).then(async ([w, m]) => {
    src = w;
    const published = (m.counts && m.counts.published_films) || 0;
    if (w.kind === "labels") {
      all = []; nextPage = 0;
      await loadPages();
      // Schema 2 (2.9): the wall is the analysed pool, read page by page from the labels files; title search covers
      // every published film (title index).
      lede.textContent = C.exploreLedePages(w.poolTotal || 0, published || w.total || 0);
    } else {
      all = w.rows;
      addOptions(all);
      // Schema 2 (2.8): the wall is the analysed pool (cards); title search covers every published film (title index).
      lede.textContent = m.schema_version >= 2 ? C.exploreLedePool(all.length, published || all.length) : C.exploreLede(all.length);
    }
    body.replaceChildren(hint, grid, h("div", { class: "more-row" }, more));
    if (!searching) apply();
  }).catch((e) => body.replaceChildren(errorState(e, load)));

  const lede = h("p", { class: "lede" }, C.loading);
  const el = h("div", { class: "wrap explore" },
    h("header", { class: "ws-head" }, h("h1", { class: "h2" }, "Explore ", h("em", {}, "cinema")), lede),
    h("div", { class: "toolbar explore-tools" },
      h("label", { class: "field explore-q" }, h("span", { class: "field-label" }, C.titleSearch), h("span", { class: "search-box" }, icon("search"), q)),
      h("label", { class: "field" }, h("span", { class: "field-label" }, C.filters.language), langSel),
      h("label", { class: "field" }, h("span", { class: "field-label" }, C.filters.decade), decSel),
      h("label", { class: "field" }, h("span", { class: "field-label" }, C.filters.sort), sortSel)),
    count, body);
  load();
  warmWorker(); // title search runs in the worker
  return { el, title: C.exploreHead };
}
