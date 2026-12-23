// 09 P2B film-page detail (2026-12-23). Reuses tests/e2e/cdp.mjs. Node 24, no packages.
//   node tests/e2e/p2b_film.mjs waterfall <base> <out.json> <profile> [id=578]        one cold load, per-request times
//   node tests/e2e/p2b_film.mjs inapp     <base> <out.json> <profile> [id=578] [n=10] landing loaded and idle first,
//       then the hash changes to the film (a reader who selects a film); ms from the change to the 10th titled row.
// Self-signed HTTPS (local HTTP/2 server): SF_CHROME_ARGS="--ignore-certificate-errors".
import { writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { launch, stats } from "./cdp.mjs";

const [mode, BASE, outPath, prof, idArg, nArg] = process.argv.slice(2);
if (!["waterfall", "inapp"].includes(mode) || !outPath) { console.error("usage: see header"); process.exit(2); }
const ID = Number(idArg || 578), N = Number(nArg || 10);
// Same numbers as p2a_50k.mjs.
const PROF = { none: { network: null, cpu: 1 },
  lan4g: { network: { latency: 80, downloadThroughput: 1_250_000, uploadThroughput: 250_000 }, cpu: 4 },
  slow4g: { network: { latency: 562.5, downloadThroughput: 180_000, uploadThroughput: 84_375 }, cpu: 4 } }[prof];
const ROW10 = "section[aria-labelledby=sim-h] ol.strips > li:nth-child(10) a";
const WATCH = `(() => { window.__qa = {}; new MutationObserver(() => { const a = document.querySelector(${JSON.stringify(ROW10)});
  if (a && a.textContent.trim() && !__qa.row10) { __qa.row10 = performance.now(); __qa.row10_text = a.textContent; }
}).observe(document, { childList: true, subtree: true }); })();`;
const own = (r) => r && r.url.startsWith(BASE);
const b = await launch({ profileRoot: dirname(outPath) });
const out = { mode, BASE, prof, id: ID, chrome: b.version.product, runs: [] };
try {
  for (let i = 0; i < (mode === "waterfall" ? 1 : N); i++) {
    const ctx = await b.newContext({ ...PROF, idleOrigin: new URL(BASE).origin });
    await b.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false }, ctx.page);
    await ctx.addInit(WATCH);
    let mark = 0, t0 = 0;
    if (mode === "inapp") {
      await ctx.navigate(BASE);
      await ctx.waitFor(`!!document.querySelector("#main form[role=search] textarea")`, { timeout: 120000 });
      await ctx.idle({ quiet: 900, timeout: 120000 });
      mark = ctx.mark();
      t0 = await ctx.eval(`(() => { const t = performance.now(); location.hash = "#/film/${ID}"; return t; })()`);
    } else await ctx.navigate(`${BASE}#/film/${ID}`);
    await ctx.waitFor(`window.__qa && __qa.row10`, { timeout: 120000 });
    const q = await ctx.eval("__qa");
    await ctx.idle({ quiet: 500, timeout: 120000 });
    const reqs = ctx.since(mark).filter(own);
    const z = reqs[0].t0;
    out.runs.push({ ms: q.row10 - t0, row10: q.row10_text, wire: reqs.reduce((a, r) => a + r.wire, 0), n: reqs.length,
      console: [...ctx.console, ...ctx.exceptions].length, third_party: [...new Set(ctx.since(0).filter((r) => r && !own(r) && !r.url.startsWith("data:")).map((r) => new URL(r.url).origin))],
      requests: mode === "waterfall" || i === 0 ? reqs.map((r) => ({ path: r.url.slice(BASE.length), start: Math.round((r.t0 - z) * 1000), end: Math.round((r.t1 - z) * 1000), wire: r.wire, proto: r.protocol, cache: r.fromCache })) : undefined });
    await ctx.close();
  }
} finally { await b.close(); }
out.ms = stats(out.runs.map((r) => r.ms));
writeFileSync(outPath, JSON.stringify(out, null, 1));
console.log(JSON.stringify({ mode, BASE, prof, id: ID, ms: out.ms, wire: out.runs[0].wire, n: out.runs[0].n, row10: out.runs[0].row10, third_party: out.runs[0].third_party }));
if (mode === "waterfall") for (const r of out.runs[0].requests) console.log(`${String(r.start).padStart(6)} ${String(r.end).padStart(6)} ${String(r.wire).padStart(7)} ${r.proto} ${r.path}`);
