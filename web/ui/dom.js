// DOM helpers. Data strings only ever go through textContent / text nodes, never innerHTML.

const SVGNS = "http://www.w3.org/2000/svg";

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  append(el, kids);
  return el;
}

function setAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.setAttribute("class", v);
    else if (k === "style" && typeof v === "object") {
      for (const [sk, sv] of Object.entries(v)) {
        if (sv == null) continue;
        if (sk.startsWith("--")) el.style.setProperty(sk, String(sv)); else el.style[sk] = sv;
      }
    }
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
}

function append(el, kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false || kid === "") continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function clear(el) { while (el.firstChild) el.firstChild.remove(); return el; }

// Icons: authored paths on a 24px grid, 1.5 stroke, round caps. Decorative unless a label is given.
const PATHS = {
  search: "M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15ZM16 16l5 5",
  arrow: "M4 12h15M13 6l6 6-6 6",
  chevron: "M9 5l7 7-7 7",
  back: "M15 5l-7 7 7 7",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 11v6M12 7.5v.5",
  alert: "M12 3l9.5 17h-19L12 3ZM12 10v4.5M12 17.5v.5",
  compare: "M8 4v16M16 4v16M3 8h5M16 16h5M3 16h5M16 8h5",
  film: "M4 4h16v16H4zM8 4v16M16 4v16M4 8h4M4 12h4M4 16h4M16 8h4M16 12h4M16 16h4",
  lock: "M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3",
  save: "M6 3h10l4 4v14H6zM9 3v5h6M9 21v-6h8v6",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14",
  close: "M6 6l12 12M18 6L6 18",
  menu: "M4 7h16M4 12h16M4 17h16",
  external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  page: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
  scene: "M3 7h18v12H3zM3 7l3-4M9 7l3-4M15 7l3-4",
  book: "M5 4h10a4 4 0 0 1 4 4v12H9a4 4 0 0 1-4-4zM5 16a4 4 0 0 1 4-4h10",
};

export function icon(name, label) {
  const svg = document.createElementNS(SVGNS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.5");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  if (label) { svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label); }
  else svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(SVGNS, "path");
  p.setAttribute("d", PATHS[name] || PATHS.info);
  svg.append(p);
  return svg;
}

// The wordmark glyph: two ruled lines joined by a numbered tick, drawn, not a glyph from a font.
export function markGlyph() {
  const svg = document.createElementNS(SVGNS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "wordmark-mark");
  const parts = [
    ["rect", { x: 3, y: 3, width: 7, height: 18, rx: 1, fill: "none", stroke: "#ebe5d7", "stroke-width": 1.2 }],
    ["rect", { x: 14, y: 3, width: 7, height: 18, rx: 1, fill: "none", stroke: "#ebe5d7", "stroke-width": 1.2 }],
    ["path", { d: "M6.5 7v8M17.5 9v8M6.5 11h11", stroke: "#bc9d5f", "stroke-width": 1.6, fill: "none", "stroke-linecap": "round" }],
  ];
  for (const [tag, a] of parts) {
    const el = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(a)) el.setAttribute(k, String(v));
    svg.append(el);
  }
  return svg;
}

export function announce(text) {
  const live = document.getElementById("live");
  if (!live) return;
  live.textContent = "";
  requestAnimationFrame(() => { live.textContent = text; });
}
