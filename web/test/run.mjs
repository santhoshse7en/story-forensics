// Node tests for the browser engine (plain node >= 22, no packages).
//   node web/test/run.mjs [<data_build_dir>]
// Without a build dir it uses the newest data/site/*/manifest.json in the repo, if any.
// 1. tokenizer golden cases (03), 2. crc32, 3. binary parsers on synthetic shards (gzip and already-inflated),
// 4. manifest checks, 5. banned UI wording, 6. if a build exists: BM25 golden queries re-scored from the exported
// shards, neighbour lists and films records checked.

import { readFile, readdir, stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { tokenize } from "../js/engine/tokenizer.js";
import { crc32 } from "../js/engine/crc32.js";
import { parseNeighbourShard, neighboursOf, parseDocs, parseTermShard, maybeGunzip, isGzip } from "../js/engine/binfmt.js";
import { Store, checkManifest, searchTitles } from "../js/engine/store.js";
import { S, BANNED } from "../js/strings.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../..");
const golden = path.join(repo, "experiments/retrieval/p1s/golden");

let pass = 0, fail = 0;
function ok(cond, name, detail = "") {
  if (cond) pass++;
  else { fail++; console.log(`FAIL ${name}${detail ? ": " + detail : ""}`); }
}

// The UI sources (web/ui/*.js and web/ui/views/*.js), read once for the source checks in 3b-3f.
const uiDir = path.join(repo, "web/ui");
const uiFiles = {};
for (const dir of [uiDir, path.join(uiDir, "views")]) {
  for (const f of (await readdir(dir)).filter((x) => x.endsWith(".js"))) {
    uiFiles[path.relative(uiDir, path.join(dir, f))] = await readFile(path.join(dir, f), "utf8");
  }
}
const uiAll = Object.values(uiFiles).join("\n");
const uiCode = uiAll.split("\n").filter((l) => !/^\s*\/\//.test(l)).join("\n"); // without whole-line comments

// ---------- 1. tokenizer ----------
const tg = JSON.parse(await readFile(path.join(golden, "tokenizer_v1.json"), "utf8"));
for (const c of tg.cases) {
  const got = tokenize(c.input);
  ok(JSON.stringify(got) === JSON.stringify(c.expected), `tokenizer ${c.name}`, `${JSON.stringify(got)} != ${JSON.stringify(c.expected)}`);
}
const { STOPWORDS } = await import("../js/engine/tokenizer.js");
ok(JSON.stringify([...STOPWORDS].sort()) === JSON.stringify([...tg.stopwords].sort()), "stopword list equals golden");
console.log(`tokenizer: ${tg.cases.length} cases`);

// ---------- 2. crc32 (zlib.crc32 reference values) ----------
ok(crc32("") === 0, "crc32 empty");
ok(crc32("hello") === 0x3610a686, "crc32 hello");
ok(crc32("The quick brown fox jumps over the lazy dog") === 0x414fa339, "crc32 fox");

// ---------- 3. binary parsers on synthetic data ----------
function header(kind, fmt, flags, count, shard) {
  const b = new Uint8Array(16), dv = new DataView(b.buffer);
  b.set([0x53, 0x46, 0x44, 0x31]); b[4] = kind; b[5] = fmt; dv.setUint16(6, flags, true);
  dv.setUint32(8, count, true); dv.setUint32(12, shard, true);
  return [...b];
}
function u32(v) { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, v, true); return [...b]; }
function u16(v) { const b = new Uint8Array(2); new DataView(b.buffer).setUint16(0, v, true); return [...b]; }
function leb(v) { const o = []; do { let x = v & 0x7f; v = Math.floor(v / 128); if (v) x |= 0x80; o.push(x); } while (v); return o; }
async function gzip(u8) {
  const s = new Blob([u8]).stream().pipeThrough(new CompressionStream("gzip"));
  return new Uint8Array(await new Response(s).arrayBuffer());
}
{
  // neighbours: films 7 and 519 (both shard 7), src present
  const lists = { 7: [[519, 255, 3], [1031, 120, 4]], 519: [[7, 255, 1]] };
  const ids = [7, 519];
  const dirLen = 16 + 8 * ids.length;
  const body = [], dir = [];
  for (const id of ids) {
    dir.push(...u32(id), ...u32(dirLen + body.length));
    body.push(lists[id].length);
    for (const [n, s, f] of lists[id]) body.push(...u32(n), s, f);
  }
  const raw = new Uint8Array([...header(1, 1, 1, 2, 7), ...dir, ...body]);
  for (const bytes of [raw, await gzip(raw)]) {
    const u8 = await maybeGunzip(bytes);
    const sh = parseNeighbourShard(u8, 1);
    const n7 = neighboursOf(sh, 7);
    ok(n7 && n7.length === 2 && n7[0].id === 519 && n7[1].src === 4 && n7[1].rank === 2, "neighbours parse");
    ok(neighboursOf(sh, 8) === null, "neighbours missing film");
  }
  ok(isGzip(await gzip(raw)) && !isGzip(raw), "gzip magic check");
  let threw = false;
  try { parseNeighbourShard(new Uint8Array([...header(1, 2, 1, 0, 0)]), 1); } catch { threw = true; }
  ok(threw, "neighbours rejects newer format_version");
}
{
  const docs = new Uint8Array([...header(3, 1, 0, 2, 0), ...u32(5), ...u16(10), ...u32(9), ...u16(300)]);
  const d = parseDocs(docs, 1);
  ok(d.ids[1] === 9 && d.dl[1] === 300, "docs parse");
  const enc = new TextEncoder();
  const shard = new Uint8Array([...header(2, 1, 0, 2, 11),
    ...enc.encode("alpha"), 0, ...leb(2), ...leb(0), 3, ...leb(200), 1,
    ...enc.encode("beta"), 0, ...leb(1), ...leb(1), 255]);
  const t = parseTermShard(shard, 1);
  const a = t.terms.get("alpha");
  ok(a && a.df === 2 && a.docs[1] === 200 && a.tfs[0] === 3, "term shard parse (gaps)");
  ok(t.terms.get("beta").tfs[0] === 255, "term shard tf u8");

  // bm25 format 2 (backend.md 2.9): per term df, then df tmdb_id gaps, df u8 tf, df varint dl. Same postings as above,
  // mapped through the docs table (doc 0 -> 5 / dl 10, doc 200 -> 9 / dl 300 in a 2-doc toy), give the same scores.
  const shard2 = new Uint8Array([...header(2, 2, 0, 2, 11),
    ...enc.encode("alpha"), 0, ...leb(2), ...leb(5), ...leb(4), 3, 1, ...leb(10), ...leb(300),
    ...enc.encode("beta"), 0, ...leb(1), ...leb(9), 255, ...leb(300)]);
  for (const bytes of [shard2, await gzip(shard2)]) {
    const t2 = parseTermShard(await maybeGunzip(bytes), 2);
    const a2 = t2.terms.get("alpha");
    ok(a2 && a2.df === 2 && a2.ids[0] === 5 && a2.ids[1] === 9 && a2.tfs[0] === 3 && a2.tfs[1] === 1 && a2.dls[0] === 10 && a2.dls[1] === 300 && !("docs" in a2),
      "term shard format 2: ids from gaps, tf column, dl column");
    ok(t2.terms.get("beta").ids[0] === 9 && t2.terms.get("beta").tfs[0] === 255 && t2.terms.get("beta").dls[0] === 300, "term shard format 2: second term");
  }
  const thr = (fn) => { try { fn(); return null; } catch (e) { return e.message; } };
  ok(thr(() => parseTermShard(shard2, 1)) !== null, "term shard format 2 rejected by a format-1 reader");
  ok(/after the last term/.test(thr(() => parseTermShard(new Uint8Array([...shard2, 0]), 2)) || ""), "term shard format 2: trailing bytes rejected");
  ok(/truncated|unterminated/.test(thr(() => parseTermShard(shard2.subarray(0, shard2.length - 3), 2)) || ""), "term shard format 2: truncated file rejected");
  const zeroGap = new Uint8Array([...header(2, 2, 0, 1, 0), ...enc.encode("x"), 0, ...leb(2), ...leb(5), ...leb(0), 1, 1, ...leb(3), ...leb(3)]);
  ok(/strictly ascend/.test(thr(() => parseTermShard(zeroGap, 2)) || ""), "term shard format 2: a zero gap after the first id is rejected");
  {
    const { scoreBm25, scoreBm25Ids } = await import("../js/engine/bm25.js");
    // Toy corpus of 4 docs: ids 5, 9, 12, 40; dl 10, 300, 7, 25. Format 1 postings use doc positions.
    const docsT = { ids: Uint32Array.from([5, 9, 12, 40]), dl: Uint16Array.from([10, 300, 7, 25]) };
    const p1 = new Map([["alpha", { df: 3, docs: Uint32Array.from([0, 1, 3]), tfs: Uint8Array.from([3, 1, 2]) }],
      ["beta", { df: 2, docs: Uint32Array.from([1, 2]), tfs: Uint8Array.from([255, 1]) }]]);
    const p2 = new Map([...p1].map(([w, p]) => [w, { df: p.df, ids: Uint32Array.from(p.docs, (d) => docsT.ids[d]), tfs: p.tfs, dls: Uint32Array.from(p.docs, (d) => docsT.dl[d]) }]));
    const params = { N: 4, avgdl: 85.5, k1: 1.2, b: 0.75 };
    const r1 = scoreBm25(["alpha", "beta", "gamma"], p1, docsT, params, 10), r2 = scoreBm25Ids(["alpha", "beta", "gamma"], p2, params, 10);
    ok(JSON.stringify(r1) === JSON.stringify(r2) && r1.results.length === 4, "scoreBm25Ids (format 2) equals scoreBm25 (format 1) bit for bit, order and matched terms included", JSON.stringify(r2.results.map((x) => [x.id, x.score])));
    // Tie on score: tmdb_id ascending.
    const tie = new Map([["w", { df: 2, ids: Uint32Array.from([30, 7]), tfs: Uint8Array.from([1, 1]), dls: Uint32Array.from([5, 5]) }]]);
    ok(scoreBm25Ids(["w"], tie, { N: 10, avgdl: 5, k1: 1.2, b: 0.75 }).results.map((x) => x.id).join() === "7,30", "scoreBm25Ids ties: tmdb_id ascending");
  }
}

// ---------- 3a. label shards (labels, poollabels; backend.md 2.9) ----------
{
  const { buildLabelShard, labelRow } = await import("../js/engine/store.js");
  const lab = buildLabelShard("labels", 3, { id: [3, 87, 171], t: ["A", "B", "C"], y: [1999, null, 2001], l: ["en", "fr", null], p: ["/a.jpg", null, "/c.png"], tr: ["dense", "none", "lexical"] });
  const ix = { pool_tiers: ["dense", "dense_dna"] };
  const r0 = labelRow(lab, lab.pos.get(3), ix), r1 = labelRow(lab, lab.pos.get(87), ix);
  ok(r0.t === "A" && r0.y === 1999 && r0.l === "en" && r0.p === "/a.jpg" && r0.tr === "dense" && r0.pool === true, "labels row: columns at one index, pool from pool_tiers");
  ok(r1.y === null && r1.p === null && r1.pool === false, "labels row: null year / poster, tier none outside the pool");
  ok(labelRow(lab, lab.pos.get(4), ix) === null, "labels row: id not in the shard -> null");
  const pl = buildLabelShard("poollabels", 0, { id: [21, 42], t: ["X", "Y"], y: [2000, 2001], l: ["en", "hi"] });
  const pr = labelRow(pl, pl.pos.get(42), {});
  ok(pr.t === "Y" && pr.l === "hi" && pr.pool === true && !("p" in pr) && !("tr" in pr), "poollabels row: t, y, l only; every row is a pool film");
  let bad = null;
  try { buildLabelShard("labels", 0, { id: [1, 2], t: ["a"], y: [1, 2], l: ["en", "en"], p: [null, null], tr: ["dense", "dense"] }); } catch (e) { bad = e.message; }
  ok(/not aligned/.test(bad || ""), "labels shard with a short column is rejected");
  bad = null;
  try { buildLabelShard("labels", 0, { id: [1], t: ["a"], y: [1], l: ["en"] }); } catch (e) { bad = e.message; }
  ok(/column p/.test(bad || ""), "labels shard without the p column is rejected");
}

// ---------- 3a2. a label shard that did not load is marked; a record without year or language is not (06 U3) ----------
{
  const { withLabels } = await import("../js/engine/search.js");
  const { titleNeighbourRows } = await import("../js/engine/pages.js");
  for (const [name, bad] of [["network error", () => { throw new TypeError("Failed to fetch"); }], ["HTTP 404", () => ({ status: 404, bytes: null })], ["HTTP 503", () => ({ status: 503, bytes: null })]]) {
    let broken = true;
    const files = { "manifest.json": { schema_version: 2, build_id: "x", kinds: { films: { format_version: 3 }, neighbours: { format_version: 1 }, bm25: { format_version: 2 }, titles: { format_version: 1 }, labels: { format_version: 1 }, poollabels: { format_version: 1, index: "pl/index.json" } } },
      "pl/index.json": { format_version: 1, shards: 2, hashes: ["h", "h"] },
      "pl/0.h.json.gz": { id: [2, 4], t: ["Two", "Four"], y: [1990, null], l: ["en", null] },
      "pl/1.h.json.gz": { id: [3], t: ["Three"], y: [1991], l: ["fr"] } };
    const store = new Store(async (rel) => (rel === "pl/1.h.json.gz" && broken ? bad() : { status: 200, bytes: new TextEncoder().encode(JSON.stringify(files[rel])) }), { sleep: async () => {} });
    await store.loadManifest();
    const rows = await withLabels(store, "poollabels", [{ id: 2, rank: 1 }, { id: 4, rank: 2 }, { id: 3, rank: 3 }]).catch((e) => e);
    ok(Array.isArray(rows) && rows[2].labelFailed === true && rows[2].t === null && rows[2].rank === 3, `withLabels, ${name}: the row of a failed shard has labelFailed`, String(rows));
    ok(Array.isArray(rows) && rows[1].t === "Four" && rows[1].y === null && rows[1].l === null && !("labelFailed" in rows[0]) && !("labelFailed" in rows[1]), `withLabels, ${name}: a record without year and language is not marked failed`);
    broken = false;
    const again = Array.isArray(rows) ? await titleNeighbourRows(store, rows) : [];
    ok(again.length === 3 && again[2].t === "Three" && again[2].rank === 3 && !("labelFailed" in again[2]) && again[0] === rows[0], `titleNeighbourRows after ${name}: reads failed rows again, leaves the others`);
  }
}

// ---------- 3a3. film page: the neighbours shard is requested when the films shard's answer begins ----------
{
  const { filmPage } = await import("../js/engine/pages.js");
  const NB = "nb/0.h.bin.gz", FILMS = "films/0.h.json.gz";
  // Films 1, 2 (pool) and 3 (outside). Films 1 and 2 have the list [2] / [1].
  const nbShard = new Uint8Array([...header(1, 1, 1, 2, 0), ...u32(1), ...u32(32), ...u32(2), ...u32(39), 1, ...u32(2), 200, 1, 1, ...u32(1), 200, 1]);
  const ix = (o) => ({ format_version: 1, shards: 1, hashes: ["h"], ...o });
  const J = { "manifest.json": { schema_version: 2, build_id: "e", kinds: { films: { format_version: 3, index: "films/i.json" }, neighbours: { format_version: 1, index: "nb/i.json" }, bm25: { format_version: 2 }, titles: { format_version: 1 }, labels: { format_version: 1, index: "lb/i.json" }, poollabels: { format_version: 1, index: "pl/i.json" } } },
    "films/i.json": ix({ format_version: 3, shards: 2, hashes: ["h", "h"], pool_tiers: ["dense"] }), "nb/i.json": ix(), "pl/i.json": ix(), "pl/0.h.json.gz": { id: [1, 2], t: ["One", "Two"], y: [2001, 2002], l: ["en", "en"] },
    [FILMS]: [{ id: 2, t: "Two", tr: "dense" }], "films/1.h.json.gz": [{ id: 1, t: "One", tr: "dense" }, { id: 3, t: "Three", tr: "none" }] };
  // nb(n, signal): behaviour of the n-th neighbours request; undefined = a normal answer. body: waits before a films body.
  const mk = async ({ nb = () => {}, body = () => {}, headers = true } = {}) => {
    const log = [], aborted = [];
    const store = new Store(async (rel, { onHeaders, signal } = {}) => {
      log.push(rel);
      if (rel.startsWith("films/") && rel !== "films/i.json") { if (headers && onHeaders) onHeaders(); await tick(); log.push(`body ${rel}`); await body(rel); }
      if (rel === NB) {
        if (signal) signal.addEventListener("abort", () => aborted.push(rel));
        const r = await nb(log.filter((x) => x === NB).length, signal);
        if (r) return r;
        return { status: 200, bytes: nbShard };
      }
      return { status: 200, bytes: new TextEncoder().encode(JSON.stringify(J[rel])) };
    }, { sleep: async () => {} });
    await store.loadManifest();
    return { store, log, aborted, n: () => log.filter((x) => x === NB).length };
  };
  const tick = () => new Promise((r) => setTimeout(r, 5));
  const untilAbort = (signal) => new Promise((_, no) => { if (signal) signal.addEventListener("abort", () => no(new DOMException("stopped", "AbortError"))); });
  const isGood = (r) => r && r.pool === true && r.neighbours.length === 1 && typeof r.neighbours[0].t === "string";
  const unhandled = []; const onU = (e) => unhandled.push(e); process.on("unhandledRejection", onU);
  {
    const { store, log, n } = await mk();
    const r = await filmPage(store, 1);
    ok(isGood(r) && n() === 1 && log.indexOf(NB) > log.indexOf("films/1.h.json.gz") && log.indexOf(NB) < log.indexOf("body films/1.h.json.gz"), "pool page: neighbours requested once, after the films answer begins and before its body is in", log.join());
  }
  {
    const { store, n } = await mk({ headers: false });
    ok(isGood(await filmPage(store, 1)) && n() === 1, "a fetcher without onHeaders: neighbours read after the record, as before");
  }
  for (const [name, nb] of [["never answers", (_n, s) => untilAbort(s)], ["network error", () => { throw new TypeError("reset"); }], ["HTTP 404", () => ({ status: 404, bytes: null })], ["bad bytes", () => ({ status: 200, bytes: new Uint8Array([1, 2]) })]]) {
    const { store, log } = await mk({ nb });
    const r = await Promise.race([filmPage(store, 3), new Promise((ok2) => setTimeout(() => ok2(null), 500))]);
    await tick();
    ok(r && r.pool === false && r.film.t === "Three" && r.neighbours === null && log.filter((x) => x === "manifest.json").length === 1, `page outside the pool, early neighbours request ${name}: page complete, no manifest refetch`);
  }
  {
    const { store, aborted, n } = await mk({ nb: (_n, s) => untilAbort(s) });
    await filmPage(store, 3); await tick();
    ok(aborted.length === 1 && n() === 1 && store.early.size === 0 && !store.files.has(NB), "page outside the pool: the early request is stopped, nothing is left behind");
  }
  {
    // Early request fails (3 attempts) while the films body is still loading: the page then asks again.
    const { store, n } = await mk({ nb: (k) => { if (k <= 3) throw new TypeError("reset"); }, body: () => new Promise((r) => setTimeout(r, 30)) });
    ok(isGood(await filmPage(store, 1)) && n() === 4, "pool page: a failed early request is dropped and the shard is read again", `${n()}`);
  }
  {
    const { store, log } = await mk({ nb: () => ({ status: 404, bytes: null }) });
    const e = await filmPage(store, 1).catch((x) => x);
    ok(e && e.status === 404 && log.filter((x) => x === "manifest.json").length === 2, "pool page: a neighbours 404 still refetches the manifest once, then fails the page");
  }
  for (const [name, order] of [["pool film asks first", [2, 3]], ["film outside the pool is known first", [3, 2]]]) {
    // Compare page: films 2 (pool) and 3 (outside) share one neighbours shard; the first record known differs.
    const slow = order[0] === 2 ? "films/1.h.json.gz" : FILMS;
    const { store } = await mk({ nb: (_n, s) => Promise.race([untilAbort(s), new Promise((r) => setTimeout(r, 60))]), body: (rel) => (rel === slow ? new Promise((r) => setTimeout(r, 25)) : null) });
    const [a, b] = await Promise.all(order.map((id) => filmPage(store, id))).then((r) => (order[0] === 2 ? r : r.reverse())).catch((e) => [e, e]);
    ok(isGood(a) && b.pool === false, `two pages sharing one neighbours shard, ${name}: stopping one request does not break the other`, String(a && a.message));
  }
  await tick(); process.off("unhandledRejection", onU);
  ok(unhandled.length === 0, "early neighbours: no unhandled rejection", String(unhandled[0]));
}

// ---------- 3b. render-list compaction (bug: a null in renderFilm output showed as the text "null") ----------
{
  const { compact } = await import("../js/util.js");
  const out = compact(["a", null, undefined, false, ["b", null, ["c"]], 0, ""]);
  ok(JSON.stringify(out) === JSON.stringify(["a", "b", "c", 0, ""]), "compact drops null/undefined/false, keeps 0 and ''");
  // The UI builds nodes with dom.js h(), whose append skips null / undefined / false / "", so a missing part never
  // shows as the text "null". A spread straight into replaceChildren/append would bypass that.
  ok(/if \(kid == null \|\| kid === false \|\| kid === ""\) continue;/.test(uiFiles["dom.js"]), "dom.js h() drops null/undefined/false children");
  const raw = uiAll.match(/(replaceChildren|\.append|\.prepend)\(\.\.\.(?!compact\()[^)]*\)/g) || [];
  ok(raw.length === 0, "no replaceChildren/append(...list) in web/ui bypasses h() or compact()", raw.join("; "));
}

// ---------- 3c. poster URL builder (util.js): only validated TMDB paths become URLs ----------
{
  const { posterUrl, posterSrcset, posterPath } = await import("../js/util.js");
  ok(posterUrl("/kJYUAP0K3bqlgXqqv8u6MCVwAJF.jpg") === "https://image.tmdb.org/t/p/w342/kJYUAP0K3bqlgXqqv8u6MCVwAJF.jpg", "poster url default w342");
  ok(posterUrl("/a_b-C9.png", "w92") === "https://image.tmdb.org/t/p/w92/a_b-C9.png", "poster url png w92");
  ok(posterSrcset("/abc.jpg") === "https://image.tmdb.org/t/p/w185/abc.jpg 185w, https://image.tmdb.org/t/p/w342/abc.jpg 342w, https://image.tmdb.org/t/p/w500/abc.jpg 500w", "poster srcset");
  ok(posterUrl("/abc.jpg", "original") === null, "poster url rejects unknown size");
  const bad = [undefined, null, "", 42, {}, ["/a.jpg"], "abc.jpg", "/abc.gif", "/abc.jpeg", "/abc.JPG", "//evil.example/a.jpg",
    "/../a.jpg", "/a/b.jpg", "/a.jpg?x=1", "/a.jpg#f", "/a b.jpg", "/a.jpg\n", "/a.jpg ", " /a.jpg", "/.jpg",
    "https://image.tmdb.org/t/p/w342/a.jpg", "/a%2F.jpg", "/a.jpg/", "javascript:alert(1)//.jpg", "/\u00e9.jpg"];
  for (const b of bad) {
    ok(posterUrl(b) === null && posterSrcset(b) === null && posterPath(b) === null, `poster rejects ${JSON.stringify(b)}`);
  }
  for (const [f, src] of Object.entries(uiFiles)) ok(!/image\.tmdb\.org|\/t\/p\//.test(src), `web/ui/${f} builds no image URL itself (only util.js does)`);
  ok(/import \{ posterPath \} from "\.\.\/js\/util\.js";/.test(uiFiles["data.js"]) && /return posterPath\(p\);/.test(uiFiles["data.js"]),
    "data.js posterPathFor validates with util.js posterPath");
  for (const [f, src] of Object.entries(uiFiles)) ok(!/wsrv\.nl\/|url=image/.test(src), `web/ui/${f} builds no wsrv.nl URL itself (only util.js does)`);
  ok(/import \{ foundByLabels, posterSource \} from "\.\.\/js\/util\.js";/.test(uiFiles["components.js"]) &&
    /posterSource\(\)\.load\(path, want, \{/.test(uiFiles["components.js"]) &&
    /set: \(u\) => img\.setAttribute\("src", u\)/.test(uiFiles["components.js"]) && /remove: \(\) => img\.remove\(\)/.test(uiFiles["components.js"]) &&
    /alive: \(\) => img\.isConnected/.test(uiFiles["components.js"]) &&
    /addEventListener\("load", \(\) => \{\s*ctl\.loaded\(cur\(\)\);/.test(uiFiles["components.js"]) &&
    /addEventListener\("error", \(\) => ctl\.failed\(cur\(\)\)\);/.test(uiFiles["components.js"]) &&
    /whenVisible\(img, \(\) => ctl\.start\(\)\);/.test(uiFiles["components.js"]) &&
    /state: \(st\) => box\.setAttribute\("data-poster-state", st\)/.test(uiFiles["components.js"]) &&
    /timeout: \(\) => markPosterTimeout\(path, want\)/.test(uiFiles["components.js"]) &&
    /performance\.mark\("sf:poster-timeout"/.test(uiFiles["components.js"]) &&
    !/setTimeout\([^)]*ctl|POSTER_TIMEOUT_MS|sf-poster-fallback/.test(uiFiles["components.js"]),
    "components.js poster(): posterSource().load drives src/remove/state; load/error feed it; timer starts when visible; timeout -> data-poster-state + mark sf:poster-timeout; no timing logic of its own");
  const imgs = uiAll.match(/h\("img", \{.*$/gm) || [];
  ok(imgs.length >= 1 && imgs.every((a) => /loading: "lazy"/.test(a) && /referrerpolicy: "no-referrer"/.test(a)),
    "every img the views create is lazy and no-referrer", `${imgs.length} img calls`);
  ok(!/createElement\("img"\)|new Image\(|innerHTML|insertAdjacentHTML|outerHTML/.test(uiCode), "no img or HTML built outside h()");
}

// ---------- 3c2. poster source (owner decisions 2026-12-23): TMDB only by default; proxy fallback behind a flag ----------
{
  const { posterUrl, posterFallbackUrl, createPosterSource, posterSource, POSTER_TIMEOUT_MS, POSTER_TIMEOUTS_TO_SWITCH,
    POSTER_PROXY_ENABLED: utilFlag } = await import("../js/util.js");
  const { POSTER_PROXY_ENABLED, POSTER_PROXY_BASE } = await import("../js/poster-proxy.js");
  const P = "/gix9thDBXfjJ8M7rYbihqbQGBcP.jpg";
  const tm = "https://image.tmdb.org/t/p/w342" + P;
  const fb = "https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw342%2Fgix9thDBXfjJ8M7rYbihqbQGBcP.jpg";
  const isProxy = (u) => typeof u === "string" && /wsrv|weserv|url=image/i.test(u);

  // The flag: off, one module, one literal line.
  ok(POSTER_PROXY_ENABLED === false && utilFlag === false, "POSTER_PROXY_ENABLED is false (poster-proxy.js, re-exported by util.js)");
  const proxySrc = await readFile(path.join(repo, "web/js/poster-proxy.js"), "utf8");
  ok((proxySrc.match(/POSTER_PROXY_ENABLED\s*=(?!=)/g) || []).length === 1 && /^export const POSTER_PROXY_ENABLED = false;$/m.test(proxySrc),
    "poster-proxy.js has exactly one assignment: export const POSTER_PROXY_ENABLED = false;");

  // Source scan of every shipped web/ file (no tests, no fonts).
  const shipped = {};
  const walk = async (d) => {
    for (const e of await readdir(d, { withFileTypes: true })) {
      const full = path.join(d, e.name), rel = path.relative(path.join(repo, "web"), full);
      if (e.isDirectory()) { if (!["test", "fonts"].includes(e.name) && !e.name.startsWith(".")) await walk(full); continue; }
      if (/\.(js|html|css|json|svg|webmanifest|txt)$/.test(e.name)) shipped[rel] = await readFile(full, "utf8");
    }
  };
  await walk(path.join(repo, "web"));
  ok(Object.keys(shipped).includes("js/util.js") && Object.keys(shipped).includes("index.html"), "shipped-file scan sees web/js and index.html", Object.keys(shipped).length);
  const wsrvFiles = Object.entries(shipped).filter(([, s]) => /wsrv/i.test(s)).map(([f]) => f);
  ok(JSON.stringify(wsrvFiles) === JSON.stringify(["js/poster-proxy.js"]), "the only shipped file naming wsrv.nl is js/poster-proxy.js", wsrvFiles.join(", "));
  const assigns = Object.entries(shipped).filter(([f, s]) => f !== "js/poster-proxy.js" && /POSTER_PROXY_ENABLED\s*=(?!=)/.test(s)).map(([f]) => f);
  ok(assigns.length === 0, "no other shipped file assigns POSTER_PROXY_ENABLED", assigns.join(", "));
  const importers = Object.entries(shipped).filter(([, s]) => /from\s+"[^"]*poster-proxy\.js"|import\(\s*"[^"]*poster-proxy\.js"/.test(s)).map(([f]) => f);
  ok(JSON.stringify(importers) === JSON.stringify(["js/util.js"]), "only util.js imports poster-proxy.js", importers.join(", "));
  // index.html may name it only as a modulepreload hint (fetch early; the flag is still read through util.js).
  const named = Object.entries(shipped).filter(([f, s]) => f !== "js/util.js" && f !== "js/poster-proxy.js" && /poster-proxy\.js/.test(s.replace(/<link rel="modulepreload" fetchpriority="low" href="js\/poster-proxy\.js">/g, ""))).map(([f]) => f);
  ok(named.length === 0, "no other shipped file names poster-proxy.js (index.html: modulepreload hint only)", named.join(", "));
  const callers = Object.entries(shipped).flatMap(([f, s]) => (s.match(/createPosterSource\([^)]*\)/g) || []).map((c) => `${f}: ${c}`));
  ok(callers.length === 2 && callers.every((c) => /createPosterSource\((storage, opts = \{\}|st)\)$/.test(c)),
    "shipped code never passes options to createPosterSource (opts.proxy is for tests only)", callers.join("; "));
  ok(/if \(POSTER_PROXY_ENABLED\) \{ try \{ st = globalThis\.sessionStorage/.test(shipped["js/util.js"]), "posterSource() reads sessionStorage only when the flag is on");

  // Proxy URL builder (kept, used only when the flag is on).
  ok(POSTER_PROXY_BASE === "https://wsrv.nl/?url=", "proxy base");
  ok(posterFallbackUrl(P, "w342") === fb && posterFallbackUrl(P) === fb, "proxy url: no scheme in url=, slashes encoded", posterFallbackUrl(P, "w342"));
  ok(posterFallbackUrl("/a_b-C9.png", "w92") === "https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw92%2Fa_b-C9.png", "proxy url png w92");
  ok(decodeURIComponent(fb.slice(POSTER_PROXY_BASE.length)) === tm.replace("https://", ""), "proxy url decodes to the TMDB url without scheme");
  ok(posterFallbackUrl(P, "original") === null, "proxy url rejects unknown size");
  for (const b of [undefined, null, "", 42, "abc.jpg", "/abc.gif", "//evil.example/a.jpg", "/../a.jpg", "/a/b.jpg", "/a.jpg?x=1",
    "/a.jpg&url=evil.example", "/a.jpg#f", "/a b.jpg", "/a%2F.jpg", "https://image.tmdb.org/t/p/w342/a.jpg", "javascript:alert(1)//.jpg"]) {
    ok(posterFallbackUrl(b) === null, `proxy url rejects ${JSON.stringify(b)}`);
  }

  // Fakes: sessionStorage (counts every access), clock, img sink.
  const mem = (init = {}) => { const m = new Map(Object.entries(init)); const s = { calls: 0, getItem: (k) => { s.calls++; return m.has(k) ? m.get(k) : null; }, setItem: (k, v) => { s.calls++; m.set(k, String(v)); }, m }; return s; };
  const clock = () => {
    let id = 0; const pending = new Map();
    return {
      setTimer: (fn, ms) => { pending.set(++id, { fn, ms }); return id; },
      clearTimer: (t) => { pending.delete(t); },
      fire() { const all = [...pending.entries()]; pending.clear(); for (const [, t] of all) t.fn(); return all.length; },
      get size() { return pending.size; }, pending,
    };
  };
  const sink = () => {
    const s = { url: null, sets: [], removed: false, attached: true, timeouts: 0, states: [],
      set: (u) => { s.url = u; s.sets.push(u); }, remove: () => { s.removed = true; }, alive: () => s.attached,
      timeout: () => { s.timeouts++; }, state: (x) => { s.states.push(x); } };
    return s;
  };
  const A = "/aaa.jpg", B = "/bbb.jpg", Cp = "/ccc.jpg";
  const tmU = (p) => posterUrl(p, "w342"), fbU = (p) => posterFallbackUrl(p, "w342");
  ok(POSTER_TIMEOUT_MS === 4000 && POSTER_TIMEOUTS_TO_SWITCH === 2, "timer constants: 4,000 ms, 2 consecutive timeouts (proxy on)");

  // ---- default source (flag off): no proxy URL for any path / size / failure sequence ----
  {
    const paths = [P, A, "/a_b-C9.png", "/x.jpg?q", "//evil/a.jpg", null, undefined, 42];
    const sizes = ["w92", "w185", "w342", "w500", "original", undefined];
    const seqs = [[], ["start"], ["start", "fire"], ["start", "fire", "fail"], ["start", "fire", "load"], ["start", "fail"],
      ["fail"], ["start", "fire", "fail", "fire"], ["start", "dispose", "fire"], ["start", "detach", "fire"], ["start", "fail", "fail"]];
    let seen = 0, bad = [];
    for (const storage of [null, mem(), mem({ "sf-poster-fallback": "1" })]) {
      const ck = clock(), s = createPosterSource(storage, { setTimer: ck.setTimer, clearTimer: ck.clearTimer });
      for (const p of paths) for (const z of sizes) {
        const urls = [s.src(p, z), s.next(p, z, s.src(p, z)), s.next(p, z, posterFallbackUrl(p, z)), s.next(p, z, tmU(p))];
        for (const seq of seqs) {
          const k = sink(), c = s.load(p, z, k);
          if (!c) continue;
          urls.push(c.url);
          for (const step of seq) {
            if (step === "start") c.start(); else if (step === "fire") ck.fire(); else if (step === "fail") c.failed(c.url);
            else if (step === "load") c.loaded(c.url); else if (step === "dispose") c.dispose(); else if (step === "detach") k.attached = false;
            urls.push(c.url, ...k.sets);
          }
        }
        for (const u of urls) { seen++; if (isProxy(u)) bad.push(`${p} ${z} ${u}`); }
      }
      ok(s.viaFallback === false && s.proxy === false, "default source: never switches the session");
      if (storage) ok(storage.calls === 0, "default source: sessionStorage never read or written", storage.calls);
    }
    ok(bad.length === 0 && seen > 1000, `default source: no proxy URL in ${seen} generated URLs`, bad.slice(0, 3).join("; "));
    ok(posterSource() === posterSource() && posterSource().proxy === false && posterSource().src(P) === tm, "posterSource(): one session-wide instance, proxy off, TMDB");
    ok(posterSource().next(P, "w342", tm) === null && posterSource().viaFallback === false, "posterSource(): TMDB error -> nothing else to try");
  }

  // ---- flag off: TMDB loading, title-card fallback, timer ----
  {
    const ck = clock(), s = createPosterSource(mem(), ck), k = sink();
    const c = s.load(A, "w342", k);
    ok(c.url === tmU(A) && c.state === "tmdb" && ck.size === 0, "off: TMDB url first; timer not started at creation (lazy img)");
    c.start(); c.start();
    ok(ck.size === 1 && [...ck.pending.values()][0].ms === 4000, "off: start() arms one 4,000 ms timer");
    c.loaded(tmU(A));
    ok(c.state === "done" && ck.size === 0 && k.sets.length === 0 && k.timeouts === 0, "off: TMDB load -> done, timer cleared, src untouched");
    ok(JSON.stringify(k.states) === '["done"]', "off: state callback on load", JSON.stringify(k.states));
  }
  {
    const ck = clock(), s = createPosterSource(mem(), ck), k = sink();
    const c = s.load(A, "w342", k); c.start(); c.failed(tmU(A));
    ok(c.state === "gone" && k.removed && ck.size === 0 && k.sets.length === 0, "off: TMDB error -> img removed (title card stays), timer cleared, no retry");
    ok(s.viaFallback === false && s.src(B, "w342") === tmU(B), "off: a TMDB error switches nothing; next poster still TMDB");
  }
  {
    const ck = clock(), s = createPosterSource(mem(), ck), k = sink();
    const c = s.load(A, "w342", k); c.start(); ck.fire();
    ok(c.state === "slow" && k.timeouts === 1 && k.sets.length === 0 && !k.removed && c.url === tmU(A), "off: timeout -> state slow, timeout recorded, load not cut off");
    ok(JSON.stringify(k.states) === '["slow"]' && ck.size === 0, "off: timeout reports 'slow' once, no new timer");
    c.start();
    ok(ck.size === 0, "off: start() in slow arms nothing");
    c.loaded(tmU(A));
    ok(c.state === "done" && k.sets.length === 0, "off: late TMDB load after the timeout still shows (done)");
    ok(s.viaFallback === false && s.consecutiveTimeouts === 0, "off: timeout counts nothing, no session switch");
  }
  {
    const ck = clock(), s = createPosterSource(mem(), ck), k = sink();
    const c = s.load(A, "w342", k); c.start(); ck.fire(); c.failed(tmU(A));
    ok(c.state === "gone" && k.removed && k.sets.length === 0, "off: TMDB error after the timeout -> img removed, card stays");
  }
  {
    const ck = clock(), s = createPosterSource(mem(), ck);
    for (const p of [A, B, Cp, "/ddd.jpg", "/eee.jpg"]) { const c = s.load(p, "w342", sink()); c.start(); ck.fire(); }
    ok(s.viaFallback === false && s.src("/fff.jpg", "w342") === tmU("/fff.jpg"), "off: many timeouts in a row switch nothing");
  }
  {
    const ck = clock(), s = createPosterSource(mem(), ck);
    const k1 = sink(), c1 = s.load(A, "w342", k1); c1.start(); c1.dispose();
    ok(ck.size === 0 && c1.state === "gone" && k1.timeouts === 0, "off: timer cleared on dispose (img removed)");
    const k2 = sink(), c2 = s.load(B, "w342", k2); c2.start(); k2.attached = false; ck.fire();
    ok(c2.state === "gone" && k2.timeouts === 0 && k2.sets.length === 0, "off: img no longer in the page when the timer fires -> no timeout recorded");
    const k3 = sink(), c3 = s.load(Cp, "w342", k3); c3.start(); ck.fire(); c3.dispose();
    ok(c3.state === "gone" && !k3.removed, "off: dispose while slow -> gone");
    ok(s.load("/x.jpg?q", "w342", sink()) === null, "off: invalid path -> no controller");
  }
  {
    const s = createPosterSource(null, { timeoutMs: 5 }), k = sink(), c = s.load(A, "w342", k); c.start();
    await new Promise((r) => setTimeout(r, 30));
    ok(c.state === "slow" && k.timeouts === 1 && k.sets.length === 0, "off: real setTimeout path marks slow after timeoutMs");
  }

  // ---- flag forced on (tests only): the kept proxy fallback still works ----
  const on = (st, ck = {}) => createPosterSource(st, { ...ck, proxy: true });
  {
    const st = mem(), s1 = on(st);
    ok(s1.proxy === true && s1.viaFallback === false && s1.src(P, "w342") === tm, "on: TMDB first");
    ok(s1.next(P, "w342", tm) === fb, "on: TMDB error -> same image via proxy");
    ok(s1.viaFallback === true && st.getItem("sf-poster-fallback") === "1", "on: first failure sets the session flag");
    ok(s1.src("/other.jpg", "w185") === posterFallbackUrl("/other.jpg", "w185"), "on: later posters go straight to the proxy");
    ok(s1.next(P, "w342", fb) === null, "on: proxy error -> nothing left");
    ok(s1.next(P, "w342", "https://elsewhere.example/x.jpg") === null, "on: unknown failed url -> no retry");
    ok(s1.src("/a.jpg?x", "w342") === null && s1.next("/a.jpg?x", "w342", tm) === null, "on: invalid path never builds a url");
    ok(on(st).src(P, "w342") === fb, "on: flag read back from sessionStorage");
    const throwing = { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); } };
    const s3 = on(throwing);
    ok(s3.src(P) === tm && s3.next(P, "w342", tm) === fb && s3.src(P) === fb, "on: works in memory when storage throws");
  }
  {
    const st = mem(), ck = clock(), s = on(st, ck), k = sink();
    const c = s.load(A, "w342", k); c.start(); ck.fire();
    ok(k.url === fbU(A) && c.state === "fallback" && k.timeouts === 1, "on: timeout switches that img to the proxy");
    ok(s.viaFallback === false && s.consecutiveTimeouts === 1 && s.src(B, "w342") === tmU(B), "on: one timeout does not switch the session");
    c.loaded(tmU(A));
    ok(c.state === "fallback", "on: late TMDB answer after the switch is ignored");
    c.loaded(fbU(A));
    ok(c.state === "done", "on: proxy copy loads");
  }
  {
    const st = mem(), ck = clock(), s = on(st, ck);
    const c1 = s.load(A, "w342", sink()), c2 = s.load(B, "w342", sink());
    c1.start(); ck.fire(); c2.start(); ck.fire();
    ok(s.viaFallback === true && st.getItem("sf-poster-fallback") === "1", "on: two consecutive timeouts set the session flag");
    const c3 = s.load(Cp, "w342", sink()); c3.start();
    ok(c3.url === fbU(Cp) && c3.state === "fallback" && ck.size === 0, "on: after the switch, straight to the proxy, no timer");
  }
  {
    const st = mem(), ck = clock(), s = on(st, ck);
    s.load(A, "w342", sink()).start(); ck.fire();
    const c2 = s.load(B, "w342", sink()); c2.start(); c2.loaded(tmU(B));
    ok(s.consecutiveTimeouts === 0, "on: TMDB load resets the timeout count");
    s.load(Cp, "w342", sink()).start(); ck.fire();
    ok(s.viaFallback === false, "on: timeout, success, timeout does not switch");
  }
  {
    const st = mem(), ck = clock(), s = on(st, ck), k = sink();
    const c = s.load(A, "w342", k); c.start(); c.failed(tmU(A));
    ok(ck.size === 0 && k.url === fbU(A) && s.viaFallback === true, "on: real TMDB error retries via the proxy and switches");
    c.failed(fbU(A));
    ok(k.removed === true && c.state === "gone", "on: proxy failure -> img removed, title card stays");
  }
  ok(posterUrl(P) === tm, "primary url unchanged");
}

// ---------- 3d. B1: retry transient network errors, never HTTP statuses; share in-flight requests (net.js) ----------
{
  const { resilientFetcher, RETRY_DELAYS_MS, isRetryableFetchError } = await import("../js/engine/net.js");
  ok(JSON.stringify(RETRY_DELAYS_MS) === "[100,300]", "retry delays 100 ms, 300 ms");
  const okRes = { status: 200, bytes: new Uint8Array([1]) };
  const mk = (behaviour) => {
    const log = { calls: 0, slept: [] };
    const f = resilientFetcher(async (rel, opts) => { log.calls++; return behaviour(log.calls, rel, opts); },
      { sleep: async (ms) => { log.slept.push(ms); } });
    return { f, log };
  };
  {
    const { f, log } = mk((n) => { if (n <= 2) throw new TypeError("Failed to fetch"); return okRes; });
    const r = await f("bm25/01.x.bin.gz").catch((e) => e);
    ok(r === okRes && log.calls === 3 && JSON.stringify(log.slept) === "[100,300]", "network error x2 then success: 3 attempts, backoff 100/300",
      `${log.calls} ${log.slept}`);
  }
  {
    const { f, log } = mk(() => { throw new TypeError("net::ERR_CONNECTION_RESET"); });
    let err = null; try { await f("a"); } catch (e) { err = e; }
    ok(err instanceof TypeError && log.calls === 3 && log.slept.length === 2, "network error x3: gives up after 2 retries and rethrows", `${log.calls}`);
  }
  {
    const { f, log } = mk(() => ({ status: 404, bytes: null }));
    const r = await f("a");
    ok(r.status === 404 && log.calls === 1 && log.slept.length === 0, "HTTP 404 is returned once, not retried");
  }
  {
    const { f, log } = mk(() => ({ status: 503, bytes: null }));
    const r = await f("a");
    ok(r.status === 503 && log.calls === 1, "HTTP 5xx status is returned, not retried");
  }
  for (const [name, err] of [["AbortError", Object.assign(new Error("aborted"), { name: "AbortError" })],
    ["error with status", Object.assign(new Error("x"), { status: 404 })],
    ["format error", Object.assign(new Error("x"), { code: "format" })],
    ["unsupported format", Object.assign(new Error("x"), { code: "unsupported_format" })]]) {
    const { f, log } = mk(() => { throw err; });
    let got = null; try { await f("a"); } catch (e) { got = e; }
    ok(got === err && log.calls === 1, `${name} is not retried`);
    ok(!isRetryableFetchError(err), `${name} classed as not retryable`);
  }
  ok(isRetryableFetchError(new TypeError("Failed to fetch")), "TypeError classed as retryable");
  {
    let release; const gate = new Promise((r) => { release = r; });
    const { f, log } = mk(async () => { await gate; return okRes; });
    const a = f("films/1.json.gz"), b = f("films/1.json.gz"), c = f("films/2.json.gz"), d = f("films/1.json.gz", { noCache: true });
    ok(a === b, "concurrent fetches of one path share one promise");
    release();
    await Promise.all([a, b, c, d]);
    ok(log.calls === 3, "dedup: 2 paths + 1 no-cache variant = 3 requests", `${log.calls}`);
    await f("films/1.json.gz");
    ok(log.calls === 4, "after it settles, a new fetch of the path goes to the network again");
  }
  {
    const { f, log } = mk(() => { throw new TypeError("reset"); });
    const res = await Promise.allSettled([f("a"), f("a")]);
    ok(res.every((x) => x.status === "rejected") && log.calls === 3, "concurrent callers share one retry sequence and both see the failure");
  }

  // Store level, synthetic in-memory build: a films shard that resets twice still loads; 404 keeps the manifest path.
  const enc = (o) => new TextEncoder().encode(JSON.stringify(o));
  const mani = { schema_version: 1, build_id: "t1", kinds: { cards: { format_version: 1, file: "cards.json" },
    films: { format_version: 2, index: "films/index.json" }, neighbours: { format_version: 1, index: "nb/index.json" },
    bm25: { format_version: 1, index: "bm25/index.json" } } };
  const files = { "manifest.json": enc(mani), "films/index.json": enc({ format_version: 2, shards: 2, hashes: ["aaaa", "bbbb"] }),
    "films/0.aaaa.json.gz": enc([{ id: 4, t: "Four" }]), "films/1.bbbb.json.gz": enc([{ id: 5, t: "Five" }]) };
  const mkStore = (shardBehaviour) => {
    const count = {};
    const fetchBytes = async (rel) => {
      count[rel] = (count[rel] || 0) + 1;
      if (rel === "films/0.aaaa.json.gz") { const r = shardBehaviour(count[rel]); if (r) return r; }
      return files[rel] ? { status: 200, bytes: files[rel] } : { status: 404, bytes: null };
    };
    return { store: new Store(fetchBytes, { sleep: async () => {} }), count };
  };
  {
    const { store, count } = mkStore((n) => { if (n <= 2) throw new TypeError("reset"); });
    await store.loadManifest();
    const f = await store.film(4);
    ok(f && f.t === "Four" && count["films/0.aaaa.json.gz"] === 3, "Store: films shard with 2 resets loads on the 3rd attempt");
  }
  {
    const { store, count } = mkStore(() => { throw new TypeError("reset"); });
    await store.loadManifest();
    let err = null; try { await store.film(4); } catch (e) { err = e; }
    ok(err instanceof TypeError && count["films/0.aaaa.json.gz"] === 3, "Store: 3 resets give up with the network error");
    let again = null; try { await store.film(4); } catch (e) { again = e; }
    ok(again && count["films/0.aaaa.json.gz"] === 6, "Store: a failed shard is not cached; the next request tries again");
  }
  {
    const { store, count } = mkStore(() => ({ status: 404, bytes: null }));
    await store.loadManifest();
    let err = null; try { await store.film(4); } catch (e) { err = e; }
    ok(err && err.status === 404 && count["films/0.aaaa.json.gz"] === 2 && count["manifest.json"] === 2,
      "Store: 404 is not retried by net.js; withRetry refetches the manifest once and tries once more",
      `shard ${count["films/0.aaaa.json.gz"]}, manifest ${count["manifest.json"]}`);
  }
  {
    const { store, count } = mkStore(() => ({ status: 200, bytes: new Uint8Array([1, 2, 3]) }));
    await store.loadManifest();
    let err = null; try { await store.film(4); } catch (e) { err = e; }
    ok(err && err.code === "format" && count["films/0.aaaa.json.gz"] === 1, "Store: an unreadable shard is not retried");
  }
}

// ---------- 3e. "Found by" labels: never "not recorded" (src bits per 03, P1S-03 section 5) ----------
{
  const { foundByLabels } = await import("../js/util.js");
  const { srcFlags } = await import("../js/engine/binfmt.js");
  const L = (src) => JSON.stringify(foundByLabels(srcFlags(src)));
  ok(L(1) === JSON.stringify([S.howLexical]), "src 1 -> shared keywords");
  ok(L(2) === JSON.stringify([S.howDense]), "src 2 -> similar meaning");
  ok(L(3) === JSON.stringify([S.howLexical, S.howDense]), "src 3 -> both");
  ok(L(0) === JSON.stringify([S.howFusedOnly]), "src 0 -> combined ranking only");
  ok(L(4) === JSON.stringify([S.howFusedOnly, S.howReverse]), "src 4 -> combined ranking only + reverse wording kept");
  ok(L(5) === JSON.stringify([S.howLexical, S.howReverse]), "src 5 -> shared keywords + via the other film's list");
  ok(L(8) === JSON.stringify([S.howFusedOnly]), "src 8 (reranked bit only) -> combined ranking only");
  ok(foundByLabels(srcFlags(null)) === null, "no src recorded -> null (column omitted)");
  for (let src = 0; src < 16; src++) ok(foundByLabels(srcFlags(src)).length > 0, `src ${src} always has a label`);
  ok(S.howFusedOnly === "combined ranking only", "fused-only wording");
  const legendTerms = S.howLegend.map(([t]) => t);
  for (const t of [S.howLexical, S.howDense, S.howFusedOnly, S.howReverse]) ok(legendTerms.includes(t), `legend explains "${t}"`);
  ok(!Object.values(S).some((v) => typeof v === "string" && /not recorded/.test(v)), "no \"not recorded\" Found-by wording in strings.js");
  const comp = uiFiles["components.js"];
  ok(/import \{ foundByLabels(, posterSource)? \} from "\.\.\/js\/util\.js";/.test(comp) && /const labels = foundByLabels\(how\);/.test(comp),
    "UI Found-by chips come from util.js foundByLabels (keeps \"combined ranking only\")");
  ok(/S\.howLegend\.map\(/.test(comp) && /howLegend\(\)/.test(uiFiles["views/film.js"]), "film page shows the Found-by legend");
  ok(/"Found by"/.test(uiFiles["views/film.js"]) && /howChips\(n\.how\)/.test(uiFiles["views/film.js"]), "neighbour rows carry Found by chips");
  ok(/if \(!res\.rows\.length && res\.failed && res\.failed\.length\)/.test(uiFiles["views/investigate.js"]),
    "zero rows with failed words does not claim that nothing shares the words");
}

// ---------- 3f. new UI shell: nav links + aria-current, mode tabs, headings, timing marks, no scores ----------
{
  const html0 = await readFile(path.join(repo, "web/index.html"), "utf8");
  const app = uiFiles["app.js"], home = uiFiles["views/home.js"], inv = uiFiles["views/investigate.js"];
  ok(/<script type="module" src="ui\/app\.js"><\/script>/.test(html0), "index.html loads ui/app.js");
  ok(!/js\/app\.js|style\.css/.test(html0), "index.html loads no old page file");
  const nav = (app.match(/const nav = h\("nav"[\s\S]*?\);\n/) || [""])[0];
  for (const r of ["home", "investigate", "explore", "method", "about"]) ok(new RegExp(`h\\("a", \\{ href: "#/[a-z]*", "data-nav": "${r}" \\}`).test(nav), `nav "${r}" is a link`);
  ok(nav && !/h\("button"/.test(nav), "nav holds no buttons");
  ok(/a\.setAttribute\("aria-current", "page"\); else a\.removeAttribute\("aria-current"\)/.test(app), "app.js moves aria-current on route");
  ok(!/role: "(tab|tablist|tabpanel)"|aria-selected/.test(uiAll.replace(home, "")), "ARIA tabs only in the mode console (home.js)");
  ok(/role: "tablist", "aria-label": "Investigation mode"/.test(home) && /role: "tab"/.test(home) &&
    /setAttribute\("aria-selected", String\(on\)\)/.test(home) && /b\.tabIndex = on \? 0 : -1/.test(home) && /ArrowRight/.test(home) && /select\(current\);/.test(home),
    "mode tabs: labelled tablist, aria-selected, roving tabindex, arrow keys, set on load");
  for (const [f, src] of Object.entries(uiFiles)) if (f.startsWith("views/")) ok(/h\("h1"/.test(src), `${f} renders an h1`);
  ok(/h\("h1", \{ class: "h2" \}, "Investigate a "/.test(inv) && /h\("h2", \{ class: "h3", id: "results-h" \}/.test(inv) &&
    /"aria-labelledby": "results-h"/.test(inv), "investigate view: h1, results h2 labels the results section");
  ok(/h\("h2", \{ class: "panel-h", id: "read-h" \}/.test(inv), "investigate view: read panel h2");
  for (const m of ["sf:bm25-start", "sf:bm25-titles", "sf:bm25-end", "sf:bm25-snippets"]) ok(uiFiles["data.js"].includes(`"${m}"`), `data.js records ${m}`);
  ok(/window\.__sfTimings = timings/.test(uiFiles["data.js"]), "timings readable as window.__sfTimings");
  ok(/if \(!sidecarP && !wantSidecar\(\)\) sidecarP = Promise\.resolve\(EMPTY_SIDECAR\);/.test(uiFiles["data.js"]),
    "dev-only preview sidecar is fetched only with ?preview (no 404 in a deployed site's console)");
  ok(!/score_u8|\bn\.s\b|\br\.s\b|\.score\b/.test(uiCode), "no neighbour score (s / score_u8) read in web/ui");
  const pctLines = uiCode.split("\n").filter((l) => /\d\s?%|\}%/.test(l) && !/style: \{/.test(l));
  ok(pctLines.length === 0, "a percent sign in web/ui code is only a CSS position (style), never shown text", pctLines.join(" | "));
}

// ---------- 4. manifest checks ----------
const base = { schema_version: 1, kinds: { cards: { format_version: 1 }, films: { format_version: 1 }, neighbours: { format_version: 1 }, bm25: { format_version: 1 } } };
const throwsCode = (m) => { try { checkManifest(m); return null; } catch (e) { return e.code; } };
ok(throwsCode(base) === null, "manifest ok");
ok(throwsCode({ ...base, schema_version: 2 }) === "unsupported_schema", "manifest schema 2 without a titles kind rejected");
ok(throwsCode({ ...base, schema_version: 2, kinds: { ...base.kinds, films: { format_version: 3 }, titles: { format_version: 1 } } }) === null, "manifest schema 2 (films 3, titles 1) accepted");
ok(throwsCode({ ...base, schema_version: 3, kinds: { ...base.kinds, titles: { format_version: 1 } } }) === "unsupported_schema", "manifest schema 3 rejected");
ok(throwsCode({ ...base, schema_version: 2, kinds: { ...base.kinds, titles: { format_version: 2 } } }) === "unsupported_format", "titles format 2 rejected");
ok(throwsCode({ ...base, kinds: { ...base.kinds, bm25: { format_version: 2 } } }) === null, "manifest bm25 format 2 accepted (2.9)");
ok(throwsCode({ ...base, kinds: { ...base.kinds, bm25: { format_version: 3 } } }) === "unsupported_format", "manifest bm25 format 3 rejected");
{
  // Schema 2, P2B (2.9): no cards; labels + poollabels. Row titles need labels or (2.8) cards.
  const { cards: _c, ...noCards } = base.kinds;
  const v29 = { schema_version: 2, kinds: { ...noCards, films: { format_version: 3 }, bm25: { format_version: 2 }, titles: { format_version: 1 }, labels: { format_version: 1 }, poollabels: { format_version: 1 } } };
  ok(throwsCode(v29) === null, "manifest schema 2 (2.9: labels, poollabels, bm25 2, no cards) accepted");
  const { labels: _l, ...noLabels } = v29.kinds;
  ok(throwsCode({ ...v29, kinds: noLabels }) === "unsupported_schema", "manifest schema 2 with neither labels nor cards rejected");
  const { poollabels: _p, ...noPool } = v29.kinds;
  ok(throwsCode({ ...v29, kinds: noPool }) === null, "manifest schema 2 with labels but no poollabels accepted (neighbour titles from labels)");
  ok(throwsCode({ ...v29, kinds: { ...v29.kinds, labels: { format_version: 2 } } }) === "unsupported_format", "labels format 2 rejected");
  ok(throwsCode({ ...v29, kinds: { ...v29.kinds, poollabels: { format_version: 2 } } }) === "unsupported_format", "poollabels format 2 rejected");
  ok(throwsCode({ ...base, kinds: noCards }) === "unsupported_schema", "manifest schema 1 without cards rejected");
}
ok(throwsCode({ ...base, kinds: { ...base.kinds, dna: { format_version: 9 } } }) === null, "unknown kind ignored");
ok(throwsCode({ ...base, kinds: { ...base.kinds, films: { format_version: 2 } } }) === null, "films format 2 (poster p) accepted");
ok(throwsCode({ ...base, kinds: { ...base.kinds, films: { format_version: 3 } } }) === null, "films format 3 (schema 2 records) accepted");
ok(throwsCode({ ...base, kinds: { ...base.kinds, films: { format_version: 4 } } }) === "unsupported_format", "films format 4 rejected");

// ---------- 4b. title index (schema 2): title_norm_v1 golden (07), code-point order, leaf ranges, matching ----------
{
  const { titleNorm, titleKeys, cmpCodePoints, findLeaves, minTitleChars, prepareLeaf, matchLeaves } = await import("../js/engine/titles.js");
  const tg = JSON.parse(await readFile(path.join(repo, "tests/unit/export/golden/title_norm_v1.json"), "utf8"));
  ok(tg.norm === "title_norm_v1", "title golden: norm version");
  let nOk = 0;
  for (const c of tg.cases) {
    const n = titleNorm(c.input), k = titleKeys(c.input, null, tg.articles);
    const good = n === c.norm && JSON.stringify(k) === JSON.stringify(c.keys);
    ok(good, `title_norm_v1 ${JSON.stringify(c.input)}`, `${JSON.stringify(n)} ${JSON.stringify(k)} vs ${JSON.stringify(c.norm)} ${JSON.stringify(c.keys)}`);
    if (good) nOk++;
  }
  console.log(`title_norm_v1 golden: ${nOk}/${tg.cases.length} cases (JS ICU ${process.versions.icu}, unicode ${process.versions.unicode}; golden Python ${tg.python}, unicodedata ${tg.unicodedata})`);
  for (const c of tg.film_keys) ok(JSON.stringify(titleKeys(c.title, c.original_title, tg.articles)) === JSON.stringify(c.keys), `title keys of ${c.title} / ${c.original_title}`);
  for (const c of tg.find_leaves.queries) ok(JSON.stringify(findLeaves(titleNorm(c.q), tg.find_leaves.los)) === JSON.stringify(c.leaves), `find_leaves "${c.q}"`, JSON.stringify(findLeaves(c.q, tg.find_leaves.los)));
  // Code points, not UTF-16 units: U+20000 (astral) sorts after U+FF21; JS < says the opposite.
  ok(cmpCodePoints("\u{20000}", "\uFF21") > 0 && "\u{20000}" < "\uFF21", "cmpCodePoints: astral after U+FF21 (plain < disagrees)");
  ok(cmpCodePoints("ab", "abc") < 0 && cmpCodePoints("abc", "ab") > 0 && cmpCodePoints("x", "x") === 0 && cmpCodePoints("", "a") < 0, "cmpCodePoints: prefix and equality");
  const astralLos = ["", "\uFF21", "\u{20000}"];
  ok(JSON.stringify(findLeaves("\u{20000}x", astralLos)) === "[2]" && JSON.stringify(findLeaves("\uFF21\uFF21", astralLos)) === "[1]", "findLeaves uses code-point order");
  ok(minTitleChars("jaw") === 3 && minTitleChars("七人") === 2 && minTitleChars("기생") === 2, "minimum query length: 3, or 2 for CJK/Hangul");
  // Matching: exact key first, then title prefix, then article-stripped prefix; newest year first; each film once.
  const leaf = prepareLeaf({ id: [1, 2, 3, 4], t: ["The Godfather", "Godfather", "Godzilla", "The Godfather Part II"], ot: [null, null, "ゴジラ", null], y: [1972, 1991, 1954, 1974] }, tg.articles);
  const mg = matchLeaves([leaf, leaf], "godf", 10);
  ok(JSON.stringify(mg.rows.map((r) => r.id)) === "[2,4,1]" && mg.total === 3, "title match order: title prefix, then article-stripped, newest first, once", JSON.stringify(mg.rows));
  ok(JSON.stringify(matchLeaves([leaf], "the godfather", 10).rows.map((r) => r.id)) === "[1,4]", "title match: exact key before prefix");
  ok(JSON.stringify(matchLeaves([leaf], titleNorm("ゴジ"), 10).rows.map((r) => r.id)) === "[3]", "title match by original title");
}

// ---------- 5. banned wording ----------
for (const [k, v] of Object.entries(S)) {
  const text = typeof v === "function" ? v(5000, "b", "c") : v;
  for (const re of BANNED) ok(!re.test(text), `banned word in S.${k}`, String(re));
}
const html = await readFile(path.join(repo, "web/index.html"), "utf8");
{
  const csp = (html.match(/http-equiv="Content-Security-Policy" content="([^"]*)"/) || [])[1] || "";
  const dir = Object.fromEntries(csp.split(";").map((d) => d.trim().split(/\s+/)).filter((d) => d[0]).map((d) => [d[0], d.slice(1).join(" ")]));
  // Poster proxy off (owner 2026-12-23): TMDB is the only third-party image origin.
  ok(dir["img-src"] === "'self' https://image.tmdb.org", "CSP img-src is exactly 'self' https://image.tmdb.org", dir["img-src"]);
  ok(!/wsrv|weserv/i.test(csp), "CSP names no poster proxy");
  for (const k of ["default-src", "script-src", "worker-src", "connect-src", "style-src"]) ok(dir[k] === "'self'", `CSP ${k} 'self'`);
  // 06 P2B_UI_WORDING_REVIEW M1 (proxy off): TMDB receives IP and poster addresses; GitHub (host) named on About.
  const foot = "Posters load directly from TMDB's image server, which receives your IP address and the addresses of the posters shown.";
  ok(html.includes(foot + " Posters remain © their rights holders."), "poster notice (TMDB: IP and poster addresses) in footer");
  ok(uiFiles["copy.js"].includes(`footPosters: "${foot} Posters remain`), "copy.js footPosters matches the footer");
  const priv = uiFiles["views/read.js"];
  ok(/GitHub receives your IP address and the files your browser requests/.test(priv) &&
    /which receive your IP address, your browser type and the poster addresses, so they can tell which films you looked at\. No referrer is sent\. If a poster does not load, a title card is shown instead\./.test(priv),
    "About privacy note names GitHub and TMDB recipients (06 M1)");
  ok(!/\b(switch|slow|cache)\b/i.test(foot + (priv.match(/Posters load directly[^"]*"/) || [""])[0]), "poster notices claim no switch on slow or failed loads");
  ok(!/wsrv|weserv/i.test(html), "index.html names no poster proxy");
  ok(S.posterNotice === foot && !/wsrv/i.test(S.posterNotice), "strings.js posterNotice: TMDB only, same as the footer");
  ok(!/wsrv/i.test(uiAll), "no web/ui file mentions wsrv.nl (copy, privacy note, comments)");
  // 06 P2B wording review: pins for the must-fix items and the schema-2 pool scope (S4).
  ok(/Films in the analysed pool were indexed two ways\./.test(uiFiles["views/read.js"]) && !/Every synopsis in the published set/.test(uiAll), "06 M2: method text limited to the analysed pool (read.js)");
  ok(/run offline over the synopses of the analysed pool/.test(uiFiles["views/home.js"]) && !/over every synopsis/.test(uiAll), "06 M2: engine step limited to the analysed pool (home.js)");
  ok(!/the differences, and what the data cannot show/.test(uiAll) && /the documented facts, and what the data cannot show/.test(uiFiles["views/read.js"]), "06 M3: About promises no differences");
  ok(/m\.schema_version >= 2 && m\.counts\.pool_films/.test(uiFiles["views/read.js"]) && /m\.schema_version >= 2 && m\.counts\.pool_films/.test(uiFiles["views/home.js"]), "06 S4: pool scope from manifest counts (read.js, home.js)");
  ok(/not endorsed or certified by TMDB/.test(html), "TMDB attribution in footer");
  ok(!/href="data:/.test(html), "no data: URLs (img-src no longer allows data:)");
}
for (const re of BANNED) ok(!re.test(html), "banned word in index.html", String(re));
ok(/<meta name="robots" content="noindex">/.test(html), "noindex meta present");
{
  // modulepreload list = the static import graphs of ui/app.js and the landing view (minus app.js), so no level waits a round trip.
  const seen = new Set();
  const walk = async (f) => {
    if (seen.has(f)) return;
    seen.add(f);
    const src = await readFile(f, "utf8");
    for (const m of src.matchAll(/^\s*import\s[^;]*?from\s+"([^"]+)"/gm)) await walk(path.resolve(path.dirname(f), m[1]));
  };
  await walk(path.join(repo, "web/ui/app.js"));
  await walk(path.join(repo, "web/ui/views/home.js")); // the landing view: most visits start there
  const graph = [...seen].map((f) => path.relative(path.join(repo, "web"), f)).filter((f) => f !== "ui/app.js").sort();
  const pre = [...html.matchAll(/<link rel="modulepreload" fetchpriority="low" href="([^"]+)">/g)].map((x) => x[1]).sort();
  ok(JSON.stringify(pre) === JSON.stringify(graph), "index.html modulepreload list = static import graph of ui/app.js and ui/views/home.js", `missing ${graph.filter((x) => !pre.includes(x))}; extra ${pre.filter((x) => !graph.includes(x))}`);
  // ui/early.js: first script, no imports (else it would wait for them), and it preloads what the film view adds to the list.
  ok(html.indexOf('src="ui/early.js"') > 0 && html.indexOf('src="ui/early.js"') < html.indexOf('src="ui/app.js"'), "ui/early.js comes before ui/app.js");
  ok(/<link rel="preload" href="data\/manifest\.json" as="fetch" crossorigin>/.test(html), "the manifest is requested by index.html");
  const early = await readFile(path.join(repo, "web/ui/early.js"), "utf8");
  ok(!/^\s*import\b/m.test(early), "ui/early.js has no imports");
  const before = new Set(seen);
  await walk(path.join(repo, "web/ui/views/film.js"));
  const added = [...seen].filter((f) => !before.has(f)).map((f) => path.relative(path.join(repo, "web"), f)).sort();
  const listed = JSON.parse(early.match(/FILM_VIEW = (\[[^\]]*\])/)[1]).sort();
  ok(JSON.stringify(added) === JSON.stringify(listed), "early.js FILM_VIEW = the files the film view adds", `${added} / ${listed}`);
}

// ---------- 6. exported build ----------
// Build dirs from the command line, or else the newest build of each slice under data/site/ (so a schema-1 s5000
// build and a schema-2 s50000 build are both tested when present).
async function findBuilds() {
  if (process.argv.length > 2) return process.argv.slice(2).map((a) => path.resolve(a));
  const site = path.join(repo, "data/site");
  const best = new Map(); // slice -> [mtime, dir]
  try {
    for (const d of await readdir(site)) {
      try {
        const f = path.join(site, d, "manifest.json");
        const st = await stat(f);
        const mf = JSON.parse(await readFile(f, "utf8"));
        const slice = (mf.inputs && mf.inputs.slice) || d;
        if (!best.has(slice) || st.mtimeMs > best.get(slice)[0]) best.set(slice, [st.mtimeMs, path.join(site, d)]);
      } catch { /* none */ }
    }
  } catch { /* no data/site */ }
  return [...best.values()].map((v) => v[1]);
}
const builds = await findBuilds();
const goldenSummary = [];
if (!builds.length) console.log("no exported build found (data/site/*/manifest.json): build tests skipped");
for (const build of builds) await testBuild(build);
for (const g of goldenSummary) console.log(`golden summary: ${g}`);

async function testBuild(build) {
  console.log(`build: ${build}`);
  const fetched = [];
  const diskFetch = async (rel) => {
    fetched.push(rel);
    try { return { status: 200, bytes: new Uint8Array(await readFile(path.join(build, rel))) }; } catch { return { status: 404, bytes: null }; }
  };
  const store = new Store(diskFetch);
  const m = await store.loadManifest();
  console.log(`manifest: build ${m.build_id}, schema ${m.schema_version}, films ${m.counts && m.counts.published_films}`);
  ok(typeof m.attribution === "string" && /not endorsed or certified by TMDB/.test(m.attribution), "manifest attribution");
  ok(/^\d{4}-\d{2}-\d{2}$/.test(m.snapshot_date || ""), "manifest snapshot_date");

  const v2 = m.schema_version >= 2;
  // BM25 golden: one file per slice (07's validate.py golden_path rule).
  const slice = (m.inputs && m.inputs.slice) || "proof-s5000";
  const bg = JSON.parse(await readFile(path.join(golden, `bm25_${slice.replace(/-/g, "_")}.json`), "utf8"));
  console.log(`bm25 golden: bm25_${slice.replace(/-/g, "_")}.json`);
  const ix = await store.bm25Params();
  ok(ix.N === bg.N, "bm25 N", `${ix.N} vs ${bg.N}`);
  if (v2) ok(ix.N === m.counts.bm25_docs && ix.N < m.counts.published_films, "schema 2: bm25 N is the docs count, not the film count", `${ix.N}`);
  ok(Math.abs(ix.avgdl - bg.avgdl) < 1e-9, "bm25 avgdl", `${ix.avgdl} vs ${bg.avgdl}`);
  const bmV2 = (ix.format_version || 1) >= 2;
  if (bmV2) {
    // Format 2 (2.9): no docs file; avgdl = total_dl / N.
    ok(!("docs" in ix) && ix.doc_key === "tmdb_id" && Math.abs(ix.total_dl / ix.N - ix.avgdl) < 1e-12, "bm25 format 2: no docs key, doc_key tmdb_id, avgdl = total_dl / N");
    let threw = null; try { await store.bm25Docs(); } catch (e) { threw = e.code; }
    ok(threw === "format", "bm25 format 2: the reader asks for no docs file");
    console.log(`bm25: format 2, N ${ix.N}, total_dl ${ix.total_dl}, avgdl ${ix.avgdl}, shards ${ix.shards}`);
  } else {
    const docs = await store.bm25Docs();
    let dlSum = 0; for (const x of docs.dl) dlSum += x;
    console.log(`bm25: N ${ix.N}, avgdl index ${ix.avgdl}, avgdl from docs ${dlSum / docs.ids.length}, shards ${ix.shards}`);
  }
  let maxErr = 0, qPass = 0;
  for (const q of bg.queries) {
    const r = await store.bm25Search(q.query, 6);
    const tokOk = JSON.stringify(tokenize(q.query)) === JSON.stringify(q.tokens);
    ok(tokOk, `bm25 tokens "${q.query}"`);
    let good = tokOk && r.failed.length === 0;
    const exp = q.top5;
    if (exp.length === 0) good = good && r.results.length === 0;
    for (let i = 0; i < exp.length; i++) {
      const g = r.results[i];
      if (!g || g.id !== exp[i].tmdb_id) { good = false; break; }
      const e = Math.abs(g.score - exp[i].score); maxErr = Math.max(maxErr, e);
      if (e > bg.score_tolerance) good = false;
    }
    if (q.score_6th != null) {
      const g6 = r.results[5];
      const e6 = g6 ? Math.abs(g6.score - q.score_6th) : Infinity; maxErr = Math.max(maxErr, e6);
      if (e6 > bg.score_tolerance) good = false;
    }
    if (q.n_scored != null && r.scored !== q.n_scored) good = false;
    ok(good, `bm25 golden "${q.query}"`, JSON.stringify(r.results.slice(0, 6).map((x) => [x.id, +x.score.toFixed(6)])) + ` scored ${r.scored}`);
    if (good) qPass++;
  }
  console.log(`bm25 golden: ${qPass}/${bg.queries.length} queries pass, max |score diff| ${maxErr.toExponential(2)}`);
  goldenSummary.push(`${m.build_id}: ${qPass}/${bg.queries.length} (bm25 format ${ix.format_version || 1}, max |score diff| ${maxErr.toExponential(2)}, tolerance ${bg.score_tolerance})`);

  // Pool list: cards (schema 1: every film; 2.8: pool films) or, in 2.9, every poollabels shard (pool films).
  // Shape {id: [...], n, pos: Map} so the checks below read it the same way.
  const hasLabels = v2 && !!m.kinds.labels;
  let cards;
  if (m.kinds.cards) {
    ok(!hasLabels, "a build has cards or labels, not both");
    cards = await store.cards();
    if (v2) ok(cards.n === m.counts.pool_films && cards.n === m.counts.cards, "schema 2 (2.8): cards = pool films", `${cards.n}`);
    else ok(cards.n === (m.counts && m.counts.published_films), "cards count = published_films", `${cards.n}`);
  } else {
    ok(v2 && hasLabels, "schema 2 (2.9): labels kind, no cards");
    const ids = [];
    if (m.kinds.poollabels) {
      const pix = await store.kindIndex("poollabels");
      for (let n = 0; n < pix.shards; n++) { const sh = await store.labelShard("poollabels", n); if (sh) ids.push(...sh.id); }
      ok(ids.length === pix.records && ids.length === m.counts.poollabels, "schema 2 (2.9): poollabels records = index count", `${ids.length}`);
    } else {
      // Interim P2B build (c8467f76): labels without poollabels; neighbour titles come from labels.
      console.log("no poollabels kind in this build: pool list from labels pool flags");
      const lix = await store.kindIndex("labels");
      for (let n = 0; n < lix.shards; n++) for (const r of await store.labelsPage(n)) if (r.pool) ids.push(r.id);
    }
    ids.sort((a, b) => a - b);
    cards = { id: ids, n: ids.length, pos: new Map(ids.map((x, i) => [x, i])) };
    ok(cards.n === m.counts.pool_films, "schema 2 (2.9): pool list = pool films", `${cards.n}`);
    await testLabels(m, store);
  }
  let sorted = true; for (let i = 1; i < cards.n; i++) if (cards.id[i] <= cards.id[i - 1]) sorted = false;
  ok(sorted, "pool list sorted by id, no duplicates");
  const { titleLookup, filmPage } = await import("../js/engine/pages.js");
  const jaws = (await titleLookup(store, "jaws", 5)).rows;
  console.log(`title search "jaws": ${jaws.map((r) => `${r.id} ${r.t} (${r.y})`).join("; ")}`);
  ok(jaws.some((r) => r.id === 578), "title search \"jaws\" finds 578");
  const sample = [];
  for (let i = 0; i < cards.n; i += Math.max(1, Math.floor(cards.n / 200))) sample.push(cards.id[i]);
  if (!sample.includes(578) && cards.pos.has(578)) sample.push(578);
  let nbOk = 0, filmOk = 0, longX = 0, srcSeen = 0, withP = 0, badP = 0;
  const { posterPath: posterPathOk } = await import("../js/util.js");
  for (const id of sample) {
    const f = await store.film(id);
    if (f && f.id === id && typeof f.t === "string") filmOk++;
    if (f && f.x && [...f.x].length > 600) longX++;
    if (f && "p" in f) { if (posterPathOk(f.p)) withP++; else badP++; }
    const nb = await store.neighbours(id);
    const good = nb && nb.length === (await store.kindIndex("neighbours")).k &&
      nb.every((r, i) => r.id !== id && cards.pos.has(r.id) && (i === 0 || r.score_u8 <= nb[i - 1].score_u8));
    if (good) nbOk++;
    if (nb && nb.some((r) => r.src != null)) srcSeen++;
  }
  ok(filmOk === sample.length, "films records found", `${filmOk}/${sample.length}`);
  ok(badP === 0, "every films record `p` passes the poster path check", `${badP} bad`);
  console.log(`posters: ${withP}/${sample.length} sampled films have p${withP === 0 ? " (this build publishes no p)" : ""}`);
  ok(nbOk === sample.length, "neighbour lists: k long, no self, ids in the pool list, score_u8 non-increasing", `${nbOk}/${sample.length}`);
  ok(longX === 0, "overview <= 600 code points");
  console.log(`checked ${sample.length} films: films ${filmOk}, neighbour lists ${nbOk}, src present in ${srcSeen}`);
  const j = await store.neighbours(578);
  if (j) console.log(`578 neighbours top 5: ${j.slice(0, 5).map((r) => `${r.id}:${r.score_u8}:src${r.src}`).join(" ")}`);
  const missing = await store.neighbours(1);
  ok(missing === null, "neighbours for a film not in the build is null");
  if (v2) await testSchema2(m, store, diskFetch, cards, filmPage, titleLookup);

  // B1 on the real build: every term shard resets once (or twice) before it loads -> golden results unchanged.
  for (const fails of [1, 2]) {
    const seen = {};
    const flaky = async (rel) => {
      if (rel.startsWith("v1/bm25/") || /\/bm25\//.test(rel)) {
        if (!rel.endsWith("index.json") && !/docs\./.test(rel)) {
          seen[rel] = (seen[rel] || 0) + 1;
          if (seen[rel] <= fails) throw new TypeError("net::ERR_CONNECTION_RESET");
        }
      }
      return diskFetch(rel);
    };
    const s2 = new Store(flaky, { sleep: async () => {} });
    await s2.loadManifest();
    let good = 0;
    for (const q of bg.queries) {
      const r = await s2.bm25Search(q.query, 5);
      if (r.failed.length === 0 && JSON.stringify(r.results.map((x) => x.id)) === JSON.stringify(q.top5.map((x) => x.tmdb_id))) good++;
    }
    ok(good === bg.queries.length && Object.keys(seen).length > 0, `B1: term shards resetting ${fails}x still give the golden top 5`, `${good}/${bg.queries.length}`);
  }
  {
    // A shard that never loads: 3 attempts, then the word is reported in failed (the honest partial message).
    const q0 = bg.queries[0];
    const s3 = new Store(diskFetch, { retry: false });
    await s3.loadManifest();
    const ix3 = await s3.bm25Params();
    const { termShard } = await import("../js/engine/crc32.js");
    const w = tokenize(q0.query)[0];
    const bad = s3.shardPath("bm25", ix3, termShard(w, ix3.shards), ".bin.gz");
    let n = 0;
    const s4 = new Store(async (rel) => { if (rel === bad) { n++; throw new TypeError("reset"); } return diskFetch(rel); }, { sleep: async () => {} });
    await s4.loadManifest();
    const r = await s4.bm25Search(q0.query, 5);
    ok(n === 3 && r.failed.includes(w), "B1: a shard that keeps failing is tried 3 times, then its words are reported failed", `${n} ${r.failed}`);
  }

  // F-1: titles are delivered before any films shard is fetched; snippets follow; the files fetched are the same set
  // as before (term shards, docs, bm25 index, cards, films index, films shards of the rows), each once.
  {
    const { bm25Progressive } = await import("../js/engine/search.js");
    for (const q of bg.queries.filter((x) => x.top5.length).slice(0, 3)) {
      const log = [];
      const s5 = new Store(async (rel, o) => { log.push(rel); return diskFetch(rel, o); });
      await s5.loadManifest();
      const filmsIx = s5.kindInfo("films").index;
      const filmsDir = filmsIx.slice(0, filmsIx.lastIndexOf("/") + 1);
      let atTitles = null, titlesRows = null; const order = []; const labelEvents = [];
      const out = await bm25Progressive(s5, q.query, {
        limit: 20,
        onTitles: (head) => { atTitles = log.slice(); titlesRows = head.rows; order.push("titles"); },
        onFilm: (i) => order.push(i),
        onLabels: (items) => labelEvents.push({ items, after: order.length }),
      });
      ok(atTitles && !atTitles.some((p) => p.startsWith(filmsDir)), `F-1 "${q.query}": no films file fetched before titles`);
      if (v2) {
        // Schema 2: the head carries id + matched words only; no films file (and no cards file) is fetched by the search.
        ok(out.lazy === true && titlesRows.length > 0 && titlesRows.every((r) => !("t" in r) && Array.isArray(r.matched)) &&
          JSON.stringify(titlesRows.slice(0, 5).map((r) => r.id)) === JSON.stringify(q.top5.map((x) => x.tmdb_id)), `lazy rows "${q.query}": ids in golden order, no titles in the head`);
        ok(!log.some((p) => p.startsWith(filmsDir) || (m.kinds.cards && p === m.kinds.cards.file)), `lazy rows "${q.query}": no films or cards file fetched`, log.join(" "));
        ok(order.length === 1, `lazy rows "${q.query}": no per-row film updates`);
        if (m.kinds.labels) await checkLabelledSearch(q, s5, log, out, titlesRows, labelEvents);
        continue;
      }
      ok(titlesRows.length > 0 && titlesRows.every((r) => typeof r.t === "string" && !("x" in r)) &&
        JSON.stringify(titlesRows.slice(0, 5).map((r) => r.id)) === JSON.stringify(q.top5.map((x) => x.tmdb_id)), `F-1 "${q.query}": titles carry card fields and the golden order`);
      ok(order[0] === "titles" && new Set(order.slice(1)).size === titlesRows.length && order.length === titlesRows.length + 1, `F-1 "${q.query}": one film update per row, after titles`);
      let same = true;
      for (let i = 0; i < out.rows.length; i++) {
        const f = await s5.film(out.rows[i].id);
        if ((f && f.x ? f.x : null) !== out.rows[i].x || out.rows[i].id !== titlesRows[i].id) same = false;
      }
      ok(same, `F-1 "${q.query}": final rows carry the films record overview`);
      ok(["queryTerms", "indexTerms", "failed", "scored", "asciiShare", "scoreMs"].every((k) => k in out) &&
        out.rows.length === titlesRows.length && out.rows.every((r, i) => r.t === titlesRows[i].t && r.y === titlesRows[i].y && "p" in r) &&
        titlesRows.every((r) => !("x" in r)), `F-1 "${q.query}": final result is complete (head fields + rows with cards and x / p), head not mutated`);
      const ixB = await s5.bm25Params();
      const { termShard } = await import("../js/engine/crc32.js");
      const expected = new Set(["manifest.json", s5.kindInfo("bm25").index, ...((ixB.format_version || 1) < 2 ? [s5.docsPath(ixB)] : []), s5.kindInfo("cards").file, filmsIx]);
      for (const w of tokenize(q.query)) { const pth = s5.shardPath("bm25", ixB, termShard(w, ixB.shards), ".bin.gz"); if (pth) expected.add(pth); }
      const fix = await s5.kindIndex("films");
      for (const r of out.rows) { const pth = s5.shardPath("films", fix, r.id % fix.shards, ".json.gz"); if (pth) expected.add(pth); }
      const got = new Set(log);
      ok(log.length === got.size, `F-1 "${q.query}": no file fetched twice`, `${log.length} vs ${got.size}`);
      ok(got.size === expected.size && [...got].every((p) => expected.has(p)), `F-1 "${q.query}": fetched set equals the pre-F-1 set`,
        `${[...got].filter((p) => !expected.has(p))} / ${[...expected].filter((p) => !got.has(p))}`);
    }
  }
}

// Schema 2 (backend.md 2.8): pool flag, non-pool film pages, empty overviews, title index on the real build.
async function testSchema2(m, store, diskFetch, cards, filmPage, titleLookup) {
  const { isPoolRecord } = await import("../js/engine/store.js");
  const { titleNorm } = await import("../js/engine/titles.js");
  const fix = await store.kindIndex("films");
  ok(Array.isArray(fix.pool_tiers) && fix.pool_tiers.length > 0, "schema 2: films index has pool_tiers", JSON.stringify(fix.pool_tiers));
  // Records of 4 whole films shards (paths from the kind index; the modulus is read, never assumed).
  const recs = [];
  for (let n = 0; n < Math.min(4, fix.shards); n++) {
    const pth = store.shardPath("films", fix, n, ".json.gz");
    if (pth) recs.push(...(await store.getFile(pth, (u8) => JSON.parse(new TextDecoder().decode(u8)))));
  }
  const pool = recs.filter((r) => isPoolRecord(r, fix)), outside = recs.filter((r) => !isPoolRecord(r, fix));
  ok(recs.every((r) => isPoolRecord(r, fix) === cards.pos.has(r.id)), "schema 2: pool flag (tr in pool_tiers) = in cards", `${pool.length} pool, ${outside.length} outside`);
  const empty = recs.filter((r) => r.x === "");
  ok(recs.every((r) => typeof r.x === "string") && empty.length > 0, "schema 2: x always a string; some empty", `${empty.length} empty of ${recs.length}`);
  console.log(`schema 2 records checked: ${recs.length} (${pool.length} pool, ${outside.length} outside, ${empty.length} empty x)`);

  // Film pages: what each fetches.
  const page = async (id) => {
    const log = [];
    const s = new Store(async (rel, o) => { log.push(rel); return diskFetch(rel, o); });
    await s.loadManifest();
    log.length = 0;
    return { r: await filmPage(s, id), log, s };
  };
  const nbDir = (s) => s.kindInfo("neighbours").index.replace(/[^/]*$/, "");
  let outsideOk = 0;
  for (const rec of outside.slice(0, 25)) {
    const { r, log, s } = await page(rec.id);
    const good = r.pool === false && r.neighbours === null && r.film && r.film.id === rec.id &&
      !log.some((p) => (p.startsWith(nbDir(s)) && !/\/index\./.test(p)) || (m.kinds.cards && p === m.kinds.cards.file) ||
        (m.kinds.poollabels && p.startsWith(m.kinds.poollabels.index.replace(/[^/]*$/, "")) && !/\/index\./.test(p))) && log.length <= 5;
    if (good) outsideOk++; else console.log(`outside page ${rec.id}: ${JSON.stringify({ pool: r.pool, nb: r.neighbours && r.neighbours.length, log })}`);
  }
  ok(outsideOk === Math.min(25, outside.length) && outsideOk > 0, "schema 2: non-pool page = record only (no neighbours, cards or poollabels shard; the 2 small kind indexes are prefetched; <= 5 files after the manifest)", `${outsideOk}`);
  {
    const { r, log, s } = await page(578);
    ok(r.pool === true && r.neighbours && r.neighbours.length === 50 && r.neighbours.every((n) => typeof n.t === "string"), "schema 2: Jaws (578) page has its 50 neighbours with titles", `${r.pool} ${r.neighbours && r.neighbours.length}`);
    console.log(`page 578 fetched (${log.length} files): ${log.join(", ")}`);
    if (m.kinds.poollabels) {
      // 2.9: neighbour titles come from poollabels only (no labels, no cards); values equal the films records.
      const lbDir = s.kindInfo("labels").index.replace(/[^/]*$/, ""), plDir = s.kindInfo("poollabels").index.replace(/[^/]*$/, "");
      const pix = await s.kindIndex("poollabels");
      const shards = new Set(r.neighbours.map((n) => n.id % pix.shards));
      const plFiles = log.filter((p) => p.startsWith(plDir) && !/index\./.test(p));
      ok(!log.some((p) => p.startsWith(lbDir)) && plFiles.length === shards.size, "2.9: Jaws page titles its neighbours from poollabels (one file per shard), reads no labels file", `${plFiles.length} poollabels shards for ${shards.size}`);
      let same = 0;
      for (const n of r.neighbours) { const f = await store.film(n.id); if (f && f.t === n.t && (f.y ?? null) === n.y && (f.l ?? null) === n.l && n.pool === true) same++; }
      ok(same === 50, "2.9: neighbour t / y / l from poollabels equal the films records", `${same}/50`);
    }
    // titleLimit (the UI titles the 10 rows it shows first): only those rows' label shards are read; the rest are
    // titled on request with the same values.
    const { titleNeighbourRows } = await import("../js/engine/pages.js");
    const lim = await (async () => {
      const log2 = [];
      const s2 = new Store(async (rel, o) => { log2.push(rel); return diskFetch(rel, o); });
      await s2.loadManifest();
      const r2 = await filmPage(s2, 578, { titleLimit: 10 });
      return { r2, log2, s2 };
    })();
    const kindT = lim.s2.neighbourTitleKind();
    const tDir = kindT === "cards" ? null : lim.s2.kindInfo(kindT).index.replace(/[^/]*$/, "");
    const tix = kindT === "cards" ? null : await lim.s2.kindIndex(kindT);
    const want = tix ? new Set(lim.r2.neighbours.slice(0, 10).map((n) => n.id % tix.shards)).size : 0;
    const got = tDir ? lim.log2.filter((p) => p.startsWith(tDir) && !/\/index\./.test(p)).length : 0;
    ok(lim.r2.neighbours.length === 50 && lim.r2.neighbours.slice(0, 10).every((n) => typeof n.t === "string") &&
      (kindT === "cards" ? lim.r2.neighbours.every((n) => typeof n.t === "string") : lim.r2.neighbours.slice(10).every((n) => !("t" in n) && n.how)) && got === want,
      `titleLimit 10: first 10 rows titled from ${kindT}, the rest untitled; ${want} label shards read`, `${got} read`);
    const more = await titleNeighbourRows(lim.s2, lim.r2.neighbours);
    ok(more.length === 50 && more.every((n, i) => n.id === r.neighbours[i].id && n.t === r.neighbours[i].t && n.y === r.neighbours[i].y && n.rank === r.neighbours[i].rank && n.how),
      "titleNeighbourRows: the other 40 rows get the same titles as a full filmPage, order and Found-by kept");
  }
  {
    const e = empty.find((x) => !isPoolRecord(x, fix)) || empty[0];
    const { r } = await page(e.id);
    ok(r.film && r.film.x === "" && r.pool === isPoolRecord(e, fix), "schema 2: empty-overview film page loads (x empty, no error)", `${e.id}`);
  }
  const none = await page(1);
  ok(none.r.film === null && none.r.pool === null && none.r.neighbours === null, "schema 2: film not in the build: no record, no pool flag");

  // Title index on the real build. Every sampled film is found by its full normalised title (all leaves allowed),
  // and with the 2-leaf limit it is found or the result says partial. Rows match the films records.
  const tix = await store.titleParams();
  ok(tix.films === m.counts.published_films && tix.leaves.length === m.counts.title_leaves, "titles index: films and leaves counts", `${tix.films} ${tix.leaves.length}`);
  let found = 0, foundOr = 0, sameRow = 0, maxRead = 0;
  const sampleT = recs.filter((_, i) => i % 7 === 0).slice(0, 300);
  for (const rec of sampleT) {
    const q = titleNorm(rec.t);
    if ([...q].length < 3) { found++; foundOr++; sameRow++; continue; }
    const all = await store.titleSearch(rec.t, { limit: 100000, maxLeaves: Infinity });
    const row = all.rows.find((x) => x.id === rec.id);
    if (row) found++;
    if (row && row.t === rec.t && (row.y ?? null) === (rec.y ?? null)) sameRow++;
    const lim = await store.titleSearch(rec.t, { limit: 100000 });
    maxRead = Math.max(maxRead, lim.leavesRead);
    if (lim.rows.some((x) => x.id === rec.id) || lim.partial) foundOr++;
  }
  ok(found === sampleT.length, "titles: every sampled film found by its normalised title", `${found}/${sampleT.length}`);
  ok(sameRow === sampleT.length, "titles: leaf t / y equal the films record", `${sameRow}/${sampleT.length}`);
  ok(foundOr === sampleT.length && maxRead <= 2, "titles: with the 2-leaf limit, found or reported partial; never more than 2 leaves read", `${foundOr}/${sampleT.length}, max ${maxRead}`);
  // Keystrokes: files fetched per keystroke (fresh store each time = cold cache).
  for (const q of ["ja", "jaw", "jaws", "the", "the godf", "七人"]) {
    const log = [];
    const s = new Store(async (rel, o) => { log.push(rel); return diskFetch(rel, o); });
    await s.loadManifest();
    log.length = 0;
    const r = await titleLookup(s, q, 48);
    const leaves = log.filter((p) => /\/titles\/\d+\./.test(p)).length;
    ok(leaves <= 2, `title keystroke "${q}": <= 2 leaves`, `${leaves}`);
    console.log(`title "${q}": tooShort ${r.tooShort}, leaves in range ${r.leaves}, read ${r.leavesRead}, partial ${r.partial}, rows ${r.rows.length}/${r.total}; files ${log.length}`);
  }
}

// 2.9 labels on a real build: every film once, right shard, sorted, columns = films records, pool flag = films flag.
async function testLabels(m, store) {
  const lix = await store.kindIndex("labels");
  const fix = await store.kindIndex("films");
  ok(lix.shards === m.partition.labels_mod && JSON.stringify(lix.columns) === JSON.stringify(["id", "t", "y", "l", "p", "tr"]) && lix.records === m.counts.published_films,
    "labels index: shards = labels_mod, columns, records = published films", `${lix.shards} ${lix.records}`);
  let n = 0, wrongShard = 0, unsorted = 0, pool = 0;
  for (let k = 0; k < lix.shards; k++) {
    const sh = await store.labelShard("labels", k);
    if (!sh) continue;
    n += sh.len;
    for (let i = 0; i < sh.len; i++) {
      if (sh.id[i] % lix.shards !== k) wrongShard++;
      if (i && sh.id[i] <= sh.id[i - 1]) unsorted++;
      if (lix.pool_tiers.includes(sh.tr[i])) pool++;
    }
  }
  ok(n === lix.records && wrongShard === 0 && unsorted === 0, "labels: every film once, in shard id mod shards, sorted", `${n} rows, ${wrongShard} misplaced, ${unsorted} unsorted`);
  ok(pool === lix.pool_records && pool === m.counts.pool_films, "labels: pool flags count = pool films", `${pool}`);
  // Columns = films records, for 4 whole films shards.
  let same = 0, total = 0;
  for (let k = 0; k < Math.min(4, fix.shards); k++) {
    const pth = store.shardPath("films", fix, k, ".json.gz");
    if (!pth) continue;
    const recs = await store.getFile(pth, (u8) => JSON.parse(new TextDecoder().decode(u8)));
    const { rows } = await store.labelsFor("labels", recs.map((r) => r.id));
    for (const r of recs) {
      total++;
      const lb = rows.get(r.id);
      if (lb && lb.t === r.t && lb.y === (r.y ?? null) && lb.l === (r.l ?? null) && lb.p === (typeof r.p === "string" ? r.p : null) && lb.tr === r.tr && lb.pool === isPoolFilm(r, fix)) same++;
    }
  }
  ok(same === total && total > 0, "labels: t, y, l, p, tr and pool flag equal the films records", `${same}/${total}`);
  ok((await store.labelOf("labels", 1)) === null, "labels: a film not in the build -> null");
  const pix = m.kinds.poollabels ? await store.kindIndex("poollabels") : { shards: m.partition.pool_labels_mod, columns: ["id", "t", "y", "l"], records: "none" };
  if (m.kinds.poollabels) ok(pix.shards === m.partition.pool_labels_mod && JSON.stringify(pix.columns) === JSON.stringify(["id", "t", "y", "l"]), "poollabels index: shards = pool_labels_mod, columns");
  // Wall pages: shard k's pool films; all pages together = the pool.
  const page0 = await store.labelsPage(0);
  const poolRows = page0.filter((r) => r.pool);
  ok(page0.length > 0 && poolRows.length > 0 && poolRows.every((r) => typeof r.t === "string" && r.id % lix.shards === 0), "labels wall page 0: pool films of labels shard 0", `${poolRows.length} of ${page0.length}`);
  console.log(`labels: ${n} rows in ${lix.shards} shards, pool ${pool}; wall page 0: ${poolRows.length} pool films; poollabels ${pix.records} in ${pix.shards} shards`);
}

function isPoolFilm(rec, fix) { return Array.isArray(fix.pool_tiers) ? fix.pool_tiers.includes(rec.tr) : true; }

// 2.9 keyword search: labels per shard after the head; the final rows carry the labels; files read = manifest, bm25
// index, the query's term shards, labels index and the labels shards of the rows. Nothing else.
async function checkLabelledSearch(q, s5, logLive, out, titlesRows, labelEvents) {
  const log = logLive.slice(); // the search's own reads; the checks below read films records through the same store
  const lix = await s5.kindIndex("labels");
  const fix = await s5.kindIndex("films");
  const shardsOfRows = new Set(out.rows.map((r) => r.id % lix.shards));
  const seen = new Map();
  for (const ev of labelEvents) for (const [i, lb] of ev.items) seen.set(i, lb);
  ok(out.labels === true && labelEvents.length === shardsOfRows.size && labelEvents.every((e) => e.after === 1) && seen.size === out.rows.length,
    `labels "${q.query}": one labels event per shard, after the head, covering every row`, `${labelEvents.length} events, ${shardsOfRows.size} shards, ${seen.size}/${out.rows.length} rows`);
  let good = 0;
  for (let i = 0; i < out.rows.length; i++) {
    const r = out.rows[i];
    const f = await s5.film(r.id);
    if (r.labelled && f && r.id === titlesRows[i].id && r.t === f.t && r.y === (f.y ?? null) && r.l === (f.l ?? null) &&
      r.p === (typeof f.p === "string" ? f.p : null) && r.pool === isPoolFilm(f, fix) && !("x" in r) && seen.get(i).t === r.t) good++;
  }
  ok(good === out.rows.length && Array.isArray(out.labelFailed) && out.labelFailed.length === 0, `labels "${q.query}": final rows carry t / y / l / p / pool equal to the films records, no x`, `${good}/${out.rows.length}`);
  const ixB = await s5.bm25Params();
  const { termShard } = await import("../js/engine/crc32.js");
  const expected = new Set(["manifest.json", s5.kindInfo("bm25").index, s5.kindInfo("labels").index]);
  for (const w of tokenize(q.query)) { const pth = s5.shardPath("bm25", ixB, termShard(w, ixB.shards), ".bin.gz"); if (pth) expected.add(pth); }
  for (const n of shardsOfRows) expected.add(s5.shardPath("labels", lix, n, ".json.gz"));
  const got = new Set(log);
  ok(log.length === got.size && got.size === expected.size && [...got].every((p) => expected.has(p)),
    `labels "${q.query}": files read = bm25 index + term shards + labels index + labels shards of the rows, each once`,
    `${log.length} fetched; extra ${[...got].filter((p) => !expected.has(p))}; missing ${[...expected].filter((p) => !got.has(p))}`);
}

console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
