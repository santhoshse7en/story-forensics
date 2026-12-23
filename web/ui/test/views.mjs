// Views rendered against a synthetic build, with failed and slow shards (06 P2B review U2, U3; Explore races).
// Imported by ui.test.mjs. Order matters: decoded shards stay cached, as in the browser, so Explore runs first.
import { test } from "node:test";
import assert from "node:assert/strict";
import { install } from "./fakedom.mjs";
import { build, TERM_SHARDS } from "./fixture.mjs";
import { termShard } from "../../js/engine/crc32.js";
import { C } from "../copy.js";

const { main, net, workers } = install(build());
const view = async (name) => (await import(`../views/${name}.js`)).default;
const mount = (v) => { main.replaceChildren(v.el); return v.el; };
async function until(fn, what) {
  for (let i = 0; i < 600; i++) { const v = fn(); if (v) return v; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error(`timed out: ${what}`);
}
const settle = () => new Promise((r) => setTimeout(r, 40));
const text = (el) => el.textContent.replace(/\s+/g, " ").trim();
const fire = (el, type) => el.dispatchEvent({ type });

test("Explore: a page or a title result that arrives late never replaces what the visitor asked for since", async () => {
  let release = net.hold(/labels\/0\.h/);
  const el = mount((await view("explore"))());
  const box = el.querySelector("#x-q"), lang = el.querySelector("#x-lang");
  const more = () => el.querySelectorAll("button").find((b) => text(b) === C.loadMore);
  const tiles = () => el.querySelectorAll(".tile-t").map(text);
  const type = (v) => { box.value = v; fire(box, "input"); };
  const onlyZebras = (n, when) => { assert.equal(tiles().length, n, when); assert.ok(tiles().every((t) => t.startsWith("Zebra")), when); };

  // Title typed before the first page is in.
  type("zebra");
  await settle();
  release();
  await until(() => tiles().length, "title results");
  await settle();
  onlyZebras(4, "first page arrived during a title search");
  assert.equal(more().hidden, true);
  type("");
  assert.equal(tiles().length, 48);

  // Title typed while "Show more films" is loading.
  const toEnd = () => { while (tiles().length % 50) more().click(); };
  toEnd();
  release = net.hold(/labels\/1\.h/);
  more().click();
  await settle();
  type("zebra");
  await until(() => tiles().length === 4, "title results");
  release();
  await until(() => !more().disabled, "page 2");
  await settle();
  onlyZebras(4, "next page arrived during a title search");
  assert.match(text(el), /4 of 4 titles/);
  type("");
  assert.match(text(el), /100 of the 200 films in the analysed pool loaded/, "the late page is kept for the wall");

  // Filter changed while the next page is loading: the filter stays applied to the arriving films.
  while (tiles().length < 100) more().click();
  release = net.hold(/labels\/2\.h/);
  more().click();
  await settle();
  lang.value = "fr"; fire(lang, "change");
  release();
  await until(() => /of 150 loaded films match/.test(text(el)), "page 3");
  assert.ok(el.querySelectorAll(".tile-m").every((m) => /French/.test(text(m))), "language filter kept");

  // Filter changed while a title search is running: the late title results are dropped.
  let answer; workers.hold = new Promise((r) => { answer = r; });
  type("zebra");
  await settle();
  lang.value = "en"; fire(lang, "change");
  const before = tiles();
  answer(); workers.hold = null;
  await settle();
  assert.equal(box.value, "");
  assert.deepEqual(tiles(), before, "late title results replaced the filtered wall");

  // The next page fails while a title search is showing: no error among the title results.
  lang.value = "all"; fire(lang, "change");
  while (tiles().length < 150) more().click();
  const undo = net.block(/labels\/3\.h/);
  more().click();
  type("zebra");
  await until(() => !more().disabled, "failed page");
  await settle();
  onlyZebras(4, "page error during a title search");
  assert.ok(!text(el).includes(C.errorTitle));
  undo();
});

const rowOf = (el, id) => el.querySelectorAll("li.strip").find((li) => li.querySelector(`a[href="#/film/${id}"]`));

test("U3 film page: a failed label shard is a failed load, a missing year is a missing year", async () => {
  const undo = net.block(/poollabels\/2\.h/); // film 1002
  const el = mount((await view("film"))({ match: [null, "1000"] }));
  await until(() => rowOf(el, 1003), "neighbour rows");
  const bad = text(rowOf(el, 1002));
  assert.ok(bad.includes("Film 1002") && bad.includes("Details did not load."), bad);
  assert.ok(!/not recorded|Untitled/.test(bad), bad);
  assert.match(text(rowOf(el, 1001)), /Movie 1001.*1951.*English/);
  const none = text(rowOf(el, 1003));
  assert.ok(/Movie 1003.*Year not recorded.*Language not recorded/.test(none) && !none.includes(C.detailsFailed), none);
  // Try again: still failing keeps the honest row, then it loads.
  const retry = () => rowOf(el, 1002).querySelectorAll("button").find((b) => text(b) === C.retry);
  retry().click();
  await new Promise((r) => setTimeout(r, 500));
  assert.ok(text(rowOf(el, 1002)).includes(C.detailsFailed));
  undo();
  retry().click();
  await until(() => /Movie 1002.*1952/.test(text(rowOf(el, 1002))), "retried row");
  assert.ok(!text(rowOf(el, 1002)).includes(C.detailsFailed));
});

test("U3 film page: a label shard that answers 404 fails its rows, not the page", async () => {
  const undo = net.status(/poollabels\/6\.h/, 404); // film 1014
  const el = mount((await view("film"))({ match: [null, "1016"] }));
  await until(() => rowOf(el, 1001) || text(el).includes(C.errorTitle), "film page");
  assert.match(text(rowOf(el, 1014)), /Film 1014.*Details did not load\./);
  assert.match(text(rowOf(el, 1001)), /Movie 1001/);
  undo();
});

test("U3 compare picks: failed label shard, genuine missing year, and a later visit retries", async () => {
  const undo = net.block(/poollabels\/5\.h/); // film 1013
  const compare = await view("compare");
  const open = () => mount(compare({ match: [null, "1008"], path: "/compare/1008", params: new URLSearchParams() }));
  const pick = (el, id) => { const a = el.querySelector(`a[href="#/compare/1008/${id}"]`); return a && text(a); };
  let el = open();
  const bad = await until(() => pick(el, 1013), "picks");
  assert.ok(/Film 1013.*Details did not load\./.test(bad) && !/not recorded|Untitled/.test(bad), bad);
  assert.match(pick(el, 1003), /Movie 1003.*Year not recorded · Language not recorded/);
  undo();
  el = open();
  assert.match(await until(() => pick(el, 1013), "picks again"), /Movie 1013.*1963/);
});

test("U3 search rows: labels and films shards both failed", async () => {
  const undo = [net.block(/v2\/labels\/2\.h/), net.block(/films\/6\.h/)]; // film 1006
  const el = mount((await view("investigate"))({ params: new URLSearchParams({ q: "shark" }) }));
  await until(() => rowOf(el, 1006) && text(rowOf(el, 1006)).includes("Details did not load."), "failed row");
  const bad = text(rowOf(el, 1006));
  assert.ok(bad.includes("Film 1006") && !/not recorded|Untitled/.test(bad), bad);
  assert.match(text(rowOf(el, 1001)), /Movie 1001.*1951/);
  undo.forEach((f) => f());
  rowOf(el, 1006).querySelectorAll("button").find((b) => text(b) === C.retry).click();
  await until(() => /Movie 1006.*1956/.test(text(rowOf(el, 1006))), "retried row");
});

test("U2 investigate: words whose shard failed are 'not searched', never 'in no indexed synopsis'", async () => {
  const shard = (w) => String(termShard(w, TERM_SHARDS)).padStart(2, "0");
  assert.equal(new Set(["shark", "lighthouse", "kraken"].map(shard)).size, 3, "fixture words need separate shards");
  const undo = net.block(new RegExp(`bm25/${shard("lighthouse")}\\.h`));
  const investigate = await view("investigate");
  const open = (q) => mount(investigate({ params: new URLSearchParams({ q }) }));
  let el = open("Shark lighthouse kraken");
  await until(() => rowOf(el, 1006) && el.querySelector(".results").getAttribute("aria-busy") === "false", "results");
  const word = (w) => el.querySelectorAll(".read-words li").find((li) => text(li).includes(w));
  assert.equal(word("lighthouse").textContent, "lighthouse (could not be searched)");
  assert.ok(!word("lighthouse").classList.contains("miss"));
  assert.equal(word("kraken").textContent, "kraken (in no indexed synopsis)");
  assert.ok(word("kraken").classList.contains("miss") && !word("shark").classList.contains("miss"));
  const panel = () => text(el.querySelector(".read-panel"));
  assert.ok(panel().includes("Not searched because of a network problem: lighthouse."));
  assert.ok(panel().includes("Struck words appear in no indexed synopsis of this build."));
  // Only a failed word: nothing is struck, so the "Struck words" line is absent.
  el = open("shark lighthouse");
  await until(() => panel().includes("Not searched"), "second search");
  assert.ok(!panel().includes("Struck words") && !panel().includes("in no indexed synopsis"));
  undo();
  // Shard back: the word is looked up, and it really is in no synopsis.
  el = open("shark lighthouse");
  await until(() => word("lighthouse").classList.contains("miss"), "third search");
  assert.ok(!panel().includes("Not searched"));
});


test("R1/R2 investigate: words typed while a search runs are not struck; one failed word reads '1 word'", async () => {
  const shard = (w) => `bm25/${String(termShard(w, TERM_SHARDS)).padStart(2, "0")}.h`;
  const count = (w) => net.log.filter((p) => p.includes(shard(w))).length;
  const investigate = await view("investigate");
  const open = (q) => mount(investigate({ params: new URLSearchParams({ q }) }));
  const release = net.hold(new RegExp(shard("submarine")));
  const seen = count("submarine");
  let el = open("shark submarine");
  await until(() => count("submarine") > seen, "held term shard");
  const box = el.querySelector("textarea");
  box.value = "shark submarine volcano"; fire(box, "input");
  release();
  await until(() => rowOf(el, 1006) && el.querySelector(".results").getAttribute("aria-busy") === "false", "results");
  const word = (w) => el.querySelectorAll(".read-words li").find((li) => text(li).includes(w));
  assert.equal(word("volcano").textContent, "volcano", "never searched, so nothing is said about it");
  assert.ok(!word("volcano").classList.contains("miss"));
  assert.ok(word("submarine").classList.contains("miss"), "searched and absent: still struck");

  const failing = async (words, want) => {
    const undo = words.map((w) => net.block(new RegExp(shard(w))));
    el = open(`shark ${words.join(" ")}`);
    await until(() => /could not be searched \(network\)/.test(text(el.querySelector(".results"))), "failed words note");
    assert.ok(text(el.querySelector(".results")).includes(want), text(el.querySelector(".results")).slice(0, 300));
    undo.forEach((f) => f());
  };
  await failing(["violin"], "1 word could not be searched (network). Results may be incomplete.");
  await failing(["violin", "orchard"], "2 words could not be searched (network). Results may be incomplete.");
});
