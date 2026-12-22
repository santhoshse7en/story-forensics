// Evidence lining: shared index words between two texts, numbered, drawn as script-supervisor coverage rules.
// Uses the engine's own tokenizer, so "shared word" means exactly what keyword search means by it.

import { tokenize, STOPWORDS } from "../js/engine/tokenizer.js";
import { h } from "./dom.js";

export { tokenize };

// Index words of a text with their character ranges (same rules as tokenize: ASCII a-z0-9 runs, len >= 3, no stopwords).
export function wordRanges(text) {
  const t = String(text ?? "").normalize("NFC");
  const out = [];
  const re = /[A-Za-z0-9]+/g;
  let m;
  while ((m = re.exec(t))) {
    const w = m[0].toLowerCase();
    if (w.length >= 3 && !STOPWORDS.has(w)) out.push({ w, start: m.index, end: m.index + m[0].length });
  }
  return { text: t, words: out };
}

// Shared terms numbered by first appearance in A. Returns Map term -> n (1-based), capped.
export function sharedTerms(a, b, cap = 24) {
  const bs = new Set(tokenize(b));
  const map = new Map();
  for (const w of tokenize(a)) {
    if (bs.has(w) && !map.has(w)) {
      map.set(w, map.size + 1);
      if (map.size >= cap) break;
    }
  }
  return map;
}

// Render text with numbered marks for the given term map. The number is shown at the first occurrence only.
export function linedText(text, terms, { firstOnly = true } = {}) {
  const { text: t, words } = wordRanges(text);
  const frag = document.createDocumentFragment();
  let at = 0;
  const seen = new Set();
  let i = 0;
  for (const r of words) {
    const n = terms.get(r.w);
    if (!n) continue;
    if (r.start > at) frag.append(t.slice(at, r.start));
    const mark = h("mark", { class: "ev", "data-ev": n, style: { "--i": i++ } }, t.slice(r.start, r.end));
    if (!firstOnly || !seen.has(r.w)) {
      mark.append(h("sup", { "aria-hidden": "true" }, String(n)));
      seen.add(r.w);
    }
    frag.append(mark);
    at = r.end;
  }
  if (at < t.length) frag.append(t.slice(at));
  return frag;
}

// Render text with explicit spans [{start, end, n, kind}] (Story DNA quotes). Spans may nest or overlap: the text is
// cut at every boundary, each piece is marked with every span covering it, and a span's number sits at its end.
export function spannedText(text, spans) {
  const t = String(text ?? "");
  const ok = spans.filter((s) => s.start >= 0 && s.end <= t.length && s.start < s.end);
  const cuts = [...new Set([0, t.length, ...ok.flatMap((s) => [s.start, s.end])])].sort((a, b) => a - b);
  const frag = document.createDocumentFragment();
  let i = 0;
  for (let k = 0; k < cuts.length - 1; k++) {
    const a = cuts[k], b = cuts[k + 1];
    const cover = ok.filter((s) => s.start <= a && s.end >= b).sort((x, y) => (x.end - x.start) - (y.end - y.start));
    if (!cover.length) { frag.append(t.slice(a, b)); continue; }
    const inner = cover[0];
    const mark = h("mark", { class: `ev${inner.kind === "only" ? " only" : ""}${cover.length > 1 ? " nested" : ""}`,
      "data-ev": inner.n, "data-evs": cover.map((s) => s.n).join(" "), style: { "--i": i++ } }, t.slice(a, b));
    const ending = cover.filter((s) => s.end === b).sort((x, y) => x.n - y.n);
    if (ending.length) mark.append(h("sup", { "aria-hidden": "true" }, ending.map((s) => s.n).join(",")));
    frag.append(mark);
  }
  return frag;
}

// Locate a Story DNA quote inside the published excerpt. Offsets index overview_norm; the excerpt is a prefix cut,
// so a quote is shown only if it is found verbatim; otherwise it is reported as outside the excerpt.
export function locateQuote(excerpt, span) {
  if (!span || !span.quote || !excerpt) return null;
  if (excerpt.slice(span.start, span.end) === span.quote) return { start: span.start, end: span.end };
  const i = excerpt.indexOf(span.quote);
  return i >= 0 ? { start: i, end: i + span.quote.length } : null;
}

// Hover or focus on any [data-ev] lights every element with the same number inside scope.
export function linkEvidence(scope) {
  const set = (n, on) => {
    const v = CSS.escape(String(n));
    for (const el of scope.querySelectorAll(`[data-ev="${v}"], [data-evs~="${v}"]`)) el.classList.toggle("lit", on);
  };
  const enter = (e) => { const el = e.target.closest("[data-ev]"); if (el && scope.contains(el)) set(el.dataset.ev, true); };
  const leave = (e) => { const el = e.target.closest("[data-ev]"); if (el && scope.contains(el)) set(el.dataset.ev, false); };
  scope.addEventListener("pointerover", enter);
  scope.addEventListener("pointerout", leave);
  scope.addEventListener("focusin", enter);
  scope.addEventListener("focusout", leave);
}

// Draw coverage rules in the left margin of a sheet body, one short rule per marked line.
export function drawMarginRules(body) {
  let rail = body.querySelector(":scope > .margin-rules");
  if (!rail) { rail = h("div", { class: "margin-rules", "aria-hidden": "true" }); body.prepend(rail); }
  const paint = () => {
    rail.replaceChildren();
    const base = body.getBoundingClientRect();
    const lines = new Map();
    for (const m of body.querySelectorAll("mark.ev")) {
      for (const r of m.getClientRects()) {
        if (r.bottom - base.top > body.clientHeight + 1) continue; // hidden by a line clamp
        const key = `${m.dataset.ev}:${Math.round(r.top)}`;
        if (lines.has(key)) continue;
        lines.set(key, { n: Number(m.dataset.ev), top: r.top - base.top, h: r.height, only: m.classList.contains("only") });
      }
    }
    let i = 0;
    for (const l of lines.values()) {
      const lane = (l.n - 1) % 4;
      rail.append(h("span", { class: l.only ? "only" : "", "data-ev": l.n,
        style: { top: `${l.top + 2}px`, height: `${Math.max(8, l.h - 4)}px`, left: `${lane * 5}px`, "--i": i++ } }));
    }
  };
  paint();
  if ("ResizeObserver" in self) new ResizeObserver(() => requestAnimationFrame(paint)).observe(body);
  if (document.fonts) document.fonts.ready.then(paint);
}

// Draw the coverage rules across the gutter: one hairline per evidence number, from its first mark in sheet A to its
// first mark in sheet B. Wide screens only; decorative (aria-hidden), the numbers carry the meaning.
export function drawGutterLinks(pages) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "gutter-links");
  svg.setAttribute("aria-hidden", "true");
  pages.append(svg);
  const paint = () => {
    svg.replaceChildren();
    const [a, b] = pages.querySelectorAll(":scope > .sheet");
    if (!a || !b || !matchMedia("(min-width: 48.01rem)").matches) return;
    const base = pages.getBoundingClientRect();
    svg.setAttribute("viewBox", `0 0 ${base.width} ${base.height}`);
    const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
    const firstOf = (sheet) => {
      const m = new Map();
      for (const el of sheet.querySelectorAll("mark.ev")) if (!m.has(el.dataset.ev)) m.set(el.dataset.ev, el.getClientRects()[0]);
      return m;
    };
    const fa = firstOf(a), fb = firstOf(b);
    for (const [n, r1] of fa) {
      const r2 = fb.get(n);
      if (!r1 || !r2) continue;
      const x1 = ra.right - base.left, y1 = r1.top + r1.height / 2 - base.top;
      const x2 = rb.left - base.left, y2 = r2.top + r2.height / 2 - base.top;
      const p = document.createElementNS(NS, "path");
      const mx = (x1 + x2) / 2;
      p.setAttribute("d", `M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`);
      p.setAttribute("data-ev", n);
      svg.append(p);
    }
  };
  requestAnimationFrame(paint);
  if ("ResizeObserver" in self) new ResizeObserver(() => requestAnimationFrame(paint)).observe(pages);
  if (document.fonts) document.fonts.ready.then(paint);
}
