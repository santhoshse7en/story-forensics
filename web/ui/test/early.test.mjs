// The early loader (web/ui/early.js): starts a film page's data requests while the page code is still loading.
import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "./fixture.mjs";
import { startEarly, earlyFetcher, preloadFilmView } from "../early.js";
import { Store } from "../../js/engine/store.js";
import { filmPage } from "../../js/engine/pages.js";


// A fetch() over the synthetic build. log: paths in request order. hold(re): answers wait until release().
function net(files = build()) {
  const log = [], aborted = [];
  let held = null, open = null;
  const bytes = (v) => (v instanceof Uint8Array ? v : new TextEncoder().encode(JSON.stringify(v)));
  const f = async (url, { signal } = {}) => {
    const rel = String(url).replace("http://t/data/", "");
    log.push(rel);
    if (signal) signal.addEventListener("abort", () => aborted.push(rel));
    if (held && held.test(rel)) await open.p;
    if (signal && signal.aborted) throw Object.assign(new Error("aborted"), { name: "AbortError" });
    if (f.fail && f.fail.test(rel)) throw new TypeError("Failed to fetch");
    const has = files.has(rel);
    return { ok: has, status: has ? 200 : 404, arrayBuffer: async () => { const b = bytes(files.get(rel)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength); } };
  };
  Object.assign(f, { log, aborted, hold(re) { held = re; open = {}; open.p = new Promise((r) => { open.go = r; }); return () => { held = null; open.go(); }; } });
  return f;
}
const BASE = "http://t/data/";
const tick = (ms = 20) => new Promise((r) => setTimeout(r, ms));
const page = async (f, id) => {
  const s = new Store(earlyFetcher(BASE, f), { retryDelays: [0, 0] });
  await s.loadManifest();
  return filmPage(s, id, { titleLimit: 10 });
};
const counts = (log) => Object.values(log.reduce((a, p) => ({ ...a, [p]: (a[p] || 0) + 1 }), {}));

test("a film address requests everything up to the neighbours shard before the page code asks", async () => {
  const f = net();
  startEarly("#/film/1000", BASE, f);
  await tick();
  for (const p of ["manifest.json", "v2/films/index.json", "v2/neighbours/index.json", "v2/poollabels/index.json", "v2/films/0.h.json.gz", "v2/neighbours/0.h.bin.gz"]) {
    assert.ok(f.log.includes(p), p);
  }
});

test("the page uses the early answers: right list, and no file requested twice", async () => {
  const f = net();
  startEarly("#/film/1000", BASE, f);
  await tick();
  const res = await page(f, 1000);
  assert.deepEqual(res.neighbours.map((n) => n.t), ["Movie 1001", "Movie 1002", "Movie 1003"]);
  assert.equal(Math.max(...counts(f.log)), 1, f.log.join(" "));
});

test("no file is requested twice when the page code catches up with the early loader", async () => {
  for (const slow of [/manifest/, /films\/index/, /films\/0/, /neighbours\/index/, /neighbours\/0/]) {
    const f = net();
    const release = f.hold(slow);
    startEarly("#/film/1000", BASE, f);
    const p = page(f, 1000);
    await tick();
    release();
    assert.equal((await p).neighbours.length, 3);
    await tick();
    assert.equal(Math.max(...counts(f.log)), 1, `${slow}: ${f.log.join(" ")}`);
  }
});

test("other pages start nothing early", async () => {
  for (const hash of ["", "#/", "#/explore", "#/film/abc", "#/compare/1000/1008"]) {
    const f = net();
    startEarly(hash, BASE, f);
    await tick();
    assert.deepEqual(f.log, [], hash);
  }
});

test("a film outside the pool: its neighbours request is stopped", async () => {
  const files = build();
  const shard = "v2/films/0.h.json.gz"; // new records: the fixture's film objects are shared by all tests
  files.set(shard, files.get(shard).map((r) => (r.id === 1000 ? { ...r, tr: "sparse" } : r)));
  const f = net(files);
  const release = f.hold(/neighbours\/0/);
  startEarly("#/film/1000", BASE, f);
  await tick();
  assert.deepEqual(f.aborted, ["v2/neighbours/0.h.bin.gz"]);
  release();
  assert.equal((await page(f, 1000)).pool, false);
});

test("a failed early request is made again by the page", async () => {
  for (const bad of [/manifest/, /films\/index/, /films\/0/, /neighbours\/0/]) {
    const f = net();
    f.fail = bad;
    startEarly("#/film/1000", BASE, f);
    await tick();
    f.fail = null;
    assert.equal((await page(f, 1000)).neighbours.length, 3, String(bad));
  }
});

test("an early request that fails while the page waits for it is made again", async () => {
  for (const bad of [/manifest/, /films\/0/, /neighbours\/0/]) {
    const f = net();
    const release = f.hold(bad);
    f.fail = bad;
    startEarly("#/film/1000", BASE, f);
    const p = page(f, 1000);
    await tick();
    setTimeout(() => { f.fail = null; }, 0);
    release();
    assert.equal((await p).neighbours.length, 3, String(bad));
  }
});

test("a file is handed over once: a later read goes to the network", async () => {
  const f = net();
  startEarly("#/film/1000", BASE, f);
  await tick();
  const read = earlyFetcher(BASE, f);
  await read("manifest.json", { noCache: true });
  await read("manifest.json", { noCache: true });
  assert.equal(f.log.filter((p) => p === "manifest.json").length, 2);
});

test("the film view's code is preloaded for a film address only", () => {
  const added = (hash) => {
    const out = [];
    preloadFilmView(hash, { createElement: () => ({ setAttribute(k, v) { this[k] = v; } }), head: { append: (l) => out.push([l.rel, l.href]) } });
    return out;
  };
  assert.deepEqual(added("#/film/578"), [["modulepreload", "ui/views/film.js"], ["modulepreload", "ui/dna.js"]]);
  assert.deepEqual(added("#/explore"), []);
});
