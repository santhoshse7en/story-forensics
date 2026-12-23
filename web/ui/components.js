// Shared view components built from the design tokens.

import { h, icon } from "./dom.js";
import { C } from "./copy.js";
import { posterPathFor, langName, yearText } from "./data.js";
import { foundByLabels, posterSource } from "../js/util.js";
import { S } from "../js/strings.js";

// Poster with a typographic title card underneath; the image fades in only when it has loaded.
export function poster({ id, t, y, p }, size = "md", imgSize) {
  const longest = Math.max(4, ...String(t || "Untitled").split(/\s+/).map((w) => [...w].length));
  const card = h("div", { class: "title-card", "aria-hidden": "true" },
    h("span", { class: "title-card-t", style: { "--fit": `${Math.min(13, 135 / longest).toFixed(2)}cqi` } }, t || "Untitled"),
    h("span", { class: "title-card-y" }, y ? String(y) : ""));
  const box = h("div", { class: `poster poster-${size}` }, card);
  const want = imgSize || ({ xs: "w92", sm: "w185", md: "w342", lg: "w500" }[size] || "w342");
  const show = () => posterPathFor(id, p).then((path) => {
    if (!path) return;
    let img = null;
    // TMDB only (the poster proxy is off; util.js createPosterSource). The title card shows until the img loads.
    // TMDB slow: the load is not cut off; the box gets data-poster-state="slow" and a performance mark
    // "sf:poster-timeout" so the timer can be seen in a real browser. TMDB error: the img is removed, the card stays.
    const ctl = posterSource().load(path, want, {
      set: (u) => img.setAttribute("src", u),
      remove: () => img.remove(),
      alive: () => img.isConnected,
      state: (st) => box.setAttribute("data-poster-state", st),
      timeout: () => markPosterTimeout(path, want),
    });
    if (!ctl) return;
    box.setAttribute("data-poster-state", ctl.state);
    img = h("img", { src: ctl.url, alt: `Poster for ${t || "this film"}`, loading: "lazy", decoding: "async", referrerpolicy: "no-referrer", width: 342, height: 513 });
    const cur = () => img.getAttribute("src");
    img.addEventListener("load", () => {
      ctl.loaded(cur());
      img.classList.add("ready"); box.classList.add("has-img");
    });
    img.addEventListener("error", () => ctl.failed(cur()));
    box.prepend(img);
    // A lazy img requests its file only near the viewport, so the timer starts then (whenVisible's 300 px margin is
    // inside every browser's lazy-load margin), not when the element is created.
    whenVisible(img, () => ctl.start());
  });
  // Without a known path the poster needs the film's record (one films shard, ~100 KB): fetch it only once the
  // poster is near the screen and still there 400 ms later, so a list does not load a shard for every row and
  // tiles replaced by the next keystroke of a title search load nothing.
  if (p === undefined) whenVisible(box, () => setTimeout(() => { if (box.isConnected) show(); }, 400));
  else show();
  return box;
}

// Performance mark for a poster timer that fired (DevTools Performance panel, or
// performance.getEntriesByName("sf:poster-timeout") in the console). Never throws.
function markPosterTimeout(path, size) {
  try { performance.mark("sf:poster-timeout", { detail: { path, size } }); } catch { /* no User Timing */ }
}

// Run fn once when el comes within 300 px of the viewport (at once where IntersectionObserver is missing).
const visTasks = new WeakMap();
let visObserver = null;
export function whenVisible(el, fn) {
  if (typeof IntersectionObserver === "undefined") { fn(); return; }
  if (!visObserver) {
    visObserver = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        visObserver.unobserve(e.target);
        const task = visTasks.get(e.target);
        visTasks.delete(e.target);
        if (task) task();
      }
    }, { rootMargin: "300px 0px" });
  }
  visTasks.set(el, fn);
  visObserver.observe(el);
}

// f.l undefined = language not loaded (title-index rows carry none); null = not recorded in TMDB.
export function filmMeta(f) {
  return h("p", { class: "strip-meta" },
    h("span", { class: "num" }, yearText(f.y)),
    f.l === undefined ? null : h("span", {}, langName(f.l)),
    f.d && f.d.length ? h("span", {}, f.d.slice(0, 2).join(", ")) : null);
}

// "Found by" chips. Labels and their rules are the engine's (util.js foundByLabels, src bits per 03): a pair that
// neither ranking alone found reads "combined ranking only", never an empty cell. how = null: the build records no src.
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export function howChips(how) {
  const labels = foundByLabels(how);
  return labels ? labels.map((t) => h("span", { class: "chip chip-how" }, cap(t))) : [];
}

// What each "Found by" label means (S.howLegend), as a disclosure under a neighbour list.
export function howLegend() {
  return disclose(S.howLegendHeading,
    h("dl", { class: "how-legend small" }, S.howLegend.map(([t, d]) => [h("dt", {}, cap(t)), h("dd", {}, d)])));
}

export function note(text, { kind = "info", strong } = {}) {
  return h("div", { class: `note${kind === "error" ? " error" : ""}`, role: kind === "error" ? "alert" : "note" },
    icon(kind === "error" ? "alert" : "info"),
    h("p", {}, strong ? h("strong", {}, strong, " ") : null, text));
}

export function stateBlock({ title, body, action }) {
  return h("div", { class: "state" },
    h("h2", { class: "state-title" }, title),
    body ? h("p", {}, body) : null,
    action || null);
}

export function errorState(err, retry) {
  return stateBlock({
    title: C.errorTitle,
    body: C.fetchError(err && (err.code || err.message) ? `${err.code || ""} ${err.message || ""}`.trim() : "unknown"),
    action: retry ? h("button", { class: "btn btn-ghost", type: "button", onclick: retry }, C.retry) : null,
  });
}

export function skeletonStrips(n = 4) {
  return h("ul", { class: "strips", "aria-hidden": "true" },
    Array.from({ length: n }, () => h("li", { class: "strip" },
      h("span"),
      h("div", { class: "poster poster-sm skeleton" }),
      h("div", {},
        h("div", { class: "skeleton sk-line", style: { width: "45%", height: "1.1rem" } }),
        h("div", { class: "skeleton sk-line", style: { width: "25%" } }),
        h("div", { class: "skeleton sk-line", style: { width: "92%" } }),
        h("div", { class: "skeleton sk-line", style: { width: "80%" } })))));
}

export function statusLine(text) {
  return h("p", { class: "status-line", role: "status" }, h("span", { class: "spinner", "aria-hidden": "true" }), text);
}

export function disclose(summary, ...body) {
  return h("details", { class: "disclose" },
    h("summary", {}, icon("chevron"), summary),
    h("div", { class: "disclose-body" }, ...body));
}

export function sheet({ head, headRight, body, foot, cls = "" }) {
  return h("article", { class: `sheet on-page ${cls}` },
    head ? h("header", { class: "sheet-head" }, head, headRight || null) : null,
    h("div", { class: "sheet-body" }, body),
    foot ? h("footer", { class: "sheet-foot" }, foot) : null);
}

export function evKeys(terms) {
  return h("ul", { class: "ev-list" },
    [...terms.entries()].map(([w, n]) => h("li", {},
      h("button", { type: "button", class: "ev-key", "data-ev": n, "aria-label": `Evidence ${n}: ${w}` }, String(n)),
      h("span", { class: "ev-word" }, w))));
}
