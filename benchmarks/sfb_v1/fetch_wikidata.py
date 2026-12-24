"""Fetch the Wikidata film links sfb-v1 starts from (docs/qa/P1_ACCEPTANCE_CRITERIA.md 1.2). Owner: 09.

  python3 benchmarks/sfb_v1/fetch_wikidata.py <new out dir>       e.g. data/benchmarks/sfb-v1/wikidata-2026-12-24

Writes one CSV per query and fetch.json (queries, UTC time, rows, SHA-256). Read-only public endpoint; only the queries
below are sent. curl, because Python's TLS store fails behind the proxy. Refuses to overwrite.
"""
import csv, hashlib, io, json, pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

URL = "https://query.wikidata.org/sparql"
FILM = "?a wdt:P4947 ?ta . ?b wdt:P4947 ?tb ."  # P4947 = TMDB movie id. a = derivative, b = source.
WP = ("SELECT ?f ?article WHERE {{ VALUES ?f {{ {} }} "
      "?article schema:about ?f ; schema:isPartOf <https://en.wikipedia.org/> . }}")
BATCH = 300  # one query for all linked films times out on the server
QUERIES = {
    "p144": f"SELECT DISTINCT ?a ?ta ?b ?tb WHERE {{ ?a wdt:P144 ?b . {FILM} }}",       # based on
    "p4969": f"SELECT DISTINCT ?a ?ta ?b ?tb WHERE {{ ?b wdt:P4969 ?a . {FILM} }}",     # derivative work
    "p941": f"SELECT DISTINCT ?a ?ta ?b ?tb WHERE {{ ?a wdt:P941 ?b . {FILM} }}",       # inspired by
    "source": "SELECT DISTINCT ?a ?ta ?s WHERE { ?a wdt:P4947 ?ta . ?a wdt:P144 ?s . "
              "FILTER NOT EXISTS { ?s wdt:P4947 ?x } }",                                 # shared non-film source
}


def ask(name, q):
    r = subprocess.run(["curl", "-sS", "--fail-with-body", "--max-time", "45", "-A",
                        "film-benchmark-script/1.0", "-H", "Accept: text/csv", "--data-urlencode", "query=" + q, URL],
                       capture_output=True)
    if r.returncode or b"TimeoutException" in r.stdout:
        raise SystemExit(f"{name}: curl {r.returncode} {r.stderr.decode()[:200]} {r.stdout.decode()[:200]}")
    rows = list(csv.reader(io.StringIO(r.stdout.decode("utf-8"))))
    if len(rows) < 2 or any(len(x) != len(rows[0]) for x in rows):
        raise SystemExit(f"{name}: empty or cut-off answer")
    return rows


def main():
    out = pathlib.Path(sys.argv[1])
    if out.exists():
        raise SystemExit(f"{out} exists")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ThreadPoolExecutor(3) as ex:  # the endpoint allows 5 at a time per client
        got = dict(zip(QUERIES, ex.map(lambda i: ask(*i), QUERIES.items())))
        films = sorted({r[c].rsplit("/", 1)[1] for k in ("p144", "p4969", "p941") for r in got[k][1:] for c in (0, 2)})
        parts = [films[i:i + BATCH] for i in range(0, len(films), BATCH)]
        wp = list(ex.map(lambda p: ask("enwiki", WP.format(" ".join("wd:" + q for q in p))), parts))
    got["enwiki"] = [wp[0][0], *(r for w in wp for r in w[1:])]
    meta = {"endpoint": URL, "fetched_utc": started, "linked_films": len(films), "files": {}}
    out.mkdir(parents=True)
    for name, rows in got.items():
        # Sorted, so the same facts give the same hash.
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows([rows[0], *sorted(rows[1:])])
        data = buf.getvalue().encode()
        (out / f"{name}.csv").write_bytes(data)
        meta["files"][f"{name}.csv"] = {"rows": len(rows) - 1, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                                        "query": QUERIES.get(name, WP.format("<batches of linked films>"))}
        print(name, len(rows) - 1)
    (out / "fetch.json").write_text(json.dumps(meta, indent=1) + "\n")


if __name__ == "__main__":
    main()
