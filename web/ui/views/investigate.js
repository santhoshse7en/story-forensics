// Investigation workspace: input on a script sheet (left), what the engine read, and lined results (right).

import { h, icon, clear, announce } from "../dom.js";
import { C } from "../copy.js";
import { keywordSearch, filmRecord, filmRow, warmWorker, langName, readHistory, saveHistory, clearHistory, manifest } from "../data.js";
import { poster, filmMeta, note, stateBlock, errorState, skeletonStrips, statusLine, disclose, whenVisible } from "../components.js";
import { tokenize, wordRanges, linedText, linkEvidence } from "../lining.js";
import { modeConsole } from "./home.js";
import { setQuery } from "../app.js";

const SNIPPET = 420;

// The part of a synopsis around its first matched index word (whole words, the tokenizer's rule: "art" is not in
// "party"). An ellipsis marks each side where text was left out.
export function snippetAround(synopsis, terms) {
  if (!synopsis) return "";
  const { text, words } = wordRanges(synopsis);
  if (text.length <= SNIPPET) return text;
  const hit = words.find((r) => terms.has(r.w));
  const start = Math.max(0, Math.min((hit ? hit.start : 0) - 80, text.length - SNIPPET));
  const cut = text.slice(start, start + SNIPPET);
  return `${start > 0 ? "…" : ""}${start > 0 ? cut.replace(/^\S*\s/, "") : cut}${start + SNIPPET < text.length ? "…" : ""}`;
}

export default function investigate({ params }) {
  const mode = params.get("mode") || "synopsis";
  const q = params.get("q") || "";
  let lastRun = null;
  const opened = new Set(); // ids of the rows whose "Why this film is here" is open, for the current search
  let state = { rows: [], lang: "all", decade: "all", sort: "rank", terms: new Map(), res: null };

  const read = h("section", { class: "read-panel", "aria-labelledby": "read-h" });
  const results = h("section", { class: "results", "aria-labelledby": "results-h", "aria-busy": "false" });
  const hist = h("section", { class: "history", "aria-labelledby": "hist-h" });
  const modeNote = h("div", { class: "mode-note" });

  const ui = modeConsole({ mode, q, compact: true, onSubmit: run });
  ui.form.addEventListener("modechange", (e) => {
    clear(modeNote);
    if (e.detail === "scene") modeNote.append(note(C.sceneWarn));
  });
  ui.form.dispatchEvent(new CustomEvent("modechange", { detail: ui.mode }));
  ui.textarea.addEventListener("input", () => renderRead(null));

  function renderRead(res) {
    const words = [...new Set(tokenize(ui.textarea.value))];
    clear(read).append(h("h2", { class: "panel-h", id: "read-h" }, C.readHeading),
      h("p", { class: "small faint" }, C.readExplain));
    if (!words.length) { read.append(h("p", { class: "small muted" }, C.tooFewWords)); return; }
    const used = res ? new Set(res.indexTerms) : null;
    // Words whose index file did not load were never looked up: they are not struck and nothing is said about them.
    // res.failed holds query terms, i.e. the same tokenizer output as `words`.
    const failed = res ? words.filter((w) => (res.failed || []).includes(w)) : [];
    // Words typed while the search was running were not in it (06 R1): only searched words can be struck.
    const searched = new Set(res ? res.queryTerms : []);
    const isMiss = (w) => used && searched.has(w) && !used.has(w) && !failed.includes(w);
    const list = h("ul", { class: "ev-list read-words" });
    for (const w of words) {
      const n = state.terms.get(w);
      const miss = isMiss(w);
      list.append(h("li", { class: miss ? "miss" : "" },
        n ? h("span", { class: "ev-key", "data-ev": n, "aria-hidden": "true" }, String(n)) : null,
        h("span", { class: "ev-word" }, w),
        miss ? h("span", { class: "visually-hidden" }, " (in no indexed synopsis)") : null,
        failed.includes(w) ? h("span", { class: "visually-hidden" }, " (could not be searched)") : null));
    }
    read.append(h("p", { class: "small muted num" }, C.words(words.length)), list);
    if (words.some(isMiss)) read.append(h("p", { class: "tiny faint" }, "Struck words appear in no indexed synopsis of this build."));
    if (failed.length) read.append(h("p", { class: "tiny faint" }, `Not searched because of a network problem: ${failed.join(", ")}.`));
    // Words typed since: neither struck nor numbered, so say that they were not looked up (06 R4).
    const late = res ? words.filter((w) => !searched.has(w)) : [];
    if (late.length) read.append(h("p", { class: "tiny faint" }, `Not in this search: ${late.join(", ")}. Search again to include ${late.length === 1 ? "it" : "them"}.`));
    read.append(note(C.dnaNotInBrowser));
  }

  function renderHistory() {
    const list = readHistory();
    clear(hist).append(h("div", { class: "panel-row" }, h("h2", { class: "panel-h", id: "hist-h" }, C.history),
      list.length ? h("button", { class: "btn btn-quiet btn-sm", type: "button", onclick: () => { clearHistory(); renderHistory(); } }, icon("trash"), C.clearHistory) : null));
    if (!list.length) { hist.append(h("p", { class: "small faint" }, C.historyEmpty)); return; }
    hist.append(h("ul", { class: "hist-list" }, list.map((e) => h("li", {},
      h("a", { href: `#/investigate?${new URLSearchParams({ mode: e.mode, q: e.q })}` },
        h("span", { class: "slug" }, e.mode), " ", e.q.length > 90 ? `${e.q.slice(0, 90)}…` : e.q)))));
  }

  async function run({ mode: m, q: text }) {
    setQuery("/investigate", { mode: m, q: text });
    lastRun = { mode: m, q: text };
    opened.clear();
    const token = (run.t = (run.t || 0) + 1);
    results.setAttribute("aria-busy", "true");
    ui.button.disabled = true;
    ui.button.firstChild.textContent = C.investigating;
    clear(results).append(statusLine(C.investigating), skeletonStrips(4));
    try {
      state = { ...state, lang: "all", decade: "all", sort: "rank" };
      const show = (res) => {
        // Rows filled from films records while the labels were loading keep their snippet and director.
        const prev = state.res && state.res.token === token ? new Map(state.res.rows.map((r) => [r.id, r])) : null;
        if (prev) for (const r of res.rows) { const o = prev.get(r.id); if (o && o.filled) carryFill(o, r); }
        res.token = token;
        state = { ...state, res, rows: res.rows };
        state.terms = new Map(res.indexTerms.map((w, i) => [w, i + 1]));
        renderRead(res);
        renderResults();
      };
      // Titles first, snippets and posters as they arrive (the final result fills them in).
      // Schema 2 with labels: titles, years, languages and posters arrive per labels shard after the ranked ids.
      const onLabels = (items) => {
        if (token !== run.t || !state.res || state.res.token !== token) return;
        for (const [i, lb] of items) { const r = state.res.rows[i]; if (r) Object.assign(r, lb, { labelled: true }); }
        scheduleRender();
      };
      const res = await keywordSearch(text, (head) => { if (token === run.t) show(head); }, onLabels);
      if (token !== run.t) return;
      // Number the index words in query order, so a word carries the same number everywhere on the page.
      show(res);
      if (el.isConnected) announce(res.rows.length ? `${res.rows.length} films found.` : "No films found.");
      // Fill in directors once the film shards are cached. Lazy rows (schema 2) get them with their record instead.
      if (!res.lazy) {
        Promise.all(res.rows.map((r) => filmRecord(r.id).then((f) => { r.d = f && f.d; }).catch(() => {})))
          .then(() => { if (token === run.t) renderResults(); });
      }
    } catch (err) {
      if (token !== run.t) return;
      clear(results).append(errorState(err, () => run(lastRun)));
    } finally {
      if (token === run.t) {
        results.setAttribute("aria-busy", "false");
        ui.button.disabled = false;
        ui.button.firstChild.textContent = C.investigate;
      }
    }
  }

  let renderQueued = false;
  function scheduleRender() {
    if (renderQueued) return;
    renderQueued = true;
    requestAnimationFrame(() => { renderQueued = false; renderResults(); });
  }

  function carryFill(from, to) {
    for (const k of ["filled", "fillP", "d", "x", "ot"]) if (from[k] !== undefined) to[k] = from[k];
    if (!to.labelled) for (const k of ["t", "y", "l", "p", "pool"]) if (from[k] !== undefined) to[k] = from[k];
  }

  // Results are rendered again when titles arrive and when a filter changes. The control that has the focus is found
  // again afterwards, by row and position in it, or by id / data-fk. Opened explanations are kept in `opened`.
  const CONTROLS = "a, button, summary";
  function keep(root) {
    const at = document.activeElement;
    const had = at && root.contains(at) ? at : null;
    const li = had && had.closest("li.strip");
    const before = li ? [...li.querySelectorAll(CONTROLS)] : [];
    const key = had && !li ? (had.id ? `#${had.id}` : had.dataset.fk ? `[data-fk="${had.dataset.fk}"]` : null) : null;
    return () => {
      const row = li && results.querySelector(`li.strip[data-id="${li.dataset.id}"]`);
      const now = row ? [...row.querySelectorAll(CONTROLS)] : [];
      // A row that gained or lost a control (a "Try again" that worked): its title, not whatever sits there now.
      const next = row ? (now.length === before.length ? now[before.indexOf(had)] : row.querySelector(".strip-title a")) : key ? results.querySelector(key) : null;
      if (next) next.focus({ preventScroll: true });
    };
  }

  function renderResults() {
    const restore = keep(results);
    paintResults();
    restore();
  }

  function paintResults() {
    const { res } = state;
    clear(results);
    if (!res) return;
    if (res.asciiShare < 0.5) { results.append(stateBlock({ title: "Your text is not in English", body: C.nonEnglish })); return; }
    if (!res.queryTerms.length) { results.append(stateBlock({ title: "Nothing to search yet", body: C.tooFewWords })); return; }
    // Zero rows with failed words: the search is incomplete, so it must not claim that no film shares the words.
    if (!res.rows.length && res.failed && res.failed.length) {
      results.append(stateBlock({ title: C.errorTitle,
        body: `${res.failed.length} ${res.failed.length === 1 ? "word" : "words"} could not be searched (network), so the search is incomplete.`,
        action: h("button", { class: "btn btn-ghost", type: "button", onclick: () => run(lastRun) }, C.retry) }));
      return;
    }
    if (!res.rows.length) { results.append(stateBlock({ title: "No shared words found", body: C.noResults })); return; }

    const langs = new Map();
    const decades = new Set();
    for (const r of res.rows) {
      langs.set(r.l, (langs.get(r.l) || 0) + 1);
      if (r.y) decades.add(Math.floor(r.y / 10) * 10);
    }
    // Lazy rows (schema 2) are filled in place when they scroll into view. Filters need every row's title, year and
    // language: from labels (2.9) or, without labels, from the films record of every row.
    const unfilled = res.lazy ? res.rows.filter((r) => !r.filled && !r.labelled) : [];
    const rankOf = new Map(res.rows.map((r, i) => [r.id, i + 1]));
    let rows = res.rows.slice();
    if (state.lang !== "all") rows = rows.filter((r) => r.l === state.lang);
    if (state.decade !== "all") rows = rows.filter((r) => r.y && Math.floor(r.y / 10) * 10 === Number(state.decade));
    if (state.sort === "newest") rows.sort((a, b) => (b.y || 0) - (a.y || 0));
    if (state.sort === "oldest") rows.sort((a, b) => (a.y || 9999) - (b.y || 9999));

    const langChips = h("div", { class: "filter-chips", role: "group", "aria-label": C.filters.language },
      [["all", C.filters.all, res.rows.length], ...[...langs.entries()].sort((a, b) => b[1] - a[1]).map(([l, n]) => [l, langName(l), n])]
        .map(([v, label, n]) => h("button", { type: "button", class: "chip", "data-fk": `lang-${v}`, "aria-pressed": String(state.lang === v),
          onclick: () => { state.lang = v; renderResults(); } }, label, h("span", { class: "faint num" }, String(n)))));
    const decadeSel = h("select", { class: "select", id: "f-decade", onchange: (e) => { state.decade = e.target.value; renderResults(); } },
      h("option", { value: "all" }, C.filters.all),
      [...decades].sort().map((d) => h("option", { value: d, selected: String(d) === String(state.decade) }, `${d}s`)));
    const sortSel = h("select", { class: "select", id: "f-sort", onchange: (e) => { state.sort = e.target.value; renderResults(); } },
      [["rank", C.filters.rank], ["newest", C.filters.newest], ["oldest", C.filters.oldest]]
        .map(([v, l]) => h("option", { value: v, selected: state.sort === v }, l)));

    const saveBtn = h("button", { class: "btn btn-ghost btn-sm", type: "button" }, icon("save"), C.saveLocal);
    saveBtn.addEventListener("click", () => {
      if (saveHistory(lastRun)) { saveBtn.replaceChildren(icon("save"), C.saved); saveBtn.disabled = true; renderHistory(); }
    });

    // Labels still on their way (the final result carries labelFailed): no button, the titles come by themselves.
    const labelsPending = res.labels && !Array.isArray(res.labelFailed);
    const filterBar = unfilled.length && labelsPending
      ? h("div", { class: "toolbar" }, h("p", { class: "tiny faint" }, C.labelRowsNote))
      : unfilled.length
      ? h("div", { class: "toolbar" },
        h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: (e) => {
          e.currentTarget.disabled = true;
          Promise.all(unfilled.map(fillRow)).then(() => { if (state.res === res) renderResults(); });
        } }, C.loadDetailsToFilter(res.rows.length)),
        h("p", { class: "tiny faint" }, C.lazyRowsNote))
      : h("div", { class: "toolbar" },
        langChips,
        h("div", { class: "toolbar-sel" },
          h("label", { class: "field" }, h("span", { class: "field-label" }, C.filters.decade), decadeSel),
          h("label", { class: "field" }, h("span", { class: "field-label" }, C.filters.sort), sortSel)));

    results.append(
      h("header", { class: "results-head" },
        h("div", {},
          h("h2", { class: "h3", id: "results-h" }, `${res.rows.length} ${res.rows.length === 1 ? "film" : "films"} to examine`),
          h("p", { class: "small muted" }, C.resultsSummary(res.rows.length, res.scored, res.indexTerms.length)),
          h("p", { class: "tiny faint" }, C.rankExplain)),
        saveBtn),
      ...(res.failed && res.failed.length ? [note(`${res.failed.length} ${res.failed.length === 1 ? "word" : "words"} could not be searched (network). Results may be incomplete.`, { kind: "error" })] : []),
      filterBar);

    if (!rows.length) {
      results.append(stateBlock({ title: C.filteredEmpty, action: h("button", { class: "btn btn-ghost", type: "button",
        onclick: () => { state.lang = "all"; state.decade = "all"; renderResults(); } }, C.clearFilters) }));
      return;
    }
    const list = h("ol", { class: "strips", "aria-label": "Results" });
    for (const r of rows) list.append(strip(r, rankOf.get(r.id)));
    results.append(list);
  }

  // Load a lazy row's films record (one films shard per row; shared shards and records are fetched once).
  function fillRow(r) {
    if (!r.fillP) {
      r.fillP = filmRow(r.id).then(({ rec, pool }) => {
        if (rec) Object.assign(r, { t: rec.t, ot: rec.ot, y: rec.y ?? null, l: rec.l ?? null, d: rec.d, x: rec.x || null, p: typeof rec.p === "string" ? rec.p : null });
        r.pool = rec ? pool : (r.labelled ? r.pool : pool);
        r.filled = true;
        r.fillError = false;
      }, () => { r.fillError = true; r.fillP = null; });
    }
    return r.fillP;
  }

  function strip(r, rank) {
    // lazyRow: no title yet (schema 2 before its labels / films record). needsRecord: snippet and director still to
    // come from the films record, loaded when the row nears the screen.
    const needsRecord = !!(state.res && state.res.lazy && !r.filled);
    const lazyRow = needsRecord && !r.labelled;
    const mine = new Map(r.matched.map((w) => [w, state.terms.get(w)]).filter(([, n]) => n).sort((a, b) => a[1] - b[1]));
    const f = { id: r.id, t: lazyRow ? `Film ${r.id}` : r.t, y: r.y, l: r.l, d: r.d, p: lazyRow || r.p === null ? "" : r.p };
    const title = lazyRow ? (r.fillError ? `Film ${r.id}` : C.rowLoading) : (r.t || `Film ${r.id}`);
    const li = h("li", { class: "strip", "data-id": r.id },
        h("span", { class: "strip-rank num", "aria-label": `Rank ${rank}` }, String(rank)),
        h("a", { href: `#/film/${r.id}`, tabindex: "-1", "aria-hidden": "true" }, poster(f, "sm")),
        h("div", { class: "strip-body" },
          h("div", {},
            h("h3", { class: "strip-title" }, h("a", { href: `#/film/${r.id}` }, title)),
            lazyRow
              ? (r.fillError
                ? h("p", { class: "strip-meta" }, h("span", {}, C.detailsFailed, " "), h("button", { class: "btn btn-quiet btn-sm", type: "button", onclick: () => refill(r, li, rank) }, C.retry))
                : h("div", { class: "skeleton sk-line", style: { width: "25%" }, "aria-hidden": "true" }))
              : filmMeta(f)),
          h("div", { class: "strip-tags" },
            r.pool === false ? h("span", { class: "chip chip-status", "data-pool": "outside", title: C.outsidePoolNote }, C.outsidePool) : null,
            h("span", { class: "chip chip-status", title: C.notAssessedNote }, C.notAssessed),
            h("span", { class: "field-label" }, C.matched),
            h("ul", { class: "ev-list" }, [...mine.entries()].map(([w, n]) => h("li", {},
              h("span", { class: "ev-key", "data-ev": n, "aria-hidden": "true" }, String(n)), h("span", { class: "ev-word" }, w))))),
          !lazyRow && r.fillError
            ? h("p", { class: "strip-meta" }, h("span", {}, C.detailsFailed, " "), h("button", { class: "btn btn-quiet btn-sm", type: "button", onclick: () => refill(r, li, rank) }, C.retry)) : null,
          r.x ? h("p", { class: "strip-snippet lined" }, linedText(snippetAround(r.x, mine), mine)) : null,
          disclose(C.whyHere,
            h("p", {}, C.whyBody(mine.size, state.terms.size)),
            h("p", {}, h("span", { class: "chip chip-how" }, C.foundByKeyword), " ", C.matchedNote),
            h("p", {}, C.notAssessedNote),
            h("p", { class: "tiny faint" }, `TMDB id ${r.id}. Synopsis: TMDB overview, published excerpt.`)),
          h("div", { class: "strip-actions" },
            h("a", { class: "btn btn-ghost btn-sm", href: `#/compare/text/${r.id}?${new URLSearchParams({ q: lastRun.q, mode: lastRun.mode })}` }, icon("compare"), C.compareText),
            h("a", { class: "btn btn-quiet btn-sm", href: `#/film/${r.id}` }, C.openProfile, icon("arrow")))));
    // Labels builds: the films record (snippet, director) is read once the row has its labels, so the films shard
    // (~100 KB) does not compete with the labels shards for the titles on a slow connection.
    const waitLabels = state.res && state.res.labels && !r.labelled && !Array.isArray(state.res.labelFailed);
    const why = li.querySelector("details");
    if (opened.has(r.id)) why.open = true;
    why.addEventListener("toggle", () => { if (why.open) opened.add(r.id); else opened.delete(r.id); });
    if (needsRecord && !r.fillError && !waitLabels) whenVisible(li, () => refill(r, li, rank));
    return li;
  }

  function refill(r, li, rank) {
    const res = state.res;
    fillRow(r).then(() => { if (state.res === res && li.isConnected) { const restore = keep(li); li.replaceWith(strip(r, rank)); restore(); } });
  }

  const sample = h("p", { class: "tiny faint" });
  manifest().then((m) => { if (!m.public) sample.textContent = C.testBuild(m.counts.published_films || 0); }).catch(() => {});

  const el = h("div", { class: "workspace wrap" },
    h("header", { class: "ws-head" },
      h("h1", { class: "h2" }, "Investigate a ", h("em", {}, "story")),
      h("p", { class: "muted" }, "Choose a mode, write or paste your text, and examine every film the search finds, with the words it shares with your text."),
      sample),
    h("div", { class: "ws-grid" },
      h("aside", { class: "ws-input", "aria-label": "Your investigation" }, ui.form, modeNote, read, hist),
      results));

  renderRead(null);
  renderHistory();
  warmWorker(["bm25", "labels"]); // searches run in the worker; it reads these two indexes now
  if (q) run({ mode, q });
  else results.append(stateBlock({ title: "Your results will appear here",
    body: "Each film comes with the words it shares with your text, lined and numbered, and a way to line it against your text in full." }));
  linkEvidence(el);
  return { el, title: "Investigate" };
}
