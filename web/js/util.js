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

// Session-wide poster source. TMDB first; wsrv.nl after evidence that TMDB is failing on this network.
// Owner decision 2026-12-23 (timer): a TMDB request that has neither loaded nor errored POSTER_TIMEOUT_MS after it
// started is switched to wsrv.nl for that image. The whole session switches to wsrv.nl (flag kept in sessionStorage
// when available) only after a real TMDB load error, or after POSTER_TIMEOUTS_TO_SWITCH consecutive TMDB timeouts;
// a TMDB load that succeeds resets the count. One slow load alone does not switch the session.
//   src(p, size)          URL to try first (null for an invalid path or size)
//   next(p, size, failed) URL to try after `failed` errored, or null when there is nothing left (remove the img)
//   load(p, size, sink)   per-image state machine (below); null for an invalid path or size
// The clock is injectable (opts.setTimer / opts.clearTimer / opts.timeoutMs) so Node tests need no DOM or real time.
export const POSTER_TIMEOUT_MS = 4000;
export const POSTER_TIMEOUTS_TO_SWITCH = 2;
const POSTER_FLAG_KEY = "sf-poster-fallback";
export function createPosterSource(storage, opts = {}) {
  const timeoutMs = opts.timeoutMs ?? POSTER_TIMEOUT_MS;
  const setTimer = opts.setTimer || ((fn, ms) => setTimeout(fn, ms));
  const clearTimer = opts.clearTimer || ((t) => clearTimeout(t));
  let viaFallback = false;
  let timeouts = 0; // consecutive TMDB timeouts in this session
  try { viaFallback = !!storage && storage.getItem(POSTER_FLAG_KEY) === "1"; } catch { /* storage unavailable */ }
  const switchSession = () => {
    if (viaFallback) return;
    viaFallback = true;
    try { if (storage) storage.setItem(POSTER_FLAG_KEY, "1"); } catch { /* ignore */ }
  };
  const self = {
    get viaFallback() { return viaFallback; },
    get consecutiveTimeouts() { return timeouts; },
    src(p, size = "w342") { return viaFallback ? posterFallbackUrl(p, size) : posterUrl(p, size); },
    next(p, size, failed) {
      const fb = posterFallbackUrl(p, size);
      if (!fb || failed === fb || failed !== posterUrl(p, size)) return null;
      switchSession(); // a real TMDB load error is evidence: switch the session
      return fb;
    },
    // One <img>. sink = { set(url) change the img src, remove() drop the img (title card stays), alive?() still in
    // the document }. Returns { url, state, start(), loaded(url), failed(url), dispose() }:
    //   url      the first src to set; state "tmdb" | "fallback" (loading via wsrv.nl) | "done" | "gone"
    //   start()  call when the request actually starts (lazy img near the viewport); starts the timer (TMDB only)
    //   loaded / failed(url)  the img's load / error events; an event for a URL that is no longer current is ignored
    //   dispose()  the img left the page: clear the timer, nothing else happens
    load(p, size = "w342", sink) {
      const first = self.src(p, size);
      if (!first) return null;
      let url = first, timer = null, state = url === posterUrl(p, size) ? "tmdb" : "fallback";
      const stop = () => { if (timer !== null) { clearTimer(timer); timer = null; } };
      const toFallback = () => {
        const fb = posterFallbackUrl(p, size);
        if (!fb) { state = "gone"; sink.remove(); return; }
        state = "fallback"; url = fb; sink.set(fb);
      };
      const ctl = {
        get url() { return url; },
        get state() { return state; },
        get timing() { return timer !== null; },
        start() {
          if (state !== "tmdb" || timer !== null) return;
          timer = setTimer(() => {
            timer = null;
            if (state !== "tmdb") return;
            if (sink.alive && !sink.alive()) { state = "gone"; return; }
            timeouts += 1;
            if (timeouts >= POSTER_TIMEOUTS_TO_SWITCH) switchSession();
            toFallback();
          }, timeoutMs);
        },
        loaded(u) {
          if (u !== url || (state !== "tmdb" && state !== "fallback")) return; // late TMDB answer after the switch
          stop();
          if (state === "tmdb") timeouts = 0;
          state = "done";
        },
        failed(u) {
          if (u !== url || (state !== "tmdb" && state !== "fallback")) return;
          stop();
          if (state === "tmdb") {
            const fb = self.next(p, size, u);
            if (fb) { state = "fallback"; url = fb; sink.set(fb); return; }
          }
          state = "gone"; sink.remove();
        },
        dispose() { stop(); if (state === "tmdb" || state === "fallback") state = "gone"; },
      };
      return ctl;
    },
  };
  return self;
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
