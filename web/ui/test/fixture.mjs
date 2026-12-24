// A small synthetic schema-2 build (labels, poollabels, bm25 format 2) for the view tests. Invented films only.
import { termShard } from "../../js/engine/crc32.js";

const enc = new TextEncoder();
const u32 = (v) => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
const leb = (v) => { const o = []; do { let x = v & 127; v = Math.floor(v / 128); if (v) x |= 128; o.push(x); } while (v); return o; };
const head = (kind, fmt, flags, count, shard) => [0x53, 0x46, 0x44, 0x31, kind, fmt, flags, 0, ...u32(count), ...u32(shard)];

export const LABEL_SHARDS = 4, POOL_SHARDS = 8, FILM_SHARDS = 8, TERM_SHARDS = 16;
// 200 pool films, 50 per labels shard. 1003 has no year and no language in its record.
export const films = Array.from({ length: 200 }, (_, i) => {
  const id = 1000 + i;
  return { id, t: id % 50 === 7 ? `Zebra ${id}` : `Movie ${id}`, y: id === 1003 ? null : 1950 + (i % 70), l: id === 1003 ? null : (i % 8 < 4 ? "en" : "fr"),
    p: null, tr: "dense", x: `Synopsis of film ${id}.` };
});
const NEIGHBOURS = { 1000: [1001, 1002, 1003], 1008: [1013, 1003], 1016: [1014, 1001] };
const POSTINGS = { shark: [1001, 1006], beach: [1001], harbour: [1007], lantern: [1012], anchor: [1021] };

export function build() {
  const files = new Map();
  const kinds = {};
  const kind = (name, fmt, ix) => { kinds[name] = { format_version: fmt, index: `v2/${name}/index.json` }; files.set(kinds[name].index, { format_version: fmt, ...ix }); };
  const cols = (rows, names) => Object.fromEntries(names.map((c) => [c, rows.map((r) => r[c])]));
  const sharded = (name, n, make, ext) => Array.from({ length: n }, (_, k) => { files.set(`v2/${name}/${String(k).padStart(String(n - 1).length, "0")}.h${ext}`, make(k)); return "h"; });
  const inShard = (n, k) => films.filter((f) => f.id % n === k);
  kind("labels", 1, { shards: LABEL_SHARDS, pool_tiers: ["dense"], records: 200, pool_records: 200,
    hashes: sharded("labels", LABEL_SHARDS, (k) => cols(inShard(LABEL_SHARDS, k), ["id", "t", "y", "l", "p", "tr"]), ".json.gz") });
  kind("poollabels", 1, { shards: POOL_SHARDS, records: 200,
    hashes: sharded("poollabels", POOL_SHARDS, (k) => cols(inShard(POOL_SHARDS, k), ["id", "t", "y", "l"]), ".json.gz") });
  kind("films", 3, { shards: FILM_SHARDS, pool_tiers: ["dense"], hashes: sharded("films", FILM_SHARDS, (k) => inShard(FILM_SHARDS, k), ".json.gz") });
  const ids = Object.keys(NEIGHBOURS).map(Number);
  const dir = [], body = [];
  for (const id of ids) {
    dir.push(...u32(id), ...u32(16 + 8 * ids.length + body.length));
    body.push(NEIGHBOURS[id].length, ...NEIGHBOURS[id].flatMap((n) => [...u32(n), 200, 3]));
  }
  kind("neighbours", 1, { shards: 1, hashes: sharded("neighbours", 1, () => new Uint8Array([...head(1, 1, 1, ids.length, 0), ...dir, ...body]), ".bin.gz") });
  kind("bm25", 2, { shards: TERM_SHARDS, tokenizer: "v1", N: 200, avgdl: 5, k1: 1.2, b: 0.75,
    hashes: sharded("bm25", TERM_SHARDS, (k) => {
      const ts = Object.keys(POSTINGS).filter((w) => termShard(w, TERM_SHARDS) === k).sort();
      return new Uint8Array([...head(2, 2, 0, ts.length, k), ...ts.flatMap((w) => {
        const p = POSTINGS[w];
        return [...enc.encode(w), 0, ...leb(p.length), ...p.flatMap((id, i) => leb(i ? id - p[i - 1] : id)), ...p.map(() => 1), ...p.flatMap(() => leb(5))];
      })]);
    }, ".bin.gz") });
  kind("titles", 1, { norm: "title_norm_v1", order: "code points", articles: ["the"], leaves: [["", "h"]] });
  files.set("v2/titles/0.h.json.gz", { ...cols(films, ["id", "t", "y"]), ot: films.map(() => null) });
  files.set("manifest.json", { schema_version: 2, build_id: "synthetic", snapshot_date: "2026-01-01", public: false,
    counts: { published_films: 200, pool_films: 200 }, kinds });
  return files;
}
