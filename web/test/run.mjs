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
    !/setTimeout\([^)]*ctl|POSTER_TIMEOUT_MS|sf-poster-fallback/.test(uiFiles["components.js"]),
    "components.js poster(): posterSource().load drives src/remove; load/error feed it; timer starts when visible; no timing logic of its own");
  const imgs = uiAll.match(/h\("img", \{.*$/gm) || [];
  ok(imgs.length >= 1 && imgs.every((a) => /loading: "lazy"/.test(a) && /referrerpolicy: "no-referrer"/.test(a)),
    "every img the views create is lazy and no-referrer", `${imgs.length} img calls`);
  ok(!/createElement\("img"\)|new Image\(|innerHTML|insertAdjacentHTML|outerHTML/.test(uiCode), "no img or HTML built outside h()");
}

// ---------- 3c2. wsrv.nl poster fallback (owner decision 2026-12-23): TMDB first, wsrv.nl after a TMDB failure ----------
{
  const { posterUrl, posterFallbackUrl, createPosterSource, posterSource, POSTER_FALLBACK_BASE } = await import("../js/util.js");
  const P = "/gix9thDBXfjJ8M7rYbihqbQGBcP.jpg";
  const tm = "https://image.tmdb.org/t/p/w342" + P;
  const fb = "https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw342%2Fgix9thDBXfjJ8M7rYbihqbQGBcP.jpg";
  ok(POSTER_FALLBACK_BASE === "https://wsrv.nl/?url=", "fallback base");
  ok(posterFallbackUrl(P, "w342") === fb, "fallback url: no scheme in url=, slashes encoded", posterFallbackUrl(P, "w342"));
  ok(posterFallbackUrl(P) === fb, "fallback url default w342");
  ok(posterFallbackUrl("/a_b-C9.png", "w92") === "https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw92%2Fa_b-C9.png", "fallback url png w92");
  ok(decodeURIComponent(fb.slice(POSTER_FALLBACK_BASE.length)) === tm.replace("https://", ""), "fallback decodes to the TMDB url without scheme");
  ok(posterFallbackUrl(P, "original") === null, "fallback rejects unknown size");
  for (const b of [undefined, null, "", 42, "abc.jpg", "/abc.gif", "//evil.example/a.jpg", "/../a.jpg", "/a/b.jpg", "/a.jpg?x=1",
    "/a.jpg&url=evil.example", "/a.jpg#f", "/a b.jpg", "/a%2F.jpg", "https://image.tmdb.org/t/p/w342/a.jpg", "javascript:alert(1)//.jpg"]) {
    ok(posterFallbackUrl(b) === null, `fallback rejects ${JSON.stringify(b)}`);
  }
  // A fake sessionStorage.
  const mem = () => { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), m }; };
  {
    const st = mem(), s1 = createPosterSource(st);
    ok(s1.viaFallback === false && s1.src(P, "w342") === tm, "source: TMDB first");
    ok(s1.next(P, "w342", tm) === fb, "source: TMDB error -> same image via wsrv.nl");
    ok(s1.viaFallback === true && st.getItem("sf-poster-fallback") === "1", "source: first failure sets the session flag");
    ok(s1.src("/other.jpg", "w185") === posterFallbackUrl("/other.jpg", "w185"), "source: later posters go straight to wsrv.nl");
    ok(s1.next(P, "w342", fb) === null, "source: wsrv.nl error -> nothing left (img removed, title card stays)");
    ok(s1.next("/other.jpg", "w185", posterFallbackUrl("/other.jpg", "w185")) === null, "source: straight-to-wsrv poster that fails -> nothing left");
    ok(s1.next(P, "w342", "https://elsewhere.example/x.jpg") === null, "source: unknown failed url -> no retry");
    ok(s1.src("/a.jpg?x", "w342") === null && s1.next("/a.jpg?x", "w342", tm) === null, "source: invalid path never builds a url");
    const s2 = createPosterSource(st);
    ok(s2.viaFallback === true && s2.src(P, "w342") === fb, "source: flag read back from sessionStorage (same tab, reload)");
  }
  {
    const throwing = { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); } };
    const s3 = createPosterSource(throwing);
    ok(s3.src(P) === tm && s3.next(P, "w342", tm) === fb && s3.src(P) === fb, "source: works in memory when storage throws");
    const s4 = createPosterSource(null);
    ok(s4.src(P) === tm && s4.next(P, "w342", tm) === fb && s4.viaFallback, "source: works with no storage");
  }

  // Timer state machine (owner decision 2026-12-23): fake clock, fake img sinks.
  {
    const { POSTER_TIMEOUT_MS, POSTER_TIMEOUTS_TO_SWITCH } = await import("../js/util.js");
    ok(POSTER_TIMEOUT_MS === 4000 && POSTER_TIMEOUTS_TO_SWITCH === 2, "timer constants: 4,000 ms, 2 consecutive timeouts");
    const clock = () => {
      let id = 0; const pending = new Map();
      return {
        setTimer: (fn, ms) => { pending.set(++id, { fn, ms }); return id; },
        clearTimer: (t) => { pending.delete(t); },
        fire() { const all = [...pending.entries()]; pending.clear(); for (const [, t] of all) t.fn(); return all.length; },
        get size() { return pending.size; }, pending,
      };
    };
    const sink = () => { const s = { url: null, removed: false, attached: true, set: (u) => { s.url = u; }, remove: () => { s.removed = true; }, alive: () => s.attached }; return s; };
    const A = "/aaa.jpg", B = "/bbb.jpg", Cp = "/ccc.jpg";
    const tmU = (p) => posterUrl(p, "w342"), fbU = (p) => posterFallbackUrl(p, "w342");

    { // timeout switches one image; one timeout does not set the session flag
      const st = mem(), ck = clock(), s = createPosterSource(st, ck), k = sink();
      const c = s.load(A, "w342", k);
      ok(c.url === tmU(A) && c.state === "tmdb" && ck.size === 0, "timer: not started at creation (lazy img)");
      c.start();
      ok(ck.size === 1 && [...ck.pending.values()][0].ms === 4000, "timer: start() arms one 4,000 ms timer");
      c.start();
      ok(ck.size === 1, "timer: start() twice arms only one timer");
      ck.fire();
      ok(k.url === fbU(A) && c.state === "fallback" && c.url === fbU(A), "timer: timeout switches that img to wsrv.nl");
      ok(s.viaFallback === false && st.getItem("sf-poster-fallback") === null && s.consecutiveTimeouts === 1, "timer: one timeout does not set the session flag");
      ok(s.src(B, "w342") === tmU(B), "timer: after one timeout new posters still try TMDB");
      c.loaded(tmU(A));
      ok(c.state === "fallback" && k.url === fbU(A), "timer: late TMDB answer after the switch is ignored (no flicker)");
      c.failed(tmU(A));
      ok(c.state === "fallback" && !k.removed, "timer: late TMDB error after the switch is ignored");
      c.loaded(fbU(A));
      ok(c.state === "done", "timer: wsrv.nl copy loads");
    }
    { // two consecutive timeouts set the flag
      const st = mem(), ck = clock(), s = createPosterSource(st, ck);
      const c1 = s.load(A, "w342", sink()), c2 = s.load(B, "w342", sink());
      c1.start(); ck.fire(); c2.start(); ck.fire();
      ok(s.viaFallback === true && st.getItem("sf-poster-fallback") === "1", "timer: two consecutive timeouts set the session flag");
      const k3 = sink(), c3 = s.load(Cp, "w342", k3);
      ok(c3.url === fbU(Cp) && c3.state === "fallback", "timer: after the switch new posters go straight to wsrv.nl");
      c3.start();
      ok(ck.size === 0, "timer: no timer for a wsrv.nl load");
    }
    { // a TMDB success in between resets the count
      const st = mem(), ck = clock(), s = createPosterSource(st, ck);
      const c1 = s.load(A, "w342", sink()); c1.start(); ck.fire();
      const c2 = s.load(B, "w342", sink()); c2.start(); c2.loaded(tmU(B));
      ok(s.consecutiveTimeouts === 0, "timer: TMDB load resets the consecutive-timeout count");
      const c3 = s.load(Cp, "w342", sink()); c3.start(); ck.fire();
      ok(s.viaFallback === false && st.getItem("sf-poster-fallback") === null, "timer: timeout, success, timeout does not set the flag");
      const c4 = s.load("/ddd.jpg", "w342", sink()); c4.start(); ck.fire();
      ok(s.viaFallback === true, "timer: the next consecutive timeout does");
    }
    { // real TMDB error sets the flag at once; wsrv failure removes the img
      const st = mem(), ck = clock(), s = createPosterSource(st, ck), k = sink();
      const c = s.load(A, "w342", k); c.start();
      c.failed(tmU(A));
      ok(ck.size === 0, "timer: cleared on error");
      ok(k.url === fbU(A) && s.viaFallback === true && st.getItem("sf-poster-fallback") === "1", "timer: real TMDB error retries via wsrv.nl and sets the flag");
      c.failed(fbU(A));
      ok(k.removed === true && c.state === "gone", "timer: wsrv.nl failure -> img removed, title card stays");
      ok(s.next(A, "w342", fbU(A)) === null, "timer: next() after a wsrv.nl failure -> null");
    }
    { // timer cleared on load; removal
      const st = mem(), ck = clock(), s = createPosterSource(st, ck), k = sink();
      const c = s.load(A, "w342", k); c.start(); c.loaded(tmU(A));
      ok(ck.size === 0 && c.state === "done" && k.url === null, "timer: cleared on load, src unchanged");
      c.start();
      ok(ck.size === 0, "timer: start() after load arms nothing");
      const k2 = sink(), c2 = s.load(B, "w342", k2); c2.start(); c2.dispose();
      ok(ck.size === 0 && c2.state === "gone", "timer: cleared on dispose (img removed)");
      const k3 = sink(), c3 = s.load(Cp, "w342", k3); c3.start(); k3.attached = false; ck.fire();
      ok(k3.url === null && s.consecutiveTimeouts === 0, "timer: img no longer in the page when the timer fires -> nothing, not counted");
      ok(s.load("/x.jpg?q", "w342", sink()) === null, "timer: invalid path -> no controller");
    }
    { // default clock wiring uses setTimeout
      const s = createPosterSource(null, { timeoutMs: 5 }), k = sink(), c = s.load(A, "w342", k); c.start();
      await new Promise((r) => setTimeout(r, 30));
      ok(k.url === fbU(A), "timer: real setTimeout path switches after timeoutMs");
    }
  }
  ok(posterSource() === posterSource() && posterSource().src(P) === tm, "posterSource() is one session-wide instance, TMDB first");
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
ok(throwsCode({ ...base, kinds: { ...base.kinds, bm25: { format_version: 2 } } }) === "unsupported_format", "manifest format 2 rejected");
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
  // 10 owns the CSP; it is adding https://wsrv.nl for the poster fallback (2026-12-23). Either form passes here.
  ok(["'self' https://image.tmdb.org", "'self' https://image.tmdb.org https://wsrv.nl"].includes(dir["img-src"]),
    "CSP img-src is 'self' https://image.tmdb.org [https://wsrv.nl]", dir["img-src"]);
  for (const k of ["default-src", "script-src", "worker-src", "connect-src", "style-src"]) ok(dir[k] === "'self'", `CSP ${k} 'self'`);
  ok(/Posters load from TMDB's image server, or from the wsrv\.nl image cache if TMDB fails; either sees your IP address\./.test(html), "poster IP notice (TMDB and wsrv.nl) in footer");
  ok(/not endorsed or certified by TMDB/.test(html), "TMDB attribution in footer");
  ok(!/href="data:/.test(html), "no data: URLs (img-src no longer allows data:)");
}
for (const re of BANNED) ok(!re.test(html), "banned word in index.html", String(re));
ok(/<meta name="robots" content="noindex">/.test(html), "noindex meta present");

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
if (!builds.length) console.log("no exported build found (data/site/*/manifest.json): build tests skipped");
for (const build of builds) await testBuild(build);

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
  if (v2) ok(cards.n === m.counts.pool_films && cards.n === m.counts.cards, "schema 2: cards = pool films", `${cards.n}`);
  else ok(cards.n === (m.counts && m.counts.published_films), "cards count = published_films", `${cards.n}`);
  let sorted = true; for (let i = 1; i < cards.n; i++) if (cards.id[i] <= cards.id[i - 1]) sorted = false;
  ok(sorted, "cards sorted by id");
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
  ok(nbOk === sample.length, "neighbour lists: k long, no self, ids in cards, score_u8 non-increasing", `${nbOk}/${sample.length}`);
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
      let atTitles = null, titlesRows = null; const order = [];
      const out = await bm25Progressive(s5, q.query, {
        limit: 20,
        onTitles: (head) => { atTitles = log.slice(); titlesRows = head.rows; order.push("titles"); },
        onFilm: (i) => order.push(i),
      });
      ok(atTitles && !atTitles.some((p) => p.startsWith(filmsDir)), `F-1 "${q.query}": no films file fetched before titles`);
      if (v2) {
        // Schema 2: rows carry id + matched words only; no cards and no films file is fetched by the search itself.
        ok(out.lazy === true && titlesRows.length > 0 && titlesRows.every((r) => !("t" in r) && Array.isArray(r.matched)) &&
          JSON.stringify(titlesRows.slice(0, 5).map((r) => r.id)) === JSON.stringify(q.top5.map((x) => x.tmdb_id)), `lazy rows "${q.query}": ids in golden order, no titles`);
        ok(!log.some((p) => p.startsWith(filmsDir) || p === s5.kindInfo("cards").file), `lazy rows "${q.query}": no films or cards file fetched`, log.join(" "));
        ok(order.length === 1, `lazy rows "${q.query}": no per-row film updates`);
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
      !log.some((p) => p.startsWith(nbDir(s)) || p === s.kindInfo("cards").file) && log.length <= 3;
    if (good) outsideOk++; else console.log(`outside page ${rec.id}: ${JSON.stringify({ pool: r.pool, nb: r.neighbours && r.neighbours.length, log })}`);
  }
  ok(outsideOk === Math.min(25, outside.length) && outsideOk > 0, "schema 2: non-pool page = record only (no neighbours or cards file, <= 3 files after the manifest)", `${outsideOk}`);
  {
    const { r, log } = await page(578);
    ok(r.pool === true && r.neighbours && r.neighbours.length === 50 && r.neighbours.every((n) => typeof n.t === "string"), "schema 2: Jaws (578) page has its 50 neighbours with titles", `${r.pool} ${r.neighbours && r.neighbours.length}`);
    console.log(`page 578 fetched: ${log.join(", ")}`);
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

console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
