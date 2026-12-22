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
