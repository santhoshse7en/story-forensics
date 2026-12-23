// DOM-free helpers shared by app.js and the Node tests.

import { S } from "./strings.js";
import { POSTER_PROXY_ENABLED, proxyPosterUrl } from "./poster-proxy.js";

// Drop null, undefined and false from a render list (flattening nested arrays), so a list can be spread into
// replaceChildren()/append(), which would otherwise turn null into the text "null".
export function compact(list) {
  return (Array.isArray(list) ? list : [list]).flat(Infinity).filter((x) => x != null && x !== false);
}

// ---------- posters (owner decision 2026-12-22: hot-linked from TMDB's image CDN, never rehosted) ----------
// The films record key `p` is a TMDB file path such as "/abc.jpg". A URL is built only from a path that matches
// POSTER_PATH_RE; anything else (missing, wrong type, "..", "//host", query strings, other extensions) gives null.
// Owner decision 2026-12-23 (P2B): image.tmdb.org is the only poster source. The poster proxy fallback is isolated in
// poster-proxy.js behind POSTER_PROXY_ENABLED (false); with it off no proxy URL is built or requested.
export const POSTER_BASE = "https://image.tmdb.org/t/p/";
export const POSTER_PATH_RE = /^\/[A-Za-z0-9_-]+\.(jpg|png)$/;
export const POSTER_SIZES = ["w92", "w185", "w342", "w500"];
export { POSTER_PROXY_ENABLED };

export function posterPath(p) {
  return typeof p === "string" && POSTER_PATH_RE.test(p) ? p : null;
}
export function posterUrl(p, size = "w342") {
  const ok = posterPath(p);
  if (!ok || !POSTER_SIZES.includes(size)) return null;
  return POSTER_BASE + size + ok;
}
// Proxy copy of a TMDB poster (flag-guarded; see poster-proxy.js). Same validation as posterUrl. Only
// createPosterSource calls it, and only when the source was created with the proxy on.
export function posterFallbackUrl(p, size = "w342") {
  const ok = posterPath(p);
  if (!ok || !POSTER_SIZES.includes(size)) return null;
  return proxyPosterUrl(ok, size);
}

// Session-wide poster source with a per-image load timer (owner decisions 2026-12-23).
// Timer: a TMDB request that has neither loaded nor errored POSTER_TIMEOUT_MS after it started has timed out.
//   Proxy off (default, every environment): the image is left alone. State becomes "slow", sink.timeout() is called
//     (components.js records data-poster-state="slow" and a performance mark "sf:poster-timeout"); the title card
//     stays visible until TMDB loads (state "done", the img fades in) or errors (state "gone", img removed, card
//     stays). Nothing switches, nothing is counted, sessionStorage is never touched.
//   Proxy on (opts.proxy, or POSTER_PROXY_ENABLED): that image switches to the proxy copy. The whole session
//     switches (flag in sessionStorage when available) only after a real TMDB load error, or after
//     POSTER_TIMEOUTS_TO_SWITCH consecutive TMDB timeouts; a TMDB load that succeeds resets the count.
//   src(p, size)          URL to try first (null for an invalid path or size)
//   next(p, size, failed) URL to try after `failed` errored, or null when there is nothing left (remove the img)
//   load(p, size, sink)   per-image state machine (below); null for an invalid path or size
// The clock is injectable (opts.setTimer / opts.clearTimer / opts.timeoutMs) so Node tests need no DOM or real time.
// opts.proxy exists for the tests only; shipped code never passes it (a web/test/run.mjs source scan checks this).
export const POSTER_TIMEOUT_MS = 4000;
export const POSTER_TIMEOUTS_TO_SWITCH = 2;
const POSTER_FLAG_KEY = "sf-poster-fallback";
export function createPosterSource(storage, opts = {}) {
  const proxy = (opts.proxy ?? POSTER_PROXY_ENABLED) === true;
  const timeoutMs = opts.timeoutMs ?? POSTER_TIMEOUT_MS;
  const setTimer = opts.setTimer || ((fn, ms) => setTimeout(fn, ms));
  const clearTimer = opts.clearTimer || ((t) => clearTimeout(t));
  let viaFallback = false;
  let timeouts = 0; // consecutive TMDB timeouts in this session (proxy on only)
  if (proxy) { try { viaFallback = !!storage && storage.getItem(POSTER_FLAG_KEY) === "1"; } catch { /* storage unavailable */ } }
  const switchSession = () => {
    if (!proxy || viaFallback) return;
    viaFallback = true;
    try { if (storage) storage.setItem(POSTER_FLAG_KEY, "1"); } catch { /* ignore */ }
  };
  const self = {
    get proxy() { return proxy; },
    get viaFallback() { return viaFallback; },
    get consecutiveTimeouts() { return timeouts; },
    src(p, size = "w342") { return proxy && viaFallback ? posterFallbackUrl(p, size) : posterUrl(p, size); },
    next(p, size, failed) {
      if (!proxy) return null; // TMDB failed: nothing else to try, the title card stays
      const fb = posterFallbackUrl(p, size);
      if (!fb || failed === fb || failed !== posterUrl(p, size)) return null;
      switchSession(); // a real TMDB load error is evidence: switch the session
      return fb;
    },
    // One <img>. sink = { set(url) change the img src, remove() drop the img (title card stays), alive?() still in
    // the document, timeout?() the TMDB timer fired for a live img, state?(s) every state change }.
    // Returns { url, state, timing, start(), loaded(url), failed(url), dispose() }:
    //   url      the first src to set; state "tmdb" | "slow" (TMDB timed out, still waiting; proxy off)
    //            | "fallback" (loading the proxy copy; proxy on) | "done" | "gone"
    //   start()  call when the request actually starts (lazy img near the viewport); starts the timer (TMDB only)
    //   loaded / failed(url)  the img's load / error events; an event for a URL that is no longer current is ignored
    //   dispose()  the img left the page: clear the timer, nothing else happens
    load(p, size = "w342", sink) {
      const first = self.src(p, size);
      if (!first) return null;
      let url = first, timer = null, state = url === posterUrl(p, size) ? "tmdb" : "fallback";
      const setState = (s) => { state = s; if (sink.state) sink.state(s); };
      const stop = () => { if (timer !== null) { clearTimer(timer); timer = null; } };
      const live = () => state === "tmdb" || state === "slow" || state === "fallback";
      const toFallback = () => {
        const fb = posterFallbackUrl(p, size);
        if (!fb) { setState("gone"); sink.remove(); return; }
        url = fb; setState("fallback"); sink.set(fb);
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
            if (sink.alive && !sink.alive()) { setState("gone"); return; }
            if (sink.timeout) sink.timeout();
            if (!proxy) { setState("slow"); return; } // keep waiting for TMDB; do not cut a slow load off
            timeouts += 1;
            if (timeouts >= POSTER_TIMEOUTS_TO_SWITCH) switchSession();
            toFallback();
          }, timeoutMs);
        },
        loaded(u) {
          if (u !== url || !live()) return; // e.g. a late TMDB answer after a proxy switch
          stop();
          if (state === "tmdb" || state === "slow") timeouts = 0;
          setState("done");
        },
        failed(u) {
          if (u !== url || !live()) return;
          stop();
          if (state === "tmdb" || state === "slow") {
            const fb = self.next(p, size, u);
            if (fb) { url = fb; setState("fallback"); sink.set(fb); return; }
          }
          setState("gone"); sink.remove();
        },
        dispose() { stop(); if (live()) setState("gone"); },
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
    if (POSTER_PROXY_ENABLED) { try { st = globalThis.sessionStorage || null; } catch { st = null; } }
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
