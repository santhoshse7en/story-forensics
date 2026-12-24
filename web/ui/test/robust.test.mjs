// Behaviour under slow, failed and out-of-order loads, and keyboard focus across re-renders.
// Own process and own synthetic build (node --test runs each *.test.mjs file separately).
import { test } from "node:test";
import assert from "node:assert/strict";
import { install } from "./fakedom.mjs";
import { build, films, TERM_SHARDS } from "./fixture.mjs";
import { termShard } from "../../js/engine/crc32.js";
import { Store } from "../../js/engine/store.js";
import { filmPage } from "../../js/engine/pages.js";
import { bm25Progressive } from "../../js/engine/search.js";
import { C } from "../copy.js";

const film = (id) => films.find((f) => f.id === id);
film(1009).l = null; // 1003 has no language either
film(1002).d = ["Ann Lee", "Bo Ray"];
film(1010).d = ["Bo Ray", "Ann Lee"];

const files = build();
const { main, net, workers, go } = install(files);
const view = async (name) => (await import(`../views/${name}.js`)).default;
const mount = (v) => { main.replaceChildren(v.el); return v.el; };
async function until(fn, what) {
  for (let i = 0; i < 600; i++) { const v = fn(); if (v) return v; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error(`timed out: ${what}`);
}
const settle = (ms = 40) => new Promise((r) => setTimeout(r, ms));
const text = (el) => el.textContent.replace(/\s+/g, " ").trim();
const button = (el, label) => el.querySelectorAll("button").find((b) => text(b) === label);
const rowOf = (el, id) => el.querySelectorAll("li.strip").find((li) => li.querySelector(`a[href="#/film/${id}"]`));
const searchDone = (el) => el.querySelector(".results").getAttribute("aria-busy") === "false";
const openSearch = async (q) => {
  const el = mount((await view("investigate"))({ params: new URLSearchParams({ q }) }));
  return el;
};
const storeOn = (block) => new Store(async (rel) => {
  if (block && block.test(rel)) throw new TypeError("Failed to fetch");
  if (!files.has(rel)) return { status: 404, bytes: null };
  const v = files.get(rel);
  return { status: 200, bytes: v instanceof Uint8Array ? v : new TextEncoder().encode(JSON.stringify(v)) };
}, { retry: false });

// ---------- worker ----------
test("a search worker that failed to load is started again by the next search", async () => {
  workers.fail = true;
  const el = await openSearch("shark");
  await until(() => text(el).includes(C.errorTitle), "error state");
  workers.fail = false;
  button(el, C.retry).click();
  await until(() => rowOf(el, 1006), "results after Try again");
});

// ---------- router ----------
test("router: a view module that loads late does not replace the page opened since", async () => {
  go("#/methodology"); // module not loaded yet
  go("#/nowhere");
  await settle(150);
  assert.match(text(main), new RegExp(C.pageNotFound));
  assert.match(document.title, /^Not found/);
});

test("router: a film that loads late does not rename the page opened since", async () => {
  await view("film");
  const release = net.hold(/films\/3\.h/); // film 1027
  go("#/film/1027");
  await settle();
  go("#/about");
  await until(() => /About Story Forensics/.test(text(main)), "about page");
  const title = document.title;
  release();
  await settle(100);
  assert.equal(document.title, title);
});

test("router: the heading of a film page gets focus once the film is there", async () => {
  document.activeElement = document.body;
  go("#/film/1032");
  const h1 = await until(() => main.querySelector("h1.profile-title"), "film heading");
  await settle();
  assert.equal(document.activeElement, h1);
});

// ---------- film page ----------
test("film page: record and synopsis show while the similar-films list is still loading, and stay if it fails", async () => {
  const s = await (async () => { const x = storeOn(/neighbours\/0\.h/); await x.loadManifest(); return x; })();
  let head = null;
  await assert.rejects(filmPage(s, 1000, { onRecord: (r) => { head = r; } }));
  assert.equal(head.film.id, 1000);
  assert.equal(head.pool, true);

  const release = net.hold(/poollabels\/1\.h/); // neighbour 1001
  const el = mount((await view("film"))({ match: [null, "1016"] }));
  await until(() => el.querySelector("h1.profile-title"), "film header before the list");
  assert.ok(text(el).includes("Synopsis of film 1016."));
  const list = () => el.querySelector("section[aria-labelledby=sim-h]");
  assert.equal(list().getAttribute("aria-busy"), "true");
  assert.equal(rowOf(el, 1001), undefined);
  assert.ok(!text(el).includes(C.noNeighbours), "loading is not 'no list'");
  release();
  await until(() => rowOf(el, 1001), "neighbour rows");
  assert.equal(list().getAttribute("aria-busy"), "false");
  assert.match(text(el.querySelector(".profile-side")), /Similar-films list2 films/);
});

test("film page: a failed title index fails the neighbour titles, not the page", async () => {
  const s = storeOn(/poollabels\/index/);
  await s.loadManifest();
  const r = await filmPage(s, 1000);
  assert.deepEqual(r.neighbours.map((n) => [n.id, n.labelFailed]), [[1001, true], [1002, true], [1003, true]]);
});

// ---------- search ----------
test("search: a failed labels index keeps the ranked list", async () => {
  const s = storeOn(/v2\/labels\/index/);
  await s.loadManifest();
  const r = await bm25Progressive(s, "shark beach");
  assert.deepEqual(r.rows.map((x) => x.id), [1001, 1006]);
  assert.deepEqual([...r.labelFailed].sort(), [1001, 1006]);
});

test("R4 search: a word typed while the search runs is named as not in this search", async () => {
  const shard = String(termShard("submarine", TERM_SHARDS)).padStart(2, "0");
  const release = net.hold(new RegExp(`bm25/${shard}\\.h`));
  const el = await openSearch("shark submarine");
  await until(() => net.log.some((p) => p.includes(`bm25/${shard}.h`)), "held shard");
  const box = el.querySelector("textarea");
  box.value = "shark submarine volcano"; box.dispatchEvent({ type: "input" });
  release();
  await until(() => rowOf(el, 1006) && searchDone(el), "results");
  assert.ok(text(el.querySelector(".read-panel")).includes("Not in this search: volcano. Search again to include it."));
});

test("R3 search: a row still loading is 'Film {id}' on its title card, not 'Untitled'", async () => {
  const release = net.hold(/v2\/labels\/0\.h/); // film 1012
  const el = await openSearch("lantern");
  const row = await until(() => rowOf(el, 1012), "row");
  assert.equal(text(row.querySelector(".title-card-t")), "Film 1012");
  release();
  await until(() => /Movie 1012/.test(text(rowOf(el, 1012))), "labelled row");
});

test("search: a titled row whose synopsis did not load says so and can be retried", async () => {
  const undo = net.block(/films\/7\.h/); // film 1007
  const el = await openSearch("harbour");
  await until(() => rowOf(el, 1007) && text(rowOf(el, 1007)).includes(C.detailsFailed), "failure is shown");
  assert.match(text(rowOf(el, 1007)), /Zebra 1007/);
  undo();
  button(rowOf(el, 1007), C.retry).click();
  await until(() => text(rowOf(el, 1007)).includes("Synopsis of film 1007."), "synopsis after retry");
  assert.ok(!text(rowOf(el, 1007)).includes(C.detailsFailed));
});

test("search: a filter keeps keyboard focus, and an opened explanation stays open", async () => {
  const el = await openSearch("shark");
  await until(() => searchDone(el) && /Synopsis of film 1006/.test(text(rowOf(el, 1006))), "filled rows");
  rowOf(el, 1006).querySelector("details").open = true;
  const chip = () => el.querySelectorAll(".filter-chips button").find((b) => text(b).startsWith("English"));
  chip().focus(); chip().click();
  assert.equal(chip().getAttribute("aria-pressed"), "true");
  assert.equal(document.activeElement, chip());
  const open = el.querySelectorAll("details").filter((d) => d.open);
  assert.equal(open.length, rowOf(el, 1006) ? 1 : 0);
  const all = el.querySelectorAll(".filter-chips button")[0]; all.focus(); all.click();
  assert.equal(rowOf(el, 1006).querySelector("details").open, true);
  assert.equal(rowOf(el, 1001).querySelector("details").open, false);
});

test("search: the excerpt starts at a matched word, not at letters inside another word", async () => {
  await view("investigate");
  const { snippetAround } = await import("../views/investigate.js");
  const filler = "Nothing here matters much. ".repeat(20);
  const x = `A party begins. ${filler}Then the art thief arrives at last.`;
  const s = snippetAround(x, new Map([["art", 1]]));
  assert.ok(s.includes("the art thief"), s.slice(0, 80));
  assert.ok(s.startsWith("…") && s.endsWith("at last."), "no ellipsis after the end of the text");
  assert.equal(snippetAround("Short text.", new Map([["art", 1]])), "Short text.");
  assert.ok(snippetAround(`The art ${filler}`, new Map([["art", 1]])).endsWith("…"));
});

// ---------- compare ----------
const openCompare = async (path, params = {}) => {
  const m = path.match(/^\/compare\/(?:text\/)?(\d+)(?:\/(\d+))?$/);
  return mount((await view("compare"))({ match: m, path, params: new URLSearchParams(params) }));
};
const fact = (el, name) => el.querySelectorAll(".facts-table tr").filter((r) => text(r).startsWith(name)).map((r) => r.children.map(text))[0];

test("compare: two missing languages cannot be compared; they are not 'Same'", async () => {
  const el = await openCompare("/compare/1003/1009");
  await until(() => el.querySelector(".facts-table"), "facts");
  assert.deepEqual(fact(el, "Original language"), ["Original language", "Not recorded", "Not recorded", "Cannot be compared"]);
});

test("compare: the same directors in another order are the same", async () => {
  const el = await openCompare("/compare/1002/1010");
  await until(() => el.querySelector(".facts-table"), "facts");
  assert.equal(fact(el, "Directed by").at(-1), "Same");
  assert.equal(fact(el, "Year").at(-1), "Differs");
});

test("compare: a film with itself asks for two different films", async () => {
  const el = await openCompare("/compare/1002/1002");
  await until(() => text(el).includes(C.sameFilm), "same-film message");
  assert.equal(el.querySelector(".facts-table"), null);
});

test("compare with my text: 'Back to results' keeps the investigation mode", async () => {
  const el = await openCompare("/compare/text/1002", { q: "shark", mode: "scene" });
  const back = await until(() => el.querySelectorAll("a").find((a) => text(a) === "Back to results"), "back link");
  assert.match(back.getAttribute("href"), /mode=scene/);
});

test("compare picks: a failed title search says so", async () => {
  const el = await openCompare("/compare/1008");
  const box = await until(() => el.querySelector("#pick-q"), "title box");
  const undo = net.block(/titles\//);
  box.value = "zebra"; box.dispatchEvent({ type: "input" });
  await until(() => text(el.querySelector(".pick-list")).includes(C.errorTitle), "error");
  undo();
});

// ---------- explore ----------
test("explore: the 'Language not recorded' filter finds the films without a language", async () => {
  const el = mount((await view("explore"))());
  await until(() => el.querySelectorAll(".tile-t").length, "wall");
  const lang = el.querySelector("#x-lang");
  const more = () => button(el, C.loadMore);
  while (!lang.options.some((o) => /not recorded/.test(text(o)))) { more().click(); await until(() => !more().disabled, "page"); }
  const opt = lang.options.find((o) => /not recorded/.test(text(o)));
  lang.value = opt.getAttribute("value") ?? text(opt);
  lang.dispatchEvent({ type: "change" });
  const n = Number(text(opt).match(/\((\d+)\)/)[1]);
  assert.equal(el.querySelectorAll(".tile-t").length, n);
});

// ---------- found in the browser check ----------
test("film page: every fact keeps its label and value in one cell of the grid", async () => {
  const el = mount((await view("film"))({ match: [null, "1002"] }));
  const facts = await until(() => el.querySelector("dl.facts"), "facts");
  assert.deepEqual(facts.children.map((c) => [c.tagName, ...c.children.map((x) => x.tagName)]),
    facts.children.map(() => ["div", "dt", "dd"]));
  assert.ok(facts.children.map(text).includes("Directed byAnn Lee, Bo Ray"));
});

test("router: coming from a menu link, focus moves to the film heading; focus the visitor moved stays", async () => {
  const link = document.querySelector('[data-nav="explore"]');
  link.focus();
  go("#/film/1040");
  const heading = () => main.querySelectorAll("h1.profile-title").find((e) => /Movie 1040/.test(text(e)));
  const h1 = await until(heading, "film heading");
  await settle();
  assert.ok(document.activeElement === h1, "heading focused");

  link.focus();
  const release = net.hold(/films\/4\.h/); // film 1044: shard 4 not read yet
  go("#/film/1044");
  const other = document.querySelector('[data-nav="about"]');
  other.focus();
  release();
  await until(() => /Movie 1044/.test(text(main)), "second film");
  await settle();
  assert.ok(document.activeElement === other, "focus not taken away");
});

test("search: after a successful 'Try again' focus goes to the row's title, not to another control", async () => {
  const undo = net.block(/films\/5\.h/); // film 1021
  const el = await openSearch("anchor");
  const retry = () => button(rowOf(el, 1021), C.retry);
  await until(() => rowOf(el, 1021) && retry(), "retry button");
  undo();
  retry().focus(); retry().click();
  await until(() => text(rowOf(el, 1021)).includes("Synopsis of film 1021."), "synopsis");
  assert.equal(document.activeElement.textContent, "Movie 1021");
});
