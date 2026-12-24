// Page-level reads shared by the worker and the Node tests (so the files a page fetches can be tested).

import { isPoolRecord, searchTitles } from "./store.js";
import { srcFlags } from "./binfmt.js";
import { withCards, withLabels } from "./search.js";

// Film page. Schema 1: every film is a pool film; record and neighbour list load in parallel (unchanged).
// Schema 2: the record decides. A pool film gets its neighbour list, titled from poollabels (backend.md 2.9; else
// labels, else the 2.8 pool cards); a film outside the analysed pool gets its record only. No list for it is
// expected, not an error, and no neighbour or label shard is fetched. The two small kind indexes a pool film needs
// next (neighbours, title kind; ~1 KB each) are requested with the record, so a pool page does not wait for them.
// Whether the film is in the pool is known only from its record (no index lists the pool ids). So the neighbours shard is
// requested when the films shard's answer begins, one round trip early, and stopped if the record says "not in the pool".
// Not earlier: the shard would then share the connection with the record and slow every page outside the pool.
// titleLimit: title only the first n neighbour rows (label kinds; rows after it have no t key until
// titleNeighbourRows fills them). Cards (schema 1, 2.8) are one file, so every row is titled there.
// onRecord({id, film, card: null, genres, pool}): called once the film's record is read, before its neighbour list
// (not called when the film has no record). The page can show the film while the list is still loading.
// Returns {id, film, card, genres, neighbours, pool}; pool is true / false, or null when the film is not published.
export async function filmPage(store, id, { titleLimit = Infinity, onRecord = null } = {}) {
  const all = store.cardsCoverAll();
  const nbEarly = all ? store.neighbours(id) : null;
  const kind = store.neighbourTitleKind();
  if (!all) {
    // Prefetch the indexes; errors surface later, where they are awaited.
    store.kindIndex("neighbours").catch(() => {});
    if (kind !== "cards") store.kindIndex(kind).catch(() => {});
  }
  let cancelEarly = null;
  const filmP = store.film(id, all ? {} : { onHeaders: () => { cancelEarly ||= store.earlyNeighbours(id); } });
  const cancel = () => { if (cancelEarly) cancelEarly(); };
  filmP.then((f) => store.inPool(f)).then((yes) => { if (!yes) cancel(); }).catch(cancel);
  const [film, genres, fix] = await Promise.all([filmP, store.genres(), store.kindIndex("films")]);
  const pool = film ? isPoolRecord(film, fix) : null;
  const g = film && Array.isArray(film.g) ? film.g.map((x) => genres.names[x] || `genre ${x}`) : [];
  if (film && onRecord) onRecord({ id, film, card: null, genres: g, pool });
  let nb = null;
  if (nbEarly) nb = await nbEarly;
  else if (pool) nb = await store.neighbours(id);
  let card = null;
  if (!film && all) card = await store.card(id);
  let neighbours = null;
  if (nb) {
    const n = kind === "cards" ? nb.length : Math.max(0, Math.min(nb.length, titleLimit));
    const head = kind === "cards" ? await withCards(store, nb) : await withLabels(store, kind, nb.slice(0, n));
    neighbours = [...head, ...nb.slice(head.length)].map((r) => ({ ...r, how: srcFlags(r.src) }));
  }
  return { id, film, card, genres: g, neighbours, pool: pool === null && card ? true : pool };
}

// Titles for neighbour rows that have none yet (rows after filmPage's titleLimit) or whose label shard failed to load
// (labelFailed). Returns new row objects in the same order; other rows are returned as they are. Same kind as filmPage.
export async function titleNeighbourRows(store, rows) {
  const need = rows.filter((r) => !("t" in r) || r.labelFailed);
  if (!need.length) return rows.slice();
  const kind = store.neighbourTitleKind();
  const done = kind === "cards" ? await withCards(store, need) : await withLabels(store, kind, need);
  const by = new Map(done.map((r) => [r.id, r]));
  return rows.map((r) => by.get(r.id) || r);
}

// Title search. Schema 2: the title index (title_norm_v1, at most 2 leaves). Schema 1: the cards list, as before.
// Returns {rows: [{id, t, y, l?, ot?}], total, tooShort, minChars, partial, source}.
export async function titleLookup(store, q, limit = 48) {
  if (store.hasTitleIndex()) return { ...(await store.titleSearch(q, { limit })), source: "titles" };
  const c = await store.cards();
  const rows = searchTitles(c, q, limit);
  return { rows, total: rows.length, tooShort: false, minChars: 1, partial: false, source: "cards" };
}
