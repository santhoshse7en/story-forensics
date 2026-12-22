// 09 acceptance run for the new UI (web/index.html -> web/ui/*, engine web/js/*). Re-run 2, 2026-12-22.
// Drives installed Google Chrome headless over CDP against infra/pages/serve.py. Node 24, no packages.
//
// Usage (worktree root, server running on the assembled site):
//   node tests/e2e/p1s_ui.mjs <scenario> <baseURL> <expected.json> <golden.json> <out.json> [runs]
// scenarios: perf-none | perf-lan4g | perf-slow4g | warm | golden | golden-hash | neighbours | wording | a11y | reset
// Selectors come from web/ui/views/{home,investigate,film}.js and web/ui/components.js (read 2026-12-22, ef05c71).

import { readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { launch, stats } from "./cdp.mjs";

const [scenario, BASE, expectedPath, goldenPath, outPath, runsArg] = process.argv.slice(2);
if (!outPath) { console.error("usage: see header"); process.exit(2); }
const RUNS = Number(runsArg || 10);
const EXP = JSON.parse(readFileSync(expectedPath, "utf8"));
const GOLD = JSON.parse(readFileSync(goldenPath, "utf8"));
const ORIGIN = new URL(BASE).origin;
const ALLOWED_THIRD_PARTY = ["https://image.tmdb.org/"]; // posters (00, 2026-12-22); counted, never a failure
const isAllowed3p = (u) => ALLOWED_THIRD_PARTY.some((o) => u.startsWith(o));

const PROFILES = {
  none: { network: null, cpu: 1 },
  lan4g: { network: { latency: 80, downloadThroughput: 1_250_000, uploadThroughput: 250_000 }, cpu: 4 },
  slow4g: { network: { latency: 562.5, downloadThroughput: 180_000, uploadThroughput: 84_375 }, cpu: 4 },
};
const Q3 = "shark beach town";
const Q10 = "a lonely detective investigates the murder of a wealthy widow in a remote mountain village in winter";

// ---- selectors (new UI) ----
const SEL = {
  homeForm: "#main form[role=search]",
  homeTa: "#main form[role=search] textarea",
  wsForm: ".ws-input form[role=search]",
  results: "section.results",
  resultLinks: "section.results ol.strips > li h3.strip-title a",
  resultErr: "section.results .note.error, section.results .state",
  filmTitle: "h1.profile-title",
  nbItems: "section[aria-labelledby=sim-h] ol.strips > li",
  nbMore: "section[aria-labelledby=sim-h] .more-row button",
};

// Watcher installed before page scripts: records performance.now() when each selector first matches.
const WATCH = `(() => {
  const W = {
    form: ${JSON.stringify(SEL.homeTa)},
    film_title: ${JSON.stringify(SEL.filmTitle)},
    nb10: ${JSON.stringify(SEL.nbItems + ":nth-child(10)")},
    titles: ${JSON.stringify("section.results ol.strips > li h3.strip-title a")},
    full: ${JSON.stringify('section.results[aria-busy="false"] ol.strips > li h3.strip-title a, section.results[aria-busy="false"] .state, section.results[aria-busy="false"] .note.error')},
  };
  const qa = window.__qa = { t: {}, reset(keys) { for (const k of keys) delete qa.t[k]; check(); } };
  function check() {
    for (const [k, s] of Object.entries(W)) if (!(k in qa.t) && document.querySelector(s)) qa.t[k] = performance.now();
  }
  new MutationObserver(check).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-busy"] });
})();`;

function cat(url) {
  const p = url.replace(ORIGIN, "");
  if (p.startsWith("/data/manifest")) return "manifest";
  const m = p.match(/^\/data\/v1\/(\w+)\/(.*)$/);
  if (m) return m[2].startsWith("index.") ? `${m[1]}-index` : m[1] === "bm25" && m[2].startsWith("docs.") ? "bm25-docs" : m[1];
  if (p.startsWith("/fonts/")) return "fonts";
  if (/\.css|\.svg/.test(p)) return "css-svg";
  if (/\.js/.test(p)) return "js";
  return "html-other";
}

function sumReq(all) {
  const posters = all.filter((r) => r && isAllowed3p(r.url));
  const list = all.filter((r) => r && !isAllowed3p(r.url));
  const net = list.filter((r) => !r.fromCache);
  const by = {};
  for (const r of net) { const c = cat(r.url); by[c] = by[c] || { n: 0, bytes: 0 }; by[c].n++; by[c].bytes += r.body || 0; }
  const seen = new Map();
  for (const r of net) seen.set(r.url, (seen.get(r.url) || 0) + 1);
  return {
    requests: list.length, network_requests: net.length,
    payload_bytes: net.reduce((a, r) => a + (r.body || 0), 0),
    wire_bytes: net.reduce((a, r) => a + (r.wire || 0), 0),
    by_category: by,
    duplicate_urls: [...seen.entries()].filter(([, n]) => n > 1).map(([u, n]) => ({ url: u.replace(ORIGIN, ""), n })),
    statuses: [...new Set(net.map((r) => r.status))],
    failed: list.filter((r) => r.failed || (r.status && r.status >= 400)).map((r) => ({ url: r.url, status: r.status, failed: r.failed })),
    third_party: list.filter((r) => !r.url.startsWith(ORIGIN) && !r.url.startsWith("data:")).map((r) => r.url),
    poster_requests: posters.length,
    poster_failed: posters.filter((r) => r.failed || (r.status && r.status >= 400)).length,
  };
}

const T = (name) => `(window.__sfTimings||[]).filter(x=>x.name===${JSON.stringify(name)}).pop()`;

async function withBrowser(fn) {
  const b = await launch({ profileRoot: dirname(outPath) });
  try { return await fn(b); } finally { await b.close(); }
}
async function newCtx(b, prof) {
  const ctx = await b.newContext(prof);
  await ctx.addInit(WATCH);
  return ctx;
}

// Submit a query through a search form (home or workspace) and wait for titles and the final state.
async function query(ctx, formSel, q) {
  const t0 = await ctx.eval(`(() => {
    const f = document.querySelector(${JSON.stringify(formSel)});
    const ta = f.querySelector('textarea');
    ta.value = ${JSON.stringify(q)};
    ta.dispatchEvent(new Event('input'));
    const before = (window.__sfTimings||[]).length;
    window.__qaBefore = before;
    const t = performance.now();
    f.requestSubmit();
    window.__qa.reset(['titles','full']);
    return t;
  })()`);
  await ctx.waitFor(`window.__qa && window.__qa.t.full`, { timeout: 120000 });
  return ctx.eval(`(() => {
    const tl = (window.__sfTimings||[]).slice(window.__qaBefore);
    const g = (n) => tl.filter(x=>x.name===n).pop();
    const res = document.querySelector('section.results');
    return {
      titles_ms: window.__qa.t.titles != null ? window.__qa.t.titles - ${t0} : null,
      full_ms: window.__qa.t.full - ${t0},
      mark_titles_ms: g('sf:bm25') ? g('sf:bm25').ms : null,
      mark_full_ms: g('sf:bm25-full') ? g('sf:bm25-full').ms : null,
      worker_ms: g('sf:bm25-end') ? g('sf:bm25-end').worker_score_ms : null,
      snippets: res.querySelectorAll('.strip-snippet').length,
      top5: [...document.querySelectorAll(${JSON.stringify(SEL.resultLinks)})].slice(0,5).map(a=>Number(a.getAttribute('href').split('/').pop())),
      errors: [...res.querySelectorAll('.note.error')].map(e=>e.textContent.trim()),
      states: [...res.querySelectorAll('.state .state-title')].map(e=>e.textContent.trim()),
    };
  })()`);
}

function checkGolden(q, r) {
  const want = q.top5.map((x) => x.tmdb_id);
  const ok = want.length ? JSON.stringify(r.top5) === JSON.stringify(want) && r.errors.length === 0
    : r.top5.length === 0 && r.states.length > 0;
  return { ok, want, got: r.top5 };
}

// ---------------- perf ----------------
async function perf(profileName) {
  const prof = PROFILES[profileName];
  const out = { profile: profileName, settings: prof, landing: [], films: {}, search: { q3: [], q10: [] }, console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let i = 0; i < RUNS; i++) {
      const ctx = await newCtx(b, prof);
      await ctx.navigate(BASE);
      await ctx.waitFor(`window.__qa && window.__qa.t.form`, { timeout: 90000 });
      const atReady = sumReq(ctx.since(0));
      await ctx.idle();
      const t = await ctx.eval(`({ready: __qa.t.form, fcp: (performance.getEntriesByName('first-contentful-paint')[0]||{}).startTime,
        load: performance.getEntriesByType('navigation')[0].loadEventEnd,
        fonts: document.fonts ? [...document.fonts].filter(f=>f.status==='loaded').length : null})`);
      out.landing.push({ ...t, at_ready: atReady, at_idle: sumReq(ctx.since(0)), heap: await ctx.heap() });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
    for (const f of EXP.cold_films) {
      const n = f.id === 578 ? RUNS : Math.max(3, Math.round(RUNS / 2));
      out.films[f.id] = { title: f.title, runs: [] };
      for (let i = 0; i < n; i++) {
        const ctx = await newCtx(b, prof);
        await ctx.navigate(`${BASE}#/film/${f.id}`);
        await ctx.waitFor(`window.__qa && window.__qa.t.nb10`, { timeout: 120000 });
        await ctx.idle();
        const t = await ctx.eval(`({title_ms: __qa.t.film_title, nb10_ms: __qa.t.nb10, h1: document.querySelector('h1.profile-title')?.textContent,
          rows: document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length})`);
        out.films[f.id].runs.push({ ...t, req: sumReq(ctx.since(0)) });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
    for (const [key, q] of [["q3", Q3], ["q10", Q10]]) {
      for (let i = 0; i < RUNS; i++) {
        const ctx = await newCtx(b, prof);
        await ctx.navigate(BASE);
        await ctx.waitFor(`window.__qa && window.__qa.t.form`, { timeout: 90000 });
        await ctx.idle();
        const m0 = ctx.mark();
        const r = await query(ctx, SEL.homeForm, q);
        await ctx.idle();
        const reqs = ctx.since(m0);
        out.search[key].push({ ...r, req: sumReq(reqs), bm25: sumReq(reqs.filter((x) => x.url.includes("/data/v1/bm25/"))), heap: await ctx.heap() });
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      }
    }
  });
  const S = (xs) => stats(xs);
  out.summary = {
    landing_ready_ms: S(out.landing.map((x) => x.ready)),
    landing_fcp_ms: S(out.landing.map((x) => x.fcp)),
    landing_payload_at_ready: S(out.landing.map((x) => x.at_ready.payload_bytes)),
    landing_payload_at_idle: S(out.landing.map((x) => x.at_idle.payload_bytes)),
    landing_requests_at_idle: S(out.landing.map((x) => x.at_idle.network_requests)),
    landing_by_category: out.landing[0].at_idle.by_category,
    landing_duplicates: out.landing[0].at_idle.duplicate_urls,
    films: Object.fromEntries(Object.entries(out.films).map(([id, f]) => [id, {
      title: f.title, rows: f.runs[0].rows,
      title_ms: S(f.runs.map((x) => x.title_ms)), nb10_ms: S(f.runs.map((x) => x.nb10_ms)),
      payload: S(f.runs.map((x) => x.req.payload_bytes)), requests: S(f.runs.map((x) => x.req.network_requests)),
      by_category: f.runs[0].req.by_category, duplicates: f.runs[0].req.duplicate_urls.length,
      posters: f.runs[0].req.poster_requests,
    }])),
    search: Object.fromEntries(Object.entries(out.search).map(([k, rs]) => [k, {
      titles_ms: S(rs.map((x) => x.titles_ms)), full_ms: S(rs.map((x) => x.full_ms)),
      mark_titles_ms: S(rs.map((x) => x.mark_titles_ms)), mark_full_ms: S(rs.map((x) => x.mark_full_ms)),
      worker_ms: S(rs.map((x) => x.worker_ms)),
      payload: S(rs.map((x) => x.req.payload_bytes)), requests: S(rs.map((x) => x.req.network_requests)),
      bm25_payload: S(rs.map((x) => x.bm25.payload_bytes)), bm25_requests: S(rs.map((x) => x.bm25.network_requests)),
      by_category: rs[0].req.by_category, duplicates: rs[0].req.duplicate_urls.length,
      top5: rs[0].top5, failures: rs.filter((x) => x.errors.length).length,
    }])),
    third_party: [...new Set([...out.landing.flatMap((x) => x.at_idle.third_party),
      ...Object.values(out.films).flatMap((f) => f.runs.flatMap((x) => x.req.third_party)),
      ...Object.values(out.search).flat().flatMap((x) => x.req.third_party)])],
    failed_requests: [...out.landing.flatMap((x) => x.at_idle.failed), ...Object.values(out.films).flatMap((f) => f.runs.flatMap((x) => x.req.failed)),
      ...Object.values(out.search).flat().flatMap((x) => x.req.failed)].length,
    console: out.console.slice(0, 10), console_count: out.console.length,
    heap_max: Math.max(...out.landing.map((x) => (x.heap.page || 0) + (x.heap.worker || 0)),
      ...Object.values(out.search).flat().map((x) => (x.heap.page || 0) + (x.heap.worker || 0))),
  };
  return out;
}

// ---------------- warm ----------------
async function warm() {
  const out = { runs: [] };
  const { first, same_shard, other_shard } = EXP.warm;
  const titles = Object.fromEntries([...EXP.cold_films, ...EXP.neighbour_sample].map((f) => [f.id, f.title]));
  const go = (id) => `(async () => {
    const t0 = performance.now();
    location.hash = '#/film/${id}';
    for (;;) {
      const h1 = document.querySelector('h1.profile-title');
      const tmdb = document.querySelector('a[href="https://www.themoviedb.org/movie/${id}"]');
      if (h1 && tmdb && document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length >= 10) break;
      await new Promise((r) => setTimeout(r, 1));
    }
    return { ms: performance.now() - t0 };
  })()`;
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    out.same_shard_title = titles[same_shard] || null;
    for (let i = 0; i < RUNS; i++) {
      const ctx = await newCtx(b, {});
      await ctx.navigate(`${BASE}#/film/${first}`);
      await ctx.waitFor(`window.__qa && window.__qa.t.nb10`);
      await ctx.idle();
      const run = {};
      for (const [k, id] of [["same_shard", same_shard], ["other_shard", other_shard], ["back_to_first", first]]) {
        const m = ctx.mark();
        const r = await ctx.eval(go(id));
        await ctx.idle({ quiet: 150 });
        run[k] = { id, ...r, req: sumReq(ctx.since(m)) };
      }
      const m = ctx.mark();
      await ctx.navigate(`${BASE}?r=${i}#/film/${other_shard}`);
      await ctx.waitFor(`window.__qa && window.__qa.t.nb10`);
      await ctx.idle({ quiet: 150 });
      run.reload = { nb10_ms: await ctx.eval(`__qa.t.nb10`), req: sumReq(ctx.since(m)) };
      await ctx.eval(`location.hash = '#/investigate'`);
      await ctx.waitFor(`document.querySelector(${JSON.stringify(SEL.wsForm)})`);
      const g = GOLD.queries;
      run.q_first = await query(ctx, SEL.wsForm, g[0].query);
      run.q_new_words = await query(ctx, SEL.wsForm, g[1].query);
      run.q_repeat = await query(ctx, SEL.wsForm, g[0].query);
      run.q_repeat2 = await query(ctx, SEL.wsForm, g[1].query);
      out.runs.push(run);
      await ctx.close();
    }
  });
  const pick = (k, f) => stats(out.runs.map((r) => f(r[k])));
  out.summary = {
    same_shard_ms: pick("same_shard", (x) => x.ms), same_shard_requests: pick("same_shard", (x) => x.req.network_requests),
    same_shard_payload: pick("same_shard", (x) => x.req.payload_bytes),
    other_shard_ms: pick("other_shard", (x) => x.ms), other_shard_requests: pick("other_shard", (x) => x.req.network_requests),
    other_shard_payload: pick("other_shard", (x) => x.req.payload_bytes), other_shard_by: out.runs[0].other_shard.req.by_category,
    back_to_first_ms: pick("back_to_first", (x) => x.ms), back_to_first_requests: pick("back_to_first", (x) => x.req.network_requests),
    reload_nb10_ms: pick("reload", (x) => x.nb10_ms), reload_network_requests: pick("reload", (x) => x.req.network_requests),
    reload_payload: pick("reload", (x) => x.req.payload_bytes), reload_statuses: out.runs[0].reload.req.statuses,
    q_first_titles: pick("q_first", (x) => x.titles_ms), q_first_full: pick("q_first", (x) => x.full_ms),
    q_new_words_titles: pick("q_new_words", (x) => x.titles_ms), q_new_words_full: pick("q_new_words", (x) => x.full_ms),
    q_new_words_worker: pick("q_new_words", (x) => x.worker_ms),
    q_repeat_titles: stats(out.runs.flatMap((r) => [r.q_repeat.titles_ms, r.q_repeat2.titles_ms])),
    q_repeat_full: stats(out.runs.flatMap((r) => [r.q_repeat.full_ms, r.q_repeat2.full_ms])),
    q_repeat_worker: stats(out.runs.flatMap((r) => [r.q_repeat.worker_ms, r.q_repeat2.worker_ms])),
  };
  return out;
}

// ---------------- golden ----------------
async function golden(viaHash) {
  const out = { mode: viaHash ? "fresh context per query, #/investigate?mode=synopsis&q=" : "fresh context per rep, 10 queries via the workspace form",
    cacheDisabled: true, reps: RUNS, results: [], failures: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (let rep = 0; rep < RUNS; rep++) {
      if (!viaHash) {
        const ctx = await newCtx(b, { cacheDisabled: true });
        await ctx.navigate(`${BASE}#/investigate`);
        await ctx.waitFor(`document.querySelector(${JSON.stringify(SEL.wsForm)})`);
        for (const q of GOLD.queries) {
          const r = await query(ctx, SEL.wsForm, q.query);
          const c = checkGolden(q, r);
          out.results.push({ rep, query: q.query, ok: c.ok, worker_ms: r.worker_ms, titles: r.titles_ms, full: r.full_ms });
          if (!c.ok) out.failures.push({ rep, query: q.query, ...c, errors: r.errors, states: r.states, requests_failed: sumReq(ctx.since(0)).failed });
        }
        out.console.push(...ctx.console, ...ctx.exceptions);
        await ctx.close();
      } else {
        for (const q of GOLD.queries) {
          const ctx = await newCtx(b, { cacheDisabled: true });
          await ctx.navigate(`${BASE}#/investigate?${new URLSearchParams({ mode: "synopsis", q: q.query })}`);
          await ctx.waitFor(`window.__qa && window.__qa.t.full`);
          await ctx.idle({ quiet: 100 });
          const r = await ctx.eval(`({top5: [...document.querySelectorAll(${JSON.stringify(SEL.resultLinks)})].slice(0,5).map(a=>Number(a.getAttribute('href').split('/').pop())),
            errors: [...document.querySelectorAll('section.results .note.error')].map(e=>e.textContent.trim()),
            states: [...document.querySelectorAll('section.results .state .state-title')].map(e=>e.textContent.trim())})`);
          const c = checkGolden(q, r);
          out.results.push({ rep, query: q.query, ok: c.ok });
          if (!c.ok) out.failures.push({ rep, query: q.query, ...c, errors: r.errors, states: r.states, requests_failed: sumReq(ctx.since(0)).failed });
          out.console.push(...ctx.console, ...ctx.exceptions);
          await ctx.close();
        }
      }
    }
  });
  out.summary = { queries_run: out.results.length, pass: out.results.filter((x) => x.ok).length, failures: out.failures.length,
    failure_examples: out.failures.slice(0, 3), console_count: out.console.length, console: out.console.slice(0, 5),
    worker_ms: stats(out.results.map((x) => x.worker_ms)), titles_ms: stats(out.results.map((x) => x.titles)), full_ms: stats(out.results.map((x) => x.full)) };
  return out;
}

// ---------------- neighbours ----------------
async function neighbours() {
  const out = { films: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await newCtx(b, {});
    await ctx.navigate(BASE);
    await ctx.waitFor(`window.__qa && window.__qa.t.form`);
    for (const f of EXP.neighbour_sample) {
      await ctx.eval(`location.hash='#/film/${f.id}'`);
      await ctx.waitFor(`document.querySelector('a[href="https://www.themoviedb.org/movie/${f.id}"]') && document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length >= 10`);
      await ctx.eval(`document.querySelector(${JSON.stringify(SEL.nbMore)})?.click()`);
      await ctx.waitFor(`document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length === 50`);
      const got = await ctx.eval(`[...document.querySelectorAll(${JSON.stringify(SEL.nbItems)})].map(li=>({rank:Number(li.querySelector('.strip-rank').textContent), id:Number(li.querySelector('h3.strip-title a').getAttribute('href').split('/').pop())}))`);
      const ids = got.map((x) => x.id);
      out.films.push({ id: f.id, match: JSON.stringify(ids) === JSON.stringify(f.neighbours), ranksOk: got.every((x, i) => x.rank === i + 1),
        firstDiff: ids.findIndex((x, i) => x !== f.neighbours[i]) });
    }
    out.console.push(...ctx.console, ...ctx.exceptions);
    out.requests = sumReq(ctx.since(0));
    await ctx.close();
  });
  out.summary = { films: out.films.length, match: out.films.filter((x) => x.match && x.ranksOk).length,
    requests: out.requests.network_requests, posters: out.requests.poster_requests, third_party: out.requests.third_party,
    console_count: out.console.length };
  return out;
}

// ---------------- wording ----------------
const BANNED = /(plagiar\w*|\bcopied\b|\bcopying\b|\bstolen\b|ripped off|lifted from|knock-?off|\btheft\b|infring\w*|\binspired\b|\binspiration\b)/gi;
async function wording() {
  const sq = (q) => `#/investigate?${new URLSearchParams({ mode: "synopsis", q })}`;
  const pages = [
    ["home", "#/", "window.__qa && window.__qa.t.form"],
    ["film 578", "#/film/578", "window.__qa && window.__qa.t.nb10"],
    ["film 20453 (hi)", "#/film/20453", "window.__qa && window.__qa.t.nb10"],
    ["film 1 (not in build)", "#/film/1", "document.querySelector('#main .state')"],
    ["search golden 1", sq(GOLD.queries[0].query), "window.__qa && window.__qa.t.full"],
    ["search Hindi", sq(GOLD.queries[8].query), "window.__qa && window.__qa.t.full"],
    ["search stopwords", sq("the and of a"), "window.__qa && window.__qa.t.full"],
    ["search no match", sq("zzqx vbnmrt qwpl"), "window.__qa && window.__qa.t.full"],
    ["explore", "#/explore", "document.querySelector('#main h1')"],
    ["methodology", "#/methodology", "document.querySelector('#main h1')"],
    ["about", "#/about", "document.querySelector('#main h1')"],
    ["compare 578", "#/compare/578", "document.querySelector('#main h1')"],
  ];
  const out = { pages: [], console: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const [name, hash, cond] of pages) {
      const ctx = await newCtx(b, {});
      await ctx.navigate(`${BASE}${hash}`);
      await ctx.waitFor(cond, { timeout: 60000 });
      await ctx.idle({ quiet: 300 });
      const w = await ctx.eval(`(() => {
        const dataSel = '.sheet-text, .strip-snippet, .strip-title, h1.profile-title, .facts dd, .title-card, .specimen blockquote, .specimen .sheet-text, .case .sheet-text, textarea, .meta, .film-meta';
        const clone = document.body.cloneNode(true);
        const data = [...clone.querySelectorAll(dataSel)].map(e=>e.textContent).join('\\n');
        clone.querySelectorAll(dataSel).forEach(e=>e.remove());
        return { ui: clone.innerText || clone.textContent, data, lang: document.documentElement.lang,
          robots: document.querySelector('meta[name=robots]')?.content,
          footer: document.querySelector('footer.billing').textContent,
          headings: [...document.querySelectorAll('h1,h2,h3')].filter(h=>h.offsetParent!==null).map(h=>h.tagName+': '+h.textContent.trim().slice(0,50)),
          states: [...document.querySelectorAll('#main .state .state-title, #main .note.error')].map(e=>e.textContent.trim()) };
      })()`);
      const ctxOf = (s, re) => [...s.matchAll(re)].map((m) => s.slice(Math.max(0, m.index - 60), m.index + 40).replace(/\s+/g, " "));
      const req = sumReq(ctx.since(0));
      out.pages.push({ name, hash, lang: w.lang, robots: w.robots,
        attribution: w.footer.includes("This product uses the TMDB API but is not endorsed or certified by TMDB."),
        snapshot: /2026-12-15/.test(w.footer), ui_banned: ctxOf(w.ui, BANNED), data_banned: ctxOf(w.data, BANNED),
        ui_pct: ctxOf(w.ui, /%/g), data_pct: ctxOf(w.data, /%/g), headings: w.headings, states: w.states,
        third_party: req.third_party, posters: req.poster_requests, failed: req.failed, console: [...ctx.console, ...ctx.exceptions] });
      out.console.push(...ctx.console, ...ctx.exceptions);
      await ctx.close();
    }
  });
  return out;
}

// ---------------- a11y keyboard smoke ----------------
async function a11y() {
  const out = { steps: [], console: [] };
  const active = `(() => { const e = document.activeElement; if (!e) return null; const cs = getComputedStyle(e);
    return { tag: e.tagName.toLowerCase(), id: e.id || null, cls: e.className || null, text: (e.textContent||'').trim().slice(0,40), href: e.getAttribute('href'),
      focusVisible: e.matches(':focus-visible'), outline: cs.outlineStyle + ' ' + cs.outlineWidth, shadow: cs.boxShadow !== 'none' }; })()`;
  const tabUntil = async (ctx, cond, max = 40, shift = false) => {
    for (let i = 0; i < max; i++) { await ctx.key("Tab", { shift }); if (await ctx.eval(cond)) return true; }
    return false;
  };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    const ctx = await newCtx(b, {});
    await ctx.navigate(BASE);
    await ctx.waitFor(`window.__qa && window.__qa.t.form`);
    await ctx.idle();
    out.lang = await ctx.eval(`document.documentElement.lang`);
    const order = [];
    for (let i = 0; i < 12; i++) { await ctx.key("Tab"); order.push(await ctx.eval(active)); }
    out.tab_order_home = order;
    out.unlabelled_controls = await ctx.eval(`[...document.querySelectorAll('input,textarea,select,button')].filter(e=>!(e.labels&&e.labels.length)&&!e.getAttribute('aria-label')&&!e.getAttribute('aria-labelledby')&&!(e.tagName==='BUTTON'&&e.textContent.trim())).map(e=>e.outerHTML.slice(0,80))`);
    // Mode tabs: ArrowRight moves focus.
    await ctx.eval(`document.querySelector('#main [role=tab][aria-selected=true]').focus()`);
    const before = await ctx.eval(`document.activeElement.dataset.mode`);
    await ctx.b.send("Input.dispatchKeyEvent", { type: "rawKeyDown", key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 }, ctx.page);
    await ctx.b.send("Input.dispatchKeyEvent", { type: "keyUp", key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 }, ctx.page);
    out.mode_tabs_arrow = { before, after: await ctx.eval(`document.activeElement.dataset.mode`) };
    await ctx.b.send("Input.dispatchKeyEvent", { type: "rawKeyDown", key: "ArrowLeft", code: "ArrowLeft", windowsVirtualKeyCode: 37 }, ctx.page);
    await ctx.b.send("Input.dispatchKeyEvent", { type: "keyUp", key: "ArrowLeft", code: "ArrowLeft", windowsVirtualKeyCode: 37 }, ctx.page);
    // Search path from the top.
    await ctx.eval(`document.activeElement.blur(); window.scrollTo(0,0)`);
    const toTa = await tabUntil(ctx, `document.activeElement && document.activeElement.matches(${JSON.stringify(SEL.homeTa)})`);
    out.steps.push({ step: "Tab to the story textarea", ok: toTa, focus: await ctx.eval(active) });
    await ctx.type(GOLD.queries[0].query);
    const toBtn = await tabUntil(ctx, `document.activeElement && document.activeElement.matches('#main form[role=search] button[type=submit]')`, 5);
    out.steps.push({ step: "Tab to the Investigate button", ok: toBtn, focus: await ctx.eval(active) });
    await ctx.key("Enter");
    await ctx.waitFor(`window.__qa && window.__qa.t.full`, { timeout: 60000 });
    const first = await ctx.eval(`document.querySelector(${JSON.stringify(SEL.resultLinks)})?.getAttribute('href')`);
    out.steps.push({ step: "Enter runs the search (Jaws first)", ok: first === "#/film/578", first, focus: await ctx.eval(active) });
    out.headings_search = await ctx.eval(`[...document.querySelectorAll('h1,h2,h3')].filter(h=>h.offsetParent!==null).map(h=>h.tagName+': '+h.textContent.trim().slice(0,50))`);
    const toRes = await tabUntil(ctx, `document.activeElement && document.activeElement.matches(${JSON.stringify(SEL.resultLinks)})`, 80);
    out.steps.push({ step: "Tab reaches the first result title link", ok: toRes, focus: await ctx.eval(active) });
    await ctx.key("Enter");
    await ctx.waitFor(`window.__qa && document.querySelector('h1.profile-title') && document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length >= 10`);
    out.steps.push({ step: "Enter opens the film page; focus on its h1", ok: await ctx.eval(`document.activeElement.matches('h1')`),
      hash: await ctx.eval(`location.hash`), focus: await ctx.eval(active) });
    out.headings_film = await ctx.eval(`[...document.querySelectorAll('h1,h2,h3')].filter(h=>h.offsetParent!==null).map(h=>h.tagName+': '+h.textContent.trim().slice(0,50))`);
    const toMore = await tabUntil(ctx, `document.activeElement && document.activeElement.matches(${JSON.stringify(SEL.nbMore)})`, 120);
    if (toMore) { await ctx.key("Enter"); await new Promise((r) => setTimeout(r, 200)); }
    out.steps.push({ step: "Tab to 'Show more' and Enter shows 50", ok: toMore && (await ctx.eval(`document.querySelectorAll(${JSON.stringify(SEL.nbItems)}).length`)) === 50,
      focus_after: await ctx.eval(active) });
    // Skip link
    await ctx.navigate(`${BASE}#/methodology`);
    await ctx.waitFor(`document.querySelector('#main h1')`);
    await ctx.eval(`document.activeElement.blur()`);
    await ctx.key("Tab");
    out.skip_link_first = await ctx.eval(active);
    out.focus_not_visible = order.filter((o) => o && o.tag !== "body" && !o.focusVisible);
    out.console.push(...ctx.console, ...ctx.exceptions);
    await ctx.close();
  });
  return out;
}

// ---------------- forced resets ----------------
async function reset() {
  const out = { modes: [] };
  await withBrowser(async (b) => {
    out.chrome = b.version.product;
    for (const n of [1, 2, 3]) {
      const ctx = await newCtx(b, { cacheDisabled: true });
      const attempts = new Map();
      const off = b.on((m) => {
        if (m.method !== "Fetch.requestPaused") return;
        const url = m.params.request.url;
        const k = (attempts.get(url) || 0) + 1;
        attempts.set(url, k);
        if (k <= n) b.send("Fetch.failRequest", { requestId: m.params.requestId, errorReason: "ConnectionReset" }, m.sessionId).catch(() => {});
        else b.send("Fetch.continueRequest", { requestId: m.params.requestId }, m.sessionId).catch(() => {});
      });
      await b.send("Fetch.enable", { patterns: [{ urlPattern: "*/data/v1/bm25/*.bin.gz", requestStage: "Request" }] }, ctx.page);
      await ctx.navigate(`${BASE}#/investigate`);
      await ctx.waitFor(`document.querySelector(${JSON.stringify(SEL.wsForm)})`);
      const res = [];
      for (const q of GOLD.queries) {
        const r = await query(ctx, SEL.wsForm, q.query);
        const c = checkGolden(q, r);
        res.push({ ok: c.ok, errors: r.errors, states: r.states });
      }
      off();
      const hist = {};
      for (const [u, k] of attempts) if (!/\/docs\./.test(u)) hist[k] = (hist[k] || 0) + 1;
      out.modes.push({ fail_first_n: n, distinct_urls: attempts.size, attempts_histogram: hist, queries: res.length,
        golden_ok: res.filter((x) => x.ok).length, with_error: res.filter((x) => x.errors.length || x.states.some((s) => /went wrong|could not|did not load|error/i.test(s))).length,
        examples: [...new Set(res.flatMap((x) => [...x.errors, ...x.states]))].slice(0, 5), console: ctx.console.length + ctx.exceptions.length });
      await ctx.close();
    }
  });
  out.summary = out.modes;
  return out;
}

const scenarios = {
  "perf-none": () => perf("none"), "perf-lan4g": () => perf("lan4g"), "perf-slow4g": () => perf("slow4g"),
  warm, golden: () => golden(false), "golden-hash": () => golden(true), neighbours, wording, a11y, reset,
};
if (!scenarios[scenario]) { console.error(`unknown scenario ${scenario}`); process.exit(2); }
const t0 = Date.now();
const result = await scenarios[scenario]();
result.scenario = scenario; result.base = BASE; result.n_runs = RUNS; result.wall_s = (Date.now() - t0) / 1000;
writeFileSync(outPath, JSON.stringify(result, null, 1));
console.log(JSON.stringify(result.summary || result, null, 1).slice(0, 8000));
