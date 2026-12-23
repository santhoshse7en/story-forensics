// Title index reader (schema 2, kind "titles" format 1; backend.md 2.8). Runs in the worker and in Node tests.
// title_norm_v1 must give the same strings as 07's Python (src/storyforensics/export/titles.py); the golden cases are
// tests/unit/export/golden/title_norm_v1.json (checked by web/test/run.mjs).

export const TITLE_NORM = "title_norm_v1";

// lowercase -> final sigma to sigma -> NFKD -> drop M* -> every non L*/N* code point to a space -> collapse, trim.
export function titleNorm(s) {
  if (!s) return "";
  return String(s).toLowerCase().replace(/ς/g, "σ").normalize("NFKD")
    .replace(/\p{M}/gu, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

// Keys of a film: norm(t), norm(ot), and each form left after removing one leading article at a time, while the
// article is followed by a space and a non-empty rest ("the a team" -> "the a team", "a team", "team").
export function titleKeys(t, ot, articles) {
  const arts = articles instanceof Set ? articles : new Set(articles || []);
  const out = new Set();
  for (let k of [titleNorm(t), titleNorm(ot)]) {
    while (k) {
      out.add(k);
      const sp = k.indexOf(" ");
      k = sp > 0 && arts.has(k.slice(0, sp)) && sp + 1 < k.length ? k.slice(sp + 1) : "";
    }
  }
  return [...out].sort(cmpCodePoints);
}

// String order by Unicode code points (Python's str order), not UTF-16 code units: an astral character (surrogate
// pair) sorts after U+E000-U+FFFF here, but before them in a plain JS comparison.
export function cmpCodePoints(a, b) {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    const x = a.charCodeAt(i), y = b.charCodeAt(i);
    if (x !== y) return a.codePointAt(i) < b.codePointAt(i) ? -1 : 1;
  }
  return a.length - b.length;
}

// Leaves whose key range can hold a key starting with q: k0 = last leaf with lo <= q, then every next leaf whose lo
// starts with q. los must be sorted in code-point order with los[0] === "".
export function findLeaves(q, los) {
  if (!q || !los || !los.length) return [];
  let lo = 0, hi = los.length - 1, k0 = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    if (cmpCodePoints(los[mid], q) <= 0) { k0 = mid; lo = mid + 1; } else hi = mid - 1;
  }
  const out = [k0];
  for (let k = k0 + 1; k < los.length && los[k].startsWith(q); k++) out.push(k);
  return out;
}

const CJK = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u;
// Shortest normalised query that is looked up: 3 code points, 2 when it holds Chinese, Japanese or Korean script.
export function minTitleChars(q) { return CJK.test(q) ? 2 : 3; }

// Decoded leaf {id, t, ot, y} -> the same columns plus the recomputed keys and norm(t) / norm(ot) per film.
export function prepareLeaf(obj, articles) {
  const arts = new Set(articles || []);
  const n = obj.id.length;
  const keys = new Array(n), full = new Array(n);
  for (let i = 0; i < n; i++) {
    keys[i] = titleKeys(obj.t[i], obj.ot[i], arts);
    full[i] = [titleNorm(obj.t[i]), titleNorm(obj.ot[i])].filter(Boolean);
  }
  return { id: obj.id, t: obj.t, ot: obj.ot, y: obj.y, keys, full, n };
}

// Matches in prepared leaves. Order: a key equals q; the title or original title starts with q; a key without its
// leading article starts with q. Then newest year first (unknown last), then id. Each film once.
export function matchLeaves(leaves, q, limit = 48) {
  const best = new Map(); // id -> row
  for (const L of leaves) {
    for (let i = 0; i < L.n; i++) {
      let b = -1;
      for (const k of L.keys[i]) {
        if (k === q) { b = 0; break; }
        if (k.startsWith(q)) b = L.full[i].includes(k) ? (b < 0 || b > 1 ? 1 : b) : (b < 0 ? 2 : b);
      }
      if (b < 0) continue;
      const id = L.id[i];
      const prev = best.get(id);
      if (!prev || b < prev.match) best.set(id, { id, t: L.t[i], ot: L.ot[i], y: L.y[i], match: b });
    }
  }
  const rows = [...best.values()].sort((a, b) => a.match - b.match || (b.y || 0) - (a.y || 0) || a.id - b.id);
  return { total: rows.length, rows: rows.slice(0, limit) };
}
