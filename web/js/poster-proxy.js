// ISOLATED POSTER PROXY (wsrv.nl). DISABLED in every environment (owner decision 2026-12-23).
//
// This module is the only shipped file that names the proxy host. It is kept for possible future use only.
// While POSTER_PROXY_ENABLED is false, util.js createPosterSource never calls proxyPosterUrl, so no proxy URL is
// ever generated or requested, and nothing is read from or written to sessionStorage for it.
//
// Enabling it on purpose needs ALL of these (frontend.md §4.5):
//   1. a source edit of the line below to `= true` (the only switch; there is no runtime, URL or storage switch),
//   2. a CSP edit adding https://wsrv.nl to img-src in web/index.html,
//   3. an owner-approved config change for 10's check_site (config/site.toml), which otherwise fails any site whose
//      shipped JS sets this constant to true or whose CSP names wsrv.nl,
//   4. privacy notice updates (footer, strings.js posterNotice, "How it works") reviewed by 06.
// Keep the line below exactly in this form: 10's checker matches it.
export const POSTER_PROXY_ENABLED = false;

// Same URL form as the owner's cinematic-universe site (data.js posterProxyURL): the TMDB source without a scheme,
// fully encoded, e.g. https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw342%2Fabc.jpg.
// The caller (util.js posterFallbackUrl) validates path and size first; this only builds the string.
export const POSTER_PROXY_BASE = "https://wsrv.nl/?url=";
export function proxyPosterUrl(validPath, size) {
  return POSTER_PROXY_BASE + encodeURIComponent(`image.tmdb.org/t/p/${size}${validPath}`);
}
