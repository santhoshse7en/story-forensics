"""Remake links between Indian films from English Wikipedia, for sfb-v1 (Wikidata under-covers them). Owner: 09.

  python3 benchmarks/sfb_v1/fetch_wikipedia.py <new out dir>      e.g. data/benchmarks/sfb-v1/wikipedia-2026-12-24

1. Articles in every "<language> remakes of <language> films" category, both languages Indian.
2. Each article's lead: a sentence with "remake of" (or "remade from"), and the films linked after those words.
3. Both articles' Wikidata item and its TMDB id (P4947), from the Wikidata query service.
Wikimedia allows 10 requests a minute without contact details in the User-Agent (Rate_limits page, 2026-12-24). None are
sent, so requests are 6.5 s apart and answers are kept in <out dir>.cache: a stopped run goes on where it was.
Writes links.jsonl (with the sentence and revision id; CC BY-SA text, stays out of git), unmatched.jsonl, fetch.json.
A row is a candidate, not a validated remake. Read-only; refuses to overwrite.
"""
import csv, hashlib, io, json, pathlib, re, subprocess, sys, time
from collections import Counter
from datetime import datetime, timezone

GAP = 6.5  # seconds between Wikipedia requests
API = "https://en.wikipedia.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
LANG = {"Hindi": "hi", "Tamil": "ta", "Telugu": "te", "Malayalam": "ml", "Kannada": "kn", "Bengali": "bn", "Marathi": "mr",
        "Gujarati": "gu", "Punjabi": "pa", "Odia": "or", "Assamese": "as"}
CAT = re.compile(r"^(\w+)(?:-language)? remakes of (\w+)(?:-language)? films$")
CUE = re.compile(r"\bremake\s+(?:of|to)\b|\bremade\s+from\b", re.I)
LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")


def curl(url, *args):
    # Retries are made here: curl's own --retry writes the refused answer in front of the good one.
    for wait in (30, 60, None):
        r = subprocess.run(["curl", "-sS", "--fail-with-body", "--max-time", "45", "-A", "film-benchmark-script/1.0", *args, url],
                           capture_output=True)
        if r.returncode == 0:
            return r.stdout
        if wait is None:
            raise SystemExit(f"curl {r.returncode} {r.stderr.decode()[:200]} {r.stdout.decode()[:200]}")
        time.sleep(wait)


def api(cache, **params):
    """All pages of a MediaWiki query, cached per request."""
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5", **params}
    out, cont = [], {}
    while True:
        p = {**params, **cont}
        f = cache / (hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:24] + ".json")
        if not f.exists():
            time.sleep(GAP)
            data = curl(API, *(x for k, v in p.items() for x in ("--data-urlencode", f"{k}={v}")))
            if "error" in json.loads(data):
                raise SystemExit(f"API: {json.loads(data)['error']}")
            f.write_bytes(data)
        d = json.loads(f.read_bytes())
        out.append(d.get("query", {}))
        cont = d.get("continue")
        if not cont:
            return out


def chunks(x, n):
    x = sorted(x)
    return [x[i:i + n] for i in range(0, len(x), n)]


def lookup(titles):
    """title -> (Wikidata item, TMDB ids). Titles that are redirects are missing."""
    res = {}
    for ts in chunks(titles, 200):
        names = " ".join(json.dumps(t, ensure_ascii=False) + "@en" for t in ts)
        q = ("SELECT ?n ?f ?t WHERE { VALUES ?n { %s } ?a schema:name ?n ; schema:isPartOf <https://en.wikipedia.org/> ; "
             "schema:about ?f . OPTIONAL { ?f wdt:P4947 ?t } }" % names)
        data = curl(SPARQL, "-H", "Accept: text/csv", "--data-urlencode", "query=" + q)
        for r in csv.DictReader(io.StringIO(data.decode())):
            e = res.setdefault(r["n"], (r["f"].rsplit("/", 1)[1], set()))
            if r["t"].isdigit():
                e[1].add(int(r["t"]))
    return res


def clean(w):
    """Lead wikitext without comments, references, templates and tables."""
    w = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref.*?</ref>", "", w, flags=re.S | re.I)
    while True:
        n = re.sub(r"\{\{[^{}]*\}\}|\{\|[^{}]*\|\}", "", w, flags=re.S)
        if n == w:
            return re.sub(r"'{2,}", "", re.sub(r"\s+", " ", w)).strip()
        w = n


def sentences(text):
    # Links hold full stops ("[[Mr. India]]"), so they are masked while splitting.
    held = []
    masked = LINK.sub(lambda m: held.append(m.group(0)) or f"\x00{len(held) - 1}\x00", text)
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"\x00])", masked):
        yield re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], s)


def remake_links(text):
    """[(order, linked title, sentence)] after each sentence's first "remake of" that speaks of this film. "A, itself a
    remake of B" speaks of A, so that part is not read. main() keeps the first link that is a film."""
    out = []
    for s in sentences(text):
        nested = [m.start() for m in re.finditer(r"\b(?:itself|which|that)\b[^.]{0,30}?\b(?:remake\s+(?:of|to)|remade\s+from|based|inspired)\b", s, re.I)]
        end = nested[0] if nested else len(s)
        m = CUE.search(s, 0, end)
        if m:
            out += [(x.group(1).strip().replace("_", " "), s) for x in LINK.finditer(s, m.end(), end)]
    return [(i, a[:1].upper() + a[1:], s) for i, (a, s) in enumerate(out)]


def main():
    out = pathlib.Path(sys.argv[1])
    if out.exists():
        raise SystemExit(f"{out} exists")
    cache = out.with_name(out.name + ".cache")
    cache.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    names = [x["title"].split(":", 1)[1] for q in api(cache, list="search", srsearch='intitle:"remakes of" intitle:films', srnamespace="14",
                                                      srlimit="500", srprop="") for x in q.get("search", [])]
    cats = sorted(c for c in names if (m := CAT.match(c)) and m[1] in LANG and m[2] in LANG and m[1] != m[2])
    groups, cur = [], []
    for c in cats:  # a search may have 300 characters
        if cur and len("|".join([*cur, c])) > 270:
            groups.append(cur)
            cur = []
        cur.append(c)
    groups.append(cur)
    print(len(cats), "categories in", len(groups), "searches", flush=True)
    lead = {}
    for g in groups:
        for q in api(cache, generator="search", gsrsearch='incategory:"%s"' % "|".join(g), gsrnamespace="0", gsrlimit="50",
                     prop="revisions", rvprop="ids|content", rvslots="main", rvsection="0"):
            for p in q.get("pages", []):
                if p.get("revisions"):
                    v = p["revisions"][0]
                    lead[p["title"]] = (v["revid"], clean(v["slots"]["main"]["content"]))
        print(len(lead), "articles", flush=True)
    found, miss = [], []
    for t, (rev, text) in sorted(lead.items()):
        hits = remake_links(text)
        if hits:
            found += [{"derivative": t, "revid": rev, "linked": a, "sentence": LINK.sub(lambda m: m[2] or m[1], s)} for _, a, s in hits]
        else:
            miss.append({"derivative": t, "revid": rev, "reason": "no remake sentence with a link in the lead"})
    it = lookup({r["derivative"] for r in found} | {r["linked"] for r in found})
    # Only an article none of whose links is a film needs its links' redirects followed.
    film = lambda t: bool(it.get(t, (None, ()))[1])
    ok = {r["derivative"] for r in found if film(r["linked"])}
    to = {}
    for ts in chunks({r["linked"] for r in found if r["derivative"] not in ok and r["linked"] not in it}, 50):
        for q in api(cache, redirects="1", titles="|".join(ts)):
            to.update({m["from"]: m["to"] for m in q.get("redirects", [])})
    it.update({k: v for k, v in lookup(set(to.values())).items() if k not in it})
    rows, got = [], set()
    for r in found:  # in reading order; only the first film linked counts
        if r["derivative"] in got:
            continue
        src = to.get(r["linked"], r["linked"])
        (dq, dt), (sq, st) = it.get(r["derivative"], (None, ())), it.get(src, (None, ()))
        # The words after "remake of" also link actors and languages: only films (items with a TMDB id) count.
        for d in sorted(dt):
            for s in sorted(st):
                if s != d:
                    got.add(r["derivative"])
                    rows.append({"derivative_id": d, "source_id": s, "derivative_qid": dq, "source_qid": sq, "derivative_article": r["derivative"],
                                 "source_article": src, "revid": r["revid"], "sentence": r["sentence"]})
    miss += [{"derivative": t, "reason": "linked film or article has no TMDB id on Wikidata"} for t in sorted({r["derivative"] for r in found} - got)]
    rows = sorted({(r["derivative_id"], r["source_id"]): r for r in rows}.values(), key=lambda r: (r["derivative_id"], r["source_id"]))
    out.mkdir(parents=True)
    meta = {"api": API, "fetched_utc": started, "categories": len(cats), "articles": len(lead), "articles_matched": len(got),
            "links": len(rows), "unmatched": dict(Counter(m["reason"] for m in miss)), "files": {}}
    for name, x in (("links", rows), ("unmatched", miss)):
        data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in x).encode()
        (out / f"{name}.jsonl").write_bytes(data)
        meta["files"][f"{name}.jsonl"] = {"rows": len(x), "sha256": hashlib.sha256(data).hexdigest()}
    (out / "fetch.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps({k: v for k, v in meta.items() if k != "files"}, indent=1))


if __name__ == "__main__":
    main()
