// BM25 as specified by 03 (golden/bm25_proof_s5000.json, p1s_lib.BM25.scores):
//   score(q,d) = sum over DISTINCT query terms w present in the index of
//                idf(w) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
//   idf(w) = ln(1 + (N - df + 0.5) / (df + 0.5))
// Terms are summed in sorted order (same as the Python reference). Order: score desc, tmdb_id asc; score > 0 only.

import { tokenize } from "./tokenizer.js";

export function queryTerms(query) {
  return [...new Set(tokenize(query))].sort();
}

export function idf(N, df) {
  return Math.log(1 + (N - df + 0.5) / (df + 0.5));
}

// params: {N, avgdl, k1, b}; docs: {ids: Uint32Array, dl: Uint16Array};
// postings: Map term -> {df, docs, tfs} (only the terms looked up need to be present).
// Returns {terms: [{term, df}], scored, results: [{id, score, matched: [term]}]} with results cut at limit.
export function scoreBm25(terms, postings, docs, params, limit = 20) {
  const { N, avgdl, k1, b } = params;
  const sc = new Float64Array(docs.ids.length);
  const hit = new Map(); // doc -> matched terms
  const used = [];
  for (const w of terms) {
    const p = postings.get(w);
    if (!p) continue;
    used.push({ term: w, df: p.df });
    const i = idf(N, p.df);
    for (let j = 0; j < p.docs.length; j++) {
      const d = p.docs[j], tf = p.tfs[j];
      sc[d] += i * tf * (k1 + 1) / (tf + k1 * (1 - b + b * docs.dl[d] / avgdl));
      let m = hit.get(d);
      if (!m) hit.set(d, (m = []));
      m.push(w);
    }
  }
  const cand = [];
  for (const d of hit.keys()) if (sc[d] > 0) cand.push(d);
  cand.sort((x, y) => (sc[y] - sc[x]) || (docs.ids[x] - docs.ids[y]));
  return {
    terms: used,
    scored: cand.length,
    results: cand.slice(0, limit).map((d) => ({ id: docs.ids[d], score: sc[d], matched: hit.get(d) })),
  };
}

// bm25 format 2 (backend.md 2.9): postings carry the tmdb_id and the document length, so no docs table is needed.
// postings: Map term -> {df, ids, tfs, dls}. Same formula, same term order (sorted), same output and tie rule
// (score desc, tmdb_id asc) as scoreBm25.
export function scoreBm25Ids(terms, postings, params, limit = 20) {
  const { N, avgdl, k1, b } = params;
  const sc = new Map(); // tmdb_id -> score
  const hit = new Map(); // tmdb_id -> matched terms
  const used = [];
  for (const w of terms) {
    const p = postings.get(w);
    if (!p) continue;
    used.push({ term: w, df: p.df });
    const i = idf(N, p.df);
    for (let j = 0; j < p.ids.length; j++) {
      const id = p.ids[j], tf = p.tfs[j];
      sc.set(id, (sc.get(id) || 0) + i * tf * (k1 + 1) / (tf + k1 * (1 - b + b * p.dls[j] / avgdl)));
      let m = hit.get(id);
      if (!m) hit.set(id, (m = []));
      m.push(w);
    }
  }
  const cand = [];
  for (const [id, s] of sc) if (s > 0) cand.push(id);
  cand.sort((x, y) => (sc.get(y) - sc.get(x)) || (x - y));
  return {
    terms: used,
    scored: cand.length,
    results: cand.slice(0, limit).map((id) => ({ id, score: sc.get(id), matched: hit.get(id) })),
  };
}
