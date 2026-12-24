// Early data requests for a film page opened by its address (a shared link, a reload).
//
// The page code is some 25 files. Without this, no data is requested until all of them have arrived, and then the
// manifest, the indexes, the film's shard and its neighbours shard follow one another. This file has no imports and is
// the first script of index.html, so that chain runs beside the page code instead of after it.
//
// It only asks for what engine/store.js will ask for, by the same rules (backend.md 2.8, 2.9), and hands the answers
// over through earlyFetcher. Anything unexpected ends the chain quietly: the page then reads the file itself, with its
// own retries and error states. Each answer is handed over once, so "Try again" always goes to the network.

const early = new Map(); // path -> {answer: Promise<{status, bytes}>, began: Promise, ctl}, requested here, not yet used
const asked = new Set(); // paths the page has asked for: no longer requested here

async function read(fetchFn, base, rel, { noCache, onHeaders, signal } = {}) {
  const res = await fetchFn(new URL(rel, base), { cache: noCache ? "no-cache" : "default", credentials: "same-origin", signal });
  if (res.ok && onHeaders) onHeaders();
  return { status: res.status, bytes: res.ok ? new Uint8Array(await res.arrayBuffer()) : null };
}

// fetchBytes for the page's Store: an early answer when there is one, else the network.
export function earlyFetcher(base, fetchFn = (...a) => fetch(...a)) {
  return (rel, opts = {}) => {
    asked.add(rel);
    const e = early.get(rel);
    if (e) {
      early.delete(rel);
      if (opts.onHeaders) e.began.then(opts.onHeaders);
      if (opts.signal) opts.signal.addEventListener("abort", () => e.ctl.abort(), { once: true });
      return e.answer; // a failure is retried by the Store like any other (engine/net.js), then from the network
    }
    return read(fetchFn, base, rel, opts);
  };
}

const STOP = new Error("early loading stopped");

export function startEarly(hash, base, fetchFn = (...a) => fetch(...a)) {
  early.clear();
  asked.clear();
  const m = /^#\/film\/(\d+)$/.exec(hash);
  if (!m) return;
  const id = Number(m[1]);

  const get = (rel, noCache) => {
    if (!rel || asked.has(rel)) throw STOP; // the page has caught up
    let onHeaders;
    const ctl = new AbortController();
    const began = new Promise((r) => { onHeaders = r; });
    const e = { ctl, began, answer: read(fetchFn, base, rel, { noCache, onHeaders, signal: ctl.signal }) };
    e.answer.catch(() => { if (early.get(rel) === e) early.delete(rel); });
    early.set(rel, e);
    return e;
  };
  const json = async (e) => {
    const { bytes } = await e.answer;
    const gz = bytes[0] === 0x1f && bytes[1] === 0x8b;
    return gz ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json()
      : JSON.parse(new TextDecoder().decode(bytes));
  };
  const shard = (index, ix, ext) => {
    const n = id % ix.shards;
    return ix.hashes[n] && `${index.slice(0, index.lastIndexOf("/") + 1)}${String(n).padStart(String(ix.shards - 1).length, "0")}.${ix.hashes[n]}${ext}`;
  };

  (async () => {
    const { schema_version: schema, kinds } = await json(get("manifest.json", true));
    if (schema !== 2) return;
    const index = (kind) => json(get(kinds[kind].index));
    const filmsP = index("films");
    const nbP = index("neighbours");
    for (const p of [filmsP, nbP]) p.catch(() => {});
    for (const rel of [kinds.poollabels && kinds.poollabels.index, kinds.lookup && kinds.lookup.genres]) {
      try { get(rel); } catch { /* not in this build, or already asked for */ }
    }
    const films = await filmsP;
    const rec = get(shard(kinds.films.index, films, ".json.gz"));
    // As in engine/pages.js: the neighbours shard when the film's answer begins, stopped if it is not a pool film.
    const nb = rec.began.then(() => nbP).then((ix) => get(shard(kinds.neighbours.index, ix, ".bin.gz")));
    nb.catch(() => {});
    const film = (await json(rec)).find((f) => f.id === id);
    if (!film || !films.pool_tiers.includes(film.tr)) (await nb).ctl.abort();
  })().catch(() => {});
}

// The film view's own code: index.html preloads the landing view only, so app.js would ask for these two files last.
export const FILM_VIEW = ["ui/views/film.js", "ui/dna.js"];
export function preloadFilmView(hash, doc) {
  if (!/^#\/film\/\d+$/.test(hash)) return;
  for (const href of FILM_VIEW) {
    const link = doc.createElement("link");
    link.setAttribute("rel", "modulepreload");
    link.setAttribute("href", href);
    doc.head.append(link);
  }
}

if (typeof document !== "undefined" && typeof location !== "undefined" && document.head) {
  preloadFilmView(location.hash, document);
  startEarly(location.hash, new URL("data/", document.baseURI).href);
}
