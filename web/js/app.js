// Main thread: routing, input and rendering only. All data work is in worker.js (frontend.md 2.2).
// DOM is built with textContent only; no data string is ever parsed as HTML.

import { S } from "./strings.js";
import { compact, posterUrl, posterSrcset, foundByLabels } from "./util.js";

// ---------- timings for 09 (performance marks, readable as window.__sfTimings) ----------
const timings = [];
window.__sfTimings = timings;
// With ?timings in the URL the list is also shown as text at the foot of the page.
const showTimings = /[?&]timings\b/.test(location.search);
function publishTimings() {
  if (!showTimings) return;
  let el = document.getElementById("sf-timings");
  if (!el) {
    el = document.createElement("pre");
    el.id = "sf-timings";
    document.querySelector("footer").append(el);
  }
  el.textContent = JSON.stringify(timings, null, 1);
}
function mark(name, detail) {
  performance.mark(name);
  timings.push({ name, t: Math.round(performance.now() * 10) / 10, ...(detail || {}) });
  publishTimings();
}
function measure(name, start, end) {
  try {
    const m = performance.measure(name, start, end);
    timings.push({ name, ms: Math.round(m.duration * 10) / 10 });
    publishTimings();
  } catch { /* a mark is missing */ }
}

// ---------- tiny DOM helper ----------
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const $ = (id) => document.getElementById(id);

// ---------- worker RPC ----------
let worker;
let seq = 0;
const pending = new Map();
// onProgress receives interim {progress} messages the worker sends before the final result (bm25 does).
function call(type, payload = {}, onProgress = null) {
  const qid = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(qid, { resolve, reject, onProgress });
    worker.postMessage({ qid, type, ...payload });
  });
}
function onWorkerMessage(ev) {
  const { qid, ok, result, error, progress } = ev.data;
  const p = pending.get(qid);
  if (!p) return;
  if (progress !== undefined) {
    if (p.onProgress) p.onProgress(progress);
    return;
  }
  pending.delete(qid);
  if (ok) p.resolve(result);
  else p.reject(Object.assign(new Error(error.message), error));
}

// ---------- state ----------
let manifest = null;
let cardsReady = null;
let filmSeq = 0, titleSeq = 0, searchSeq = 0;
let firstNeighboursRendered = false;

const LANG = (() => {
  try { return new Intl.DisplayNames(["en"], { type: "language" }); } catch { return null; }
})();
// TMDB uses a few codes that are not ISO 639-1 (Sourced: TMDB language list; "cn" is Cantonese).
const TMDB_LANG = { cn: "Cantonese", xx: "No language" };
function langName(code) {
  if (!code) return "language unknown";
  if (TMDB_LANG[code]) return TMDB_LANG[code];
  try { return (LANG && LANG.of(code)) || code; } catch { return code; }
}
function yearText(y) { return y ? String(y) : "year unknown"; }

// ---------- status line ----------
function status(msg, kind = "info") {
  const el = $("status");
  el.className = `status status-${kind}`;
  el.textContent = msg || "";
  el.hidden = !msg;
}
function errorText(e) {
  if (e.code === "unsupported_schema" || e.code === "unsupported_format") return S.unsupportedSchema;
  if (e.code === "format") return S.formatError(e.message);
  if (e.status === 404) return S.dataChanged; // still 404 after the manifest was refetched once
  return S.fetchError(e.status ? `HTTP ${e.status}` : e.message);
}

// ---------- header / footer ----------
function renderChrome(m) {
  $("footer-attribution").textContent = m.attribution || S.footerAttribution;
  $("footer-posters").textContent = S.posterNotice;
  $("footer-snapshot").textContent = S.footerSnapshot(m.snapshot_date || "unknown", m.build_id || "unknown");
  const n = m.counts && m.counts.published_films;
  const isSample = /-s\d+/.test(m.build_id || "") || (n != null && n < 100000);
  const banner = $("sample-banner");
  if (isSample) {
    banner.textContent = S.sample(n || 0, m.build_id || "unknown");
    banner.hidden = false;
  }
}

// ---------- routing ----------
function route() {
  const hash = location.hash || "#/";
  const film = hash.match(/^#\/film\/(\d+)/);
  const search = hash.match(/^#\/search(?:\?q=(.*))?$/);
  if (film) {
    showTab("film");
    showFilm(Number(film[1]));
  } else if (search) {
    showTab("search");
    const q = search[1] ? decodeURIComponent(search[1]) : "";
    if ($("search-q").value !== q) $("search-q").value = q;
    if (q) runSearch(q);
  } else {
    showTab("film");
    $("film-detail").replaceChildren();
  }
}
// The two modes are links (each changes the URL), not ARIA tabs (finding A-1): the current one has aria-current.
function showTab(name) {
  for (const t of ["film", "search"]) {
    $(`view-${t}`).hidden = t !== name;
    if (t === name) $(`tab-${t}`).setAttribute("aria-current", "page");
    else $(`tab-${t}`).removeAttribute("aria-current");
  }
}

// ---------- Mode A: title lookup ----------
function ensureCards() {
  if (!cardsReady) {
    status(S.loadingTitles);
    cardsReady = call("loadCards").then((r) => {
      mark("sf:cards-loaded", { films: r.n });
      measure("sf:cards", "sf:cards-start", "sf:cards-loaded");
      status("");
      return r;
    }, (e) => { cardsReady = null; status(errorText(e), "error"); throw e; });
    mark("sf:cards-start");
  }
  return cardsReady;
}

async function onTitleInput() {
  const q = $("title-q").value;
  const my = ++titleSeq;
  const list = $("title-results");
  if (!q.trim()) { list.replaceChildren(); return; }
  try {
    await ensureCards();
    const rows = await call("titleSearch", { q });
    if (my !== titleSeq) return;
    if (!rows.length) { list.replaceChildren(h("li", { class: "muted" }, S.titleNoMatch)); return; }
    list.replaceChildren(...rows.map((r) =>
      h("li", {}, h("a", { href: `#/film/${r.id}` }, r.t || S.unknownTitle(r.id)),
        h("span", { class: "meta" }, ` ${yearText(r.y)} · ${langName(r.l)}`))));
  } catch { /* status already shows the error */ }
}

// ---------- Mode A: film page ----------
async function showFilm(id) {
  const my = ++filmSeq;
  if (!firstNeighboursRendered) mark("sf:film-start-first", { film: id });
  const box = $("film-detail");
  box.replaceChildren(h("p", { class: "muted" }, S.loadingFilm));
  $("title-results").replaceChildren();
  try {
    await ensureCards();
    const r = await call("film", { id });
    if (my !== filmSeq) return;
    box.replaceChildren(...compact(renderFilm(r)));
    if (!firstNeighboursRendered && r.neighbours) {
      firstNeighboursRendered = true;
      mark("sf:first-neighbours-rendered", { film: id });
      measure("sf:first-neighbours", "sf:film-start-first", "sf:first-neighbours-rendered");
    }
    box.querySelector("h2")?.focus();
  } catch (e) {
    if (my !== filmSeq) return;
    box.replaceChildren(h("p", { class: "status status-error" }, errorText(e)));
  }
}

// ---------- posters (hot-linked from the TMDB image CDN; util.js builds and validates every URL) ----------
// Film page poster: 2:3 box with explicit size, lazy, no referrer. Missing path or a failed load shows a
// typographic placeholder in the same box, so the layout does not move.
function posterPlaceholder(title, year, cls) {
  return h("div", { class: `${cls} poster-none`, role: "img", "aria-label": S.posterNoneLabel(title, year) },
    h("span", { class: "poster-none-title", "aria-hidden": "true" }, title),
    h("span", { class: "poster-none-note", "aria-hidden": "true" }, `${year} · ${S.posterNone}`));
}
function filmPoster(p, title, year) {
  const src = posterUrl(p, "w342");
  if (!src) return posterPlaceholder(title, year, "poster");
  const img = h("img", {
    class: "poster", width: 342, height: 513, loading: "lazy", decoding: "async", referrerpolicy: "no-referrer",
    alt: S.posterAlt(title, year), sizes: "(max-width: 30rem) 120px, 185px", srcset: posterSrcset(p), src,
  });
  img.addEventListener("error", () => img.replaceWith(posterPlaceholder(title, year, "poster")), { once: true });
  return img;
}
// Thumbnail (w92) for list rows. Decorative: the title link next to it names the film, so alt is empty.
function thumb(p) {
  const src = posterUrl(p, "w92");
  if (!src) return h("span", { class: "thumb thumb-none", "aria-hidden": "true" });
  const img = h("img", { class: "thumb", width: 92, height: 138, loading: "lazy", decoding: "async",
    referrerpolicy: "no-referrer", alt: "", src });
  img.addEventListener("error", () => img.replaceWith(h("span", { class: "thumb thumb-none", "aria-hidden": "true" })), { once: true });
  return img;
}

function renderFilm({ id, film, card, genres, neighbours }) {
  if (!film && !card) return [h("p", { class: "status status-info" }, S.filmNotFound(id))];
  const f = film || { id, t: card.t, y: card.y, l: card.l };
  const facts = [
    yearText(f.y),
    langName(f.l),
    genres && genres.length ? genres.join(", ") : "genres not listed",
    f.rt ? `${f.rt} min` : "runtime unknown",
  ];
  const title = f.t || S.unknownTitle(id);
  const out = [
    h("div", { class: "film-head" },
      filmPoster(f.p, title, yearText(f.y)),
      h("div", { class: "film-facts" },
        h("h2", { tabindex: "-1" }, title),
        f.ot ? h("p", { class: "meta" }, `Original title: ${f.ot}`) : null,
        h("p", { class: "meta" }, facts.join(" · ")),
        f.d && f.d.length ? h("p", { class: "meta" }, `Directed by ${f.d.join(", ")}`) : null)),
    h("h3", {}, S.overviewHeading),
  ];
  if (f.x) {
    out.push(h("blockquote", { class: "overview" }, f.x));
    out.push(h("p", { class: "source" }, S.overviewSource(manifest.snapshot_date || "unknown"), " ",
      h("a", { href: `https://www.themoviedb.org/movie/${id}`, rel: "noopener noreferrer", target: "_blank" }, S.tmdbLink)));
  } else {
    out.push(h("p", { class: "muted" }, S.noOverview));
  }
  out.push(h("h3", {}, S.neighboursHeading));
  if (!neighbours) {
    out.push(h("p", { class: "muted" }, S.noNeighbours));
    return out;
  }
  out.push(h("p", { class: "explain" }, S.neighboursExplain));
  out.push(h("p", { class: "muted" }, S.noReports));
  // "Found by" column only when the build records src for some row; its legend sits under the table.
  const showHow = neighbours.some((n) => n.how);
  const rows = neighbours.map((n) => {
    const how = foundByLabels(n.how);
    return h("tr", {},
      h("td", { class: "num" }, String(n.rank)),
      h("td", {}, h("a", { href: `#/film/${n.id}` }, n.t || S.unknownTitle(n.id))),
      h("td", {}, yearText(n.y)),
      h("td", {}, langName(n.l)),
      showHow ? h("td", { class: "how" }, how ? how.join(", ") : "") : null);
  });
  out.push(h("table", { class: "neighbours", "aria-describedby": showHow ? "found-by-legend" : null },
    h("thead", {}, h("tr", {}, h("th", { scope: "col" }, S.rank), h("th", { scope: "col" }, "Title"),
      h("th", { scope: "col" }, "Year"), h("th", { scope: "col" }, "Language"),
      showHow ? h("th", { scope: "col" }, S.howHeading) : null)),
    h("tbody", {}, rows)));
  if (showHow) {
    out.push(h("div", { class: "legend", id: "found-by-legend" },
      h("p", { class: "legend-head" }, S.howLegendHeading),
      h("dl", {}, S.howLegend.flatMap(([term, def]) => [h("dt", {}, term), h("dd", {}, def)]))));
  }
  return out;
}

// ---------- Mode B: BM25 ----------
// Progressive (F-1): the ranked titles render as soon as the worker has scored and attached the cards
// (mark sf:bm25-titles; sf:bm25-end is kept as an alias for 09's harness). Overview snippets and thumbnails then
// fill in, row by row, as their films shards arrive (mark sf:bm25-snippets when every row is filled).
async function runSearch(q) {
  const my = ++searchSeq;
  const box = $("search-results");
  box.setAttribute("aria-busy", "true");
  box.replaceChildren(h("p", { class: "muted" }, S.searching));
  $("tab-search").setAttribute("href", `#/search?q=${encodeURIComponent(q)}`);
  mark("sf:bm25-start", { q_len: q.length });
  let slots = null; // per row: {thumbSlot, textBox, matched, filled}
  const fill = (i, v) => {
    const sl = slots && slots[i];
    if (!sl || sl.filled) return;
    sl.filled = true;
    sl.thumbSlot.replaceWith(thumb(v.p));
    if (v.x) sl.textBox.insertBefore(h("p", { class: "snippet" }, snippet(v.x)), sl.matched);
  };
  const onProgress = (pr) => {
    if (my !== searchSeq) return;
    if (pr.stage === "titles") {
      const r = renderSearch(pr);
      slots = r.slots;
      box.replaceChildren(...compact(r.nodes));
      mark("sf:bm25-titles", { rows: pr.rows.length, scored: pr.scored, worker_score_ms: Math.round(pr.scoreMs * 10) / 10 });
      mark("sf:bm25-end", { scored: pr.scored, worker_score_ms: Math.round(pr.scoreMs * 10) / 10 });
      measure("sf:bm25", "sf:bm25-start", "sf:bm25-end");
    } else if (pr.stage === "film") {
      fill(pr.i, pr);
    }
  };
  try {
    const r = await call("bm25", { q }, onProgress);
    if (my !== searchSeq) return;
    r.rows.forEach((v, i) => fill(i, v)); // in case an interim message was missed; a no-op otherwise
    if (slots && slots.loading) slots.loading.remove();
    box.setAttribute("aria-busy", "false");
    mark("sf:bm25-snippets", { rows: r.rows.length, with_text: r.rows.filter((v) => v.x).length });
    measure("sf:bm25-full", "sf:bm25-start", "sf:bm25-snippets");
  } catch (e) {
    if (my !== searchSeq) return;
    box.setAttribute("aria-busy", "false");
    box.replaceChildren(h("p", { class: "status status-error" }, errorText(e)));
  }
}

function snippet(x, n = 280) {
  if (!x) return null;
  if (x.length <= n) return x;
  const cut = x.lastIndexOf(" ", n);
  return x.slice(0, cut > 0 ? cut : n) + " …";
}

// Returns {nodes, slots}. Rows start with a same-size thumbnail placeholder and no snippet; fill() completes them.
function renderSearch(r) {
  const out = [h("h3", { id: "results-heading" }, S.resultsHeading)];
  if (r.rows.length === 0) {
    if (r.asciiShare < 0.5) out.push(h("p", { class: "status status-info" }, S.nonEnglish));
    else if (r.queryTerms.length === 0) out.push(h("p", { class: "status status-info" }, S.searchEmptyQuery));
    // "Nothing shares these words" is only true when every word was searched.
    else if (!r.failed.length) out.push(h("p", { class: "status status-info" }, S.searchNoResults));
    if (r.failed.length) out.push(h("p", { class: "status status-error" }, S.failedTerms(r.failed.length, r.queryTerms.length)));
    return { nodes: out, slots: [] };
  }
  if (r.asciiShare < 0.5) out.push(h("p", { class: "status status-info" }, S.nonEnglish));
  out.push(h("p", { class: "meta" }, S.resultCount(r.rows.length, r.scored)));
  if (r.failed.length) out.push(h("p", { class: "status status-error" }, S.failedTerms(r.failed.length, r.queryTerms.length)));
  const slots = [];
  out.push(h("ol", { class: "results", "aria-labelledby": "results-heading" }, r.rows.map((row) => {
    const thumbSlot = h("span", { class: "thumb thumb-pending", "aria-hidden": "true" });
    const matched = h("p", { class: "matched" }, `${S.matchedWords}: ${row.matched.join(", ")}`);
    const textBox = h("div", {},
      h("a", { href: `#/film/${row.id}` }, row.t || S.unknownTitle(row.id)),
      h("span", { class: "meta" }, ` ${yearText(row.y)} · ${langName(row.l)}`),
      matched);
    slots.push({ thumbSlot, textBox, matched, filled: false });
    return h("li", {}, h("div", { class: "with-thumb" }, thumbSlot, textBox));
  })));
  slots.loading = h("p", { class: "muted loading-snippets" }, S.loadingSnippets);
  out.push(slots.loading);
  out.push(h("p", { class: "source" }, S.overviewSource(manifest.snapshot_date || "unknown")));
  return { nodes: out, slots };
}

// ---------- boot ----------
async function boot() {
  $("title-q").addEventListener("input", onTitleInput);
  $("title-q").addEventListener("focus", () => { if (manifest) ensureCards().catch(() => {}); }, { once: true });
  $("search-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const q = $("search-q").value.trim();
    if (!q) return;
    const target = `#/search?q=${encodeURIComponent(q)}`;
    if (location.hash === target) runSearch(q); else location.hash = target;
  });

  if (typeof Worker === "undefined") { status(S.noWorker, "error"); return; }
  try {
    worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  } catch {
    status(S.noWorker, "error");
    return;
  }
  worker.onmessage = onWorkerMessage;
  worker.onerror = () => status(S.noWorker, "error");

  status(S.loadingManifest);
  mark("sf:manifest-start");
  try {
    manifest = await call("init", { base: new URL("data/", document.baseURI).href });
  } catch (e) {
    if ((e.code === "unsupported_schema" || e.code === "unsupported_format") && !sessionStorage.getItem("sf-reloaded")) {
      sessionStorage.setItem("sf-reloaded", "1"); // backend.md 2.6: reload once to get the new shell
      location.reload();
      return;
    }
    status(errorText(e), "error");
    document.body.classList.add("no-data");
    return;
  }
  sessionStorage.removeItem("sf-reloaded");
  mark("sf:manifest-loaded", { build_id: manifest.build_id });
  measure("sf:manifest", "sf:manifest-start", "sf:manifest-loaded");
  status("");
  renderChrome(manifest);
  $("title-q").disabled = false;
  $("search-q").disabled = false;
  $("search-go").disabled = false;
  window.addEventListener("hashchange", route);
  route();
}

boot();
