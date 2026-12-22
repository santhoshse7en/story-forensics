// Search worker (module worker). All fetching, decoding, scoring and lookups happen here (frontend.md 2.2).
// Messages in:  {qid, type, ...}. Messages out: {qid, ok, result | error: {code, message}, ms}.

import { Store, searchTitles, SUPPORTED_SCHEMA } from "./engine/store.js";
import { srcFlags } from "./engine/binfmt.js";
import { asciiLetterShare } from "./engine/tokenizer.js";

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

async function withCards(list) {
  const c = await store.cards();
  return list.map((r) => {
    const i = c.pos.get(r.id);
    return { ...r, t: i == null ? null : c.t[i], y: i == null ? null : c.y[i], l: i == null ? null : c.l[i] };
  });
}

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
  async bm25({ q }) {
    const t0 = performance.now();
    const r = await store.bm25Search(q, 20);
    const t1 = performance.now();
    const rows = await withCards(r.results);
    // Overview snippets from the films shards of the result rows.
    const films = await Promise.all(rows.map((row) => store.film(row.id).catch(() => null)));
    // The same records carry the poster path, so search thumbnails cost no extra data requests.
    rows.forEach((row, i) => {
      row.x = films[i] && films[i].x ? films[i].x : null;
      row.p = films[i] && typeof films[i].p === "string" ? films[i].p : null;
    });
    return {
      queryTerms: r.queryTerms,
      indexTerms: r.terms.map((t) => t.term),
      failed: r.failed,
      scored: r.scored,
      rows,
      asciiShare: asciiLetterShare(q),
      scoreMs: t1 - t0,
    };
  },
};

self.onmessage = async (ev) => {
  const { qid, type } = ev.data || {};
  const t0 = performance.now();
  try {
    if (type !== "init" && !store) throw Object.assign(new Error("not initialised"), { code: "state" });
    const h = handlers[type];
    if (!h) throw Object.assign(new Error(`unknown message ${type}`), { code: "state" });
    const result = await h(ev.data);
    self.postMessage({ qid, ok: true, result, ms: performance.now() - t0 });
  } catch (e) {
    self.postMessage({ qid, ok: false, error: { code: e.code || "error", message: String(e.message || e), status: e.status || null }, ms: performance.now() - t0 });
  }
};
