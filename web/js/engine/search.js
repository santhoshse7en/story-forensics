// Progressive BM25 search (finding F-1, P1S-09). Runs in the worker and in Node tests.
// Stage 1: score, attach card fields (title, year, language) and hand the ranked rows to onTitles at once.
// Stage 2: load the films record of each row (overview snippet `x`, poster path `p`) and hand each one to onFilm as
// its shard arrives. The set of files fetched is the same as before: term shards, docs, cards, films index and the
// films shards of the result rows. Only the order of delivery changed.

import { asciiLetterShare } from "./tokenizer.js";

export async function withCards(store, list) {
  const c = await store.cards();
  return list.map((r) => {
    const i = c.pos.get(r.id);
    return { ...r, t: i == null ? null : c.t[i], y: i == null ? null : c.y[i], l: i == null ? null : c.l[i] };
  });
}

function filmFields(f) {
  return { x: f && f.x ? f.x : null, p: f && typeof f.p === "string" ? f.p : null };
}

// onTitles(head): head = {queryTerms, indexTerms, failed, scored, rows, asciiShare, scoreMs}; rows have no x / p yet.
// onFilm(i, {x, p}): row i's films record arrived (x / p null when the record or the shard is missing).
// Returns {rows: [{id, x, p}]} once every row is filled.
export async function bm25Progressive(store, q, { limit = 20, onTitles = () => {}, onFilm = () => {}, now = () => performance.now() } = {}) {
  const t0 = now();
  const r = await store.bm25Search(q, limit);
  const t1 = now();
  const rows = await withCards(store, r.results);
  onTitles({
    queryTerms: r.queryTerms,
    indexTerms: r.terms.map((t) => t.term),
    failed: r.failed,
    scored: r.scored,
    rows,
    asciiShare: asciiLetterShare(q),
    scoreMs: t1 - t0,
  });
  const filled = await Promise.all(rows.map(async (row, i) => {
    const f = await store.film(row.id).catch(() => null);
    const v = filmFields(f);
    onFilm(i, v);
    return { id: row.id, ...v };
  }));
  return { rows: filled };
}
