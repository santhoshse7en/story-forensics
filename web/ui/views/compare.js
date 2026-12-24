// Comparison workspace: two films (or your text and a film) on facing sheets, lined with numbered evidence.

import { h, icon, clear } from "../dom.js";
import { C } from "../copy.js";
import { film, filmHead, storyDna, manifest, titleSearch, titleNeighbours, warmWorker, langName, yearText, runtimeText, tmdbUrl } from "../data.js";
import { poster, howChips, note, stateBlock, errorState, sheet, evKeys, disclose, filmMeta } from "../components.js";
import { sharedTerms, linedText, linkEvidence, drawMarginRules, drawGutterLinks } from "../lining.js";
import { flattenDna, SLOTS, verdictChip } from "../dna.js";
import { relationFor, wikidataUrl } from "../casebook.js";

export default function compare({ match, path, params }) {
  const el = h("div", { class: "compare" }, h("div", { class: "wrap" }, h("div", { class: "skeleton", style: { height: "18rem", marginTop: "var(--s-6)" } })));
  const view = { el, title: "Comparison" };
  const fail = (err, again) => el.replaceChildren(h("div", { class: "wrap" }, errorState(err, again)));

  if (path.startsWith("/compare/text/")) {
    const id = Number(match[1]);
    const q = params.get("q") || "";
    const load = () => Promise.all([filmHead(id), manifest()]).then(([r, m]) => el.replaceChildren(textVsFilm(q, r, m, params.get("mode") || "synopsis"))).catch((e) => fail(e, load));
    view.ready = load();
    view.title = "Your text, lined";
    return view;
  }
  const a = Number(match[1]);
  const b = match[2] ? Number(match[2]) : null;
  if (!b) {
    warmWorker(); // the title box searches through the worker
    // The pick list shows up to 24 neighbours; film() titles the first 10, so title the rest of those 24 first.
    const load = () => film(a).then(async (r) => {
      const nb = r.neighbours ? await titleNeighbours(r.neighbours.slice(0, 24)) : r.neighbours;
      el.replaceChildren(pickSecond({ ...r, neighbours: nb }));
    }).catch((e) => fail(e, load));
    view.ready = load();
    view.title = C.pickSecond;
    return view;
  }
  if (a === b) { el.replaceChildren(h("div", { class: "wrap" }, stateBlock({ title: C.sameFilm, action: h("a", { class: "btn btn-ghost", href: `#/compare/${a}` }, C.pickSecond) }))); return view; }
  const load = () => Promise.all([film(a), film(b), manifest(), storyDna(a), storyDna(b)])
    .then(([A, B, m, dA, dB]) => {
      if (!(A.film || A.card) || !(B.film || B.card)) {
        el.replaceChildren(h("div", { class: "wrap" }, stateBlock({ title: C.notFound(!(A.film || A.card) ? a : b) })));
        return;
      }
      const fa = A.film || A.card, fb = B.film || B.card;
      if (el.isConnected) document.title = `${fa.t} and ${fb.t} · ${C.brand}`; // not if another page is open by now
      el.replaceChildren(twoFilms(A, B, fa, fb, m, dA, dB));
    }).catch((e) => fail(e, load));
  view.ready = load();
  return view;
}

function facing(fa, fb, labelA = "A", labelB = "B") {
  const side = (f, lab) => h("div", { class: `face face-${lab.toLowerCase()}` },
    f.id ? h("a", { href: `#/film/${f.id}`, tabindex: "-1", "aria-hidden": "true" }, poster(f, "md")) : h("div", { class: "poster poster-md you-card" },
      h("div", { class: "title-card" }, h("span", { class: "title-card-t" }, C.yourText), h("span", { class: "title-card-y" }, "THIS BROWSER"))),
    h("div", { class: "face-id" },
      h("h2", { class: "face-title" }, f.id ? h("a", { href: `#/film/${f.id}` }, f.t) : f.t),
      f.id ? filmMeta(f) : null));
  return h("div", { class: "facing" }, side(fa, labelA), h("div", { class: "facing-gutter", "aria-hidden": "true" }, h("span", {}, "×")), side(fb, labelB));
}

function linedPages(fa, fb, xa, xb, headA, headB) {
  const terms = sharedTerms(xa, xb, 30);
  const page = (f, x, head) => {
    const s = sheet({ head, body: h("p", { class: "sheet-text lined" }, terms.size ? linedText(x, terms, { firstOnly: false }) : x), cls: "draw-in" });
    requestAnimationFrame(() => drawMarginRules(s.querySelector(".sheet-body")));
    return s;
  };
  const sec = h("section", { class: "cmp-sec", "aria-labelledby": "lined-h" },
    h("div", { class: "sec-row" }, h("h2", { class: "h3", id: "lined-h" }, C.linedHead), h("span", { class: "small faint num" }, C.sharedCount(terms.size, terms.size >= 30))),
    h("p", { class: "small muted measure" }, C.linedExplain),
    terms.size ? h("div", { class: "cmp-keys" }, evKeys(terms)) : note(C.noShared),
    h("div", { class: "pages" }, page(fa, xa, headA), page(fb, xb, headB)));
  if (terms.size) drawGutterLinks(sec.querySelector(".pages"));
  linkEvidence(sec);
  return sec;
}

// The same directors listed in another order are the same directors.
const sameNames = (a, b) => [...(a || [])].sort().join("\n") === [...(b || [])].sort().join("\n");

const ty = (f) => `${f.t} (${f.y || "n.d."})`;

function twoFilms(A, B, fa, fb, m, dA, dB) {
  const rel = relationFor(fa.id, fb.id);
  const inA = (A.neighbours || []).find((n) => n.id === fb.id);
  const inB = (B.neighbours || []).find((n) => n.id === fa.id);
  const xa = fa.x || "", xb = fb.x || "";

  const label = h("div", { class: "verdict-card" },
    h("p", { class: "field-label" }, C.labelHead),
    h("p", { class: "verdict-label" }, C.labelNotAssessed),
    h("p", { class: "small muted" }, C.labelWhy),
    h("a", { class: "small", href: "#/methodology#labels" }, "What the labels mean"));
  const relation = h("div", { class: "verdict-card" },
    h("p", { class: "field-label" }, C.relationHead),
    rel ? [h("p", { class: "verdict-label" }, rel.kind), h("p", { class: "small muted" }, C.relationNote), h("p", { class: "small muted" }, rel.fact),
      h("p", { class: "tiny faint" }, "Sources: Wikidata ", rel.refs.map((q, i) => [i ? ", " : "", h("a", { href: wikidataUrl(q), rel: "noopener noreferrer", target: "_blank" }, q)]), ". Listed in the project's set of documented remakes.")]
      : [h("p", { class: "verdict-label" }, C.relationNone), h("p", { class: "small muted" }, C.relationNoneBody)]);
  const data = h("div", { class: "verdict-card" },
    h("p", { class: "field-label" }, C.inData),
    h("p", { class: "small" }, inA ? C.rankIn(ty(fa), inA.rank, ty(fb)) : A.pool === false ? C.noListFor(ty(fa)) : C.notInList(ty(fa), ty(fb))),
    inA ? h("div", { class: "chips" }, howChips(inA.how)) : null,
    h("p", { class: "small" }, inB ? C.rankIn(ty(fb), inB.rank, ty(fa)) : B.pool === false ? C.noListFor(ty(fb)) : C.notInList(ty(fb), ty(fa))),
    inB ? h("div", { class: "chips" }, howChips(inB.how)) : null);

  const head = (f, lab) => h("span", {}, h("strong", {}, `${lab} · ${f.t.toUpperCase()}`), ` · ${f.y || "N.D."}`);

  // Story elements side by side (only where both films have Story DNA)
  let dnaSec;
  if (dA && dB) {
    const FA = flattenDna(dA, xa), FB = flattenDna(dB, xb);
    const rows = SLOTS.map(([key, labelText]) => {
      const sa = FA.slots.find((s) => s.key === key), sb = FB.slots.find((s) => s.key === key);
      const both = sa.status === "stated" && sb.status === "stated";
      const cell = (s) => s.status === "stated"
        ? h("ul", { class: "cmp-els" }, s.items.map((e) => h("li", {}, h("p", {}, e.text), e.quote ? h("p", { class: "dna-quote" }, `“${e.quote}”`) : null, verdictChip(e.verdict))))
        : h("p", { class: "none" }, C.notInSource);
      return h("tr", { class: both ? "both" : "" },
        h("th", { scope: "row" }, labelText, h("span", { class: `chip ${both ? "chip-pilot" : ""}` }, both ? C.comparable : C.notComparable)),
        h("td", { "data-side": `A · ${fa.t}` }, cell(sa)), h("td", { "data-side": `B · ${fb.t}` }, cell(sb)));
    });
    const nBoth = rows.filter((r) => r.classList.contains("both")).length;
    dnaSec = h("section", { class: "cmp-sec", "aria-labelledby": "dna-h" },
      h("div", { class: "sec-row" }, h("h2", { class: "h3", id: "dna-h" }, C.dnaSideHead), h("span", { class: "chip chip-pilot" }, C.dnaPilot)),
      h("p", { class: "small muted measure" }, C.dnaSideExplain, ` ${nBoth} of 11 elements are stated in both. Matching inside a row is for you to judge; automatic alignment is not built yet.`),
      h("div", { class: "table-scroll" }, h("table", { class: "ledger dna-side" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Element"), h("th", { scope: "col" }, `A · ${fa.t}`), h("th", { scope: "col" }, `B · ${fb.t}`))),
        h("tbody", {}, rows))),
      h("p", { class: "tiny faint" }, C.dnaPilotNote(dA.extractor.model, dA.extractor.prompt_version), " ", C.readingNote, "."));
  } else {
    dnaSec = h("section", { class: "cmp-sec" }, h("h2", { class: "h3" }, C.dnaSideHead), note(C.dnaNone));
  }

  // Documented facts
  // A value missing on either side cannot be compared: pass null for it, never a "not recorded" text.
  const fact = (k, va, vb, same = va === vb) => {
    return h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, va || "Not recorded"), h("td", {}, vb || "Not recorded"),
      h("td", { class: "fact-diff" }, va && vb ? (same ? "Same" : "Differs") : "Cannot be compared"));
  };
  const facts = h("section", { class: "cmp-sec", "aria-labelledby": "facts-h" },
    h("h2", { class: "h3", id: "facts-h" }, C.factsHead),
    h("p", { class: "small muted" }, C.factsNote),
    h("div", { class: "table-scroll" }, h("table", { class: "ledger facts-table" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, ""), h("th", { scope: "col" }, `A · ${fa.t}`), h("th", { scope: "col" }, `B · ${fb.t}`), h("th", { scope: "col" }, ""))),
      h("tbody", {},
        fact("Year", fa.y ? String(fa.y) : null, fb.y ? String(fb.y) : null),
        fact("Original language", fa.l ? langName(fa.l) : null, fb.l ? langName(fb.l) : null),
        fact("Directed by", fa.d && fa.d.join(", "), fb.d && fb.d.join(", "), sameNames(fa.d, fb.d)),
        fact("Runtime", runtimeText(fa.rt), runtimeText(fb.rt))))));

  const cannot = h("section", { class: "cmp-sec", "aria-labelledby": "cannot-h" },
    h("h2", { class: "h3", id: "cannot-h" }, C.differHead),
    h("p", { class: "small muted measure" }, C.differBody),
    h("h3", { class: "panel-h" }, "What cannot be compared"),
    h("ul", { class: "cannot-list small muted" },
      h("li", {}, C.sceneRow),
      dA && dB && (flattenDna(dA, xa).slots.at(-1).status !== "stated" || flattenDna(dB, xb).slots.at(-1).status !== "stated")
        ? h("li", {}, "At least one synopsis does not describe the ending, so endings cannot be compared.") : null,
      h("li", {}, "Anything not described in either synopsis.")));

  const prov = h("section", { class: "cmp-sec" }, disclose(C.provenance,
    h("table", { class: "ledger compact" }, h("tbody", {}, [
      ["Synopses", `TMDB overviews, snapshot ${m.snapshot_date}, published excerpts (≤ 600 characters)`],
      ["Build", m.build_id],
      ["Similar-films lists", `k = 50, fusion ${m.fusion || "n/a"}`],
      ["Shared words", "Tokenizer v1: ASCII words of 3+ letters, stopwords removed, no stemming"],
      ["Story DNA", dA || dB ? `${(dA || dB).extractor.model}, prompt ${(dA || dB).extractor.prompt_version}, pilot` : "None"],
      ["Classification", "Not issued in this build"],
    ].map(([k, v]) => h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, v)))))));

  return h("div", { class: "wrap cmp" },
    h("header", { class: "cmp-head" },
      h("h1", { class: "visually-hidden" }, `${fa.t} and ${fb.t}`),
      facing(fa, fb),
      h("p", { class: "tiny faint cmp-scope" }, C.compareScope(m.snapshot_date))),
    h("div", { class: "verdicts" }, label, relation, data),
    xa && xb ? linedPages(fa, fb, xa, xb, head(fa, "A"), head(fb, "B")) : note(C.noSynopsis),
    dnaSec, facts, cannot, prov);
}

function textVsFilm(q, r, m, mode) {
  const f = r.film || r.card;
  if (!f) return h("div", { class: "wrap" }, stateBlock({ title: C.notFound("?") }));
  const you = { t: C.yourText };
  const back = h("a", { class: "btn btn-quiet", href: `#/investigate?${new URLSearchParams({ q, mode })}` }, icon("back"), "Back to results");
  return h("div", { class: "wrap cmp" },
    h("header", { class: "cmp-head" },
      back,
      h("h1", { class: "visually-hidden" }, `Your text and ${f.t}`),
      facing(you, f, "A", "B"),
      h("p", { class: "tiny faint cmp-scope" }, C.compareScope(m.snapshot_date))),
    note(C.dnaNotInBrowser, { strong: "Shared words only." }),
    q && f.x ? linedPages(you, f, q, f.x, h("span", {}, h("strong", {}, "A · YOUR TEXT"), " · THIS BROWSER ONLY"), h("span", {}, h("strong", {}, `B · ${f.t.toUpperCase()}`), ` · ${f.y || "N.D."}`)) : note(C.noSynopsis),
    h("section", { class: "cmp-sec" }, h("h2", { class: "h3" }, C.labelHead), h("p", { class: "small muted measure" }, "No label is given for your own text. Labels need Story DNA, which cannot be extracted in the browser.")));
}

function pickSecond(r) {
  const fa = r.film || r.card;
  if (!fa) return h("div", { class: "wrap" }, stateBlock({ title: C.notFound("?") }));
  const out = h("ul", { class: "pick-list" });
  const input = h("input", { class: "input", type: "search", id: "pick-q", placeholder: C.titlePlaceholder, autocomplete: "off", spellcheck: "false" });
  let t = 0;
  input.addEventListener("input", () => {
    const my = ++t;
    const q = input.value.trim();
    if (q.length < 2) { renderList(r.neighbours || [], true); return; }
    titleSearch(q).then((res) => {
      if (my !== t) return;
      if (res.tooShort) { clear(out).append(h("li", { class: "small muted" }, C.titleTooShort(res.minChars))); return; }
      renderList(res.rows.filter((x) => x.id !== fa.id), false, res.partial);
    }).catch((e) => { if (my === t) clear(out).append(h("li", {}, errorState(e))); });
  });
  function renderList(rows, isNeighbours, partial = false) {
    clear(out);
    if (!rows.length && isNeighbours && r.pool === false) return; // the lede above already says why there is no list
    if (!rows.length) { out.append(h("li", { class: "small muted" }, partial ? C.titlePartial : C.titleNoMatch)); return; }
    if (partial) out.append(h("li", { class: "small muted" }, C.titlePartial));
    for (const n of rows.slice(0, 24)) {
      out.append(h("li", {}, h("a", { class: "pick", href: `#/compare/${fa.id}/${n.id}` },
        poster(n.labelFailed ? { ...n, t: `Film ${n.id}` } : n, "xs"),
        h("span", { class: "pick-id" }, h("span", { class: "pick-t" }, n.t || `Film ${n.id}`), h("span", { class: "small faint num" }, n.labelFailed ? C.detailsFailed : n.l === undefined ? yearText(n.y) : `${yearText(n.y)} · ${langName(n.l)}`)),
        isNeighbours ? h("span", { class: "small faint num" }, `#${n.rank}`) : null)));
    }
  }
  renderList(r.neighbours || [], true);
  return h("div", { class: "wrap cmp" },
    h("header", { class: "ws-head" },
      h("p", { class: "slug" }, `Film A · ${fa.t} · ${yearText(fa.y)}`),
      h("h1", { class: "h2" }, C.pickSecond)),
    h("div", { class: "pick-grid" },
      h("label", { class: "field" }, h("span", { class: "field-label" }, C.titleSearch), h("span", { class: "search-box" }, icon("search"), input)),
      r.pool === false ? h("p", { class: "small muted" }, `${fa.t} is outside the analysed pool, so no films are listed as similar to it.`)
        : h("p", { class: "small muted" }, `Or choose from the films listed as similar to ${fa.t}:`),
      out),
    h("p", {}, h("a", { href: tmdbUrl(fa.id), rel: "noopener noreferrer", target: "_blank", class: "small" }, C.viewTmdb)));
}
