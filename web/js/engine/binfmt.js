// Binary formats of the static data contract (backend.md 2.3). Little-endian. Browser and Node.

export const KIND_NEIGHBOURS = 1;
export const KIND_BM25_SHARD = 2;
export const KIND_BM25_DOCS = 3;
export const HEADER_BYTES = 16;

export class FormatError extends Error {
  constructor(msg) { super(msg); this.name = "FormatError"; this.code = "format"; }
}

// Gzip bytes start with 1f 8b. A host may already have inflated a .gz file (Content-Encoding: gzip),
// so only inflate when the magic is there (10's finding, deployment.md 12.6).
export function isGzip(u8) {
  return u8.length >= 2 && u8[0] === 0x1f && u8[1] === 0x8b;
}

export async function maybeGunzip(u8) {
  if (!isGzip(u8)) return u8;
  const stream = new Blob([u8]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

const dec = new TextDecoder("utf-8");

export function decodeJson(u8) {
  return JSON.parse(dec.decode(u8));
}

export function readHeader(u8, expectKind, maxFormat) {
  if (u8.length < HEADER_BYTES) throw new FormatError("file shorter than header");
  if (u8[0] !== 0x53 || u8[1] !== 0x46 || u8[2] !== 0x44 || u8[3] !== 0x31) throw new FormatError("bad magic, expected SFD1");
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  const h = {
    kind: u8[4],
    formatVersion: u8[5],
    flags: dv.getUint16(6, true),
    count: dv.getUint32(8, true),
    shard: dv.getUint32(12, true),
  };
  if (expectKind != null && h.kind !== expectKind) throw new FormatError(`kind ${h.kind}, expected ${expectKind}`);
  if (maxFormat != null && h.formatVersion > maxFormat) throw new FormatError(`format_version ${h.formatVersion} is newer than ${maxFormat}`);
  return h;
}

// Unsigned LEB128. cur = {pos}. Values stay below 2^32 here.
function varint(u8, cur) {
  let v = 0, mul = 1, b;
  do {
    if (cur.pos >= u8.length) throw new FormatError("truncated varint");
    b = u8[cur.pos++];
    v += (b & 0x7f) * mul;
    mul *= 128;
  } while (b & 0x80);
  return v;
}

// ---- neighbours (kind 1) ----
// Header; directory of count x (u32 tmdb_id, u32 byte_offset) sorted by id; then per film u8 n and
// n x (u32 tmdb_id, u8 score[, u8 src]). src present when flags bit 0 is set.
export function parseNeighbourShard(u8, maxFormat) {
  const h = readHeader(u8, KIND_NEIGHBOURS, maxFormat);
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  const ids = new Uint32Array(h.count);
  const offs = new Uint32Array(h.count);
  for (let i = 0; i < h.count; i++) {
    ids[i] = dv.getUint32(HEADER_BYTES + 8 * i, true);
    offs[i] = dv.getUint32(HEADER_BYTES + 8 * i + 4, true);
  }
  return { header: h, srcPresent: (h.flags & 1) === 1, ids, offs, u8, dv };
}

// Returns null if the film is not in the shard, else [{id, rank, score_u8, src}].
// byte_offset is counted from the start of the (inflated) file (07's exporter; checked against its output).
export function neighboursOf(shard, tmdbId) {
  const { ids, offs, dv, u8, srcPresent } = shard;
  let lo = 0, hi = ids.length - 1, at = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    if (ids[mid] === tmdbId) { at = mid; break; }
    if (ids[mid] < tmdbId) lo = mid + 1; else hi = mid - 1;
  }
  if (at < 0) return null;
  let p = offs[at];
  if (p >= u8.length) throw new FormatError("neighbour offset past end of file");
  const n = u8[p++];
  const rec = srcPresent ? 6 : 5;
  if (p + n * rec > u8.length) throw new FormatError("neighbour records past end of file");
  const out = [];
  for (let r = 0; r < n; r++, p += rec) {
    out.push({ id: dv.getUint32(p, true), rank: r + 1, score_u8: u8[p + 4], src: srcPresent ? u8[p + 5] : null });
  }
  return out;
}

// src bits (backend.md 2.3; 03 P1S report): 0 BM25, 1 dense, 2 reverse direction only, 3 reranked.
export function srcFlags(src) {
  if (src == null) return null;
  return { lexical: !!(src & 1), dense: !!(src & 2), reverseOnly: !!(src & 4), reranked: !!(src & 8) };
}

// ---- bm25 docs (kind 3): per doc u32 tmdb_id, u16 doc_length; doc id = position ----
export function parseDocs(u8, maxFormat) {
  const h = readHeader(u8, KIND_BM25_DOCS, maxFormat);
  if (HEADER_BYTES + 6 * h.count > u8.length) throw new FormatError("docs file truncated");
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  const ids = new Uint32Array(h.count);
  const dl = new Uint16Array(h.count);
  for (let i = 0, p = HEADER_BYTES; i < h.count; i++, p += 6) {
    ids[i] = dv.getUint32(p, true);
    dl[i] = dv.getUint16(p + 4, true);
  }
  return { header: h, ids, dl };
}

// ---- bm25 term shard (kind 2): per term, sorted by bytes: term UTF-8, 0x00, varint df, then
// format 1: df x (varint doc_gap, u8 tf); first gap is the doc id itself (gap from 0). Doc id -> tmdb_id, dl via docs.
//   Posting = {df, docs: Uint32Array (doc ids), tfs: Uint8Array}.
// format 2 (backend.md 2.9): three columns of df values: varint tmdb_id gap (first absolute, ids strictly ascend),
//   u8 tf, varint dl (document length in tokens). No docs file. The file ends exactly after the last term.
//   Posting = {df, ids: Uint32Array (tmdb ids), tfs: Uint8Array, dls: Uint32Array}. ----
export function parseTermShard(u8, maxFormat) {
  const h = readHeader(u8, KIND_BM25_SHARD, maxFormat);
  const v2 = h.formatVersion >= 2;
  const terms = new Map();
  const cur = { pos: HEADER_BYTES };
  for (let t = 0; t < h.count; t++) {
    const start = cur.pos;
    while (cur.pos < u8.length && u8[cur.pos] !== 0) cur.pos++;
    if (cur.pos >= u8.length) throw new FormatError("unterminated term");
    const term = dec.decode(u8.subarray(start, cur.pos));
    cur.pos++;
    const df = varint(u8, cur);
    if (v2) {
      const ids = new Uint32Array(df);
      const tfs = new Uint8Array(df);
      const dls = new Uint32Array(df);
      let id = 0;
      for (let i = 0; i < df; i++) {
        const gap = varint(u8, cur);
        if (i > 0 && gap < 1) throw new FormatError("tmdb_id gap 0 (ids must strictly ascend)");
        id += gap;
        ids[i] = id;
      }
      if (cur.pos + df > u8.length) throw new FormatError("truncated tf column");
      tfs.set(u8.subarray(cur.pos, cur.pos + df));
      cur.pos += df;
      for (let i = 0; i < df; i++) dls[i] = varint(u8, cur);
      terms.set(term, { df, ids, tfs, dls });
      continue;
    }
    const docs = new Uint32Array(df);
    const tfs = new Uint8Array(df);
    let doc = 0;
    for (let i = 0; i < df; i++) {
      doc += varint(u8, cur);
      docs[i] = doc;
      if (cur.pos >= u8.length) throw new FormatError("truncated posting");
      tfs[i] = u8[cur.pos++];
    }
    terms.set(term, { df, docs, tfs });
  }
  if (v2 && cur.pos !== u8.length) throw new FormatError(`${u8.length - cur.pos} bytes after the last term`);
  return { header: h, terms };
}
