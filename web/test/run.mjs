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
  ok(/import \{ posterUrl as tmdbPosterUrl \} from "\.\.\/js\/util\.js";/.test(uiFiles["data.js"]) && /return tmdbPosterUrl\(p, size\);/.test(uiFiles["data.js"]),
    "data.js posterUrl delegates to util.js posterUrl");
  const imgs = uiAll.match(/h\("img", \{.*$/gm) || [];
  ok(imgs.length >= 1 && imgs.every((a) => /loading: "lazy"/.test(a) && /referrerpolicy: "no-referrer"/.test(a)),
    "every img the views create is lazy and no-referrer", `${imgs.length} img calls`);
  ok(!/createElement\("img"\)|new Image\(|innerHTML|insertAdjacentHTML|outerHTML/.test(uiCode), "no img or HTML built outside h()");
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
  ok(/import \{ foundByLabels \} from "\.\.\/js\/util\.js";/.test(comp) && /const labels = foundByLabels\(how\);/.test(comp),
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
      let atTitles = null, titlesRows = null; const order = [];
      const out = await bm25Progressive(s5, q.query, {
        limit: 20,
        onTitles: (head) => { atTitles = log.slice(); titlesRows = head.rows; order.push("titles"); },
        onFilm: (i) => order.push(i),
      });
      ok(atTitles && !atTitles.some((p) => p.startsWith(filmsDir)), `F-1 "${q.query}": no films file fetched before titles`);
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
      const expected = new Set(["manifest.json", s5.kindInfo("bm25").index, s5.docsPath(ixB), s5.kindInfo("cards").file, filmsIx]);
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

console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
