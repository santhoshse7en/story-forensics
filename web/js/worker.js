// Search worker (module worker). All fetching, decoding, scoring and lookups happen here (frontend.md 2.2).
// Messages in:  {qid, type, ...}. Messages out: {qid, ok, result | error: {code, message}, ms}.
// A handler may also send interim results first: {qid, progress} (used by bm25: titles, then one per films record).

import { Store, searchTitles, SUPPORTED_SCHEMA } from "./engine/store.js";
import { srcFlags } from "./engine/binfmt.js";
import { bm25Progressive, withCards as attachCards } from "./engine/search.js";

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
    supported_schema: SUPPORTED_SCHEMA,
  };
}

const withCards = (list) => attachCards(store, list);

const handlers = {
  async init({ base }) {
    store = new Store(browserFetcher(base));
    return manifestSummary(await store.loadManifest());
  },
  async loadCards() {
    const c = await store.cards();
    return { n: c.n };
  },
  async titleSearch({ q }) {
    const c = await store.cards();
    return searchTitles(c, q, 20);
  },
  async film({ id }) {
    const [film, nb, genres] = await Promise.all([store.film(id), store.neighbours(id), store.genres()]);
    let card = null;
    if (!film) card = await store.card(id);
    const g = film && Array.isArray(film.g) ? film.g.map((x) => genres.names[x] || `genre ${x}`) : [];
    const neighbours = nb ? (await withCards(nb)).map((r) => ({ ...r, how: srcFlags(r.src) })) : null;
    return { id, film, card, genres: g, neighbours };
  },
  // Progressive (F-1): ranked titles go out as soon as scoring and the cards are ready; each overview snippet and
  // poster path follows as its films shard arrives. The final result repeats them, so nothing depends on order.
  async bm25({ q }, emit) {
    return bm25Progressive(store, q, {
      limit: 20,
      onTitles: (head) => emit({ stage: "titles", ...head }),
      onFilm: (i, v) => emit({ stage: "film", i, ...v }),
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
