// Data access for the static data contract (backend.md 2.2-2.6). Runs in the search worker and in Node tests.
// fetchBytes(relPath, {noCache}) -> Promise<{status: number, bytes: Uint8Array|null}>; relPath is relative to data/.

import { maybeGunzip, decodeJson, parseNeighbourShard, neighboursOf, parseDocs, parseTermShard } from "./binfmt.js";
import { termShard } from "./crc32.js";
import { queryTerms, scoreBm25 } from "./bm25.js";
import { TOKENIZER_VERSION } from "./tokenizer.js";
import { resilientFetcher } from "./net.js";

export const SUPPORTED_SCHEMA = [1];
// Highest format_version this reader understands, per kind. Kinds not listed are ignored.
// films 2 = films 1 plus the optional poster path key `p` (backend.md 2.6; owner decision 2026-12-22). 1 still reads.
export const MAX_FORMAT = { cards: 1, films: 2, neighbours: 1, bm25: 1, lookup: 1 };
export const REQUIRED_KINDS = ["cards", "films", "neighbours", "bm25"];

export class DataError extends Error {
  constructor(code, msg, extra = {}) { super(msg); this.name = "DataError"; this.code = code; Object.assign(this, extra); }
}

// Fallback genre names: TMDB movie genre ids, identical to 02's data/corpus/proof-s5000/genres.json.
const TMDB_GENRES = { 12: "Adventure", 14: "Fantasy", 16: "Animation", 18: "Drama", 27: "Horror", 28: "Action",
  35: "Comedy", 36: "History", 37: "Western", 53: "Thriller", 80: "Crime", 99: "Documentary", 878: "Science Fiction",
  9648: "Mystery", 10402: "Music", 10749: "Romance", 10751: "Family", 10752: "War", 10770: "TV Movie" };

const LRU_MAX = 400;

export class Store {
  // Every fetch goes through resilientFetcher (net.js): network errors are retried twice (100 ms, 300 ms), HTTP
  // statuses are not, and concurrent requests for one path are shared. `retry: false` turns this off;
  // `retryDelays` and `sleep` are for tests.
  constructor(fetchBytes, { now = () => Date.now(), retry = true, retryDelays, sleep, onRetry } = {}) {
    this.fetchBytes = retry ? resilientFetcher(fetchBytes, { delays: retryDelays, sleep, onRetry }) : fetchBytes;
    this.now = now;
    this.manifest = null;
    this.reset();
  }

  reset() {
    this.indexes = new Map(); // kind -> Promise<index json>
    this.files = new Map(); // path -> Promise<decoded> (LRU by insertion)
    this.cardsP = null;
    this.docsP = null;
    this.genresP = null;
  }

  // ---------- manifest ----------
  async loadManifest() {
    const r = await this.fetchBytes("manifest.json", { noCache: true });
    if (r.status !== 200 || !r.bytes) throw new DataError("fetch", `manifest.json: HTTP ${r.status}`, { status: r.status });
    let m;
    try { m = decodeJson(await maybeGunzip(r.bytes)); } catch (e) { throw new DataError("format", `manifest.json: ${e.message}`); }
    checkManifest(m);
    if (this.manifest && this.manifest.build_id !== m.build_id) this.reset();
    this.manifest = m;
    return m;
  }

  // Mid-deploy 404 (backend.md 2.6): refetch the manifest once and retry with the new paths.
  async withRetry(fn) {
    try {
      return await fn();
    } catch (e) {
      if (!(e instanceof DataError) || e.status !== 404) throw e;
      const old = this.manifest && this.manifest.build_id;
      await this.loadManifest();
      if (this.manifest.build_id === old) this.reset();
      return await fn();
    }
  }

  async getFile(path, decode) {
    if (this.files.has(path)) {
      const p = this.files.get(path);
      this.files.delete(path);
      this.files.set(path, p);
      return p;
    }
    const p = (async () => {
      const r = await this.fetchBytes(path, {});
      if (r.status !== 200 || !r.bytes) throw new DataError("fetch", `${path}: HTTP ${r.status}`, { status: r.status, path });
      const raw = await maybeGunzip(r.bytes);
      try { return decode(raw); } catch (e) { throw new DataError("format", `${path}: ${e.message}`, { path }); }
    })();
    this.files.set(path, p);
    p.catch(() => this.files.delete(path));
    while (this.files.size > LRU_MAX) this.files.delete(this.files.keys().next().value);
    return p;
  }

  kindInfo(kind) {
    const k = this.manifest && this.manifest.kinds && this.manifest.kinds[kind];
    if (!k) throw new DataError("missing_kind", `kind ${kind} is not in this build`);
    return k;
  }

  kindIndex(kind) {
    if (!this.indexes.has(kind)) {
      const path = this.kindInfo(kind).index;
      const p = this.getFile(path, (u8) => {
        const ix = decodeJson(u8);
        if (ix.format_version > MAX_FORMAT[kind]) throw new Error(`format_version ${ix.format_version} too new`);
        return ix;
      });
      this.indexes.set(kind, p);
      p.catch(() => this.indexes.delete(kind));
    }
    return this.indexes.get(kind);
  }

  // Shard file path: <dir of index>/<nnn>.<h16><ext>. An empty hash means the shard has no records.
  shardPath(kind, ix, n, ext) {
    const indexPath = this.kindInfo(kind).index;
    const dir = indexPath.slice(0, indexPath.lastIndexOf("/") + 1);
    const h = ix.hashes ? ix.hashes[n] : null;
    if (!h) return null;
    const width = String(ix.shards - 1).length;
    return `${dir}${String(n).padStart(width, "0")}.${h}${ext}`;
  }

  // ---------- cards (title list) ----------
  cards() {
    if (!this.cardsP) {
      const p = this.withRetry(async () => {
        const path = this.kindInfo("cards").file;
        return this.getFile(path, (u8) => buildCards(decodeJson(u8)));
      });
      this.cardsP = p;
      p.catch(() => { this.cardsP = null; });
    }
    return this.cardsP;
  }

  async card(id) {
    const c = await this.cards();
    const i = c.pos.get(id);
    return i == null ? null : { id, t: c.t[i], y: c.y[i], l: c.l[i] };
  }

  // ---------- genres ----------
  genres() {
    if (!this.genresP) {
      this.genresP = (async () => {
        const k = this.manifest.kinds && this.manifest.kinds.lookup;
        const path = k && (k.genres || k.file);
        if (!path) return { names: TMDB_GENRES, source: "built-in TMDB genre list" };
        try {
          const g = await this.getFile(path, decodeJson);
          return { names: g.genres || g, source: "build lookup" };
        } catch {
          return { names: TMDB_GENRES, source: "built-in TMDB genre list" };
        }
      })();
    }
    return this.genresP;
  }

  // ---------- films ----------
  async film(id) {
    return this.withRetry(async () => {
      const ix = await this.kindIndex("films");
      const n = id % ix.shards;
      const path = this.shardPath("films", ix, n, ".json.gz");
      if (!path) return null;
      const arr = await this.getFile(path, decodeJson);
      return findById(arr, id);
    });
  }

  // ---------- neighbours ----------
  async neighbours(id) {
    return this.withRetry(async () => {
      const ix = await this.kindIndex("neighbours");
      const n = id % ix.shards;
      const path = this.shardPath("neighbours", ix, n, ".bin.gz");
      if (!path) return null;
      const shard = await this.getFile(path, (u8) => parseNeighbourShard(u8, MAX_FORMAT.neighbours));
      return neighboursOf(shard, id);
    });
  }

  // ---------- bm25 ----------
  async bm25Params() {
    const ix = await this.kindIndex("bm25");
    if (ix.tokenizer && ix.tokenizer !== TOKENIZER_VERSION) {
      throw new DataError("unsupported_format", `bm25 tokenizer ${ix.tokenizer}, this page has ${TOKENIZER_VERSION}`);
    }
    return ix;
  }

  docsPath(ix) {
    const indexPath = this.kindInfo("bm25").index;
    const dir = indexPath.slice(0, indexPath.lastIndexOf("/") + 1);
    if (typeof ix.docs === "string") return ix.docs.includes("/") ? ix.docs : dir + ix.docs;
    if (ix.docs && ix.docs.file) return ix.docs.file.includes("/") ? ix.docs.file : dir + ix.docs.file;
    if (ix.docs_hash) return `${dir}docs.${ix.docs_hash}.bin.gz`;
    throw new DataError("format", "bm25 index names no docs file");
  }

  async bm25Docs() {
    if (!this.docsP) {
      const p = this.withRetry(async () => {
        const ix = await this.bm25Params();
        return this.getFile(this.docsPath(ix), (u8) => parseDocs(u8, MAX_FORMAT.bm25));
      });
      this.docsP = p;
      p.catch(() => { this.docsP = null; });
    }
    return this.docsP;
  }

  // Full BM25 search. A term shard that fails to load is skipped and reported in `failed`.
  async bm25Search(query, limit = 20) {
    const terms = queryTerms(query);
    if (terms.length === 0) return { terms: [], queryTerms: [], scored: 0, results: [], failed: [], params: null };
    return this.withRetry(async () => {
      const ix = await this.bm25Params();
      const docs = await this.bm25Docs();
      const postings = new Map();
      const failed = [];
      await Promise.all(terms.map(async (w) => {
        const path = this.shardPath("bm25", ix, termShard(w, ix.shards), ".bin.gz");
        if (!path) return; // empty shard: no term in it
        try {
          const shard = await this.getFile(path, (u8) => parseTermShard(u8, MAX_FORMAT.bm25));
          const p = shard.terms.get(w);
          if (p) postings.set(w, p);
        } catch (e) {
          if (e instanceof DataError && e.status === 404) throw e; // let withRetry refetch the manifest
          failed.push(w);
        }
      }));
      const params = { N: ix.N, avgdl: ix.avgdl, k1: ix.k1, b: ix.b };
      const r = scoreBm25(terms, postings, docs, params, limit);
      return { ...r, queryTerms: terms, failed, params };
    });
  }
}

// ---------- helpers ----------

export function checkManifest(m) {
  if (!m || typeof m !== "object") throw new DataError("format", "manifest is not an object");
  if (!SUPPORTED_SCHEMA.includes(m.schema_version)) {
    throw new DataError("unsupported_schema", `schema_version ${m.schema_version} is not in [${SUPPORTED_SCHEMA}]`);
  }
  const kinds = m.kinds || {};
  for (const k of REQUIRED_KINDS) {
    if (!kinds[k]) throw new DataError("unsupported_schema", `manifest has no kind ${k}`);
  }
  for (const [k, v] of Object.entries(kinds)) {
    if (MAX_FORMAT[k] != null && v.format_version > MAX_FORMAT[k]) {
      throw new DataError("unsupported_format", `kind ${k} format_version ${v.format_version} > ${MAX_FORMAT[k]}`);
    }
  }
}

function buildCards(c) {
  const n = c.id.length;
  const pos = new Map();
  for (let i = 0; i < n; i++) pos.set(c.id[i], i);
  // Folded titles for search: strip accents, lowercase, collapse non-alphanumerics.
  const fold = c.t.map((t) => foldTitle(t || ""));
  return { id: c.id, t: c.t, y: c.y, l: c.l, pos, fold, n };
}

export function foldTitle(s) {
  return String(s).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

// Title lookup: exact, then prefix, then word-prefix, then substring. Ties by year desc presence, then id.
export function searchTitles(cards, q, limit = 20) {
  const f = foldTitle(q);
  if (!f) return [];
  const buckets = [[], [], [], []];
  for (let i = 0; i < cards.n; i++) {
    const t = cards.fold[i];
    let b = -1;
    if (t === f) b = 0;
    else if (t.startsWith(f)) b = 1;
    else if (t.includes(" " + f)) b = 2;
    else if (t.includes(f)) b = 3;
    if (b >= 0) buckets[b].push(i);
  }
  const out = [];
  for (const bk of buckets) {
    bk.sort((a, b) => cards.t[a].length - cards.t[b].length || cards.id[a] - cards.id[b]);
    for (const i of bk) {
      out.push({ id: cards.id[i], t: cards.t[i], y: cards.y[i], l: cards.l[i] });
      if (out.length >= limit) return out;
    }
  }
  return out;
}

function findById(arr, id) {
  let lo = 0, hi = arr.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    const v = arr[mid].id;
    if (v === id) return arr[mid];
    if (v < id) lo = mid + 1; else hi = mid - 1;
  }
  return arr.find((r) => r.id === id) || null; // in case a shard is not sorted
}
