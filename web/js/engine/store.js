// Data access for the static data contract (backend.md 2.2-2.6). Runs in the search worker and in Node tests.
// fetchBytes(relPath, {noCache, onHeaders, signal}) -> Promise<{status: number, bytes: Uint8Array|null}>; relPath is
// relative to data/. Optional: a fetcher may call onHeaders() when a 200 answer has begun, before its body is read, and
// may stop on signal (AbortSignal). A fetcher that ignores both still works (see earlyNeighbours).

import { maybeGunzip, decodeJson, parseNeighbourShard, neighboursOf, parseDocs, parseTermShard } from "./binfmt.js";
import { termShard } from "./crc32.js";
import { queryTerms, scoreBm25, scoreBm25Ids } from "./bm25.js";
import { TOKENIZER_VERSION } from "./tokenizer.js";
import { resilientFetcher } from "./net.js";
import { TITLE_NORM, titleNorm, minTitleChars, findLeaves, prepareLeaf, matchLeaves, cmpCodePoints } from "./titles.js";

// Schema 1: v1/ paths, pool films only (proof-s5000). Schema 2 (backend.md 2.8): every film of the slice has a films
// record and title entries; neighbour lists and the analysed pool stay pool-only; new kind "titles".
// Schema 2, P2B revision (backend.md 2.9): no cards; new kinds "labels" (every film: t, y, l, p, tr) and "poollabels"
// (pool films: t, y, l); bm25 format 2 (postings carry tmdb_id and dl, no docs file). A schema-2 build from P2A (2.8:
// pool-only cards, bm25 format 1) still reads: neighbour titles from cards, search rows filled lazily from films.
export const SUPPORTED_SCHEMA = [1, 2];
// Highest format_version this reader understands, per kind. Kinds not listed are ignored.
// films 2 = films 1 plus the optional poster path key `p` (backend.md 2.6; owner decision 2026-12-22). 1 still reads.
// films 3 = same keys, records for non-pool films too; pool flag = films index pool_tiers includes rec.tr (2.8).
// bm25 2 = postings (tmdb_id gap, tf, dl), no docs file (2.9). 1 still reads.
export const MAX_FORMAT = { cards: 1, films: 3, neighbours: 1, bm25: 2, lookup: 1, titles: 1, labels: 1, poollabels: 1 };
export const REQUIRED_KINDS = ["cards", "films", "neighbours", "bm25"];
export const REQUIRED_KINDS_V2 = ["films", "neighbours", "bm25", "titles"];
// Schema 2 also needs row titles from one of these: labels (2.9) or the pool-only cards file (2.8).
export const ROW_TITLE_KINDS_V2 = ["labels", "cards"];
// Columns of the columnar label kinds (2.9), in file order.
export const LABEL_COLUMNS = { labels: ["id", "t", "y", "l", "p", "tr"], poollabels: ["id", "t", "y", "l"] };
// Title search reads at most this many leaves per lookup; a range spanning more is reported as partial.
export const TITLE_MAX_LEAVES = 2;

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
    this.early = new Map(); // neighbours path -> AbortController, for early requests nobody has asked for yet
    this.cardsP = null;
    this.docsP = null;
    this.genresP = null;
  }

  // True when the cards file lists every published film (schema 1). In schema 2 there are no all-film cards: rows
  // take their titles from labels (2.9), or are filled lazily from films records (2.8 builds without labels).
  cardsCoverAll() { return !this.manifest || this.manifest.schema_version < 2; }
  hasKind(kind) { return !!(this.manifest && this.manifest.kinds && this.manifest.kinds[kind]); }
  hasTitleIndex() { return this.hasKind("titles"); }
  hasLabels() { return this.manifest && this.manifest.schema_version >= 2 && this.hasKind("labels"); }
  // Kind that titles neighbour rows: poollabels (2.9 option B2), else labels, else cards (schema 1 and 2.8).
  neighbourTitleKind() {
    if (this.manifest && this.manifest.schema_version >= 2) {
      if (this.hasKind("poollabels")) return "poollabels";
      if (this.hasKind("labels")) return "labels";
    }
    return "cards";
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

  async getFile(path, decode, opts = {}) {
    if (this.files.has(path)) {
      const p = this.files.get(path);
      this.files.delete(path);
      this.files.set(path, p);
      return p;
    }
    const p = (async () => {
      const r = await this.fetchBytes(path, opts);
      if (r.status !== 200 || !r.bytes) throw new DataError("fetch", `${path}: HTTP ${r.status}`, { status: r.status, path });
      const raw = await maybeGunzip(r.bytes);
      try { return decode(raw); } catch (e) { throw new DataError("format", `${path}: ${e.message}`, { path }); }
    })();
    this.files.set(path, p);
    p.catch(() => { if (this.files.get(path) === p) this.files.delete(path); });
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

  // ---------- labels, poollabels (schema 2, backend.md 2.9) ----------
  // Shard n of a label kind, decoded: {kind, n, id, t, y, l, p?, tr?, pos: Map id -> index, len}. Null = empty shard.
  async labelShard(kind, n) {
    return this.withRetry(async () => {
      const ix = await this.kindIndex(kind);
      const path = this.shardPath(kind, ix, n, ".json.gz");
      if (!path) return null;
      return this.getFile(path, (u8) => buildLabelShard(kind, n, decodeJson(u8)));
    });
  }

  // One film's labels row: {id, t, y, l, p?, tr?, pool}, or null when the film is not in the kind (not published;
  // for poollabels: not a pool film). pool: labels -> tr in the labels index pool_tiers; poollabels -> true.
  async labelOf(kind, id) {
    const ix = await this.kindIndex(kind);
    const sh = await this.labelShard(kind, id % ix.shards);
    return sh ? labelRow(sh, sh.pos.get(id), ix) : null;
  }

  // Labels for many ids at once; each shard is fetched once. Returns Map id -> row (missing ids absent). A shard that
  // fails to load leaves its ids out and is listed in failed (ids), so the caller can say what is missing. A 404 counts
  // as failed too: labelShard has already refetched the manifest and tried once more. A kind index that does not load
  // fails every id: titles are missing then, but the caller's list (neighbours, ranked ids) is still good.
  async labelsFor(kind, ids) {
    let ix;
    try { ix = await this.withRetry(() => this.kindIndex(kind)); } catch { return { rows: new Map(), failed: [...ids] }; }
    const byShard = new Map();
    for (const id of ids) {
      const n = id % ix.shards;
      if (!byShard.has(n)) byShard.set(n, []);
      byShard.get(n).push(id);
    }
    const out = new Map();
    const failed = [];
    await Promise.all([...byShard.entries()].map(async ([n, list]) => {
      try {
        const sh = await this.labelShard(kind, n);
        if (!sh) return;
        for (const id of list) { const r = labelRow(sh, sh.pos.get(id), ix); if (r) out.set(id, r); }
      } catch { failed.push(...list); }
    }));
    return { rows: out, failed };
  }

  // Explore wall page k (2.9): the films of labels shard k, as rows {id, t, y, l, p, tr, pool}; empty shard -> [].
  async labelsPage(k) {
    const ix = await this.kindIndex("labels");
    if (k < 0 || k >= ix.shards) return [];
    const sh = await this.labelShard("labels", k);
    if (!sh) return [];
    const rows = [];
    for (let i = 0; i < sh.len; i++) rows.push(labelRow(sh, i, ix));
    return rows;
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
  // onHeaders: called when the films shard's answer begins (only if this call is the one that requests the shard).
  async film(id, { onHeaders } = {}) {
    return this.withRetry(async () => {
      const ix = await this.kindIndex("films");
      const n = id % ix.shards;
      const path = this.shardPath("films", ix, n, ".json.gz");
      if (!path) return null;
      const arr = await this.getFile(path, decodeJson, onHeaders ? { onHeaders } : {});
      return findById(arr, id);
    });
  }

  // Is this films record in the analysed pool? Schema 1 publishes pool films only; schema 2 marks the pool with
  // films index pool_tiers (a record whose tr is in it). A missing record is not in the pool.
  async inPool(rec) {
    if (!rec) return false;
    return isPoolRecord(rec, await this.kindIndex("films"));
  }

  // ---------- titles (schema 2) ----------
  titleLeafPath(ix, k) {
    const indexPath = this.kindInfo("titles").index;
    const dir = indexPath.slice(0, indexPath.lastIndexOf("/") + 1);
    const leaf = ix.leaves[k];
    if (!leaf) return null;
    const width = String(ix.leaves.length - 1).length;
    return `${dir}${String(k).padStart(width, "0")}.${leaf[1]}.json.gz`;
  }

  async titleParams() {
    const ix = await this.kindIndex("titles");
    if (ix.norm !== TITLE_NORM) throw new DataError("unsupported_format", `titles norm ${ix.norm}, this page has ${TITLE_NORM}`);
    if (ix.order && ix.order !== "code points") throw new DataError("unsupported_format", `titles order ${ix.order}`);
    return ix;
  }

  // Title lookup in the title index. Returns {q, minChars, tooShort, rows: [{id, t, ot, y, match}], total,
  // leaves (leaves in the key range), leavesRead, partial (range had more leaves than were read)}.
  async titleSearch(input, { limit = 48, maxLeaves = TITLE_MAX_LEAVES } = {}) {
    const q = titleNorm(input);
    const minChars = minTitleChars(q);
    const empty = { q, minChars, rows: [], total: 0, leaves: 0, leavesRead: 0, partial: false };
    if (!q || [...q].length < minChars) return { ...empty, tooShort: true };
    return this.withRetry(async () => {
      const ix = await this.titleParams();
      const los = ix.leaves.map((l) => l[0]);
      const ks = findLeaves(q, los);
      const read = ks.slice(0, maxLeaves);
      const leaves = await Promise.all(read.map((k) => {
        const path = this.titleLeafPath(ix, k);
        return this.getFile(path, (u8) => prepareLeaf(decodeJson(u8), ix.articles));
      }));
      const m = matchLeaves(leaves, q, limit);
      return { ...empty, tooShort: false, rows: m.rows, total: m.total, leaves: ks.length, leavesRead: read.length, partial: ks.length > read.length };
    });
  }

  // ---------- neighbours ----------
  async neighbours(id) {
    return this.withRetry(async () => {
      const ix = await this.kindIndex("neighbours");
      const n = id % ix.shards;
      const path = this.shardPath("neighbours", ix, n, ".bin.gz");
      if (!path) return null;
      this.early.delete(path); // wanted now: cancelling an early request must not stop it any more
      const shard = await this.getFile(path, readNeighbours);
      return neighboursOf(shard, id);
    });
  }

  // Request film id's neighbours shard before its films record has said whether it is a pool film. neighbours(id) then
  // picks the request up. Never throws; a failure is dropped and neighbours(id) reads the shard as if nothing had
  // happened. Returns cancel(): stops the request, unless neighbours() of any film has asked for the same shard.
  earlyNeighbours(id) {
    const ctl = new AbortController();
    let path = null;
    (async () => {
      const ix = await this.kindIndex("neighbours");
      const p = this.shardPath("neighbours", ix, id % ix.shards, ".bin.gz");
      if (!p || ctl.signal.aborted || this.files.has(p)) return;
      path = p;
      this.early.set(p, ctl);
      try { await this.getFile(p, readNeighbours, { signal: ctl.signal }); } finally { if (this.early.get(p) === ctl) this.early.delete(p); }
    })().catch(() => {});
    return () => {
      if (path !== null) {
        if (this.early.get(path) !== ctl) return; // asked for, or finished: keep it
        this.early.delete(path);
        this.files.delete(path);
      }
      ctl.abort();
    };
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
    if (bm25IsV2(await this.bm25Params())) throw new DataError("format", "bm25 format 2 has no docs file");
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
  // bm25 format 2: the term shards are all that is read (no docs file); format 1 also reads the docs file.
  async bm25Search(query, limit = 20) {
    const terms = queryTerms(query);
    if (terms.length === 0) return { terms: [], queryTerms: [], scored: 0, results: [], failed: [], params: null };
    return this.withRetry(async () => {
      const ix = await this.bm25Params();
      const v2 = bm25IsV2(ix);
      const docs = v2 ? null : await this.bm25Docs();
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
      for (const [w, p] of postings) {
        if (v2 !== ("ids" in p)) throw new DataError("format", `bm25 term "${w}": shard format does not match the index format_version ${ix.format_version}`);
      }
      const r = v2 ? scoreBm25Ids(terms, postings, params, limit) : scoreBm25(terms, postings, docs, params, limit);
      return { ...r, queryTerms: terms, failed, params };
    });
  }
}

// ---------- helpers ----------

const readNeighbours = (u8) => parseNeighbourShard(u8, MAX_FORMAT.neighbours);

export function checkManifest(m) {
  if (!m || typeof m !== "object") throw new DataError("format", "manifest is not an object");
  if (!SUPPORTED_SCHEMA.includes(m.schema_version)) {
    throw new DataError("unsupported_schema", `schema_version ${m.schema_version} is not in [${SUPPORTED_SCHEMA}]`);
  }
  const kinds = m.kinds || {};
  for (const k of m.schema_version >= 2 ? REQUIRED_KINDS_V2 : REQUIRED_KINDS) {
    if (!kinds[k]) throw new DataError("unsupported_schema", `manifest has no kind ${k}`);
  }
  if (m.schema_version >= 2 && !ROW_TITLE_KINDS_V2.some((k) => kinds[k])) {
    throw new DataError("unsupported_schema", `manifest has neither ${ROW_TITLE_KINDS_V2.join(" nor ")}`);
  }
  for (const [k, v] of Object.entries(kinds)) {
    if (MAX_FORMAT[k] != null && v.format_version > MAX_FORMAT[k]) {
      throw new DataError("unsupported_format", `kind ${k} format_version ${v.format_version} > ${MAX_FORMAT[k]}`);
    }
  }
}

export function isPoolRecord(rec, filmsIndex) {
  if (!rec) return false;
  const tiers = filmsIndex && filmsIndex.pool_tiers;
  return Array.isArray(tiers) ? tiers.includes(rec.tr) : true;
}

export { cmpCodePoints };

export function bm25IsV2(ix) { return (ix && ix.format_version) >= 2; }

// Columnar label shard -> lookup structure. Checks the columns the reader needs and that they line up.
export function buildLabelShard(kind, n, c) {
  if (!c || !Array.isArray(c.id)) throw new Error(`${kind} shard ${n}: no id column`);
  const len = c.id.length;
  for (const col of LABEL_COLUMNS[kind]) {
    if (!Array.isArray(c[col]) || c[col].length !== len) throw new Error(`${kind} shard ${n}: column ${col} missing or not aligned`);
  }
  const pos = new Map();
  for (let i = 0; i < len; i++) pos.set(c.id[i], i);
  return { kind, n, id: c.id, t: c.t, y: c.y, l: c.l, p: c.p || null, tr: c.tr || null, pos, len };
}

// Row i of a decoded label shard, or null. p only for labels (poster path or null); pool from tr / kind.
export function labelRow(sh, i, ix) {
  if (i == null || i < 0 || i >= sh.len) return null;
  const r = { id: sh.id[i], t: sh.t[i], y: sh.y[i] ?? null, l: sh.l[i] ?? null };
  if (sh.kind === "labels") {
    r.p = typeof sh.p[i] === "string" ? sh.p[i] : null;
    r.tr = sh.tr[i];
    r.pool = Array.isArray(ix && ix.pool_tiers) ? ix.pool_tiers.includes(r.tr) : null;
  } else {
    r.pool = true;
  }
  return r;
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
