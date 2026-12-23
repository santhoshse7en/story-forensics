// Search worker (module worker). All fetching, decoding, scoring and lookups happen here (frontend.md 2.2).
// Messages in:  {qid, type, ...}. Messages out: {qid, ok, result | error: {code, message}, ms}.
// A handler may also send interim results first: {qid, progress} (used by bm25: titles, then one per films record).

import { Store, SUPPORTED_SCHEMA } from "./engine/store.js";
import { bm25Progressive } from "./engine/search.js";
import { filmPage, titleLookup } from "./engine/pages.js";

let store = null;

function browserFetcher(base) {
  return async (rel, { noCache } = {}) => {
    const res = await fetch(new URL(rel, base), { cache: noCache ? "no-cache" : "default", credentials: "same-origin" });
    if (!res.ok) return { status: res.status, bytes: null };
    return { status: res.status, bytes: new Uint8Array(await res.arrayBuffer()) };
  };
}

function manifestSummary(m) {
  return {
    build_id: m.build_id,
    schema_version: m.schema_version,
    snapshot_date: m.snapshot_date,
    attribution: m.attribution,
    counts: m.counts || {},
    public: m.public,
    fusion: m.pipelines && m.pipelines.fusion,
    scope: m.scope || null,
    supported_schema: SUPPORTED_SCHEMA,
  };
}

const handlers = {
  async init({ base }) {
    store = new Store(browserFetcher(base));
    return manifestSummary(await store.loadManifest());
  },
  // Read kind indexes ahead of the first query (missing kinds are skipped).
  async warm({ kinds }) {
    const done = [];
    await Promise.all((kinds || []).map(async (k) => {
      if (!store.hasKind(k)) return;
      try { await store.kindIndex(k); done.push(k); } catch { /* the query will report it */ }
    }));
    return { done };
  },
  async titleSearch({ q }) {
    return titleLookup(store, q, 48);
  },
  async film({ id }) {
    return filmPage(store, id);
  },
  // Progressive (F-1): ranked rows go out as soon as scoring is done (schema 1: with card titles); then, schema 1:
  // each overview snippet and poster path as its films shard arrives; schema 2 with labels: titles, years, languages,
  // posters and pool flags as each labels shard arrives. The final result repeats them, so nothing depends on order.
  async bm25({ q }, emit) {
    return bm25Progressive(store, q, {
      limit: 20,
      onTitles: (head) => emit({ stage: "titles", ...head }),
      onFilm: (i, v) => emit({ stage: "film", i, ...v }),
      onLabels: (items) => emit({ stage: "labels", items }),
    });
  },
};

self.onmessage = async (ev) => {
  const { qid, type } = ev.data || {};
  const t0 = performance.now();
  try {
    if (type !== "init" && !store) throw Object.assign(new Error("not initialised"), { code: "state" });
    const h = handlers[type];
    if (!h) throw Object.assign(new Error(`unknown message ${type}`), { code: "state" });
    const result = await h(ev.data, (progress) => self.postMessage({ qid, progress }));
    self.postMessage({ qid, ok: true, result, ms: performance.now() - t0 });
  } catch (e) {
    self.postMessage({ qid, ok: false, error: { code: e.code || "error", message: String(e.message || e), status: e.status || null }, ms: performance.now() - t0 });
  }
};
