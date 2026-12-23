// Reader check for a synthetic site over HTTP (P2A-09 finding F6). Owner: 10 devops-security.
// Uses 08's engine (web/js/engine/store.js, search.js) unchanged, fetching from a running server (serve.py or the
// Pages URL), and checks the three flows 09 times: film page (pool film + neighbours, non-pool film), title search,
// synopsis (BM25) search with row titles.
//
//   python3 infra/pages/serve.py <site> --port 8741 &
//   node infra/pages/check_synth_reader.mjs http://127.0.0.1:8741/
// Exit 0 = every check passed. Prints one JSON line per check.
import { Store } from "../../web/js/engine/store.js";
import { bm25Progressive } from "../../web/js/engine/search.js";
import { maybeGunzip, decodeJson } from "../../web/js/engine/binfmt.js";

const base = new URL(process.argv[2] || "http://127.0.0.1:8741/");
const dataUrl = new URL("data/", base);
const fetchBytes = async (rel, { noCache } = {}) => {
  const r = await fetch(new URL(rel, dataUrl), noCache ? { cache: "no-store" } : {});
  return { status: r.status, bytes: r.ok ? new Uint8Array(await r.arrayBuffer()) : null };
};
let failed = 0;
const check = (name, ok, extra = {}) => {
  if (!ok) failed++;
  console.log(JSON.stringify({ check: name, ok: !!ok, ...extra }));
};

const store = new Store(fetchBytes);
const man = await store.loadManifest();
check("manifest loads (schema, kinds, format_version)", man.schema_version === 2 && man.kinds.titles, { build: man.build_id });

// Pick films from the first non-empty films shard: one pool film, one non-pool film, one with an overview.
const fix = await store.kindIndex("films");
const n0 = fix.hashes.findIndex((h) => h);
const shard = decodeJson(await maybeGunzip((await fetchBytes(store.shardPath("films", fix, n0, ".json.gz"))).bytes));
const pool = shard.find((r) => (fix.pool_tiers || []).includes(r.tr));
const nonpool = shard.find((r) => !(fix.pool_tiers || []).includes(r.tr));
const withX = shard.find((r) => (r.x || "").length >= 200);

const safe = async (f) => { try { return await f(); } catch (e) { return { error: String(e.message || e) }; } };
const fp = pool ? await safe(() => store.film(pool.id)) : null;
check("pool film record found in its id mod N shard", fp && pool && fp.id === pool.id, { id: pool && pool.id, shard: n0, err: fp && fp.error });
check("pool film is in the pool", !!(fp && !fp.error && await store.inPool(fp)));
const nb = pool ? await safe(() => store.neighbours(pool.id)) : null;
check("pool film has neighbours", Array.isArray(nb) ? nb.length > 0 : !!(nb && (nb.length || nb.ids)), { n: nb && nb.length });
const fn = nonpool ? await safe(() => store.film(nonpool.id)) : null;
check("non-pool film record found, not in pool", !!(fn && !fn.error && fn.id === nonpool.id && !(await store.inPool(fn))), { id: nonpool && nonpool.id, err: fn && fn.error });

const ts = await safe(() => store.titleSearch(withX.t));
const hits = (ts && (ts.results || ts.rows || ts)) || [];
check("title search finds the film by its title", Array.isArray(hits) && hits.some((h) => (h.id ?? h) === withX.id),
  { q: withX.t, hits: Array.isArray(hits) ? hits.length : null });

const words = withX.x.toLowerCase().match(/[a-z0-9]{6,}/g) || [];
const q = words.slice(0, 3).join(" ");
const res = (await safe(() => bm25Progressive(store, q, { limit: 20, now: () => Date.now() })));
const row = (res.rows || []).find((r) => r.id === withX.id);
check("synopsis search returns the film in the top 20", !!row, { q, scored: res.scored, failed: res.failed, err: res.error });
const titled = await Promise.all((res.rows || []).slice(0, 5).map((r) => safe(() => store.film(r.id))));
check("synopsis rows get titles from films records", titled.length > 0 && titled.every((f) => f && f.t), { rows: (res.rows || []).length });

// P2B kinds (backend.md 2.9), only when the build has them. Uses only kindIndex/shardPath (not 08's newer label
// helpers), so it checks the data format rather than the UI code: the pool film is in its labels and poollabels
// shard (id mod N) with the films record's t/y/l; the non-pool film is in labels with tr outside pool_tiers and
// absent from poollabels; labels carry no poster path; poollabels has exactly id,t,y,l.
const colShard = async (kind, id) => {
  const ix = await store.kindIndex(kind);
  const n = id % ix.shards;
  if (!ix.hashes[n]) return { ix, obj: null };
  return { ix, obj: decodeJson(await maybeGunzip((await fetchBytes(store.shardPath(kind, ix, n, ".json.gz"))).bytes)) };
};
const rowOf = (obj, id) => { const i = obj ? obj.id.indexOf(id) : -1; return i < 0 ? null : Object.fromEntries(Object.keys(obj).map((k) => [k, obj[k][i]])); };
if (man.kinds.labels) {
  const lp = await safe(() => colShard("labels", pool.id));
  const r = lp.obj && rowOf(lp.obj, pool.id);
  check("labels: pool film row in id mod N shard, same t/y/l, tr in pool_tiers",
    !!(r && r.t === pool.t && r.y === pool.y && r.l === pool.l && lp.ix.pool_tiers.includes(r.tr)), { err: lp.error });
  const ln = await safe(() => colShard("labels", nonpool.id));
  const rn = ln.obj && rowOf(ln.obj, nonpool.id);
  check("labels: non-pool film row, tr outside pool_tiers, p null", !!(rn && !ln.ix.pool_tiers.includes(rn.tr) && rn.p === null),
    { err: ln.error });
  check("cards kind absent with labels", !man.kinds.cards);
}
if (man.kinds.poollabels) {
  const pp = await safe(() => colShard("poollabels", pool.id));
  const r = pp.obj && rowOf(pp.obj, pool.id);
  check("poollabels: pool film row with films t/y/l, keys exactly id,t,y,l",
    !!(r && r.t === pool.t && r.y === pool.y && r.l === pool.l && Object.keys(pp.obj).join() === "id,t,y,l"), { err: pp.error });
  const pn = await safe(() => colShard("poollabels", nonpool.id));
  check("poollabels: non-pool film absent", !!(pn && !pn.error && !rowOf(pn.obj, nonpool.id)), { err: pn.error });
}

console.log(JSON.stringify({ passed: !failed, failed }));
process.exit(failed ? 1 : 0);
