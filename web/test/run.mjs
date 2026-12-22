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
}

// ---------- 3b. render-list compaction (bug: a null in renderFilm output showed as the text "null") ----------
{
  const { compact } = await import("../js/util.js");
  const out = compact(["a", null, undefined, false, ["b", null, ["c"]], 0, ""]);
  ok(JSON.stringify(out) === JSON.stringify(["a", "b", "c", 0, ""]), "compact drops null/undefined/false, keeps 0 and ''");
  const src = await readFile(path.join(repo, "web/js/app.js"), "utf8");
  const raw = src.match(/replaceChildren\(\.\.\.(?!compact\()(?!rows\.map)[^)]*\)/g) || [];
  ok(raw.length === 0, "every replaceChildren(...list) in app.js goes through compact()", raw.join("; "));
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
  const appSrc = await readFile(path.join(repo, "web/js/app.js"), "utf8");
  ok(!/image\.tmdb\.org/.test(appSrc), "app.js builds no image URL itself (only util.js does)");
  ok((appSrc.match(/loading: "lazy"/g) || []).length === 2 && (appSrc.match(/referrerpolicy: "no-referrer"/g) || []).length === 2,
    "every poster/thumb img is lazy and no-referrer");
}

// ---------- 4. manifest checks ----------
const base = { schema_version: 1, kinds: { cards: { format_version: 1 }, films: { format_version: 1 }, neighbours: { format_version: 1 }, bm25: { format_version: 1 } } };
const throwsCode = (m) => { try { checkManifest(m); return null; } catch (e) { return e.code; } };
ok(throwsCode(base) === null, "manifest ok");
ok(throwsCode({ ...base, schema_version: 2 }) === "unsupported_schema", "manifest schema 2 rejected");
ok(throwsCode({ ...base, kinds: { ...base.kinds, bm25: { format_version: 2 } } }) === "unsupported_format", "manifest format 2 rejected");
ok(throwsCode({ ...base, kinds: { ...base.kinds, dna: { format_version: 9 } } }) === null, "unknown kind ignored");
ok(throwsCode({ ...base, kinds: { ...base.kinds, films: { format_version: 2 } } }) === null, "films format 2 (poster p) accepted");
ok(throwsCode({ ...base, kinds: { ...base.kinds, films: { format_version: 3 } } }) === "unsupported_format", "films format 3 rejected");

// ---------- 5. banned wording ----------
for (const [k, v] of Object.entries(S)) {
  const text = typeof v === "function" ? v(5000, "b", "c") : v;
  for (const re of BANNED) ok(!re.test(text), `banned word in S.${k}`, String(re));
}
const html = await readFile(path.join(repo, "web/index.html"), "utf8");
{
  const csp = (html.match(/http-equiv="Content-Security-Policy" content="([^"]*)"/) || [])[1] || "";
  const dir = Object.fromEntries(csp.split(";").map((d) => d.trim().split(/\s+/)).filter((d) => d[0]).map((d) => [d[0], d.slice(1).join(" ")]));
  ok(dir["img-src"] === "'self' https://image.tmdb.org", "CSP img-src is exactly 'self' https://image.tmdb.org", dir["img-src"]);
  for (const k of ["default-src", "script-src", "worker-src", "connect-src", "style-src"]) ok(dir[k] === "'self'", `CSP ${k} 'self'`);
  ok(/Posters load from TMDB's image server, which sees your IP address\./.test(html), "poster IP notice in footer");
  ok(/not endorsed or certified by TMDB/.test(html), "TMDB attribution in footer");
  ok(!/href="data:/.test(html), "no data: URLs (img-src no longer allows data:)");
}
for (const re of BANNED) ok(!re.test(html), "banned word in index.html", String(re));
ok(/<meta name="robots" content="noindex">/.test(html), "noindex meta present");

// ---------- 6. exported build ----------
async function findBuild() {
  if (process.argv[2]) return path.resolve(process.argv[2]);
  const site = path.join(repo, "data/site");
  let best = null, bestT = 0;
  try {
    for (const d of await readdir(site)) {
      try { const s = await stat(path.join(site, d, "manifest.json")); if (s.mtimeMs > bestT) { best = path.join(site, d); bestT = s.mtimeMs; } } catch { /* none */ }
    }
  } catch { /* no data/site */ }
  return best;
}
const build = await findBuild();
if (!build) {
  console.log("no exported build found (data/site/*/manifest.json): build tests skipped");
} else {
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

  // BM25 golden
  const bg = JSON.parse(await readFile(path.join(golden, "bm25_proof_s5000.json"), "utf8"));
  const ix = await store.bm25Params();
  ok(ix.N === bg.N, "bm25 N", `${ix.N} vs ${bg.N}`);
  ok(Math.abs(ix.avgdl - bg.avgdl) < 1e-9, "bm25 avgdl", `${ix.avgdl} vs ${bg.avgdl}`);
  const docs = await store.bm25Docs();
  let dlSum = 0; for (const x of docs.dl) dlSum += x;
  console.log(`bm25: N ${ix.N}, avgdl index ${ix.avgdl}, avgdl from docs ${dlSum / docs.ids.length}, shards ${ix.shards}`);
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

  // cards, films, neighbours
  const cards = await store.cards();
  ok(cards.n === (m.counts && m.counts.published_films), "cards count = published_films", `${cards.n}`);
  let sorted = true; for (let i = 1; i < cards.n; i++) if (cards.id[i] <= cards.id[i - 1]) sorted = false;
  ok(sorted, "cards sorted by id");
  const jaws = searchTitles(cards, "jaws", 5);
  console.log(`title search "jaws": ${jaws.map((r) => `${r.id} ${r.t} (${r.y})`).join("; ")}`);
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
  ok(nbOk === sample.length, "neighbour lists: k long, no self, ids in cards, score_u8 non-increasing", `${nbOk}/${sample.length}`);
  ok(longX === 0, "overview <= 600 code points");
  console.log(`checked ${sample.length} films: films ${filmOk}, neighbour lists ${nbOk}, src present in ${srcSeen}`);
  const j = await store.neighbours(578);
  if (j) console.log(`578 neighbours top 5: ${j.slice(0, 5).map((r) => `${r.id}:${r.score_u8}:src${r.src}`).join(" ")}`);
  const missing = await store.neighbours(1);
  ok(missing === null, "neighbours for a film not in the build is null");
}

console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
