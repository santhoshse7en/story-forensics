// 09 P2A browser measurements: 50K schema-2 build (local) and the synthetic Pages site (remote).
// Reuses tests/e2e/cdp.mjs (installed Chrome headless over CDP). Node 24, no packages. 2026-12-22.
//
// Usage:
//   node tests/e2e/p2a_50k.mjs <scenario> <baseURL> <out.json> [profile=none] [runs=5] [opts-json]
// scenarios: probe | compare | landing | film | explore | title-cold | title-typed | bm25-cold | bm25-warm
// profiles:  none (laptop, unthrottled) | lan4g (10 Mbit/s, 80 ms, CPU 4x) | slow4g (1.44 Mbit/s, 562.5 ms, CPU 4x)
// opts-json: {"ids":[578,2856], "golden":"<path>", "titles":[...], "queries":[...], "limit":n}
// Viewport 1280x900 (same as 08's P2A check). Every context is fresh (empty HTTP cache) unless the scenario is warm.
// Selectors read from web/ui/views/{home,investigate,film,explore}.js and web/ui/components.js on 2026-12-22.

import { readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { launch, stats } from "./cdp.mjs";

const [scenario, BASE, outPath, profArg, runsArg, optsArg] = process.argv.slice(2);
if (!outPath) { console.error("usage: see header"); process.exit(2); }
const RUNS = Number(runsArg || 5);
const OPTS = optsArg ? JSON.parse(optsArg) : {};
const ORIGIN = new URL(BASE).origin;
const REMOTE = !/^http:\/\/(127\.0\.0\.1|localhost)[:/]/.test(BASE);
const PROFILES = {
  none: { network: null, cpu: 1 },
  lan4g: { network: { latency: 80, downloadThroughput: 1_250_000, uploadThroughput: 250_000 }, cpu: 4 },
  slow4g: { network: { latency: 562.5, downloadThroughput: 180_000, uploadThroughput: 84_375 }, cpu: 4 },
};
const PROF = PROFILES[profArg || "none"];
const ROW_LOADING = "Loading film details…"; // web/ui/copy.js rowLoading

// Fixed title queries (34): English prefixes and full titles, then non-Latin original titles, all in the 50K sample
// (data/corpus/proof-s50000/corpus.parquet, read 2026-12-22).
export const TITLE_QUERIES = [
  "the godf", "jaws", "half past", "seven samurai", "your name", "oldboy", "stalker", "drishyam", "vikram vedha",
  "the intouchables", "kaithi", "ring", "shaolin", "ghajini", "rang de", "dersu", "t-34", "la famille", "bienvenue",
  "welcome to the", "burn the stage", "a tale of", "kung fu", "cloudy mountain",
  "君の名は", "七人の侍", "リング", "一個人的武林", "新少林寺", "올드보이", "장화", "दृश्यम्", "விக்ரம்", "Сталкер",
];
// 20 extra synopsis queries written by 09 (no golden top 5; latency only). The 10 golden queries come first.
export const EXTRA_QUERIES = [
  "a retired hitman seeks revenge for his dog",
  "two brothers fight over the family farm after their father dies",
  "a young woman travels to the city to become a singer",
  "astronauts stranded on mars must survive",
  "a detective hunts a serial killer in the rain",
  "zombies overrun a small town",
  "a poor boy falls in love with a rich girl",
  "a heist goes wrong and the robbers turn on each other",
  "a ghost haunts a family in their new house",
  "soldiers trapped behind enemy lines during the war",
  "a teacher inspires a class of difficult students",
  "a cop and a criminal swap identities",
  "a village fights a corrupt landlord",
  "a dog finds its way home across the country",
  "a lawyer defends an innocent man accused of murder",
  "high school friends reunite after twenty years",
  "a scientist creates a dangerous creature",
  "a king is betrayed by his brother",
  "a woman escapes an abusive marriage",
  "pirates search for buried treasure on an island",
];

const WATCH = `(() => {
  const W = { form: "#main form[role=search] textarea", ws: ".ws-input form[role=search] textarea",
    film_title: "h1.profile-title", nb10: "section[aria-labelledby=sim-h] ol.strips > li:nth-child(10)",
    outside: "#main [data-pool=outside]", tile1: "ul.wall li a.tile",
    facts: "#facts-h", pick24: "ul.pick-list li:nth-child(24) a.pick" };
  const qa = window.__qa = { t: {} };
  function check() { for (const [k, s] of Object.entries(W)) if (!(k in qa.t) && document.querySelector(s)) qa.t[k] = performance.now(); }
  new MutationObserver(check).observe(document, { childList: true, subtree: true });
})();`;

function cat(url) {
  const p = url.startsWith(BASE) ? "/" + url.slice(BASE.length) : url.replace(ORIGIN, "");
  if (p.startsWith("/data/manifest")) return "manifest";
  const m = p.match(/^\/data\/v\d\/(\w+)\/(.*)$/);
  if (m) return m[2].startsWith("index.") ? `${m[1]}-index` : m[1] === "bm25" && m[2].startsWith("docs.") ? "bm25-docs" : m[1];
  if (p.startsWith("/fonts/")) return "fonts";
  if (/\.css|\.svg/.test(p)) return "css-svg";
  if (/\.js/.test(p)) return "js";
  return "html-other";
}

const isPoster = (u) => u.startsWith("https://image.tmdb.org/");
function sumReq(all) {
  const posters = all.filter((r) => r && isPoster(r.url));
  const list = all.filter((r) => r && !isPoster(r.url) && !r.url.startsWith("data:"));
  const net = list.filter((r) => !r.fromCache);
  const by = {};
  for (const r of net) { const c = cat(r.url); by[c] = by[c] || { n: 0, bytes: 0 }; by[c].n++; by[c].bytes += r.wire || 0; }
  const seen = new Map();
  for (const r of net) seen.set(r.url, (seen.get(r.url) || 0) + 1);
  const ttfb = net.filter((r) => r.timing).map((r) => r.timing.receiveHeadersStart ?? r.timing.receiveHeadersEnd);
  const conn = net.filter((r) => r.timing && r.timing.connectStart >= 0).map((r) => r.timing.connectEnd - r.timing.connectStart);
  return {
    requests: list.length, network_requests: net.length,
    wire_bytes: net.reduce((a, r) => a + (r.wire || 0), 0),
    body_bytes: net.reduce((a, r) => a + (r.body || 0), 0),
    by_category: by,
    duplicate_urls: [...seen.entries()].filter(([, n]) => n > 1).map(([u, n]) => ({ url: u.replace(ORIGIN, ""), n })),
    statuses: [...new Set(net.map((r) => r.status))],
    failed: list.filter((r) => r.failed || (r.status && r.status >= 400)).map((r) => ({ url: r.url.replace(ORIGIN, ""), status: r.status, failed: r.failed })),
    third_party: [...new Set(list.filter((r) => !r.url.startsWith(ORIGIN)).map((r) => new URL(r.url).origin))],
    poster_requests: posters.length,
    poster_failed: posters.filter((r) => r.failed || (r.status && r.status >= 400)).length,
    ttfb_ms: stats(ttfb), connect_ms: stats(conn), new_connections: conn.length,
    xcache: Object.fromEntries([...new Set(net.map((r) => r.xcache))].map((x) => [String(x), net.filter((r) => r.xcache === x).length])),
    per_request: REMOTE ? net.map((r) => ({ path: r.url.replace(BASE, "/"), status: r.status, wire: r.wire, proto: r.protocol, xcache: r.xcache,
      ttfb: r.timing ? Math.round(r.timing.receiveHeadersStart ?? r.timing.receiveHeadersEnd) : null,
      total: r.t1 && r.t0 ? Math.round((r.t1 - r.t0) * 1000) : null })) : undefined,
  };
}

async function withBrowser(fn) {
  const b = await launch({ profileRoot: dirname(outPath) });
  try { return await fn(b); } finally { await b.close(); }
}
async function newCtx(b, extra = {}) {
  const ctx = await b.newContext({ ...PROF, idleOrigin: REMOTE ? ORIGIN : undefined, ...extra });
  await b.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false }, ctx.page);
  await ctx.addInit(WATCH);
  return ctx;
}
const QUIET = 900; // > the 400 ms poster settle in components.js, so poster shard fetches are counted

// ---------- landing ----------
async function landing() {
  const out = { runs: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let i = 0; i < RUNS; i++) {
      const ctx = await newCtx(b);
      await ctx.navigate(BASE);
      await ctx.waitFor(`window.__qa && window.__qa.t.form`, { timeout: 120000 });
      const atReady = sumReq(ctx.since(0));
      await ctx.idle({ quiet: QUIET, timeout: 120000 });
      const t = await ctx.eval(`({ready: __qa.t.form, fcp: (performance.getEntriesByName('first-contentful-paint')[0]||{}).startTime,
        load: performance.getEntriesByType('navigation')[0].loadEventEnd, ttfb_doc: performance.getEntriesByType('navigation')[0].responseStart})`);
      out.runs.push({ ...t, at_ready: atReady, at_idle: sumReq(ctx.since(0)), heap: await ctx.heap() });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
  });
  const S = stats;
  out.summary = {
    ready_ms: S(out.runs.map((x) => x.ready)), fcp_ms: S(out.runs.map((x) => x.fcp)), load_ms: S(out.runs.map((x) => x.load)),
    doc_ttfb_ms: S(out.runs.map((x) => x.ttfb_doc)),
    wire_at_ready: S(out.runs.map((x) => x.at_ready.wire_bytes)), wire_at_idle: S(out.runs.map((x) => x.at_idle.wire_bytes)),
    body_at_idle: S(out.runs.map((x) => x.at_idle.body_bytes)),
    requests_at_idle: S(out.runs.map((x) => x.at_idle.network_requests)), by_category: out.runs[0].at_idle.by_category,
    ttfb_ms_run0: out.runs[0].at_idle.ttfb_ms, failed: out.runs.flatMap((x) => x.at_idle.failed),
    third_party: [...new Set(out.runs.flatMap((x) => x.at_idle.third_party))],
    console_count: out.console.length, console: out.console.slice(0, 5),
  };
  return out;
}

// ---------- film pages ----------
async function film() {
  const ids = OPTS.ids || [578, 2856];
  const out = { films: {}, console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const id of ids) {
      out.films[id] = [];
      for (let i = 0; i < RUNS; i++) {
        const ctx = await newCtx(b);
        await ctx.navigate(`${BASE}#/film/${id}`);
        await ctx.waitFor(`window.__qa && (window.__qa.t.nb10 || window.__qa.t.outside || document.querySelector('#main .state'))`, { timeout: 120000 });
        const atReady = sumReq(ctx.since(0));
        await ctx.idle({ quiet: QUIET, timeout: 120000 });
        const t = await ctx.eval(`({title_ms: __qa.t.film_title ?? null, nb10_ms: __qa.t.nb10 ?? null, outside_ms: __qa.t.outside ?? null,
          h1: document.querySelector('h1.profile-title')?.textContent ?? null,
          rows: document.querySelectorAll('section[aria-labelledby=sim-h] ol.strips > li').length,
          state: document.querySelector('#main .state')?.textContent?.slice(0,120) ?? null})`);
        out.films[id].push({ ...t, at_ready: atReady, req: sumReq(ctx.since(0)) });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
  });
  out.summary = Object.fromEntries(Object.entries(out.films).map(([id, rs]) => [id, {
    h1: rs[0].h1, rows: rs[0].rows, state: rs[0].state, outside: rs[0].outside_ms != null,
    title_ms: stats(rs.map((x) => x.title_ms)), nb10_ms: stats(rs.map((x) => x.nb10_ms)),
    wire_at_ready: stats(rs.map((x) => x.at_ready.wire_bytes)), wire_at_idle: stats(rs.map((x) => x.req.wire_bytes)),
    requests_at_idle: stats(rs.map((x) => x.req.network_requests)),
    data_requests: stats(rs.map((x) => Object.entries(x.req.by_category).filter(([k]) => !["js", "fonts", "css-svg", "html-other"].includes(k)).reduce((a, [, v]) => a + v.n, 0))),
    data_wire: stats(rs.map((x) => Object.entries(x.req.by_category).filter(([k]) => !["js", "fonts", "css-svg", "html-other"].includes(k)).reduce((a, [, v]) => a + v.bytes, 0))),
    by_category: rs[0].req.by_category, posters: rs[0].req.poster_requests, failed: rs.flatMap((x) => x.req.failed),
    ttfb_ms_run0: rs[0].req.ttfb_ms,
  }]));
  out.summary.console_count = out.console.length; out.summary.console = out.console.slice(0, 5);
  return out;
}

// ---------- explore first screen ----------
async function explore() {
  const out = { runs: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let i = 0; i < RUNS; i++) {
      const ctx = await newCtx(b);
      await ctx.navigate(`${BASE}#/explore`);
      await ctx.waitFor(`window.__qa && (window.__qa.t.tile1 || document.querySelector('#main .state'))`, { timeout: 180000 });
      const atTiles = sumReq(ctx.since(0));
      await ctx.idle({ quiet: QUIET, timeout: 180000 });
      const t = await ctx.eval(`({tile1_ms: __qa.t.tile1 ?? null, tiles: document.querySelectorAll('ul.wall li a.tile').length,
        in_view: [...document.querySelectorAll('ul.wall li a.tile')].filter(a=>{const r=a.getBoundingClientRect();return r.top<innerHeight&&r.bottom>0;}).length,
        state: document.querySelector('#main .state')?.textContent?.slice(0,120) ?? null, done: performance.now()})`);
      out.runs.push({ ...t, at_tiles: atTiles, req: sumReq(ctx.since(0)) });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
  });
  const rs = out.runs;
  out.summary = { tile1_ms: stats(rs.map((x) => x.tile1_ms)), settled_ms: stats(rs.map((x) => x.done)), tiles: rs[0].tiles, in_view: rs[0].in_view, state: rs[0].state,
    wire_at_tiles: stats(rs.map((x) => x.at_tiles.wire_bytes)), wire_at_idle: stats(rs.map((x) => x.req.wire_bytes)),
    requests_at_idle: stats(rs.map((x) => x.req.network_requests)), by_category: rs[0].req.by_category,
    posters: rs[0].req.poster_requests, poster_failed: rs[0].req.poster_failed, failed: rs.flatMap((x) => x.req.failed),
    ttfb_ms_run0: rs[0].req.ttfb_ms, console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// One title lookup in Explore: set the box, wait until the status line changes. Returns ms and the result.
const TITLE_ONE = (q) => `(async () => {
  const inp = document.querySelector('#x-q');
  const cnt = document.querySelector('.explore p[role=status]');
  cnt.textContent = '__qa__';
  const t0 = performance.now();
  const done = new Promise((res) => {
    const mo = new MutationObserver(() => { if (cnt.textContent !== '__qa__') { mo.disconnect(); res(performance.now()); } });
    mo.observe(cnt, { childList: true, characterData: true, subtree: true });
    setTimeout(() => { mo.disconnect(); res(null); }, 60000);
  });
  inp.value = ${JSON.stringify(q)};
  inp.dispatchEvent(new Event('input'));
  const t1 = await done;
  const tiles = [...document.querySelectorAll('ul.wall li a.tile')];
  return { ms: t1 == null ? null : t1 - t0, count: cnt.textContent,
    empty: document.querySelector('ul.wall .wall-empty')?.textContent?.slice(0,100) ?? null,
    n: tiles.length, top3: tiles.slice(0,3).map(a => Number(a.getAttribute('href').split('/').pop())),
    top3t: tiles.slice(0,3).map(a => a.querySelector('.tile-t')?.textContent) };
})()`;

async function exploreReady(ctx) {
  await ctx.navigate(`${BASE}#/explore`);
  await ctx.waitFor(`window.__qa && window.__qa.t.tile1 && document.querySelector('#x-q')`, { timeout: 180000 });
  await ctx.idle({ quiet: QUIET, timeout: 180000 });
}

// ---------- title search, cold (fresh context per query; Explore loaded and idle first) ----------
async function titleCold() {
  const qs = (OPTS.titles || TITLE_QUERIES).slice(0, OPTS.limit || 999);
  const out = { runs: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const q of qs) {
      const ctx = await newCtx(b);
      await exploreReady(ctx);
      const m0 = ctx.mark();
      const r = await ctx.eval(TITLE_ONE(q));
      const atResult = sumReq(ctx.since(m0));
      await ctx.idle({ quiet: QUIET, timeout: 120000 });
      const all = sumReq(ctx.since(m0));
      out.runs.push({ q, ...r, lookup: atResult, with_posters: all });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
  });
  const rs = out.runs;
  const bytesOf = (x, cats) => cats.reduce((a, c) => a + ((x.by_category[c] || {}).bytes || 0), 0);
  const nOf = (x, cats) => cats.reduce((a, c) => a + ((x.by_category[c] || {}).n || 0), 0);
  out.summary = { n: rs.length, ms: stats(rs.map((x) => x.ms)),
    no_result: rs.filter((x) => x.ms == null).map((x) => x.q),
    lookup_title_bytes: stats(rs.map((x) => bytesOf(x.lookup, ["titles", "titles-index"]))),
    lookup_title_files: stats(rs.map((x) => nOf(x.lookup, ["titles", "titles-index"]))),
    after_idle_wire: stats(rs.map((x) => x.with_posters.wire_bytes)),
    after_idle_films_shards: stats(rs.map((x) => nOf(x.with_posters, ["films"]))),
    failed: rs.flatMap((x) => x.with_posters.failed),
    results: rs.map((x) => ({ q: x.q, ms: x.ms && Math.round(x.ms), count: x.count, empty: x.empty, top3: x.top3, top3t: x.top3t })),
    console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// ---------- title search, typed (one context; one input event per character; waits for each result) ----------
async function titleTyped() {
  const qs = (OPTS.titles || TITLE_QUERIES).slice(0, OPTS.limit || 999);
  const out = { keys: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await newCtx(b);
    await exploreReady(ctx);
    for (const q of qs) {
      const chars = [...q];
      for (let k = 1; k <= chars.length; k++) {
        const prefix = chars.slice(0, k).join("");
        const m0 = ctx.mark();
        const r = await ctx.eval(TITLE_ONE(prefix));
        const req = sumReq(ctx.since(m0));
        const kind = /titles$/.test(r.count) ? "titles" : r.empty && /at least/.test(r.empty) ? "too-short" : r.count === "" ? "too-short" : /^[\d,]+ of [\d,]+ films/.test(r.count) || k < 2 ? "wall" : r.empty ? "no-match" : "other";
        out.keys.push({ q, prefix, k, ms: r.ms, kind, count: r.count, net_files: req.network_requests, net_bytes: req.wire_bytes });
        await sleep(30);
      }
      await ctx.idle({ quiet: 500, timeout: 120000 });
    }
    out.session = sumReq(ctx.since(0));
    out.console.push(...ctx.console, ...ctx.exceptions);
    await ctx.close();
  });
  const look = out.keys.filter((x) => x.kind === "titles" || x.kind === "no-match");
  out.summary = { keystrokes: out.keys.length, lookups: look.length, kinds: Object.fromEntries([...new Set(out.keys.map((x) => x.kind))].map((k) => [k, out.keys.filter((x) => x.kind === k).length])),
    lookup_ms: stats(look.map((x) => x.ms)), lookup_ms_with_fetch: stats(look.filter((x) => x.net_files > 0).map((x) => x.ms)),
    lookup_ms_no_fetch: stats(look.filter((x) => x.net_files === 0).map((x) => x.ms)),
    all_keys_ms: stats(out.keys.map((x) => x.ms)),
    session_wire: out.session.wire_bytes, session_requests: out.session.network_requests, session_by: out.session.by_category,
    failed: out.session.failed, console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// ---------- BM25 synopsis search ----------
// Submits through the workspace form and times, in the page: list rendered, first-screen rows titled, rows 1..10 titled,
// aria-busy false. Rows only fill when near the screen (whenVisible), so after the list renders the page is scrolled one
// row at a time (as a reader would) until row 10 is in view; "top10_titled_ms" includes that.
const BM25_ONE = (q) => `(async () => {
  const f = document.querySelector('.ws-input form[role=search]');
  const ta = f.querySelector('textarea');
  const res = document.querySelector('section.results');
  ta.value = ${JSON.stringify(q)};
  ta.dispatchEvent(new Event('input'));
  const before = (window.__sfTimings||[]).length;
  const T = {};
  const titled = (li) => { const a = li.querySelector('h3.strip-title a'); return a && a.textContent !== ${JSON.stringify(ROW_LOADING)}; };
  const lis = () => [...res.querySelectorAll('ol.strips > li')];
  const check = () => {
    const now = performance.now() - t0;
    const L = lis();
    if (L.length && T.list == null) T.list = now;
    if (L.length) {
      const view = L.filter((li) => { const r = li.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; });
      if (T.screen == null && view.length && view.every(titled)) { T.screen = now; T.screen_rows = view.length; }
      const top = L.slice(0, 10);
      if (T.top10 == null && top.length && top.every(titled)) T.top10 = now;
      if (T.top1 == null && titled(L[0])) T.top1 = now;
    }
    if (res.getAttribute('aria-busy') === 'false' && T.list != null && T.busy_off == null) T.busy_off = now;
    if (res.querySelector('.state, .note.error') && T.state == null) T.state = now;
  };
  const mo = new MutationObserver(check);
  mo.observe(res, { childList: true, subtree: true, attributes: true, characterData: true });
  const t0 = performance.now();
  f.requestSubmit();
  const deadline = t0 + 120000;
  // wait for the list (or a state), then scroll row by row to row 10
  while (T.list == null && T.state == null && performance.now() < deadline) await new Promise(r => setTimeout(r, 5));
  let scrolled = 0;
  while (T.list != null && T.top10 == null && performance.now() < deadline) {
    const L = lis();
    const firstUntitled = L.slice(0, 10).find((li) => !titled(li));
    if (firstUntitled) {
      const r = firstUntitled.getBoundingClientRect();
      if (r.top > innerHeight) { window.scrollBy(0, Math.min(r.top - innerHeight + r.height, 400)); scrolled++; }
    }
    check();
    await new Promise(r => setTimeout(r, 10));
  }
  while (T.busy_off == null && T.state == null && performance.now() < deadline) { check(); await new Promise(r => setTimeout(r, 5)); }
  mo.disconnect();
  window.scrollTo(0, 0);
  const tl = (window.__sfTimings||[]).slice(before);
  const g = (n) => tl.filter(x => x.name === n).pop();
  return { ...T, scrolled, worker_ms: g('sf:bm25-end') ? g('sf:bm25-end').worker_score_ms : null,
    mark_titles_ms: g('sf:bm25') ? g('sf:bm25').ms : null,
    rows: lis().length, top5: lis().slice(0,5).map(li => Number(li.dataset.id)),
    errors: [...res.querySelectorAll('.note.error')].map(e => e.textContent.trim().slice(0,100)),
    states: [...res.querySelectorAll('.state .state-title')].map(e => e.textContent.trim()) };
})()`;

function queries() {
  const golden = OPTS.golden ? JSON.parse(readFileSync(OPTS.golden, "utf8")).queries : [];
  const g = golden.map((x) => ({ q: x.query, want: x.top5.map((y) => y.tmdb_id) }));
  const extra = (OPTS.queries || EXTRA_QUERIES).map((q) => ({ q, want: null }));
  return [...g, ...extra].slice(0, OPTS.limit || 999);
}
const goldOk = (want, got) => want == null ? null : want.length ? JSON.stringify(want) === JSON.stringify(got) : got.length === 0;

async function wsReady(ctx) {
  await ctx.navigate(`${BASE}#/investigate`);
  await ctx.waitFor(`window.__qa && window.__qa.t.ws`, { timeout: 120000 });
  await ctx.idle({ quiet: 300, timeout: 120000 });
}

function bm25Summary(rs) {
  const nOf = (x, c) => ((x.by_category[c] || {}).n || 0);
  const bOf = (x, c) => ((x.by_category[c] || {}).bytes || 0);
  return { n: rs.length, list_ms: stats(rs.map((x) => x.list)), top1_titled_ms: stats(rs.map((x) => x.top1)),
    screen_titled_ms: stats(rs.map((x) => x.screen)), screen_rows: stats(rs.map((x) => x.screen_rows)),
    top10_titled_ms: stats(rs.map((x) => x.top10)), busy_off_ms: stats(rs.map((x) => x.busy_off)),
    worker_ms: stats(rs.map((x) => x.worker_ms)), scrolled_steps: stats(rs.map((x) => x.scrolled)),
    wire: stats(rs.map((x) => x.req.wire_bytes)), requests: stats(rs.map((x) => x.req.network_requests)),
    bm25_wire: stats(rs.map((x) => bOf(x.req, "bm25") + bOf(x.req, "bm25-docs") + bOf(x.req, "bm25-index"))),
    films_shards: stats(rs.map((x) => nOf(x.req, "films"))), films_wire: stats(rs.map((x) => bOf(x.req, "films"))),
    golden_checked: rs.filter((x) => x.gold != null).length, golden_pass: rs.filter((x) => x.gold === true).length,
    golden_fail: rs.filter((x) => x.gold === false).map((x) => ({ q: x.q, want: x.want, got: x.top5 })),
    with_errors: rs.filter((x) => x.errors.length).map((x) => ({ q: x.q, errors: x.errors })),
    failed: rs.flatMap((x) => x.req.failed) };
}

async function bm25Cold() {
  const out = { runs: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let rep = 0; rep < RUNS; rep++) {
      for (const { q, want } of queries()) {
        const ctx = await newCtx(b);
        await wsReady(ctx);
        const m0 = ctx.mark();
        const r = await ctx.eval(BM25_ONE(q));
        await ctx.idle({ quiet: QUIET, timeout: 120000 });
        out.runs.push({ rep, q, want, gold: goldOk(want, r.top5), ...r, req: sumReq(ctx.since(m0)) });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
  });
  out.summary = { ...bm25Summary(out.runs), console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// Warm: one context; pass 1 runs every query once (shared cache = a session), pass 2 repeats them (all cached).
async function bm25Warm() {
  const out = { pass1: [], pass2: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await newCtx(b);
    await wsReady(ctx);
    for (const pass of ["pass1", "pass2"]) {
      for (const { q, want } of queries()) {
        const m0 = ctx.mark();
        const r = await ctx.eval(BM25_ONE(q));
        await ctx.idle({ quiet: 300, timeout: 120000 });
        out[pass].push({ q, want, gold: goldOk(want, r.top5), ...r, req: sumReq(ctx.since(m0)) });
      }
    }
    out.heap = await ctx.heap();
    out.console.push(...ctx.console, ...ctx.exceptions);
    await ctx.close();
  });
  out.summary = { session: bm25Summary(out.pass1), repeat: bm25Summary(out.pass2), heap: out.heap, console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// ---------- compare (P2B, 2026-12-23) ----------
// Two films: #/compare/a/b, done when the facts table (#facts-h) is in the page. Pick list: #/compare/a, done when
// the 24th pick row is titled (or the list shows a state). Selectors from web/ui/views/compare.js on 2026-12-23.
async function compare() {
  const pairs = OPTS.pairs || [[578, 9360]];
  const picks = OPTS.picks || [578];
  const out = { pairs: {}, picks: {}, console: [] };
  // The pick list renders only after its 24 rows are titled (compare.js), so li:nth-child(24) means "titled".
  const one = async (b, hash, key) => {
    const ctx = await newCtx(b);
    await ctx.navigate(`${BASE}#${hash}`);
    await ctx.waitFor(`window.__qa && (window.__qa.t.${key} || document.querySelector('#main .state'))`, { timeout: 120000 });
    await ctx.idle({ quiet: QUIET, timeout: 120000 });
    const t = await ctx.eval(`({done_ms: __qa.t.${key} ?? null, h1: document.querySelector('#main h1')?.textContent ?? null,
      picks: document.querySelectorAll('ul.pick-list a.pick').length,
      state: document.querySelector('#main .state')?.textContent?.slice(0,120) ?? null})`);
    const r = { ...t, req: sumReq(ctx.since(0)) };
    out.console.push(...ctx.console, ...ctx.exceptions);
    await ctx.close();
    return r;
  };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const [a, c] of pairs) {
      out.pairs[`${a}/${c}`] = [];
      for (let i = 0; i < RUNS; i++) out.pairs[`${a}/${c}`].push(await one(b, `/compare/${a}/${c}`, "facts"));
    }
    for (const a of picks) {
      out.picks[a] = [];
      for (let i = 0; i < RUNS; i++) out.picks[a].push(await one(b, `/compare/${a}`, "pick24"));
    }
  });
  const sum = (rs) => ({ h1: rs[0].h1, picks: rs[0].picks, state: rs[0].state, done_ms: stats(rs.map((x) => x.done_ms)),
    wire_at_idle: stats(rs.map((x) => x.req.wire_bytes)), requests_at_idle: stats(rs.map((x) => x.req.network_requests)),
    data_requests: stats(rs.map((x) => Object.entries(x.req.by_category).filter(([k]) => !["js", "fonts", "css-svg", "html-other"].includes(k)).reduce((a, [, v]) => a + v.n, 0))),
    data_wire: stats(rs.map((x) => Object.entries(x.req.by_category).filter(([k]) => !["js", "fonts", "css-svg", "html-other"].includes(k)).reduce((a, [, v]) => a + v.bytes, 0))),
    by_category: rs[0].req.by_category, failed: rs.flatMap((x) => x.req.failed) });
  out.summary = { pairs: Object.fromEntries(Object.entries(out.pairs).map(([k, rs]) => [k, sum(rs)])),
    picks: Object.fromEntries(Object.entries(out.picks).map(([k, rs]) => [k, sum(rs)])),
    console_count: out.console.length, console: out.console.slice(0, 5) };
  return out;
}

// ---------- probe: layout facts used to design the scenarios ----------
async function probe() {
  const out = {};
  await withBrowser(async (b) => {
    const ctx = await newCtx(b);
    await wsReady(ctx);
    const r = await ctx.eval(BM25_ONE("a great white shark terrorises a small beach town"));
    out.bm25 = r;
    out.heights = await ctx.eval(`[...document.querySelectorAll('section.results ol.strips > li')].slice(0,10).map(li=>Math.round(li.getBoundingClientRect().height))`);
    out.first_top = await ctx.eval(`Math.round(document.querySelector('section.results ol.strips > li')?.getBoundingClientRect().top ?? -1)`);
    await ctx.close();
  });
  return out;
}

const scenarios = { probe, compare, landing, film, explore, "title-cold": titleCold, "title-typed": titleTyped, "bm25-cold": bm25Cold, "bm25-warm": bm25Warm };
if (!scenarios[scenario]) { console.error(`unknown scenario ${scenario}`); process.exit(2); }
const t0 = Date.now();
const result = await scenarios[scenario]();
Object.assign(result, { scenario, base: BASE, profile: profArg || "none", settings: PROF, n_runs: RUNS, opts: OPTS, wall_s: (Date.now() - t0) / 1000,
  machine: "Apple M4 Pro", viewport: "1280x900" });
writeFileSync(outPath, JSON.stringify(result, null, 1));
console.log(JSON.stringify(result.summary || result, null, 1).slice(0, 6000));
