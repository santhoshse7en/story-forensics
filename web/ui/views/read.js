// Methodology and About: long-form reading pages.

import { h } from "../dom.js";
import { C, LABELS } from "../copy.js";
import { manifest } from "../data.js";

function article(title, lede, sections) {
  const toc = h("nav", { class: "toc", "aria-label": "On this page" },
    h("p", { class: "field-label" }, "On this page"),
    h("ol", {}, sections.map(([id, t]) => h("li", {}, h("a", { href: `#${location.hash.split("#")[1].split("?")[0]}#${id}` }, t)))));
  return h("div", { class: "wrap reading" },
    h("header", { class: "reading-head" }, h("h1", { class: "h1" }, title), h("p", { class: "lede" }, lede)),
    h("div", { class: "reading-grid" }, toc,
      h("div", { class: "prose" }, sections.map(([id, t, ...body]) => h("section", { id, "aria-labelledby": `${id}-h` },
        h("h2", { class: "h3", id: `${id}-h` }, t), ...body)))));
}

const p = (...k) => h("p", {}, ...k);

export default function read({ path }) {
  const count = h("span", { class: "num" }, "a sample");
  // Schema 2: lists cover the analysed pool only (counts.pool_films), not every published film (06 P2B S4).
  const listScope = h("span", {}, "; lists are computed among them only.");
  manifest().then((m) => {
    count.textContent = `a sample of ${(m.counts.published_films || 0).toLocaleString("en")} films`;
    if (m.schema_version >= 2 && m.counts.pool_films) listScope.textContent = `. Similar-films lists cover the ${m.counts.pool_films.toLocaleString("en")} films of the analysed pool and are computed among them only.`;
  }).catch(() => {});
  if (path === "/about") {
    const snap = h("span", {}, "…");
    manifest().then((m) => { snap.textContent = `${m.snapshot_date}, build ${String(m.build_id).replace(/-dirty$/, "")}`; }).catch(() => {});
    return { title: C.nav.about, el: article("About Story Forensics", C.tagline, [
      ["what", "What it is",
        p("Story Forensics investigates narrative similarity across film. It finds films whose synopses share words or describe similar things, and shows the evidence: the shared words, quoted from both synopses, the documented facts, and what the data cannot show."),
        p("It is a research instrument, not a judge. It never claims that one film took its story from another.")],
      ["data", "Data",
        p("Film records and synopses come from The Movie Database (TMDB). ", C.footAttribution),
        p("Snapshot: ", snap, ". Synopses are published as excerpts of up to 600 characters, each with a link to its TMDB page."),
        p(C.footPosters)],
      ["models", "Models",
        p("Similar-films lists were computed offline with BM25 keyword search and the Qwen3-Embedding-0.6B model (Apache-2.0). Pilot Story DNA was extracted offline with qwen2.5:7b (Apache-2.0). No model runs on a server, and the text you type is not sent anywhere.")],
      ["type", "Type",
        p(C.footFonts, " The fonts are served from this site; no font service is contacted.")],
      ["privacy", "Privacy",
        p("There are no accounts, cookies, analytics or trackers. Your text is kept in the page address after the # sign, which browsers do not send to servers. Saved investigations are stored in your browser only, and you can clear them at any time. The text stays in your browser history, and a link you copy contains it. Searching downloads index files whose names depend on your words, so the host's logs could show roughly which words or title letters were searched, never the text itself."),
        p("This site is hosted on GitHub Pages. GitHub receives your IP address and the files your browser requests, as for any website. Posters load directly from TMDB's image servers, which receive your IP address, your browser type and the poster addresses, so they can tell which films you looked at. No referrer is sent. If a poster does not load, a title card is shown instead.")],
    ]) };
  }
  return { title: C.nav.method, el: article("Methodology", "How Story Forensics finds similar stories, what counts as evidence, and where the data stops.", [
    ["find", "1. Finding candidates",
      p("Films in the analysed pool were indexed two ways. Keyword search (BM25) rewards rare words that two synopses share. Search by meaning (a local embedding model) finds synopses that say similar things in different words. The two rankings are merged into each pool film's similar-films list, and each film in it is marked with how it was found. Films outside the pool have no such list."),
      p("When you investigate your own text, keyword search runs in your browser. All three modes run the same search; the mode changes the guidance, not the method.")],
    ["dna", "2. Story DNA",
      p("A local language model reads a synopsis and records its story elements: premise, characters and their roles, relationships, motivations, central conflict, inciting incident, key events, turning points, setting, distinctive devices and resolution."),
      p("Each element must quote the synopsis. A quote that cannot be found in the text will be rejected by code. An element the synopsis does not state is recorded as not in the source, never guessed."),
      p("Story DNA is not published yet. A first pilot on 10 films did not pass its quality check: it missed the premise in every film and made unsupported claims. A revised prompt is being tested; elements will appear only after they pass an independent review.")],
    ["lining", "3. Lining the evidence",
      p("Evidence is drawn like a lined script. A numbered rule sits beside the exact words both texts use; the same number marks them in both. Hover or focus a number to light it on both sides."),
      p("Shared words are the weakest kind of evidence. They explain why a film appeared in a list, nothing more.")],
    ["labels", "4. Classification labels",
      p("A comparison may end in one of seven labels. A label needs a reviewed Story DNA comparison; this build does not issue labels yet."),
      h("dl", { class: "label-defs" }, LABELS.map(([l, d]) => [h("dt", {}, h("span", { class: "chip chip-label" }, l)), h("dd", {}, d)])),
      p("Labels never come with percentages. Possible creative influence additionally needs a documented external link; text similarity alone never earns it.")],
    ["facts", "5. Facts and readings",
      p("Documented facts (year, language, director, and remake links recorded in Wikidata as P144 \u201cbased on\u201d or P4969 \u201cderivative work\u201d) are shown as facts with their source. Anything a model wrote is marked as the model's reading, not a quote.")],
    ["limits", "6. Limits of the data",
      h("ul", { class: "limits-list" },
        h("li", {}, "Synopses describe the premise. Endings and turning points are rarely stated, so they often cannot be compared."),
        h("li", {}, "A detail missing from a synopsis is not a difference between films."),
        h("li", {}, "There is no scene text in the catalogue. Scene-level verification cannot be performed."),
        h("li", {}, "Keyword search reads English only. Titles in other scripts can be found, but their synopses in other languages are not keyword-searchable."),
        h("li", {}, "This build is ", count, listScope))],
  ]) };
}
