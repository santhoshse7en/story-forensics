// Data layer for the views: worker RPC to the proof-slice engine (unchanged), plus two read-only extras the
// engine does not expose: the title cards list (for Explore) and the UI preview sidecar (posters, pilot Story DNA).

import { Store } from "../js/engine/store.js";

let worker = null;
let seq = 0;
const pending = new Map();
let manifestP = null;
let cardsP = null;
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
  worker.onerror = (e) => {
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

export function manifest() {
  if (!manifestP) {
    manifestP = call("init", { base: dataBase() });
    manifestP.catch(() => { manifestP = null; });
  }
  return manifestP;
}

export async function film(id) {
  if (filmCache.has(id)) return filmCache.get(id);
  await manifest();
  const p = call("film", { id });
  filmCache.set(id, p);
  p.catch(() => filmCache.delete(id));
  return p;
}

// Film record only (identity, excerpt, poster path), read with the engine's Store on the main thread. Unlike the
// worker's "film" message it does not load neighbour lists or the title cards, so lists and the home page stay light.
let recordStore = null;
const recordCache = new Map();
export function filmRecord(id) {
  if (!recordCache.has(id)) {
    if (!recordStore) {
      const base = dataBase();
      recordStore = new Store(async (rel, { noCache } = {}) => {
        const res = await fetch(new URL(rel, base), { cache: noCache ? "no-cache" : "default", credentials: "same-origin" });
        return { status: res.status, bytes: res.ok ? new Uint8Array(await res.arrayBuffer()) : null };
      });
      recordStore.ready = recordStore.loadManifest();
    }
    const p = recordStore.ready.then(() => recordStore.film(id));
    recordCache.set(id, p);
    p.catch(() => { recordCache.delete(id); recordStore = recordStore && recordStore.ready ? recordStore : null; });
  }
  return recordCache.get(id);
}

export async function titleSearch(q) {
  await manifest();
  return call("titleSearch", { q });
}

// Keyword search. The worker sends the ranked titles first ({stage: "titles", ...head}), then one films record per row,
// and finishes with {rows: [{id, x, p}]} only (engine/search.js bm25Progressive). onHead gets the titles early so the
// list can render before snippets arrive; the returned value merges head and rows. Older engines return everything at
// once; that shape is passed through.
export async function keywordSearch(q, onHead) {
  await manifest();
  let head = null;
  const res = await call("bm25", { q }, (pg) => {
    if (pg && pg.stage === "titles") {
      const { stage, ...rest } = pg;
      head = rest;
      if (onHead) onHead(head);
    }
  });
  if (res && Array.isArray(res.queryTerms)) return res;
  if (!head) throw Object.assign(new Error("search returned no titles"), { code: "format" });
  const byPos = (res && res.rows) || [];
  return { ...head, rows: head.rows.map((r, i) => ({ ...r, ...(byPos[i] && byPos[i].id === r.id ? byPos[i] : {}) })) };
}

async function gunzipJson(res) {
  if ("DecompressionStream" in self) {
    const stream = res.body.pipeThrough(new DecompressionStream("gzip"));
    return JSON.parse(await new Response(stream).text());
  }
  throw Object.assign(new Error("This browser cannot unpack the title list."), { code: "unsupported" });
}

// Raw manifest (the worker returns a summary without file paths).
let rawManifestP = null;
function rawManifest() {
  if (!rawManifestP) {
    rawManifestP = fetch(new URL("manifest.json", dataBase()), { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw Object.assign(new Error(`manifest HTTP ${r.status}`), { code: "fetch" });
      return r.json();
    });
    rawManifestP.catch(() => { rawManifestP = null; });
  }
  return rawManifestP;
}

// All published films as parallel arrays {id, t, y, l}. One gzip file (~0.1 MB for the 5,000-film build).
export function cards() {
  if (!cardsP) {
    cardsP = (async () => {
      const m = await rawManifest();
      const res = await fetch(new URL(m.kinds.cards.file, dataBase()));
      if (!res.ok) throw Object.assign(new Error(`cards HTTP ${res.status}`), { code: "fetch" });
      const c = await gunzipJson(res);
      const pos = new Map();
      c.id.forEach((id, i) => pos.set(id, i));
      return { ...c, pos, n: c.id.length };
    })();
    cardsP.catch(() => { cardsP = null; });
  }
  return cardsP;
}

// Preview sidecar: posters + pilot Story DNA. Optional: the site works without it.
export function sidecar() {
  if (!sidecarP) {
    sidecarP = fetch(new URL("ui-preview/sidecar.json", document.baseURI))
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((s) => s || { posters: {}, dna: {}, review_meta: null });
  }
  return sidecarP;
}

// Posters are hot-linked from TMDB, never rehosted (ADR 0004). The path is the export's optional films key `p`
// (backend.md, films format 2), read from the film record through the worker. Only a plain file path is accepted.
const TMDB_IMG = "https://image.tmdb.org/t/p/";
const POSTER_PATH = /^\/[A-Za-z0-9_-]+\.(jpg|png)$/;
const POSTER_SIZES = new Set(["w92", "w154", "w185", "w342", "w500"]);
export async function posterUrl(id, size = "w342", known) {
  let p = known;
  if (p === undefined) {
    try { const r = await filmRecord(id); p = r ? r.p : undefined; } catch { p = undefined; }
  }
  if (typeof p !== "string" || !POSTER_PATH.test(p) || !POSTER_SIZES.has(size)) return null;
  return `${TMDB_IMG}${size}${p}`;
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
