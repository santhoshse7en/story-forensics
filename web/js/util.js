// DOM-free helpers shared by app.js and the Node tests.

import { S } from "./strings.js";

// Drop null, undefined and false from a render list (flattening nested arrays), so a list can be spread into
// replaceChildren()/append(), which would otherwise turn null into the text "null".
export function compact(list) {
  return (Array.isArray(list) ? list : [list]).flat(Infinity).filter((x) => x != null && x !== false);
}

// ---------- posters (owner decision 2026-12-22: hot-linked from TMDB's image CDN, never rehosted) ----------
// Owner decision 2026-12-23: image.tmdb.org stays the primary source; the wsrv.nl image cache is a fallback used only
// after a TMDB load fails (same URL form as the owner's cinematic-universe site, data.js posterProxyURL).
// The films record key `p` is a TMDB file path such as "/abc.jpg". A URL is built only from a path that matches
// POSTER_PATH_RE; anything else (missing, wrong type, "..", "//host", query strings, other extensions) gives null.
export const POSTER_BASE = "https://image.tmdb.org/t/p/";
export const POSTER_PATH_RE = /^\/[A-Za-z0-9_-]+\.(jpg|png)$/;
export const POSTER_SIZES = ["w92", "w185", "w342", "w500"];

export function posterPath(p) {
  return typeof p === "string" && POSTER_PATH_RE.test(p) ? p : null;
}
export function posterUrl(p, size = "w342") {
  const ok = posterPath(p);
  if (!ok || !POSTER_SIZES.includes(size)) return null;
  return POSTER_BASE + size + ok;
}
// Fallback copy through wsrv.nl. The source is given without a scheme and fully encoded, e.g.
// https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw342%2Fabc.jpg. Same validation as posterUrl.
export const POSTER_FALLBACK_BASE = "https://wsrv.nl/?url=";
export function posterFallbackUrl(p, size = "w342") {
  const ok = posterPath(p);
  if (!ok || !POSTER_SIZES.includes(size)) return null;
  return POSTER_FALLBACK_BASE + encodeURIComponent(`image.tmdb.org/t/p/${size}${ok}`);
}

// Session-wide poster source. TMDB first; the first failed TMDB load switches the whole session to wsrv.nl (kept in
// sessionStorage when available), so later posters do not each make a failed request first.
//   src(p, size)          URL to try first (null for an invalid path or size)
//   next(p, size, failed) URL to try after `failed` errored, or null when there is nothing left (remove the img)
const POSTER_FLAG_KEY = "sf-poster-fallback";
export function createPosterSource(storage) {
  let viaFallback = false;
  try { viaFallback = !!storage && storage.getItem(POSTER_FLAG_KEY) === "1"; } catch { /* storage unavailable */ }
  return {
    get viaFallback() { return viaFallback; },
    src(p, size = "w342") { return viaFallback ? posterFallbackUrl(p, size) : posterUrl(p, size); },
    next(p, size, failed) {
      const fb = posterFallbackUrl(p, size);
      if (!fb || failed === fb || failed !== posterUrl(p, size)) return null;
      if (!viaFallback) {
        viaFallback = true;
        try { if (storage) storage.setItem(POSTER_FLAG_KEY, "1"); } catch { /* ignore */ }
      }
      return fb;
    },
  };
}
let sessionPosters = null;
export function posterSource() {
  if (!sessionPosters) {
    let st = null;
    try { st = globalThis.sessionStorage || null; } catch { st = null; }
    sessionPosters = createPosterSource(st);
  }
  return sessionPosters;
}

// srcset for the film page; widths are the TMDB size names.
export function posterSrcset(p) {
  if (!posterPath(p)) return null;
  return ["w185", "w342", "w500"].map((s) => `${posterUrl(p, s)} ${s.slice(1)}w`).join(", ");
}

// ---------- "Found by" labels for a neighbour row ----------
// how = srcFlags(src) from binfmt.js, or null when the build records no src. Returns a list of labels, or null when
// nothing is recorded (the column is then left out). A row with neither the keyword bit nor the meaning bit was put
// in the top 50 by the combined ranking alone (03, P1S-03 section 5): it is labelled so, never "not recorded".
export function foundByLabels(how) {
  if (!how) return null;
  const out = [];
  if (how.lexical) out.push(S.howLexical);
  if (how.dense) out.push(S.howDense);
  if (!how.lexical && !how.dense) out.push(S.howFusedOnly);
  if (how.reverseOnly) out.push(S.howReverse);
  return out;
}
