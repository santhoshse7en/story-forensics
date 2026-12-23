// Network resilience for the data fetcher (bug B1, P1S-09): retry transient network errors and share in-flight
// requests. Wraps fetchBytes(relPath, {noCache}) -> Promise<{status, bytes}> and keeps the same signature.
//
// - Retry only when the fetcher THROWS (fetch() rejects with TypeError on a connection reset, refused connection or
//   a body that breaks off mid-stream). An HTTP status, including 404, is returned as before and never retried here:
//   the caller's 404 path (refetch the manifest once) stays in charge. Decode/format errors happen after the fetch,
//   so they are never retried either.
// - AbortError is not retried.
// - Two calls for the same path while the first is in flight share one request. The first call's opts are the ones used.
// - opts.signal (AbortSignal): on abort the path is free again at once, so a later call starts a new request.

export const RETRY_DELAYS_MS = [100, 300];

const realSleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function isRetryableFetchError(e) {
  if (!e || e.name === "AbortError") return false;
  if (e.status != null || e.code === "format" || e.code === "unsupported_format") return false;
  return true; // TypeError ("Failed to fetch", "network error") and other thrown transport errors
}

export function resilientFetcher(fetchBytes, { delays = RETRY_DELAYS_MS, sleep = realSleep, onRetry = null } = {}) {
  const inflight = new Map();
  return (rel, opts = {}) => {
    const key = `${opts.noCache ? "nc" : "c"}:${rel}`;
    const have = inflight.get(key);
    if (have) return have;
    const p = (async () => {
      for (let attempt = 0; ; attempt++) {
        try {
          return await fetchBytes(rel, opts);
        } catch (e) {
          if (attempt >= delays.length || !isRetryableFetchError(e)) throw e;
          if (onRetry) onRetry(rel, attempt + 1, e);
          await sleep(delays[attempt]);
        }
      }
    })();
    inflight.set(key, p);
    const clear = () => { if (inflight.get(key) === p) inflight.delete(key); };
    p.then(clear, clear);
    if (opts.signal) opts.signal.addEventListener("abort", clear, { once: true });
    return p;
  };
}
