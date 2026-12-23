// Film intelligence profile: identity, synopsis sheet, Story DNA strand, completeness, similar films.

import { h, icon } from "../dom.js";
import { C } from "../copy.js";
import { film, storyDna, manifest, titleNeighbours, langName, yearText, runtimeText, tmdbUrl } from "../data.js";
import { poster, filmMeta, howChips, howLegend, note, stateBlock, errorState, skeletonStrips, sheet, disclose } from "../components.js";
import { spannedText, linkEvidence, drawMarginRules } from "../lining.js";
import { flattenDna, strand, elementIndex } from "../dna.js";

const FIRST = 10;

export default function filmView({ match }) {
  const id = Number(match[1]);
  const el = h("div", { class: "profile" }, h("div", { class: "wrap" }, h("div", { class: "skeleton", style: { height: "22rem", marginTop: "var(--s-6)" } })));
  const view = { el, title: "Film" };

  async function load() {
    try {
      const [res, m, dna] = await Promise.all([film(id), manifest(), storyDna(id)]);
      if (!res.film && !res.card) {
        el.replaceChildren(h("div", { class: "wrap" }, stateBlock({ title: C.notFound(id), action: h("a", { class: "btn btn-ghost", href: "#/explore" }, C.nav.explore) })));
        return;
      }
      const f = res.film || { ...res.card };
      document.title = `${f.t} (${f.y || "n.d."}) · ${C.brand}`;
      el.replaceChildren(render(f, res, m, dna));
      linkEvidence(el);
      const syn = el.querySelector(".profile-main > .sheet .sheet-body");
      if (syn) requestAnimationFrame(() => drawMarginRules(syn));
    } catch (err) {
      el.replaceChildren(h("div", { class: "wrap" }, errorState(err, load)));
    }
  }
  load();
  return view;
}

function render(f, res, m, dna) {
  const excerpt = f.x || "";
  // res.pool false: a schema-2 film outside the analysed pool. Its record is all there is; no neighbour list exists.
  const outside = res.pool === false;
  const flat = dna ? flattenDna(dna, excerpt) : null;
  const fullChars = dna ? dna.source.chars : excerpt.length;

  // Identity
  const facts = h("dl", { class: "facts" },
    f.ot && f.ot !== f.t ? [h("dt", {}, C.originalTitle), h("dd", {}, f.ot)] : null,
    h("dt", {}, "Year"), h("dd", { class: "num" }, yearText(f.y)),
    h("dt", {}, "Original language"), h("dd", {}, langName(f.l)),
    f.rt ? [h("dt", {}, "Runtime"), h("dd", { class: "num" }, runtimeText(f.rt))] : null,
    res.genres && res.genres.length ? [h("dt", {}, "Genres"), h("dd", {}, res.genres.join(", "))] : null,
    f.d && f.d.length ? [h("dt", {}, C.directedBy), h("dd", {}, f.d.join(", "))] : null);

  const head = h("section", { class: "profile-head" },
    h("div", { class: "wrap profile-head-in" },
      poster(res.film ? { ...f, p: typeof f.p === "string" ? f.p : null } : f, "lg", "w500"),
      h("div", { class: "profile-id" },
        outside ? h("p", {}, h("span", { class: "chip chip-status", "data-pool": "outside" }, C.outsidePool)) : null,
        h("h1", { class: "h1 profile-title" }, f.t),
        facts,
        h("div", { class: "profile-actions" },
          h("a", { class: "btn btn-primary", href: `#/compare/${f.id}` }, icon("compare"), "Compare with another film"),
          excerpt ? h("a", { class: "btn btn-ghost", href: `#/investigate?${new URLSearchParams({ mode: "synopsis", q: excerpt })}` }, icon("search"), "Investigate this synopsis") : null,
          h("a", { class: "btn btn-quiet", href: tmdbUrl(f.id), rel: "noopener noreferrer", target: "_blank" }, C.viewTmdb, icon("external"))))));

  // Synopsis sheet, lined with Story DNA spans when present
  const spans = flat ? flat.elements.filter((e) => e.at).map((e) => ({ start: e.at.start, end: e.at.end, n: e.n })) : [];
  const syn = excerpt
    ? sheet({
      head: h("span", {}, h("strong", {}, C.synopsisHead.toUpperCase()), ` · TMDB · ${excerpt.length} CHARACTERS`),
      body: h("p", { class: "sheet-text serif lined" }, spans.length ? spannedText(excerpt, spans) : excerpt),
      foot: h("p", {}, C.synopsisSource(m.snapshot_date), dna && fullChars > excerpt.length ? ` ${C.synopsisCut}` : "", " ",
        h("a", { href: tmdbUrl(f.id), rel: "noopener noreferrer", target: "_blank" }, C.viewTmdb)) })
    : note(C.noSynopsis);

  // Story DNA
  const dnaSec = h("section", { class: "profile-sec", "aria-labelledby": "dna-h" },
    h("div", { class: "sec-row" }, h("h2", { class: "h3", id: "dna-h" }, C.dnaHead), dna ? h("span", { class: "chip chip-pilot" }, C.dnaPilot) : null));
  if (flat) {
    dnaSec.append(
      h("p", { class: "small muted measure" }, C.dnaPilotNote(dna.extractor.model, dna.extractor.prompt_version)),
      h("h3", { class: "panel-h" }, C.dnaMapHead),
      strand(flat, fullChars, excerpt.length),
      h("p", { class: "tiny faint" }, C.dnaMapNote),
      disclose(`All ${flat.elements.length} extracted elements, with quotes and review`, elementIndex(flat)));
  } else {
    dnaSec.append(note(outside ? C.dnaOutside : C.dnaNone));
  }

  // Completeness
  const stated = flat ? flat.slots.filter((s) => s.status === "stated").length : 0;
  const vcount = flat ? flat.elements.reduce((a, e) => { const v = e.verdict ? e.verdict.v : "none"; a[v] = (a[v] || 0) + 1; return a; }, {}) : {};
  const comp = h("aside", { class: "profile-side", "aria-labelledby": "comp-h" },
    h("h2", { class: "panel-h", id: "comp-h" }, C.completeness),
    h("table", { class: "ledger compact" }, h("tbody", {},
      row("Synopsis", excerpt ? `${excerpt.length} characters published` : "None"),
      dna ? row("Full synopsis", `${fullChars} characters`) : null,
      row("Search coverage", outside ? C.coverageOutside([...excerpt].length >= 40) : (C.tier[f.tr] || "Not recorded")),
      row("Story DNA", flat ? `${stated} of 11 elements stated` : "Not extracted"),
      flat ? row("Review", `${Object.entries(vcount).map(([k, n]) => `${n} ${REVIEW_WORD[k] || k}`).join(", ")} (pilot, read by its author)`) : null,
      row("Ending described", flat ? (flat.slots.find((s) => s.key === "resolution").status === "stated" ? "Yes" : "No") : "Unknown"),
      row("Similar-films list", outside ? C.noListOutsidePool : (res.neighbours ? `${res.neighbours.length} films` : "None")),
      row("Scene text", "None in the data"))),
    h("p", { class: "tiny faint" }, `TMDB id ${f.id}. Snapshot ${m.snapshot_date}.`));

  // Similar films
  const sim = h("section", { class: "profile-sec", "aria-labelledby": "sim-h" },
    h("h2", { class: "h3", id: "sim-h" }, C.similarHead));
  if (outside) sim.append(note(C.outsidePoolNote, { strong: `${C.outsidePool}.` }), h("p", { class: "small muted measure" }, C.poolRule));
  else sim.append(h("p", { class: "small muted measure" }, C.similarExplain), howLegend());
  if (outside) { /* no list by design */ } else if (!res.neighbours || !res.neighbours.length) sim.append(note(C.noNeighbours));
  else {
    const list = h("ol", { class: "strips" });
    const add = (from, to) => res.neighbours.slice(from, to).forEach((n) => list.append(neighbourRow(f, n)));
    add(0, FIRST);
    sim.append(list);
    if (res.neighbours.length > FIRST) {
      const more = h("button", { class: "btn btn-ghost", type: "button" }, C.showMore(res.neighbours.length - FIRST));
      // Rows after the first FIRST get their titles now (one label shard per row group; data.js NB_TITLED).
      more.addEventListener("click", () => {
        more.disabled = true;
        titleNeighbours(res.neighbours).then((rows) => { res.neighbours = rows; add(FIRST, rows.length); more.parentNode.remove(); })
          .catch((e) => { more.disabled = false; more.parentNode.after(errorState(e)); });
      });
      sim.append(h("div", { class: "more-row" }, more));
    }
  }

  return h("div", {}, head,
    h("div", { class: "wrap profile-grid" },
      h("div", { class: "profile-main" }, syn, dnaSec, sim),
      comp));
}

const REVIEW_WORD = { S: "supported", P: "partly supported", U: "not supported", R: "rejected", none: "unreviewed" };

function row(k, v) { return h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, v)); }

function neighbourRow(a, n) {
  // labelFailed: the row's label shard did not load. That says nothing about the record, so no "not recorded".
  const f = { id: n.id, t: n.t || (n.labelFailed ? `Film ${n.id}` : n.t), y: n.y, l: n.l };
  const li = h("li", { class: "strip" },
    h("span", { class: "strip-rank num", "aria-label": `Rank ${n.rank}` }, String(n.rank)),
    h("a", { href: `#/film/${n.id}`, tabindex: "-1", "aria-hidden": "true" }, poster(f, "sm")),
    h("div", { class: "strip-body" },
      h("div", {}, h("h3", { class: "strip-title" }, h("a", { href: `#/film/${n.id}` }, n.t || `Film ${n.id}`)),
        n.labelFailed
          ? h("p", { class: "strip-meta" }, h("span", {}, C.detailsFailed, " "), h("button", { class: "btn btn-quiet btn-sm", type: "button", onclick: again }, C.retry))
          : filmMeta(f)),
      h("div", { class: "strip-tags" }, h("span", { class: "chip chip-status", title: C.notAssessedNote }, C.notAssessed), h("span", { class: "field-label" }, "Found by"), howChips(n.how)),
      h("div", { class: "strip-actions" },
        h("a", { class: "btn btn-ghost btn-sm", href: `#/compare/${a.id}/${n.id}` }, icon("compare"), `${C.compare} with ${a.t}`))));
  function again() {
    titleNeighbours([n]).then(([row]) => {
      if (row.labelFailed || !li.isConnected) return;
      const next = neighbourRow(a, row);
      li.replaceWith(next);
      next.querySelector(".strip-title a").focus();
    }).catch(() => {}); // still failing: the row keeps saying so
  }
  return li;
}

export { neighbourRow, skeletonStrips };
