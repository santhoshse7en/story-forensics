// Presentation-layer unit tests. Run: node --test web/ui/test/ (with the engine at web/js/).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const ui = path.join(here, "..");
const { C, LABELS } = await import(path.join(ui, "copy.js"));
const { BANNED } = await import(path.join(ui, "..", "js", "strings.js"));
const { sharedTerms, wordRanges, locateQuote } = await import(path.join(ui, "lining.js"));

function strings(v, out = []) {
  if (typeof v === "string") out.push(v);
  else if (typeof v === "function") {
    try { out.push(String(v(1, 2, 3))); } catch { /* needs other args */ }
    try { out.push(String(v("A", 3, "B"))); } catch { /* ignore */ }
  } else if (Array.isArray(v)) v.forEach((x) => strings(x, out));
  else if (v && typeof v === "object") Object.values(v).forEach((x) => strings(x, out));
  return out;
}

test("no banned wording in copy.js", () => {
  for (const s of strings([C, LABELS])) for (const re of BANNED) assert.ok(!re.test(s), `banned ${re} in: ${s}`);
});

test("no banned wording in any view source", () => {
  const files = [...readdirSync(ui).filter((f) => f.endsWith(".js")).map((f) => path.join(ui, f)),
    ...readdirSync(path.join(ui, "views")).map((f) => path.join(ui, "views", f))];
  for (const f of files) {
    const src = readFileSync(f, "utf8");
    for (const re of BANNED) assert.ok(!re.test(src), `banned ${re} in ${path.basename(f)}`);
  }
});

test("no percentages or confidence numbers in copy", () => {
  for (const s of strings([C, LABELS])) assert.ok(!/\d\s?%|confidence\s*:/i.test(s), `score-like text: ${s}`);
});

test("seven labels, as in AGENTS.md", () => {
  assert.deepEqual(LABELS.map((l) => l[0].toLowerCase()), [
    "strong narrative similarity", "possible creative influence", "structural similarity", "shared cinematic trope",
    "scene resemblance", "superficial resemblance", "insufficient evidence"]);
});

test("shared terms use the engine tokenizer and number by first appearance", () => {
  const m = sharedTerms("The shark terrorises a beach town; the shark returns.", "A beach resort and a shark.");
  assert.deepEqual([...m.entries()], [["shark", 1], ["beach", 2]]);
});

test("word ranges skip stopwords and short words", () => {
  const { words } = wordRanges("He and the Shark of Amity");
  assert.deepEqual(words.map((w) => w.w), ["shark", "amity"]);
  assert.equal(words[0].start, 11);
});

test("quotes are located verbatim or reported missing", () => {
  const x = "After being hit by an iron rod, he forgets.";
  assert.deepEqual(locateQuote(x, { start: 0, end: 5, quote: "After" }), { start: 0, end: 5 });
  assert.deepEqual(locateQuote(x, { start: 99, end: 104, quote: "iron" }), { start: 22, end: 26 });
  assert.equal(locateQuote(x, { start: 0, end: 4, quote: "steel" }), null);
});

// 06 wording review (docs/research/evidence/P1S_UI_WORDING_REVIEW.md): lock the fixes.
const web = path.join(ui, "..");
const viewSources = () => [
  ...readdirSync(ui).filter((f) => f.endsWith(".js")).map((f) => readFileSync(path.join(ui, f), "utf8")),
  ...readdirSync(path.join(ui, "views")).map((f) => readFileSync(path.join(ui, "views", f), "utf8")),
  readFileSync(path.join(web, "index.html"), "utf8")].join("\n");
const allCopy = () => strings([C, LABELS]).join("\n") + "\n" + viewSources();

test("M1: headline is the owner's, in one constant, and the old tagline is gone", async () => {
  const { HEADLINE } = await import(path.join(ui, "copy.js"));
  assert.equal(C.tagline, "Find films that tell a similar story, and see the evidence.");
  assert.equal(HEADLINE.lead + HEADLINE.em + HEADLINE.tail, C.tagline);
  const html = readFileSync(path.join(web, "index.html"), "utf8");
  assert.equal(html.match(/<title>([^<]*)<\/title>/)[1], `${C.brand}: ${C.tagline}`);
  assert.ok(!/DNA of every story|every story/i.test(allCopy()), "old tagline present");
  const home = readFileSync(path.join(ui, "views", "home.js"), "utf8");
  assert.ok(/HEADLINE\.lead, h\("em", \{\}, HEADLINE\.em\), HEADLINE\.tail\),\s*status,/.test(home), "H1 must use HEADLINE with the status line under it");
});

test("M1: test-build status line under the H1, count from the manifest", () => {
  assert.equal(C.testBuildStatus(5000),
    "Test build: 5,000 films. Story DNA is not published yet. Results are based on shared words and similar synopses.");
  const home = readFileSync(path.join(ui, "views", "home.js"), "utf8");
  assert.ok(/C\.testBuildStatus\(m\.counts\.published_films/.test(home));
});

test("M2: no 'Official remake'; every casebook kind is 'Remake (Wikidata)' with a Wikidata fact", async () => {
  const { CASEBOOK } = await import(path.join(ui, "casebook.js"));
  assert.equal(CASEBOOK.length, 5);
  for (const c of CASEBOOK) {
    assert.equal(c.kind, "Remake (Wikidata)");
    assert.match(c.fact, /^Wikidata records /);
  }
  assert.ok(!/official/i.test(allCopy()), "'official' present");
});

test("M3: no claim of a rarest-words reduction (the engine does none)", () => {
  assert.ok(!/30 rarest|rarest words of your text|reduced to their/i.test(allCopy()));
  assert.ok(!/too common in a long text/i.test(allCopy()));
});

test("M4/M5: principles and casebook lede promise nothing the build lacks", () => {
  const home = readFileSync(path.join(ui, "views", "home.js"), "utf8");
  assert.ok(home.includes("Tropes are named (planned)") && home.includes("This build marks no tropes."));
  assert.ok(home.includes("Until Story DNA passes review it lists documented facts only."));
  assert.ok(home.includes("Five remakes recorded in Wikidata."));
  assert.ok(!home.includes("what the two synopses support"));
});

test("M6: an unchecked relation reads 'Not checked', never 'None recorded'", () => {
  assert.equal(C.relationNone, "Not checked");
  assert.match(C.relationNoneBody, /No record was looked up for this pair\./);
  const all = allCopy();
  assert.ok(!/None recorded/.test(all));
  assert.ok(readFileSync(path.join(ui, "views", "compare.js"), "utf8").includes("C.relationNone"));
});

test("S-items: hard-coded sample size, present-tense rejection, label-styled status chip", () => {
  const src = viewSources();
  assert.ok(!/5,000 films/.test(src), "film count must come from the manifest");
  assert.ok(!/is rejected by code/.test(src) && /will be rejected by code/.test(src));
  assert.ok(!/chip-label", title: C\.notAssessedNote/.test(src), "'Not assessed' must not look like a label");
  assert.ok(!/at premise level|Both state this|connected in the data|distinctive (words|overlap)/.test(allCopy()));
  assert.equal(C.sharedCount(30, true), "First 30 shared words");
  assert.equal(C.sharedCount(1, false), "1 shared word");
});

test("U1: the Explore ledes name the title-search exception (06 P2B review 7.2)", () => {
  assert.equal(C.exploreLedePages(11472, 50000), "Browse the 11,472 films of the analysed pool, a page at a time. Filters and sorting apply to the pages loaded so far. Title search covers the 50,000 films in this build, except very short titles.");
  assert.equal(C.exploreLedePool(11472, 50000), "Browse the 11,472 films of the analysed pool. Filter by language and decade. Title search covers the 50,000 films in this build, except very short titles.");
});

await import("./views.mjs"); // views rendered with failed and slow shards
