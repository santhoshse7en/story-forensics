// Progressive BM25 search (finding F-1, P1S-09). Runs in the worker and in Node tests.
// Schema 1: stage 1 scores, attaches card fields (title, year, language) and hands the ranked rows to onTitles at
// once; stage 2 loads the films record of each row (overview snippet `x`, poster path `p`) and hands each one to
// onFilm as its shard arrives.
// Schema 2 with labels (backend.md 2.9): onTitles gets the ranked ids at once (head.lazy = true, head.labels = true);
// then the labels shards of the rows are read (first those of the top FIRST_WAVE rows, then the rest) and onLabels(items) gets [[i, label], ...] as each shard
// arrives (label = {t, y, l, p, tr, pool}). No films shard is read here: the page reads a row's films record (snippet
// `x`, director `d`) when the row scrolls into view. The final result carries the labels.
// Schema 2 without labels (a P2A 2.8 build): rows go out with id and matched words only and are filled from films
// records by the page (head.lazy = true, head.labels = false).

import { asciiLetterShare } from "./tokenizer.js";
import { labelRow } from "./store.js";

// Rows whose labels shards are read first (a phone screen shows 2-3 result rows; P2A-09 probe).
export const FIRST_WAVE = 4;

function labelRowOf(sh, id, ix) {
  const r = labelRow(sh, sh.pos.get(id), ix);
  if (!r) return null;
  const { id: _id, ...rest } = r;
  return rest;
}

// Title rows from a label kind ("labels" or "poollabels"): {...row, t, y, l, pool[, p, tr]}. Rows missing from the
// kind keep t / y / l null. A row whose shard failed to load has labelFailed: true as well, so a view never reports it
// as a record without year or language; calling this again for the row retries it.
export async function withLabels(store, kind, list) {
  const { rows, failed } = await store.labelsFor(kind, list.map((r) => r.id));
  const bad = new Set(failed);
  return list.map(({ labelFailed: _was, ...r }) => {
    const lb = rows.get(r.id);
    if (!lb) return { ...r, t: null, y: null, l: null, ...(bad.has(r.id) ? { labelFailed: true } : {}) };
    const { id, ...rest } = lb;
    return { ...r, ...rest };
  });
}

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
export async function bm25Progressive(store, q, { limit = 20, onTitles = () => {}, onFilm = () => {}, onLabels = () => {}, now = () => performance.now() } = {}) {
  const t0 = now();
  const r = await store.bm25Search(q, limit);
  const t1 = now();
  const lazy = typeof store.cardsCoverAll === "function" && !store.cardsCoverAll();
  const labels = lazy && typeof store.hasLabels === "function" && !!store.hasLabels();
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
    labels,
  };
  onTitles(head);
  if (labels) {
    const got = new Map(); // row index -> label
    const labelFailed = [];
    // No labels index: no titles, but the ranked list stands. Every row is reported as failed.
    const ix = await store.kindIndex("labels").catch(() => null);
    if (!ix) return { ...head, labelFailed: rows.map((x) => x.id), rows: rows.map((x) => ({ ...x })) };
    // Shards in rank order of their first row, so the top rows are requested first.
    const byShard = new Map();
    rows.forEach((row, i) => {
      const n = row.id % ix.shards;
      if (!byShard.has(n)) byShard.set(n, []);
      byShard.get(n).push(i);
    });
    // Two waves: the shards of the first FIRST_WAVE rows (what a phone screen shows), then the rest, so the top rows
    // do not share the connection with every other row's shard (P2B-08 phone measurements).
    const entries = [...byShard.entries()];
    const firstWave = entries.filter(([, idx]) => idx[0] < FIRST_WAVE);
    const rest = entries.filter(([, idx]) => idx[0] >= FIRST_WAVE);
    const readShard = async ([n, idx]) => {
      let sh = null;
      try { sh = await store.labelShard("labels", n); } catch { labelFailed.push(...idx.map((i) => rows[i].id)); return; }
      const items = [];
      for (const i of idx) {
        const lb = sh ? labelRowOf(sh, rows[i].id, ix) : null;
        if (lb) { got.set(i, lb); items.push([i, lb]); }
      }
      if (items.length) onLabels(items);
    };
    await Promise.all(firstWave.map(readShard));
    await Promise.all(rest.map(readShard));
    return {
      ...head,
      labelFailed,
      rows: rows.map((x, i) => (got.has(i) ? { ...x, ...got.get(i), labelled: true } : { ...x })),
    };
  }
  if (lazy) return { ...head, rows: rows.map((x) => ({ ...x })) };
  const filled = await Promise.all(rows.map(async (row, i) => {
    const f = await store.film(row.id).catch(() => null);
    const v = filmFields(f);
    onFilm(i, v);
    return { ...row, ...v };
  }));
  return { ...head, rows: filled };
}
