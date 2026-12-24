// App shell: masthead, fragment router, footer. Views live in ./views/.

import { h, $, icon, markGlyph, clear } from "./dom.js";
import { C } from "./copy.js";
import { manifest, prefetchRoute } from "./data.js";
import { stateBlock, errorState } from "./components.js";

const routes = [
  [/^\/?$/, () => import("./views/home.js"), "home"],
  [/^\/investigate$/, () => import("./views/investigate.js"), "investigate"],
  [/^\/explore$/, () => import("./views/explore.js"), "explore"],
  [/^\/film\/(\d+)$/, () => import("./views/film.js"), "explore"],
  [/^\/compare\/text\/(\d+)$/, () => import("./views/compare.js"), "investigate"],
  [/^\/compare\/(\d+)\/(\d+)$/, () => import("./views/compare.js"), "explore"],
  [/^\/compare\/(\d+)$/, () => import("./views/compare.js"), "explore"],
  [/^\/methodology$/, () => import("./views/read.js"), "method"],
  [/^\/about$/, () => import("./views/read.js"), "about"],
];

export function parseHash() {
  const raw = location.hash.replace(/^#/, "").split("#")[0] || "/";
  const [path, qs] = raw.split("?");
  return { path, params: new URLSearchParams(qs || "") };
}

export function go(path, params) {
  const qs = params ? new URLSearchParams(params).toString() : "";
  location.hash = qs ? `${path}?${qs}` : path;
}

// Replace the fragment without a navigation (keeps the visitor's text in the URL, never sent to a server).
export function setQuery(path, params) {
  const qs = new URLSearchParams(params).toString();
  history.replaceState(null, "", `#${path}${qs ? `?${qs}` : ""}`);
}

function masthead() {
  const nav = h("nav", { class: "nav", id: "site-nav", "aria-label": "Main" },
    h("a", { href: "#/", "data-nav": "home" }, C.nav.home),
    h("a", { href: "#/investigate", "data-nav": "investigate" }, C.nav.investigate),
    h("a", { href: "#/explore", "data-nav": "explore" }, C.nav.explore),
    h("a", { href: "#/methodology", "data-nav": "method" }, C.nav.method),
    h("a", { href: "#/about", "data-nav": "about" }, C.nav.about),
    h("a", { class: "btn btn-primary btn-sm", href: "#/investigate", "data-cta": "" }, C.nav.cta));
  const toggle = h("button", { class: "btn btn-quiet nav-toggle", type: "button", "aria-expanded": "false", "aria-controls": "site-nav" },
    icon("menu"), h("span", { class: "nav-toggle-label" }, C.nav.menu));
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(open));
    nav.dataset.open = String(open);
  });
  nav.addEventListener("click", (e) => {
    if (e.target.closest("a")) { toggle.setAttribute("aria-expanded", "false"); nav.dataset.open = "false"; }
  });
  return h("header", { class: "mast" },
    h("div", { class: "wrap mast-in" },
      h("a", { class: "wordmark", href: "#/", "aria-label": `${C.brand}, home` },
        markGlyph(),
        h("span", { class: "wordmark-name" }, "Story ", h("i", {}, "Forensics"))),
      h("a", { class: "btn btn-primary btn-sm mast-cta", href: "#/investigate" }, "Investigate"),
      toggle, nav));
}

// The footer is static HTML (attribution and poster notice are there before any script runs); fill the build facts.
function fillFooter() {
  const snap = document.getElementById("foot-snapshot");
  const agate = document.getElementById("foot-agate");
  manifest().then((m) => {
    const build = String(m.build_id).replace(/-dirty$/, "");
    if (snap) snap.textContent = C.footSnapshot(m.snapshot_date, build);
    if (agate) agate.textContent = [
      `BUILD ${build}`, `SCHEMA ${m.schema_version}`, `FILMS ${(m.counts.published_films || 0).toLocaleString("en")}`,
      `NEIGHBOUR LISTS ${(m.counts.neighbour_lists || 0).toLocaleString("en")}`, `STORY DNA FILMS ${m.counts.dna_films || 0}`,
      `FUSION ${m.fusion || "n/a"}`, m.public ? "PUBLIC" : "TEST ONLY, NOT PUBLIC",
    ].join("  ·  ");
  }).catch(() => {});
}

let current = null;

// Keyboard and screen-reader users land on the new page's heading, not on the body.
function focusHeading(h1) {
  h1.setAttribute("tabindex", "-1");
  h1.focus({ preventScroll: true });
}

async function render() {
  // Taken before any await: a view module that arrives after the visitor has gone elsewhere must not be shown.
  const token = (render.token = (render.token || 0) + 1);
  const from = document.activeElement; // the link that was followed, or the body
  const { path, params } = parseHash();
  const main = $("#main");
  const hit = routes.map(([re, load, nav]) => ({ m: path.match(re), load, nav })).find((r) => r.m);
  for (const a of document.querySelectorAll("[data-nav]")) {
    if (hit && a.dataset.nav === hit.nav) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  if (current && current.destroy) current.destroy();
  current = null;
  if (!hit) {
    clear(main).append(h("div", { class: "wrap" }, h("h1", { class: "visually-hidden", tabindex: "-1" }, C.pageNotFound),
      stateBlock({ title: C.pageNotFound, action: h("a", { class: "btn btn-ghost", href: "#/" }, C.backHome) })));
    document.title = `Not found · ${C.brand}`;
    return;
  }
  prefetchRoute(path); // data reads start while the view module loads
  let mod;
  try {
    mod = await hit.load();
  } catch (err) {
    if (token !== render.token) return;
    // Browsers may remember a failed module, so trying again means loading the page again.
    clear(main).append(h("div", { class: "wrap" }, errorState(err, () => location.reload())));
    return;
  }
  if (token !== render.token) return;
  const view = mod.default({ match: hit.m, params, path });
  current = view;
  clear(main).append(view.el);
  document.title = view.title ? `${view.title} · ${C.brand}` : `${C.brand}: ${C.tagline}`;
  if (!render.first) {
    const anchor = location.hash.split("#")[2];
    const target = anchor && document.getElementById(anchor);
    if (target) target.scrollIntoView(); else window.scrollTo(0, 0);
    const h1 = main.querySelector("h1");
    if (h1) focusHeading(h1);
    // Views that load first (film, compare) have no heading yet: focus it when it is there, unless the visitor has
    // moved on or has already put the focus somewhere on the page.
    else if (view.ready) {
      view.ready.then(() => {
        const at = document.activeElement;
        const late = view.el.querySelector("h1");
        if (late && current === view && (!at || at === from || at === document.body)) focusHeading(late);
      });
    }
  }
  render.first = false;
}
render.first = true;

function boot() {
  document.body.prepend(masthead());
  fillFooter();
  // Views that edit their own query use setQuery (replaceState), which does not fire hashchange.
  window.addEventListener("hashchange", render);
  render();
}

boot();
