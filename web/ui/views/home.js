// Home: a cinema research publication front page with a working investigation input.

import { h, icon } from "../dom.js";
import { C, LABELS, HEADLINE } from "../copy.js";
import { filmRecord, manifest, warmWorker } from "../data.js";
import { poster, sheet, evKeys } from "../components.js";
import { sharedTerms, linedText, linkEvidence, drawMarginRules } from "../lining.js";
import { CASEBOOK } from "../casebook.js";
import { go } from "../app.js";

export function modeConsole({ mode = "synopsis", q = "", onSubmit, compact = false } = {}) {
  let current = C.modes.find((m) => m.id === mode) || C.modes[0];
  const tabs = h("div", { class: "modes", role: "tablist", "aria-label": "Investigation mode" });
  const ta = h("textarea", { class: "script", id: `story-${compact ? "w" : "h"}`, rows: compact ? 9 : 6, spellcheck: "true",
    "aria-label": "Your text", placeholder: current.placeholder, maxlength: 6000 }, "");
  ta.value = q;
  const slugLeft = h("span", {}, h("strong", {}, current.slug), " · ENGLISH");
  const count = h("span", { class: "num", "aria-live": "off" });
  const limit = h("p", { class: "console-limit small" }, current.limit);
  const btn = h("button", { class: "btn btn-primary btn-lg", type: "submit" }, C.investigate, icon("arrow"));
  const updateCount = () => {
    const n = ta.value.trim() ? ta.value.trim().split(/\s+/).length : 0;
    count.textContent = `${n} ${n === 1 ? "word" : "words"}`;
  };
  const select = (m, focus) => {
    current = m;
    for (const b of tabs.children) {
      const on = b.dataset.mode === m.id;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
    }
    slugLeft.firstChild.textContent = m.slug;
    ta.placeholder = m.placeholder;
    limit.textContent = m.limit;
    form.dataset.mode = m.id;
    form.dispatchEvent(new CustomEvent("modechange", { detail: m.id }));
  };
  C.modes.forEach((m, i) => {
    const b = h("button", { class: "mode", role: "tab", type: "button", "data-mode": m.id, "aria-controls": ta.id },
      h("span", { class: "mode-n" }, m.n), m.label);
    b.addEventListener("click", () => select(m));
    b.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (d) { e.preventDefault(); select(C.modes[(i + d + C.modes.length) % C.modes.length], true); }
    });
    tabs.append(b);
  });
  ta.addEventListener("input", updateCount);
  // The search worker starts when someone begins to type, not on page load (data.js workerReady).
  ta.addEventListener("focus", () => warmWorker(["bm25", "labels"]), { once: true });
  ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) form.requestSubmit(); });
  const form = h("form", { class: `console${compact ? " console-compact" : ""}`, role: "search", "aria-label": "Investigate a story" },
    tabs,
    sheet({ head: slugLeft, headRight: count, body: ta,
      foot: h("div", { class: "console-foot" },
        h("p", { class: "console-privacy" }, icon("lock"), C.privacy), btn) }),
    limit);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = ta.value.trim();
    if (!text) { ta.focus(); return; }
    onSubmit({ mode: current.id, q: text });
  });
  select(current);
  updateCount();
  return { form, textarea: ta, button: btn, get mode() { return current.id; } };
}

function heroSpecimen() {
  const pair = CASEBOOK[0];
  const box = h("figure", { class: "specimen", "aria-label": "A worked example: two real synopses lined against each other" });
  const loading = h("div", { class: "specimen-load" },
    h("div", { class: "skeleton", style: { height: "12rem" } }), h("div", { class: "skeleton", style: { height: "12rem" } }));
  box.append(loading);
  Promise.all([filmRecord(pair.a), filmRecord(pair.b)]).then(([fa, fb]) => {
    if (!fa || !fb || !fa.x || !fb.x) { box.remove(); return; }
    const terms = sharedTerms(fa.x, fb.x, 9);
    const page = (f, side) => {
      const body = h("p", { class: "sheet-text lined" }, linedText(f.x, terms));
      const s = sheet({ head: h("span", {}, h("strong", {}, side), ` · ${f.t.toUpperCase()} · ${f.y}`), body: body, cls: "specimen-page draw-in" });
      requestAnimationFrame(() => drawMarginRules(s.querySelector(".sheet-body")));
      return s;
    };
    const cap = h("figcaption", { class: "specimen-cap" },
      h("div", { class: "specimen-posters" }, poster(fa, "xs"), poster(fb, "xs")),
      h("div", {},
        h("p", { class: "small" }, h("span", { class: "italic" }, fa.t), ` (${fa.y}) and `, h("span", { class: "italic" }, fb.t), ` (${fb.y}). `,
          `Numbered rules mark the first ${terms.size} words both synopses use. Shared words are not evidence of similarity. The full comparison adds the documented facts and what cannot be compared.`),
        h("a", { class: "specimen-link small", href: `#/compare/${fa.id}/${fb.id}` }, "Open the full comparison", icon("arrow"))));
    const keys = h("div", { class: "specimen-keys" }, evKeys(terms));
    loading.replaceWith(h("div", { class: "specimen-pages" }, page(fa, "A"), page(fb, "B")), keys, cap);
    linkEvidence(box);
  }).catch(() => box.remove());
  return box;
}

function callSheet() {
  return h("section", { class: "sec wrap", "aria-labelledby": "ways" },
    h("div", { class: "sec-head" },
      h("h2", { class: "h2", id: "ways" }, "Three ways ", h("em", {}, "in")),
      h("p", { class: "lede" }, "Bring as much or as little as you have. Each mode says plainly what it can and cannot check.")),
    h("ol", { class: "callsheet" },
      C.modes.map((m) => h("li", { class: "callsheet-row" },
        h("span", { class: "callsheet-n", "aria-hidden": "true" }, m.n),
        h("h3", { class: "callsheet-name" }, h("a", { href: `#/investigate?mode=${m.id}` }, m.label)),
        h("div", { class: "callsheet-cell" }, h("p", { class: "field-label" }, "You bring"), h("p", {}, m.bring)),
        h("div", { class: "callsheet-cell" }, h("p", { class: "field-label" }, "You get"), h("p", {}, m.get)),
        h("div", { class: "callsheet-cell callsheet-limit" }, h("p", { class: "field-label" }, "Limit"), h("p", {}, m.limit))))));
}

function casebook() {
  const list = h("ul", { class: "casebook", role: "list" });
  const fill = () => CASEBOOK.forEach((c, i) => {
    const li = list.children[i];
    Promise.all([filmRecord(c.a), filmRecord(c.b)]).then(([A, B]) => {
      const fa = A || { id: c.a }, fb = B || { id: c.b };
      li.append(
        h("a", { class: "case-link", href: `#/compare/${c.a}/${c.b}`, "aria-label": `Compare ${fa.t} (${fa.y}) with ${fb.t} (${fb.y})` },
          h("div", { class: "case-posters" }, poster(fa, "md"), poster(fb, "md")),
          h("h3", { class: "case-title" }, h("span", { class: "italic" }, fa.t), h("span", { class: "case-x" }, " & "), h("span", { class: "italic" }, fb.t)),
          h("p", { class: "case-meta small faint num" }, `${c.kind} · ${fa.y} · ${fb.y}`)));
    }).catch(() => li.remove());
  });
  CASEBOOK.forEach(() => list.append(h("li", { class: "case" })));
  // Load the casebook only when it nears the viewport, so the first visit stays light.
  if ("IntersectionObserver" in self) {
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); fill(); } }, { rootMargin: "400px" });
    io.observe(list);
  } else fill();
  return h("section", { class: "sec", "aria-labelledby": "cases" },
    h("div", { class: "wrap" },
      h("div", { class: "sec-head" },
        h("h2", { class: "h2", id: "cases" }, "From the ", h("em", {}, "casebook")),
        h("p", { class: "lede" }, "Five remakes recorded in Wikidata. Each page lines the two synopses word by word, lists the documented facts, cites the record that links them, and states what cannot be compared."))),
    h("div", { class: "casebook-rail" }, h("div", { class: "wrap" }, list)));
}

function engineSteps() {
  const steps = [
    ["Find", "Live", "Candidates come from two searches run offline over the synopses of the analysed pool: shared words (BM25) and similar meaning (a local embedding model). In your browser, keyword search runs live on your own text."],
    ["Extract", "Planned", "A local language model reads each synopsis and writes its Story DNA: premise, characters, relationships, motivations, events, turns, ending. Every element must quote the synopsis. A first pilot did not pass its quality check; a revised version is being tested."],
    ["Line", "Live for words", "Evidence is drawn like a lined script: a numbered rule beside the exact words both texts use. Lining by story element follows the Story DNA rollout."],
    ["Judge", "Planned", "A classification from seven labels, checked against tropes and by an independent reviewer. Never a percentage, and never a claim of copying."],
  ];
  return h("section", { class: "sec wrap", "aria-labelledby": "engine" },
    h("div", { class: "sec-head" },
      h("h2", { class: "h2", id: "engine" }, "How the engine ", h("em", {}, "reads"), " a story"),
      h("p", { class: "lede" }, "Four steps, each with its real status in this build.")),
    h("ol", { class: "procession" },
      steps.map(([name, status, body], i) => h("li", { class: "step" },
        h("h3", { class: "h3" }, name),
        h("span", { class: `chip ${status === "Planned" ? "" : "chip-pilot"}` }, status),
        h("p", { class: "small muted" }, body)))),
    h("p", { class: "sec-more" }, h("a", { href: "#/methodology" }, "Read the methodology", icon("arrow"))));
}

function principles() {
  return h("section", { class: "sec wrap", "aria-labelledby": "principles" },
    h("div", { class: "grid principles" },
      h("div", { class: "principles-lead" },
        h("h2", { class: "h2", id: "principles" }, "We report ", h("em", {}, "evidence"), ". We never declare copying."),
        h("p", { class: "lede" }, "Two stories can share a shape because they share a source, a genre, or simply a good idea. The site shows what the text supports and stops there.")),
      h("ul", { class: "principles-list" },
        [["Quoted, both sides", "Every similarity cites the words of both synopses, with the source and snapshot date."],
          ["Differences, too", "Each comparison has a 'Where they differ' section. Until Story DNA passes review it lists documented facts only. A detail missing from a synopsis is never counted as a difference."],
          ["Tropes are named (planned)", "When labels are issued, common devices such as revenge or amnesia will be marked as tropes, apart from distinctive matches. This build marks no tropes."],
          ["Facts apart from readings", "Documented facts come from records. Model interpretations are marked as readings, not quotes."],
          ["No scores", "No percentages or gauges. Results are ranked, and the rank is never presented as a probability."]]
          .map(([t, b]) => h("li", {}, h("h3", { class: "h4" }, t), h("p", { class: "muted small" }, b))))),
    h("div", { class: "labels-strip" },
      h("p", { class: "field-label" }, "The seven classifications"),
      h("ul", { class: "labels-row" }, LABELS.map(([l]) => h("li", {}, h("a", { class: "chip chip-label", href: "#/methodology#labels" }, l))))));
}

function limits() {
  const count = h("span", { class: "num" }, "a sample of");
  const poolScope = h("span", {}, "");
  manifest().then((m) => {
    count.textContent = `a sample of ${(m.counts.published_films || 0).toLocaleString("en")}`;
    if (m.schema_version >= 2 && m.counts.pool_films) poolScope.textContent = ` Similar-films lists cover the ${m.counts.pool_films.toLocaleString("en")} films of the analysed pool.`;
  }).catch(() => {});
  return h("section", { class: "sec wrap", "aria-labelledby": "limits" },
    h("div", { class: "limits" },
      h("h2", { class: "h3", id: "limits" }, "What this build cannot do yet"),
      h("ul", { class: "limits-list small muted" },
        h("li", {}, "It holds ", count, " films, not the full catalogue of 1.29 million.", poolScope),
        h("li", {}, "Keyword search reads English only. Search by meaning in other languages needs an optional large download, not yet offered."),
        h("li", {}, "Synopses are short (published up to 600 characters) and rarely describe the ending."),
        h("li", {}, "There is no scene text in the data, so scenes cannot be verified."),
        h("li", {}, "Story DNA is not published yet: the first extraction pilot did not pass its quality check. Classification labels are not issued yet.")),
      h("a", { class: "btn btn-ghost", href: "#/methodology#limits" }, "All limits and how they are handled")));
}

export default function home() {
  const consoleUi = modeConsole({ onSubmit: ({ mode, q }) => go("/investigate", { mode, q, run: "1" }) });
  const status = h("p", { class: "hero-status small faint", id: "hero-status" });
  manifest().then((m) => { if (!m.public) status.textContent = C.testBuildStatus(m.counts.published_films || 0); }).catch(() => {});
  const el = h("div", { class: "home" },
    h("section", { class: "hero wrap", "aria-labelledby": "home-h1" },
      h("div", { class: "hero-copy" },
        h("h1", { class: "h1 hero-title", id: "home-h1" }, HEADLINE.lead, h("em", {}, HEADLINE.em), HEADLINE.tail),
        status,
        h("p", { class: "lede" }, "Bring a synopsis, a story or a scene. Story Forensics finds films whose synopses describe something similar",
          h("span", { class: "lede-more" }, ", and lines up the evidence the way a script supervisor lines a script: numbered, quoted from both sides, with the limits stated"), "."),
        consoleUi.form),
      heroSpecimen()),
    callSheet(),
    casebook(),
    engineSteps(),
    principles(),
    limits());
  return { el, title: null };
}
