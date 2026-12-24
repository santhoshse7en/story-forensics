// Data layer for the views: worker RPC to the engine, plus main-thread reads with the engine's Store for light
// lookups the views make on their own (film records, labels rows for posters, Explore wall pages), and the dev-only
// UI preview sidecar (pilot Story DNA).

import { Store, SUPPORTED_SCHEMA } from "../js/engine/store.js";
import { filmPage, titleNeighbourRows } from "../js/engine/pages.js";
import { posterPath } from "../js/util.js";

let worker = null;
let workerInitP = null;
let seq = 0;
const pending = new Map();
let manifestP = null;
let sidecarP = null;
const filmCache = new Map();

const dataBase = () => new URL("data/", document.baseURI).href;

function startWorker() {
  if (worker) return;
  worker = new Worker(new URL("../js/worker.js", import.meta.url), { type: "module" });
  worker.onmessage = (ev) => {
    const data = ev.data || {};
    const { qid, ok, result, error } = data;
    const p = pending.get(qid);
    if (!p) return;
    // Interim {qid, progress} messages come before the final one; the final result repeats everything they carry.
    if ("progress" in data) { if (p.onProgress) p.onProgress(data.progress); return; }
    if (!("ok" in data)) return;
    pending.delete(qid);
    if (ok) p.resolve(result);
    else p.reject(Object.assign(new Error(error ? error.message : "worker error"), error || {}));
  };
  // The script did not load, or it stopped on an uncaught error. A worker in that state may never answer again, so it is
  // dropped: the next call starts a new one (otherwise "Try again" would wait for ever).
  worker.onerror = (e) => {
    worker.terminate();
    worker = null;
    workerInitP = null;
    for (const p of pending.values()) p.reject(Object.assign(new Error(e.message || "worker failed"), { code: "worker" }));
    pending.clear();
  };
}

function call(type, payload = {}, onProgress) {
  startWorker();
  const qid = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(qid, { resolve, reject, onProgress });
    worker.postMessage({ qid, type, ...payload });
  });
}

// The search worker (BM25 scoring, title lookups) starts on the first search, or when a search view warms it. Pages
// that only read records (home, film, compare, about) never start it: on a slow phone its module graph and its own
// manifest read cost several round trips (P2B-08 phone measurements).
function workerReady() {
  if (!workerInitP) {
    const p = call("init", { base: dataBase() });
    workerInitP = p;
    p.catch(() => { if (workerInitP === p) workerInitP = null; });
  }
  return workerInitP;
}
// kinds: kind indexes the worker should read now (e.g. ["bm25", "labels"] on the search page), so the first query
// does not wait a round trip for them.
export function warmWorker(kinds) {
  const p = workerReady();
  if (kinds && kinds.length) p.then(() => call("warm", { kinds })).catch(() => {});
  else p.catch(() => {});
}

// Start a route's data reads before its view module has loaded (app.js render). Same cache as the views' calls.
export function prefetchRoute(path) {
  const m = path.match(/^\/film\/(\d+)$/) || path.match(/^\/compare\/(\d+)(?:\/(\d+))?$/);
  if (!m) return;
  for (const id of m.slice(1)) if (id) film(Number(id)).catch(() => {});
}

// Manifest summary (same fields as the worker's init answer), read by the main-thread Store.
export function manifest() {
  if (!manifestP) {
    manifestP = mainStore().then((s) => manifestSummary(s.manifest));
    manifestP.catch(() => { manifestP = null; });
  }
  return manifestP;
}

function manifestSummary(m) {
  return {
    build_id: m.build_id, schema_version: m.schema_version, snapshot_date: m.snapshot_date, attribution: m.attribution,
    counts: m.counts || {}, public: m.public, fusion: m.pipelines && m.pipelines.fusion, scope: m.scope || null,
    supported_schema: SUPPORTED_SCHEMA,
  };
}

// Film page data (engine/pages.js filmPage) on the main thread: record, genres, pool flag, neighbour list. Only the
// first NB_TITLED neighbour rows are titled (the rows the page shows first); titleNeighbours titles more on request.
export const NB_TITLED = 10;
function filmEntry(id) {
  if (!filmCache.has(id)) {
    let onRecord;
    const record = new Promise((r) => { onRecord = r; });
    const full = mainStore().then((s) => filmPage(s, id, { titleLimit: NB_TITLED, onRecord }));
    // The first of the two: the record alone, or the full answer when there is no record (or nothing loaded).
    const head = Promise.race([record, full]);
    head.catch(() => {});
    const entry = { head, full };
    filmCache.set(id, entry);
    full.catch(() => { if (filmCache.get(id) === entry) filmCache.delete(id); });
  }
  return filmCache.get(id);
}
export function film(id) { return filmEntry(id).full; }
// The film without its neighbour list: {id, film, card, genres, pool}, as soon as its record is read.
export function filmHead(id) { return filmEntry(id).head; }

// Titles for neighbour rows without one (rows after NB_TITLED). Returns new rows in the same order.
export async function titleNeighbours(rows) {
  return titleNeighbourRows(await mainStore(), rows);
}

// Main-thread Store (the engine's reader, same retry rules as the worker). Unlike the worker's "film" message its
// reads load no neighbour lists, so lists and the home page stay light. One manifest load, shared.
let mainStoreP = null;
function mainStore() {
  if (!mainStoreP) {
    const base = dataBase();
    const s = new Store(async (rel, { noCache, onHeaders, signal } = {}) => {
      const res = await fetch(new URL(rel, base), { cache: noCache ? "no-cache" : "default", credentials: "same-origin", signal });
      if (res.ok && onHeaders) onHeaders();
      return { status: res.status, bytes: res.ok ? new Uint8Array(await res.arrayBuffer()) : null };
    });
    mainStoreP = s.loadManifest().then(() => s);
    mainStoreP.catch(() => { mainStoreP = null; });
  }
  return mainStoreP;
}

// Film record (identity, excerpt `x`, director `d`, poster path `p`): one films shard.
const recordCache = new Map();
export function filmRecord(id) {
  if (!recordCache.has(id)) {
    const p = mainStore().then((s) => s.film(id));
    recordCache.set(id, p);
    p.catch(() => recordCache.delete(id));
  }
  return recordCache.get(id);
}

// Film record plus its pool flag (schema 2: films index pool_tiers; schema 1: always in the pool). Used for search
// result rows that are filled in lazily. Shard fetches are shared: one request per films shard, however many rows.
export function filmRow(id) {
  return filmRecord(id).then(async (rec) => ({ rec, pool: rec ? await (await mainStore()).inPool(rec) : null }));
}

// Labels row {id, t, y, l, p, tr, pool} (schema 2 with labels, backend.md 2.9): one labels shard (~23 KB at full
// scale) instead of a films shard (~100 KB). Builds without labels fall back to the films record (same t, y, l, p).
const labelCache = new Map();
export function labelRecord(id) {
  if (!labelCache.has(id)) {
    const p = mainStore().then((s) => (s.hasLabels() ? s.labelOf("labels", id) : s.film(id)));
    labelCache.set(id, p);
    p.catch(() => labelCache.delete(id));
  }
  return labelCache.get(id);
}

// Explore wall source. Schema 2 with labels: labels shard k is wall page k (its pool films), next page = next shard;
// no file lists the whole pool, so filters and sorting apply to the pages loaded so far. Otherwise: the cards file
// (schema 1: every published film; P2A schema 2: the pool), all at once.
// Returns {kind: "labels", pages, poolTotal, total, page(k) -> rows} or {kind: "cards", rows, total}.
export async function wallSource() {
  const s = await mainStore();
  if (s.hasLabels()) {
    const ix = await s.kindIndex("labels");
    return { kind: "labels", pages: ix.shards, poolTotal: ix.pool_records, total: ix.records,
      page: async (k) => (await s.labelsPage(k)).filter((r) => r.pool) };
  }
  const c = await s.cards();
  return { kind: "cards", rows: c.id.map((id, i) => ({ id, t: c.t[i], y: c.y[i], l: c.l[i] })), total: c.n };
}

// Title search: {rows: [{id, t, y, ot?, l?}], total, tooShort, minChars, partial, source} (engine/pages.js).
// Schema 2 reads the title index (at most 2 leaves per lookup); schema 1 the cards list.
export async function titleSearch(q) {
  await workerReady();
  return call("titleSearch", { q });
}

// ---------- timings for 09 (performance marks, readable as window.__sfTimings) ----------
// Same names as the proof-slice page: sf:bm25-start, sf:bm25-titles (sf:bm25-end is kept as an alias for 09's
// harness), sf:bm25-snippets, and the measures sf:bm25 and sf:bm25-full.
const timings = [];
if (typeof window !== "undefined") window.__sfTimings = timings;
function mark(name, detail) {
  try { performance.mark(name); } catch { /* no performance API */ }
  timings.push({ name, t: Math.round(performance.now() * 10) / 10, ...(detail || {}) });
}
function measure(name, start, end) {
  try {
    const m = performance.measure(name, start, end);
    timings.push({ name, ms: Math.round(m.duration * 10) / 10 });
  } catch { /* a mark is missing */ }
}

// Keyword search. The worker sends the ranked titles first ({stage: "titles", ...head}), then one films record per row,
// and finishes with the complete result: the head fields again and rows with x / p (engine/search.js bm25Progressive).
// onHead gets the titles early so the list can render before snippets arrive. A final result without queryTerms (an
// engine before the complete final result) is merged with the head.
// Schema 2 with labels: onLabels(items) gets [[row index, {t, y, l, p, tr, pool}], ...] as each labels shard arrives;
// "sf:bm25-labelled" marks the first rows with titles.
export async function keywordSearch(q, onHead, onLabels) {
  await workerReady();
  let head = null;
  let labelled = false;
  mark("sf:bm25-start", { q_len: q.length });
  const res = await call("bm25", { q }, (pg) => {
    if (pg && pg.stage === "labels") {
      if (!labelled) { labelled = true; mark("sf:bm25-labelled", { rows: pg.items.length }); }
      if (onLabels) onLabels(pg.items);
      return;
    }
    if (pg && pg.stage === "titles") {
      const { stage, ...rest } = pg;
      head = rest;
      const ms = Math.round(rest.scoreMs * 10) / 10;
      mark("sf:bm25-titles", { rows: rest.rows.length, scored: rest.scored, worker_score_ms: ms });
      mark("sf:bm25-end", { scored: rest.scored, worker_score_ms: ms });
      measure("sf:bm25", "sf:bm25-start", "sf:bm25-end");
      if (onHead) onHead(head);
    }
  });
  let out;
  if (res && Array.isArray(res.queryTerms)) out = res;
  else {
    if (!head) throw Object.assign(new Error("search returned no titles"), { code: "format" });
    const byPos = (res && res.rows) || [];
    out = { ...head, rows: head.rows.map((r, i) => ({ ...r, ...(byPos[i] && byPos[i].id === r.id ? byPos[i] : {}) })) };
  }
  mark("sf:bm25-snippets", { rows: out.rows.length, with_text: out.rows.filter((v) => v.x).length });
  measure("sf:bm25-full", "sf:bm25-start", "sf:bm25-snippets");
  return out;
}

// Preview sidecar: posters + pilot Story DNA. Optional: the site works without it. It is dev-only and never deployed
// (ADR 0004), so it is fetched only when the page URL asks for it (?preview, before the #); otherwise every film page
// of a deployed site would log a 404 for it in the console.
const EMPTY_SIDECAR = { posters: {}, dna: {}, review_meta: null };
const wantSidecar = () => typeof location !== "undefined" && /[?&]preview\b/.test(location.search);
export function sidecar() {
  if (!sidecarP && !wantSidecar()) sidecarP = Promise.resolve(EMPTY_SIDECAR);
  if (!sidecarP) {
    sidecarP = fetch(new URL("ui-preview/sidecar.json", document.baseURI))
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((s) => s || EMPTY_SIDECAR);
  }
  return sidecarP;
}

// Posters are hot-linked from TMDB, never rehosted (ADR 0004); TMDB is the only poster source. The path
// is the export's optional films key `p` (backend.md, films format 2). Path validation and URL building are the
// engine's (web/js/util.js posterPath / posterSource). Returns the validated path or null.
// Without a known path it reads the film's labels row (schema 2 with labels), else its films record.
export async function posterPathFor(id, known) {
  let p = known;
  if (p === undefined) {
    try { const r = await labelRecord(id); p = r ? r.p : undefined; } catch { p = undefined; }
  }
  return posterPath(p);
}

export async function storyDna(id) {
  const s = await sidecar();
  const d = s.dna[String(id)];
  return d ? { ...d, review_meta: s.review_meta } : null;
}

// ---------- formatting ----------
const LANG_EXTRA = { cn: "Cantonese", xx: "No language", sh: "Serbo-Croatian" };
let langNames = null;
try { langNames = new Intl.DisplayNames(["en"], { type: "language" }); } catch { langNames = null; }
export function langName(code) {
  if (!code) return "Language not recorded";
  if (LANG_EXTRA[code]) return LANG_EXTRA[code];
  try { return (langNames && langNames.of(code)) || code; } catch { return code; }
}

// Industry is inferred from the original language only, so it is named as a language family, never a country.
export function yearText(y) { return y ? String(y) : "Year not recorded"; }
export function runtimeText(m) { return m ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min` : null; }

export function tmdbUrl(id) { return `https://www.themoviedb.org/movie/${id}`; }

// ---------- local history (this browser only, saved on request) ----------
const HKEY = "sf.history.v1";
export function readHistory() {
  try { return JSON.parse(localStorage.getItem(HKEY) || "[]"); } catch { return []; }
}
export function saveHistory(entry) {
  try {
    const list = readHistory().filter((e) => !(e.q === entry.q && e.mode === entry.mode));
    list.unshift({ ...entry, at: new Date().toISOString() });
    localStorage.setItem(HKEY, JSON.stringify(list.slice(0, 12)));
    return true;
  } catch { return false; }
}
export function clearHistory() { try { localStorage.removeItem(HKEY); } catch { /* storage blocked */ } }
