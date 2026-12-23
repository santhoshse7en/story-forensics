// Explore: the published films as a poster wall, filtered by language and decade, or found by title.

import { h, icon, clear } from "../dom.js";
import { C } from "../copy.js";
import { cards, titleSearch, langName, yearText, manifest } from "../data.js";
import { poster, errorState, stateBlock, note } from "../components.js";
import { CASEBOOK } from "../casebook.js";

const FEATURED = CASEBOOK.flatMap((c) => [c.a, c.b]);
const letterFirst = (t) => /^\p{L}/u.test(String(t).replace(/^[^\p{L}\p{N}]+/u, ""));

const PAGE = 48;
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

  const tile = (f) => h("li", {}, h("a", { class: "tile", href: `#/film/${f.id}` },
    poster(f, "md", "w185"),
    h("span", { class: "tile-t" }, f.t),
    f.ot && f.ot !== f.t ? h("span", { class: "tile-m small faint" }, f.ot) : null,
    // Title-index rows carry no language (f.l undefined): show the year only rather than "not recorded".
    h("span", { class: "tile-m small faint num" }, f.l === undefined ? yearText(f.y) : `${yearText(f.y)} · ${langName(f.l)}`)));

  function paint(reset) {
    if (reset) { clear(grid); shown = 0; }
    const next = list.slice(shown, shown + PAGE);
    next.forEach((f) => grid.append(tile(f)));
    shown += next.length;
    count.textContent = C.exploreCount(list.length, all.length);
    more.hidden = shown >= list.length;
    if (!list.length) grid.replaceChildren(h("li", { class: "wall-empty" }, stateBlock({ title: C.filteredEmpty })));
  }

  function apply() {
    hint.replaceChildren();
    const l = langSel.value, d = decSel.value, s = sortSel.value;
    list = all.filter((f) => (l === "all" || f.l === l) && (d === "all" || (f.y && Math.floor(f.y / 10) * 10 === Number(d))));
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
    if (v.length < 2) { apply(); return; }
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
  for (const s of [langSel, decSel, sortSel]) s.addEventListener("change", () => { q.value = ""; apply(); });
  more.addEventListener("click", () => paint(false));

  const load = () => Promise.all([cards(), manifest()]).then(([c, m]) => {
    all = c.id.map((id, i) => ({ id, t: c.t[i], y: c.y[i], l: c.l[i] }));
    const langs = new Map();
    const decs = new Set();
    for (const f of all) { langs.set(f.l, (langs.get(f.l) || 0) + 1); if (f.y) decs.add(Math.floor(f.y / 10) * 10); }
    [...langs.entries()].sort((a, b) => b[1] - a[1]).forEach(([l, n]) => langSel.append(h("option", { value: l }, `${langName(l)} (${n.toLocaleString("en")})`)));
    [...decs].sort((a, b) => b - a).forEach((d) => decSel.append(h("option", { value: d }, `${d}s`)));
    // Schema 2: the wall is the analysed pool (cards); title search covers every published film (title index).
    lede.textContent = m.schema_version >= 2 ? C.exploreLedePool(all.length, (m.counts && m.counts.published_films) || all.length) : C.exploreLede(all.length);
    body.replaceChildren(hint, grid, h("div", { class: "more-row" }, more));
    apply();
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
  return { el, title: C.exploreHead };
}
