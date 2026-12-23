// Every UI string in one place, so 06 can review wording (frontend.md 4.2). Banned words are checked by test/run.mjs.

export const S = {
  appName: "Story Forensics",
  tagline: "Find films whose TMDB overviews describe similar stories. Test build.",
  tabFilm: "Films like this film",
  tabSearch: "Synopsis keyword search",
  searchHeading: "Synopsis keyword search",
  resultsHeading: "Results",

  loadingManifest: "Loading the data index…",
  loadingTitles: "Loading the title list (once per visit)…",
  loadingFilm: "Loading film…",
  searching: "Searching…",
  loadingSnippets: "Loading overview excerpts…",

  sample: (n, buildId) =>
    `Test sample: this build holds ${n.toLocaleString("en")} films, a small sample of the catalogue (build ${buildId}). ` +
    "Lists are computed among these films only. They are not representative of the full catalogue.",
  unsupportedSchema: "The site is updating. This page and its data do not match yet. Please reload in a few minutes.",
  fetchError: (detail) => `Data could not be loaded (${detail}). Check your connection and reload the page.`,
  dataChanged: "The site's data changed while this page was open. Reload the page to continue.",
  formatError: (detail) => `The data file could not be read (${detail}). This is a fault in the build, not in your query.`,
  noWorker: "This browser cannot run the search engine (module workers are not supported).",

  titleLabel: "Film title",
  titlePlaceholder: "Type a film title, e.g. Jaws",
  titleNoMatch: "No film in this build has a title that matches. The test build holds only a sample of films.",
  titleHint: "Pick a film to see the films whose overviews are closest to it.",

  filmNotFound: (id) => `Film ${id} is not in the published set of this build.`,
  overviewHeading: "Overview (excerpt)",
  overviewSource: (date) => `Source: TMDB overview, snapshot ${date}. Up to 600 characters are shown.`,
  noOverview: "No overview is published for this film.",
  tmdbLink: "View on TMDB",
  neighboursHeading: "Films with similar overview text",
  neighboursExplain:
    "Ranked by a mix of shared keywords and semantic closeness of the two overviews. The rank orders the list; " +
    "it is not a similarity percentage. Similar overview text does not show that one film influenced another.",
  noNeighbours: "No neighbour list is published for this film.",
  howLexical: "shared keywords",
  howDense: "similar meaning",
  howReverse: "via the other film's list",
  howFusedOnly: "combined ranking only",
  howHeading: "Found by",
  // Legend under the neighbour table. Meanings of the src bits per 03 (P1S-03 section 5).
  howLegendHeading: "What \"Found by\" means",
  howLegend: [
    ["shared keywords", "the keyword ranking (BM25) alone puts the pair in its top 50, in either direction."],
    ["similar meaning", "the semantic (embedding) ranking alone puts the pair in its top 50, in either direction."],
    ["combined ranking only",
      "neither ranking alone puts the pair in its top 50; the film is here because the combined ranking does."],
    ["via the other film's list",
      "the film comes in through the other direction: this film is close to it in that film's own ranking."],
  ],
  noReports: "Comparison reports are not part of this test build.",
  unknownTitle: (id) => `Film ${id} (no title in this build)`,

  searchLabel: "Describe a story in English",
  searchPlaceholder: "e.g. a great white shark terrorises a small beach town",
  searchButton: "Search",
  searchExplain:
    "Keyword search (BM25) over English TMDB overviews. It finds overviews that share your words. " +
    "Shared words are not evidence of similarity.",
  matchedWords: "Matched words",
  searchEmptyQuery: "Your text has no searchable words (words of three or more letters, excluding very common ones).",
  searchNoResults:
    "No synopsis in the catalogue shares these words. That does not mean no similar film exists: keyword search only finds shared words.",
  nonEnglish:
    "Keyword search covers English synopses only. Your text is mostly in another script, so it matched nothing. " +
    "Describe the story in English. (Semantic search for other languages is not part of this test build.)",
  failedTerms: (n, total) => `${n} of ${total} words could not be searched (network).`,
  resultCount: (shown, total) => `Showing ${shown} of ${total} films that share at least one word.`,
  rank: "Rank",

  footerAttribution: "This product uses the TMDB API but is not endorsed or certified by TMDB.",
  posterNotice: "Posters load directly from TMDB's image server, which receives your IP address and the addresses of the posters shown.",
  posterAlt: (title, year) => `Poster for ${title} (${year})`,
  posterNone: "No poster",
  posterNoneLabel: (title, year) => `No poster available for ${title} (${year})`,
  footerSnapshot: (date, build) => `Data: TMDB snapshot ${date}, build ${build}.`,
  footerPrinciple:
    "Story Forensics reports text evidence only. Similar overviews do not show that one film influenced another.",
};

// Words the UI must never show (EF section 4, frontend.md 4.2).
export const BANNED = [/plagiar/i, /\bcopied\b/i, /\bstolen\b/i, /ripped off/i, /lifted from/i, /knock-?off/i,
  /\btheft\b/i, /infring/i, /proven inspiration/i, /confirmed inspiration/i, /inspired by/i];
