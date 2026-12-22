// 09 P1 proof-slice browser acceptance run (docs/qa/P1S_ACCEPTANCE_RESULTS.md).
// Drives installed Google Chrome headless over CDP against a local static server. Node 24, no packages.
//
// Usage (from the worktree root, server already running on the assembled site):
//   node tests/e2e/p1s_acceptance.mjs <scenario> <baseURL> <expected.json> <golden.json> <out.json> [runs]
// scenarios: perf-none | perf-lan4g | perf-slow4g | warm | golden | golden-hash | neighbours | wording | a11y | reset
// Re-run 2 (2026-12-22): progressive search (titles, then snippets; aria-busy), result links inside div.with-thumb,
// posters from image.tmdb.org counted as an allowed third-party origin (ALLOWED_THIRD_PARTY), forced-reset scenario.
// expected.json comes from tests/e2e/make_expected.py; golden.json is experiments/retrieval/p1s/golden/bm25_proof_s5000.json.

import { readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { launch, stats } from "./cdp.mjs";

const [scenario, BASE, expectedPath, goldenPath, outPath, runsArg] = process.argv.slice(2);
if (!outPath) { console.error("usage: see header"); process.exit(2); }
const RUNS = Number(runsArg || 20);
const EXP = JSON.parse(readFileSync(expectedPath, "utf8"));
const GOLD = JSON.parse(readFileSync(goldenPath, "utf8"));
const ORIGIN = new URL(BASE).origin;
// Allowed third-party origin since the poster change (00, 2026-12-22). Counted separately, never as a failure.
const ALLOWED_THIRD_PARTY = ["https://image.tmdb.org/"];
const isAllowed3p = (u) => ALLOWED_THIRD_PARTY.some((o) => u.startsWith(o));

// Throttle profiles. Emulation on one M4 Pro; not a phone or a mid-range laptop measurement.
const PROFILES = {
  none: { network: null, cpu: 1 },
  // 09's own network profile (P1_ACCEPTANCE_CRITERIA.md 2.6): 10 Mbit/s down, 2 Mbit/s up, 80 ms RTT; plus 4x CPU.
  lan4g: { network: { latency: 80, downloadThroughput: 1_250_000, uploadThroughput: 250_000 }, cpu: 4 },
  // Slow-4G-like (DevTools' former "Fast 3G" numbers, from memory, Unverified): 562.5 ms, 1.44/0.675 Mbit/s; 4x CPU.
  slow4g: { network: { latency: 562.5, downloadThroughput: 180_000, uploadThroughput: 84_375 }, cpu: 4 },
};

const Q3 = "shark beach town";
const Q10 = "a lonely detective investigates the murder of a wealthy widow in a remote mountain village in winter";

const T = (name) => `(window.__sfTimings||[]).find(x=>x.name===${JSON.stringify(name)})`;
const READY = `(${T("sf:manifest-loaded")}) && !document.getElementById('search-q').disabled`;
const NB_DONE = `document.querySelectorAll('#film-detail table.neighbours tbody tr').length`;

function sumReq(all) {
  const posters = all.filter((r) => r && isAllowed3p(r.url));
  const list = all.filter((r) => r && !isAllowed3p(r.url));
  const net = list.filter((r) => r && !r.fromCache);
  return {
    requests: list.length,
    network_requests: net.length,
    payload_bytes: net.reduce((a, r) => a + (r.body || 0), 0),
    wire_bytes: net.reduce((a, r) => a + (r.wire || 0), 0),
    data_payload_bytes: net.filter((r) => r.url.includes("/data/")).reduce((a, r) => a + (r.body || 0), 0),
    failed: list.filter((r) => r.failed || (r.status && r.status >= 400)).map((r) => ({ url: r.url, status: r.status, failed: r.failed })),
    third_party: list.filter((r) => !r.url.startsWith(ORIGIN) && !r.url.startsWith("data:")).map((r) => r.url),
    poster_requests: posters.length,
    poster_failed: posters.filter((r) => r.failed || (r.status && r.status >= 400)).length,
  };
}

// Submit a query through the form and time it in the page: submit -> results (or a status) in the DOM -> next frame.
function submitQuery(q) {
  return `(async () => {
    const box = document.getElementById('search-results');
    const ta = document.getElementById('search-q');
    const before = (window.__sfTimings||[]).length;
    ta.value = ${JSON.stringify(q)};
    const t0 = performance.now();
    let t1 = null;
    const done = new Promise((res) => {
      const ok = () => box.querySelector('ol.results, p.status');
      const full = () => box.getAttribute('aria-busy') === 'false' && ok();
      const check = () => {
        if (t1 == null && ok()) t1 = performance.now();
        if (t1 != null && full()) { mo.disconnect(); res(performance.now()); }
      };
      const mo = new MutationObserver(check);
      mo.observe(box, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-busy'] });
    });
    document.getElementById('search-form').requestSubmit();
    const tFull = await done;
    const t2 = await new Promise((r) => requestAnimationFrame(() => setTimeout(() => r(performance.now()), 0)));
    const tl = (window.__sfTimings||[]).slice(before);
    const end = tl.find((x) => x.name === 'sf:bm25-end');
    const ms = tl.find((x) => x.name === 'sf:bm25');
    const fm = tl.find((x) => x.name === 'sf:bm25-full');
    return {
      e2e_dom_ms: t1 - t0, e2e_full_ms: tFull - t0, e2e_frame_ms: t2 - t0,
      mark_bm25_ms: ms ? ms.ms : null, mark_full_ms: fm ? fm.ms : null,
      worker_ms: end ? end.worker_score_ms : null, scored: end ? end.scored : null,
      snippets: box.querySelectorAll('p.snippet').length,
      top5: [...box.querySelectorAll('ol.results > li')].slice(0, 5).map((li) => Number(li.querySelector('a[href^="#/film/"]').getAttribute('href').split('/').pop())),
      errors: [...box.querySelectorAll('p.status-error')].map((p) => p.textContent),
      info: [...box.querySelectorAll('p.status-info')].map((p) => p.textContent),
    };
  })()`;
}

async function withBrowser(fn) {
  const b = await launch({ profileRoot: dirname(outPath) });
  try { return await fn(b); } finally { await b.close(); }
}

// ---------------- performance: cold landing, cold film, cold first query ----------------
async function perf(profileName) {
  const prof = PROFILES[profileName];
  const out = { profile: profileName, settings: prof, landing: [], films: {}, bm25: { q3: [], q10: [] }, console: [], cpu: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    // (a) landing
    for (let i = 0; i < RUNS; i++) {
      const ctx = await b.newContext(prof);
      await ctx.navigate(BASE);
      await ctx.waitFor(READY, { timeout: 60000 });
      const atReady = sumReq(ctx.since(0));
      await ctx.idle();
      const t = await ctx.eval(`({ready: ${T("sf:manifest-loaded")}.t, manifest_ms: ${T("sf:manifest")}.ms,
        fcp: (performance.getEntriesByName('first-contentful-paint')[0]||{}).startTime,
        dcl: performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd})`);
      out.landing.push({ ...t, at_ready: atReady, at_idle: sumReq(ctx.since(0)), heap: await ctx.heap() });
      out.console.push(...ctx.console, ...ctx.exceptions);
      if (i === 0) out.cpu = [...ctx.sessions.values()].map((s) => ({ type: s.type, cpu: s.cpuThrottle || "n/a" }));
      await ctx.close();
    }
    // (b) cold film pages (direct URL)
    for (const f of EXP.cold_films) {
      const n = f.id === 578 ? RUNS : Math.max(5, Math.round(RUNS / 2));
      out.films[f.id] = { title: f.title, runs: [] };
      for (let i = 0; i < n; i++) {
        const ctx = await b.newContext(prof);
        await ctx.navigate(`${BASE}#/film/${f.id}`);
        await ctx.waitFor(`${T("sf:first-neighbours-rendered")} && ${NB_DONE} === 50`, { timeout: 90000 });
        await ctx.idle();
        const t = await ctx.eval(`({manifest_loaded: ${T("sf:manifest-loaded")}.t, cards_loaded: ${T("sf:cards-loaded")}.t,
          neighbours_rendered: ${T("sf:first-neighbours-rendered")}.t, film_to_neighbours_ms: ${T("sf:first-neighbours")}.ms,
          rows: ${NB_DONE}, h2: document.querySelector('#film-detail h2')?.textContent})`);
        out.films[f.id].runs.push({ ...t, req: sumReq(ctx.since(0)) });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
    // (c) first BM25 query after landing
    for (const [key, q] of [["q3", Q3], ["q10", Q10]]) {
      for (let i = 0; i < RUNS; i++) {
        const ctx = await b.newContext(prof);
        await ctx.navigate(BASE);
        await ctx.waitFor(READY, { timeout: 60000 });
        await ctx.idle();
        const m0 = ctx.mark();
        const r = await ctx.eval(submitQuery(q));
        await ctx.idle();
        const reqs = ctx.since(m0);
        const bm25Only = reqs.filter((x) => x.url.includes("/data/v1/bm25/"));
        out.bm25[key].push({ ...r, req: sumReq(reqs), bm25_files: sumReq(bm25Only), heap: await ctx.heap() });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
  });
  out.summary = {
    landing_ready_ms: stats(out.landing.map((x) => x.ready)),
    landing_payload_at_ready: stats(out.landing.map((x) => x.at_ready.payload_bytes)),
    landing_payload_at_idle: stats(out.landing.map((x) => x.at_idle.payload_bytes)),
    landing_requests_at_idle: stats(out.landing.map((x) => x.at_idle.network_requests)),
    films: Object.fromEntries(Object.entries(out.films).map(([id, f]) => [id, {
      title: f.title,
      neighbours_rendered_ms: stats(f.runs.map((x) => x.neighbours_rendered)),
      film_to_neighbours_ms: stats(f.runs.map((x) => x.film_to_neighbours_ms)),
      manifest_loaded_ms: stats(f.runs.map((x) => x.manifest_loaded)),
      cards_loaded_ms: stats(f.runs.map((x) => x.cards_loaded)),
      payload: stats(f.runs.map((x) => x.req.payload_bytes)),
      data_payload: stats(f.runs.map((x) => x.req.data_payload_bytes)),
      requests: stats(f.runs.map((x) => x.req.network_requests)),
    }])),
    bm25: Object.fromEntries(Object.entries(out.bm25).map(([k, rs]) => [k, {
      e2e_frame_ms: stats(rs.map((x) => x.e2e_frame_ms)),
      e2e_dom_ms: stats(rs.map((x) => x.e2e_dom_ms)),
      e2e_full_ms: stats(rs.map((x) => x.e2e_full_ms)),
      mark_full_ms: stats(rs.map((x) => x.mark_full_ms)),
      mark_bm25_ms: stats(rs.map((x) => x.mark_bm25_ms)),
      worker_ms: stats(rs.map((x) => x.worker_ms)),
      payload: stats(rs.map((x) => x.req.payload_bytes)),
      requests: stats(rs.map((x) => x.req.network_requests)),
      bm25_payload: stats(rs.map((x) => x.bm25_files.payload_bytes)),
      bm25_requests: stats(rs.map((x) => x.bm25_files.network_requests)),
      failures: rs.filter((x) => x.errors.length).length,
    }])),
    third_party: [...new Set([...out.landing.flatMap((x) => x.at_idle.third_party)])],
    console_count: out.console.length,
    heap_max: Math.max(...out.landing.map((x) => (x.heap.page || 0) + (x.heap.worker || 0)),
      ...Object.values(out.bm25).flat().map((x) => (x.heap.page || 0) + (x.heap.worker || 0))),
  };
  return out;
}

// ---------------- warm: second film page same shard / other shard; repeat query ----------------
async function warm(profileName = "none") {
  const prof = PROFILES[profileName];
  const out = { profile: profileName, runs: [] };
  const { first, same_shard, other_shard } = EXP.warm;
  const go = (id) => `(async () => {
    const t0 = performance.now();
    location.hash = '#/film/${id}';
    for (;;) {
      const h2 = document.querySelector('#film-detail h2');
      const rows = document.querySelectorAll('#film-detail table.neighbours tbody tr').length;
      if (h2 && rows === 50 && location.hash === '#/film/${id}' && document.querySelector('#film-detail a[href="https://www.themoviedb.org/movie/${id}"]')) break;
      await new Promise((r) => setTimeout(r, 1));
    }
    const t1 = performance.now();
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
    return { ms: t1 - t0, frame_ms: performance.now() - t0 };
  })()`;
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let i = 0; i < RUNS; i++) {
      const ctx = await b.newContext(prof);
      await ctx.navigate(`${BASE}#/film/${first}`);
      await ctx.waitFor(`${T("sf:first-neighbours-rendered")} && ${NB_DONE} === 50`);
      await ctx.idle();
      const run = {};
      for (const [k, id] of [["same_shard", same_shard], ["other_shard", other_shard], ["back_to_first", first]]) {
        const m = ctx.mark();
        const r = await ctx.eval(go(id));
        await ctx.idle({ quiet: 150 });
        run[k] = { id, ...r, req: sumReq(ctx.since(m)) };
      }
      // Reload the page: HTTP cache warm, in-memory LRU gone.
      const m = ctx.mark();
      await ctx.navigate(`${BASE}?r=${i}#/film/${other_shard}`);
      await ctx.waitFor(`${T("sf:first-neighbours-rendered")} && ${NB_DONE} === 50`);
      await ctx.idle({ quiet: 150 });
      run.reload = { id: other_shard, neighbours_rendered: (await ctx.eval(`${T("sf:first-neighbours-rendered")}.t`)),
        req: sumReq(ctx.since(m)) };
      // Warm BM25: first query (cold shards), new words, then the same query again (all files in memory).
      const g = GOLD.queries;
      ctx.mark();
      await ctx.eval(`location.hash='#/search'`);
      run.q_first = await ctx.eval(submitQuery(g[0].query));
      run.q_new_words = await ctx.eval(submitQuery(g[1].query));
      run.q_repeat = await ctx.eval(submitQuery(g[0].query));
      run.q_repeat2 = await ctx.eval(submitQuery(g[1].query));
      out.runs.push(run);
      await ctx.close();
    }
  });
  const pick = (k, f) => stats(out.runs.map((r) => f(r[k])));
  out.summary = {
    same_shard_ms: pick("same_shard", (x) => x.frame_ms),
    same_shard_requests: pick("same_shard", (x) => x.req.network_requests),
    same_shard_payload: pick("same_shard", (x) => x.req.payload_bytes),
    other_shard_ms: pick("other_shard", (x) => x.frame_ms),
    other_shard_requests: pick("other_shard", (x) => x.req.network_requests),
    other_shard_payload: pick("other_shard", (x) => x.req.payload_bytes),
    back_to_first_ms: pick("back_to_first", (x) => x.frame_ms),
    back_to_first_requests: pick("back_to_first", (x) => x.req.network_requests),
    reload_neighbours_rendered_ms: pick("reload", (x) => x.neighbours_rendered),
    reload_network_requests: pick("reload", (x) => x.req.network_requests),
    reload_payload: pick("reload", (x) => x.req.payload_bytes),
    q_new_words_e2e: pick("q_new_words", (x) => x.e2e_frame_ms),
    q_new_words_worker: pick("q_new_words", (x) => x.worker_ms),
    q_repeat_e2e: stats(out.runs.flatMap((r) => [r.q_repeat.e2e_frame_ms, r.q_repeat2.e2e_frame_ms])),
    q_repeat_worker: stats(out.runs.flatMap((r) => [r.q_repeat.worker_ms, r.q_repeat2.worker_ms])),
    q_repeat_dom: stats(out.runs.flatMap((r) => [r.q_repeat.e2e_dom_ms, r.q_repeat2.e2e_dom_ms])),
    q_new_words_dom: pick("q_new_words", (x) => x.e2e_dom_ms),
    q_first_dom: pick("q_first", (x) => x.e2e_dom_ms),
    q_first_worker: pick("q_first", (x) => x.worker_ms),
    q_first_full: pick("q_first", (x) => x.e2e_full_ms),
    q_new_words_full: pick("q_new_words", (x) => x.e2e_full_ms),
    q_repeat_full: stats(out.runs.flatMap((r) => [r.q_repeat.e2e_full_ms, r.q_repeat2.e2e_full_ms])),
  };
  return out;
}

// ---------------- golden BM25 through the UI, repeated ----------------
function checkGolden(q, r) {
  const want = q.top5.map((x) => x.tmdb_id);
  const ok = want.length ? JSON.stringify(r.top5) === JSON.stringify(want)
    : r.top5.length === 0 && r.info.length > 0;
  return { ok, want, got: r.top5, errors: r.errors, info: r.info };
}

async function golden(viaHash) {
  const out = { mode: viaHash ? "fresh context per query, hash URL" : "fresh context per rep, 10 queries via form",
    cacheDisabled: true, reps: RUNS, results: [], failures: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let rep = 0; rep < RUNS; rep++) {
      if (!viaHash) {
        const ctx = await b.newContext({ cacheDisabled: true });
        await ctx.navigate(`${BASE}#/search`);
        await ctx.waitFor(READY);
        for (const q of GOLD.queries) {
          const r = await ctx.eval(submitQuery(q.query));
          const c = checkGolden(q, r);
          out.results.push({ rep, query: q.query, ok: c.ok, worker_ms: r.worker_ms, e2e: r.e2e_frame_ms });
          if (!c.ok || r.errors.length) out.failures.push({ rep, query: q.query, ...c, requests_failed: sumReq(ctx.since(0)).failed });
        }
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      } else {
        for (const q of GOLD.queries) {
          const ctx = await b.newContext({ cacheDisabled: true });
          await ctx.navigate(`${BASE}#/search?q=${encodeURIComponent(q.query)}`);
          await ctx.waitFor(`document.querySelector('#search-results ol.results, #search-results p.status') && document.getElementById('search-results').getAttribute('aria-busy') === 'false'`);
          await ctx.idle({ quiet: 100 });
          const r = await ctx.eval(`({top5: [...document.querySelectorAll('#search-results ol.results > li')].slice(0,5).map(li=>Number(li.querySelector('a[href^="#/film/"]').getAttribute('href').split('/').pop())),
            errors: [...document.querySelectorAll('#search-results p.status-error')].map(p=>p.textContent),
            info: [...document.querySelectorAll('#search-results p.status-info')].map(p=>p.textContent)})`);
          const c = checkGolden(q, r);
          out.results.push({ rep, query: q.query, ok: c.ok });
          if (!c.ok || r.errors.length) out.failures.push({ rep, query: q.query, ...c, requests_failed: sumReq(ctx.since(0)).failed });
          out.console.push(...ctx.console, ...ctx.exceptions);
          await ctx.close();
        }
      }
    }
  });
  out.summary = { queries_run: out.results.length, pass: out.results.filter((x) => x.ok).length,
    failures: out.failures.length, console_count: out.console.length,
    worker_ms: stats(out.results.map((x) => x.worker_ms)), e2e_ms: stats(out.results.map((x) => x.e2e)) };
  return out;
}

// ---------------- neighbours of 20 sampled films vs 03's parquet ----------------
async function neighbours() {
  const out = { films: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await b.newContext({});
    await ctx.navigate(BASE);
    await ctx.waitFor(READY);
    for (const f of EXP.neighbour_sample) {
      await ctx.eval(`location.hash='#/film/${f.id}'`);
      await ctx.waitFor(`location.hash==='#/film/${f.id}' && document.querySelector('#film-detail a[href="https://www.themoviedb.org/movie/${f.id}"]') && ${NB_DONE}===50`);
      const got = await ctx.eval(`[...document.querySelectorAll('#film-detail table.neighbours tbody tr')].map(tr=>({rank:Number(tr.cells[0].textContent), id:Number(tr.cells[1].querySelector('a').getAttribute('href').split('/').pop())}))`);
      const ids = got.map((x) => x.id);
      const ranksOk = got.every((x, i) => x.rank === i + 1);
      out.films.push({ id: f.id, title: f.title, match: JSON.stringify(ids) === JSON.stringify(f.neighbours), ranksOk,
        firstDiff: ids.findIndex((x, i) => x !== f.neighbours[i]) });
    }
    out.console.push(...ctx.console, ...ctx.exceptions);
    out.requests = sumReq(ctx.since(0));
    await ctx.close();
  });
  out.summary = { films: out.films.length, match: out.films.filter((x) => x.match && x.ranksOk).length };
  return out;
}

// ---------------- wording, attribution, noindex, states ----------------
const BANNED = /(plagiar\w*|\bcopied\b|\bcopying\b|\bstolen\b|ripped off|lifted from|knock-?off|\btheft\b|infring\w*|\binspired\b|\binspiration\b)/gi;
function wordingCheck() {
  // Runs in the page. Separates UI text from data text (overviews, snippets, titles from TMDB).
  return `(() => {
    const clone = document.body.cloneNode(true);
    const dataSel = 'blockquote.overview, p.snippet, #film-detail h2, table.neighbours tbody td:nth-child(2), ol.results a[href^="#/film/"], #film-detail p.meta, ol.results span.meta, ol.results .meta, p.matched, #title-results, .poster-none-title, .poster-none-note';
    const dataText = [...clone.querySelectorAll(dataSel)].map((e) => e.textContent).join('\\n');
    clone.querySelectorAll(dataSel).forEach((e) => e.remove());
    clone.querySelectorAll('textarea, input').forEach((e) => e.remove());
    const ui = clone.innerText || clone.textContent;
    return { ui, data: dataText, full: document.body.innerText,
      lang: document.documentElement.getAttribute('lang'),
      robots: document.querySelector('meta[name=robots]')?.content,
      footer: document.querySelector('footer').innerText,
      banner: document.getElementById('sample-banner').hidden ? null : document.getElementById('sample-banner').textContent };
  })()`;
}

async function wording() {
  const pages = [
    ["landing", "#/", null],
    ["film 578", "#/film/578", `${NB_DONE}===50`],
    ["film 20453 (hi)", "#/film/20453", `${NB_DONE}===50`],
    ["film not in build (1)", "#/film/1", `document.querySelector('#film-detail p.status')`],
    ["search golden 1", `#/search?q=${encodeURIComponent(GOLD.queries[0].query)}`, `document.querySelector('#search-results ol.results') && document.getElementById('search-results').getAttribute('aria-busy') === 'false'`],
    ["search Hindi", `#/search?q=${encodeURIComponent(GOLD.queries[8].query)}`, `document.querySelector('#search-results p.status')`],
    ["search stopwords", `#/search?q=${encodeURIComponent("the and of a")}`, `document.querySelector('#search-results p.status')`],
    ["search no match", `#/search?q=${encodeURIComponent("zzqx vbnmrt qwpl")}`, `document.querySelector('#search-results p.status')`],
  ];
  const out = { pages: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const [name, hash, cond] of pages) {
      const ctx = await b.newContext({});
      await ctx.navigate(`${BASE}${hash}`);
      await ctx.waitFor(READY);
      if (cond) await ctx.waitFor(cond);
      await ctx.idle({ quiet: 150 });
      const w = await ctx.eval(wordingCheck());
      const hits = (s) => [...s.matchAll(BANNED)].map((m) => s.slice(Math.max(0, m.index - 40), m.index + 40));
      const pct = (s) => [...s.matchAll(/%/g)].map((m) => s.slice(Math.max(0, m.index - 40), m.index + 10));
      const req = sumReq(ctx.since(0));
      out.pages.push({ poster_requests: req.poster_requests, poster_failed: req.poster_failed, name, hash, lang: w.lang, robots: w.robots, footer: w.footer, banner: w.banner,
        ui_banned: hits(w.ui), data_banned: hits(w.data), ui_pct: pct(w.ui), data_pct: pct(w.data),
        has_attribution: w.footer.includes("This product uses the TMDB API but is not endorsed or certified by TMDB."),
        has_snapshot: w.footer.includes("2026-12-15"),
        overview_source: /Source: TMDB overview, snapshot 2026-12-15/.test(w.full),
        state_text: await ctx.eval(`[...document.querySelectorAll('#film-detail p.status, #search-results p.status')].map(p=>p.textContent)`),
        requests: req.requests, third_party: req.third_party, console: [...ctx.console, ...ctx.exceptions] });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
    // robots.txt served
    const ctx = await b.newContext({});
    out.robots_txt = await ctx.eval(`1`).then(() => null);
    await ctx.navigate(`${BASE}robots.txt`);
    await ctx.waitFor(`document.body && document.body.innerText.length > 0`);
    out.robots_txt = await ctx.eval(`document.body.innerText`);
    await ctx.close();
  });
  return out;
}

// ---------------- accessibility smoke (keyboard only) ----------------
async function a11y() {
  const out = { steps: [], console: [] };
  const active = `(() => { const e = document.activeElement; if (!e) return null; const cs = getComputedStyle(e);
    return { tag: e.tagName.toLowerCase(), id: e.id || null, text: (e.textContent||'').trim().slice(0,40), href: e.getAttribute('href'),
      focusVisible: e.matches(':focus-visible'), outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor }; })()`;
  const headings = `[...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(h=>h.offsetParent!==null||h.tagName==='H1').map(h=>h.tagName+': '+h.textContent.trim().slice(0,40))`;
  const labels = `[...document.querySelectorAll('input,textarea,select,button')].map(e=>({tag:e.tagName.toLowerCase(), id:e.id,
    label: e.labels && e.labels.length ? e.labels[0].textContent.trim() : (e.getAttribute('aria-label') || (e.tagName==='BUTTON' ? e.textContent.trim() : null))}))`;
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await b.newContext({});
    await ctx.navigate(BASE);
    await ctx.waitFor(READY);
    out.lang = await ctx.eval(`document.documentElement.lang`);
    out.headings_landing = await ctx.eval(headings);
    out.labels = await ctx.eval(labels);
    // Tab order from the top of the page.
    const order = [];
    for (let i = 0; i < 6; i++) { await ctx.key("Tab"); order.push(await ctx.eval(active)); }
    out.tab_order_landing = order;
    // Film path: focus title box by Tab, type, Tab to first result, Enter.
    await ctx.eval(`document.activeElement && document.activeElement.blur(); window.scrollTo(0,0)`);
    let found = false;
    for (let i = 0; i < 10 && !found; i++) { await ctx.key("Tab"); found = (await ctx.eval(`document.activeElement.id`)) === "title-q"; }
    out.steps.push({ step: "Tab to title box", ok: found, focus: await ctx.eval(active) });
    await ctx.type("jaws");
    await ctx.waitFor(`document.querySelector('#title-results li a')`);
    await ctx.key("Tab");
    const f1 = await ctx.eval(active);
    out.steps.push({ step: "Tab from title box goes to first result", ok: f1.tag === "a" && /#\/film\//.test(f1.href || ""), focus: f1 });
    await ctx.key("Enter");
    await ctx.waitFor(`${NB_DONE}===50`);
    const f2 = await ctx.eval(active);
    out.steps.push({ step: "Enter opens film page; focus on its heading", ok: f2.tag === "h2", focus: f2,
      hash: await ctx.eval(`location.hash`) });
    out.headings_film = await ctx.eval(headings);
    // Search path: Shift+Tab back to the search tab, Enter, Tab to the textarea, type, Tab to the button, Enter.
    let back = false;
    for (let i = 0; i < 20 && !back; i++) { await ctx.key("Tab", { shift: true }); back = (await ctx.eval(`document.activeElement.id`)) === "tab-search"; }
    out.steps.push({ step: "Shift+Tab back to the search tab", ok: back, focus: await ctx.eval(active) });
    await ctx.key("Enter");
    await ctx.waitFor(`!document.getElementById('view-search').hidden`);
    out.steps.push({ step: "Enter on search tab shows the search view", ok: true, focus_after: await ctx.eval(active) });
    let ta = false;
    for (let i = 0; i < 5 && !ta; i++) { await ctx.key("Tab"); ta = (await ctx.eval(`document.activeElement.id`)) === "search-q"; }
    out.steps.push({ step: "Tab to search textarea", ok: ta, focus: await ctx.eval(active) });
    await ctx.type("a great white shark terrorises a small beach town");
    await ctx.key("Tab");
    const btn = await ctx.eval(active);
    out.steps.push({ step: "Tab to Search button", ok: btn.id === "search-go", focus: btn });
    await ctx.key("Enter");
    await ctx.waitFor(`document.querySelector('#search-results ol.results') && document.getElementById('search-results').getAttribute('aria-busy') === 'false'`);
    const r = await ctx.eval(`({first: document.querySelector('#search-results ol.results li a[href^="#/film/"]').getAttribute('href'), focus: document.activeElement.id})`);
    out.steps.push({ step: "Enter runs the search", ok: r.first === "#/film/578", result: r });
    out.headings_search = await ctx.eval(headings);
    // Ctrl/Enter inside textarea does not submit (plain textarea): record behaviour only.
    // Arrow keys on the tab list (ARIA tabs pattern expects Left/Right to move between tabs).
    await ctx.eval(`document.getElementById('tab-film').focus()`);
    await ctx.b.send("Input.dispatchKeyEvent", { type: "rawKeyDown", key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 }, ctx.page);
    await ctx.b.send("Input.dispatchKeyEvent", { type: "keyUp", key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 }, ctx.page);
    out.tabs_arrow_right = await ctx.eval(`document.activeElement.id`);
    out.tab_tabindex = await ctx.eval(`[...document.querySelectorAll('[role=tab]')].map(t=>({id:t.id, tabindex:t.getAttribute('tabindex'), selected:t.getAttribute('aria-selected')}))`);
    out.nav_current = await ctx.eval(`[...document.querySelectorAll('nav a[aria-current="page"]')].map(a=>a.id)`);
    out.role_tab_count = await ctx.eval(`document.querySelectorAll('[role=tab],[role=tablist],[role=tabpanel]').length`);
    out.status_role = await ctx.eval(`document.getElementById('status').getAttribute('role')`);
    out.console.push(...ctx.console, ...ctx.exceptions);
    await ctx.close();
  });
  return out;
}

// ---------------- forced resets on BM25 term shards (B1 retry check) ----------------
// CDP Fetch interception on the page session (it also pauses the worker's requests): the first `n` attempts for each
// term-shard URL fail with ConnectionReset, later attempts continue. n = 1, 2 should be absorbed by the page's retry;
// n = 3 (all attempts) must show the "could not be searched (network)" message.
async function reset() {
  const out = { modes: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const n of [1, 2, 3]) {
      const ctx = await b.newContext({ cacheDisabled: true });
      const attempts = new Map();
      let paused = 0;
      const off = b.on((m) => {
        if (m.method !== "Fetch.requestPaused") return;
        paused++;
        const url = m.params.request.url;
        const k = (attempts.get(url) || 0) + 1;
        attempts.set(url, k);
        const sid = m.sessionId;
        if (k <= n) b.send("Fetch.failRequest", { requestId: m.params.requestId, errorReason: "ConnectionReset" }, sid).catch(() => {});
        else b.send("Fetch.continueRequest", { requestId: m.params.requestId }, sid).catch(() => {});
      });
      await b.send("Fetch.enable", { patterns: [{ urlPattern: "*/data/v1/bm25/*.bin.gz", requestStage: "Request" }] }, ctx.page);
      await ctx.navigate(`${BASE}#/search`);
      await ctx.waitFor(READY);
      const res = [];
      for (const q of GOLD.queries) {
        const r = await ctx.eval(submitQuery(q.query));
        const c = checkGolden(q, r);
        res.push({ query: q.query, ok: c.ok, errors: r.errors, top5: r.top5, want: c.want });
      }
      off();
      const termShardUrls = [...attempts.keys()].filter((u) => !/\/docs\./.test(u) && !/index\./.test(u));
      const hist = {};
      for (const u of termShardUrls) hist[attempts.get(u)] = (hist[attempts.get(u)] || 0) + 1;
      out.modes.push({ fail_first_n: n, paused, distinct_urls: attempts.size, attempts_histogram: hist,
        queries: res.length, golden_ok: res.filter((x) => x.ok).length,
        with_error_message: res.filter((x) => x.errors.length).length,
        error_examples: res.filter((x) => x.errors.length).slice(0, 3).map((x) => x.errors[0]),
        console: [...ctx.console, ...ctx.exceptions].length });
      await ctx.close();
    }
  });
  out.summary = out.modes.map(({ fail_first_n, paused, distinct_urls, attempts_histogram, golden_ok, queries, with_error_message, error_examples }) =>
    ({ fail_first_n, paused, distinct_urls, attempts_histogram, golden_ok, queries, with_error_message, error_examples }));
  return out;
}

const scenarios = {
  "perf-none": () => perf("none"), "perf-lan4g": () => perf("lan4g"), "perf-slow4g": () => perf("slow4g"),
  warm: () => warm("none"), golden: () => golden(false), "golden-hash": () => golden(true), neighbours, wording, a11y, reset,
};
if (!scenarios[scenario]) { console.error(`unknown scenario ${scenario}`); process.exit(2); }
const t0 = Date.now();
const result = await scenarios[scenario]();
result.scenario = scenario; result.base = BASE; result.n_runs = RUNS; result.wall_s = (Date.now() - t0) / 1000;
writeFileSync(outPath, JSON.stringify(result, null, 1));
console.log(JSON.stringify(result.summary || result, null, 1).slice(0, 6000));
