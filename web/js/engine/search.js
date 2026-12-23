// Progressive BM25 search (finding F-1, P1S-09). Runs in the worker and in Node tests.
// Stage 1: score, attach card fields (title, year, language) and hand the ranked rows to onTitles at once.
// Stage 2: load the films record of each row (overview snippet `x`, poster path `p`) and hand each one to onFilm as
// its shard arrives. The set of files fetched is the same as before: term shards, docs, cards, films index and the
// films shards of the result rows. Only the order of delivery changed.
// Schema 2 (cards hold pool films only, most result rows are not in them): no cards and no films shards are fetched
// here. Rows go out with id and matched words only (head.lazy = true); the page loads the films record of each row
// when it scrolls into view (interim answer to P2A-07 open decision B; no extra data family).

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
// Returns the complete result once every row is filled: the head fields again plus rows with card fields and x / p,
// i.e. {queryTerms, indexTerms, failed, scored, asciiShare, scoreMs, rows: [{...head row, x, p}]}. A caller can ignore
// the progress messages and read only this.
export async function bm25Progressive(store, q, { limit = 20, onTitles = () => {}, onFilm = () => {}, now = () => performance.now() } = {}) {
  const t0 = now();
  const r = await store.bm25Search(q, limit);
  const t1 = now();
  const lazy = typeof store.cardsCoverAll === "function" && !store.cardsCoverAll();
  const rows = lazy ? r.results.map((x) => ({ ...x })) : await withCards(store, r.results);
  const head = {
    queryTerms: r.queryTerms,
    indexTerms: r.terms.map((t) => t.term),
    failed: r.failed,
    scored: r.scored,
    rows,
    asciiShare: asciiLetterShare(q),
    scoreMs: t1 - t0,
    lazy,
  };
  onTitles(head);
  if (lazy) return { ...head, rows: rows.map((x) => ({ ...x })) };
  const filled = await Promise.all(rows.map(async (row, i) => {
    const f = await store.film(row.id).catch(() => null);
    const v = filmFields(f);
    onFilm(i, v);
    return { ...row, ...v };
  }));
  return { ...head, rows: filled };
}
