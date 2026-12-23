// Page-level reads shared by the worker and the Node tests (so the files a page fetches can be tested).

import { isPoolRecord, searchTitles } from "./store.js";
import { srcFlags } from "./binfmt.js";
import { withCards } from "./search.js";

// Film page. Schema 1: every film is a pool film; record and neighbour list load in parallel (unchanged).
// Schema 2: the record decides. A pool film gets its neighbour list (and the cards for its titles); a film outside
// the analysed pool gets its record only. No list for it is expected, not an error, and nothing more is fetched.
// Returns {id, film, card, genres, neighbours, pool}; pool is true / false, or null when the film is not published.
export async function filmPage(store, id) {
  const all = store.cardsCoverAll();
  const nbEarly = all ? store.neighbours(id) : null;
  const [film, genres, fix] = await Promise.all([store.film(id), store.genres(), store.kindIndex("films")]);
  const pool = film ? isPoolRecord(film, fix) : null;
  let nb = null;
  if (nbEarly) nb = await nbEarly;
  else if (pool) nb = await store.neighbours(id);
  let card = null;
  if (!film && all) card = await store.card(id);
  const g = film && Array.isArray(film.g) ? film.g.map((x) => genres.names[x] || `genre ${x}`) : [];
  const neighbours = nb ? (await withCards(store, nb)).map((r) => ({ ...r, how: srcFlags(r.src) })) : null;
  return { id, film, card, genres: g, neighbours, pool: pool === null && card ? true : pool };
}

// Title search. Schema 2: the title index (title_norm_v1, at most 2 leaves). Schema 1: the cards list, as before.
// Returns {rows: [{id, t, y, l?, ot?}], total, tooShort, minChars, partial, source}.
export async function titleLookup(store, q, limit = 48) {
  if (store.hasTitleIndex()) return { ...(await store.titleSearch(q, { limit })), source: "titles" };
  const c = await store.cards();
  const rows = searchTitles(c, q, limit);
  return { rows, total: rows.length, tooShort: false, minChars: 1, partial: false, source: "cards" };
}
