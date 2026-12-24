"""sfb-v1 candidates: apply docs/qa/P1_ACCEPTANCE_CRITERIA.md 1.2 and count the supply per stratum (1.3). Owner: 09.

  ../cinematic-universe/.venv-embed/bin/python benchmarks/sfb_v1/build_candidates.py <wikidata dir> <pool_flags db> <out dir>
      [<wikipedia dir>]

Reads the snapshot read-only. Writes candidates.jsonl, dropped.jsonl and supply.json. Nothing here is validated: a
Wikidata link is a candidate until 01 has read the evidence. Not built here: the "easy" tag, hard and random negatives.
"""
import collections, csv, hashlib, json, pathlib, sqlite3, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipelines/corpus/p1s"))
from eval_pairs import CANDIDATES, PILOT, VALIDATED  # noqa: E402
from select_sample import DEFAULT_DB, overview_copy, ro_uri  # noqa: E402

INDIAN = {"hi", "ta", "te", "ml", "kn", "bn", "mr", "gu", "pa", "or", "as"}
REMAKE = {"P144", "P4969", "WP"}
CAP = 3  # pairs per cluster per stratum
TARGET = {"R_main": 300, "R_indian": 100, "R_indian_cross": 60, "R_nonindian_cross": 100, "R_same_language": 50,
          "R_short": 50, "S": 100, "I": 30}


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


class Union:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        self.p[max(a, b)] = min(a, b)  # the root is the smallest id


def read(path):
    q = lambda v: v.rsplit("/", 1)[1] if v.startswith("http://www.wikidata.org/entity/") else v
    with open(path, newline="") as f:
        return [{k: q(v) for k, v in r.items()} for r in csv.DictReader(f)]


def main():
    wd, flags, out = map(pathlib.Path, sys.argv[1:4])
    con = sqlite3.connect(ro_uri(DEFAULT_DB), uri=True)
    con.execute("ATTACH ? AS fl", (ro_uri(flags),))
    meta = dict(con.execute("SELECT * FROM _meta"))
    fp = json.loads(con.execute("SELECT v FROM fl.p1s_meta WHERE k='fp'").fetchone()[0])
    assert fp["snapshot"] == meta["snapshot"], "pool flags are from another snapshot"

    links = collections.defaultdict(set)  # (source, derivative) -> properties
    qid = {}
    for prop in ("p144", "p4969", "p941"):
        for r in read(wd / f"{prop}.csv"):
            a, b = int(r["ta"]), int(r["tb"])
            links[(b, a)].add(prop.upper())
            qid.setdefault(a, set()).add(r["a"])
            qid.setdefault(b, set()).add(r["b"])
    sentence, wp_article = {}, {}
    if len(sys.argv) > 4:  # fetch_wikipedia.py: Indian remakes, which Wikidata under-covers
        for line in open(pathlib.Path(sys.argv[4]) / "links.jsonl", encoding="utf-8"):
            r = json.loads(line)
            k = (r["source_id"], r["derivative_id"])
            links[k].add("WP")
            sentence[k] = {"article": r["derivative_article"], "revid": r["revid"], "sentence": r["sentence"]}
            for q, t in ((r["source_qid"], r["source_article"]), (r["derivative_qid"], r["derivative_article"])):
                wp_article[q] = "https://en.wikipedia.org/wiki/" + t.replace(" ", "_")
            qid.setdefault(k[0], set()).add(r["source_qid"])
            qid.setdefault(k[1], set()).add(r["derivative_qid"])
    works = collections.defaultdict(set)  # non-film source -> films
    for r in read(wd / "source.csv"):
        if r["s"].startswith("Q") and r["ta"].isdigit():  # Wikidata's "unknown value" is a URL
            works[r["s"]].add(int(r["ta"]))
            qid.setdefault(int(r["ta"]), set()).add(r["a"])
    article = {**wp_article, **{r["f"]: r["article"] for r in read(wd / "enwiki.csv")}}
    known = {(a, b): (rel, ref) for a, b, rel, ref, _ in [*PILOT, *VALIDATED]}
    pilot = {x for k in known for x in k}
    seen = {x for a, b, _ in CANDIDATES for x in (a, b)}  # 01's X/Y pairs: already scored in P1S and P2A

    ids = {x for k in links for x in k} | pilot | {x for v in works.values() for x in v}
    film = {}
    con.execute("CREATE TEMP TABLE want(id INTEGER PRIMARY KEY)")
    con.executemany("INSERT INTO want VALUES (?)", [(i,) for i in ids])
    for r in con.execute("""SELECT m.tmdb_id, m.title, m.original_language, substr(m.release_date,1,10), m.vote_count, m.overview,
        e.wikidata_id, f.primary_reason, f.olen, f.r_boilerplate + f.r_duplicate + f.r_nonnarr FROM want JOIN movies m ON m.tmdb_id=want.id
        LEFT JOIN external_ids e ON e.tmdb_id=m.tmdb_id LEFT JOIN fl.fr f ON f.tmdb_id=m.tmdb_id"""):
        tier = "pool" if r[7] == "in_pool" else "short" if r[7] == "6_overview_lt_150" and (r[8] or 0) >= 40 and not r[9] else r[7]
        film[r[0]] = dict(id=r[0], title=r[1], lang=r[2], date=r[3] or "", votes=r[4] or 0, ov=r[5], qid=r[6], tier=tier)

    dropped, kept = [], []

    def check(s, d, dated=True):
        """Reason to drop the pair, or None."""
        if s == d:
            return "self_pair"
        if s not in film or d not in film:
            return "not_in_snapshot"
        for x in (s, d):
            if film[x]["qid"] not in qid.get(x, ()):
                return "wikidata_id_disagrees" if film[x]["qid"] else "wikidata_id_missing_in_snapshot"
        if dated and film[s]["date"] and film[d]["date"] and film[d]["date"][:4] < film[s]["date"][:4]:
            return "derivative_older"
        tiers = {film[s]["tier"], film[d]["tier"]}
        if not tiers <= {"pool", "short"}:
            return "outside_pool"
        if overview_copy(film[s]["ov"], film[d]["ov"])[0]:
            return "copied_overview"
        return None

    def add(cls, s, d, props, extra=None):
        why = None if (s, d) in known else check(s, d, dated=cls != "S")
        row = {"class": cls, "source_id": s, "derivative_id": d, "links": sorted(props), **(extra or {})}
        if (s, d) in sentence:
            row["wikipedia"] = sentence[(s, d)]
        if why:
            dropped.append({**row, "reason": why})
        else:
            tiers = {film[s]["tier"], film[d]["tier"]}
            row["regime"] = "main" if tiers == {"pool"} else "short" if tiers <= {"pool", "short"} else "outside_pool"
            for side, x in (("source", s), ("derivative", d)):
                f = film[x]
                row[side] = {"title": f["title"], "lang": f["lang"], "year": f["date"][:4], "votes": f["votes"],
                             "article": next((article[q] for q in sorted(qid.get(x, ())) if q in article), None)}
            kept.append(row)

    done = set()
    for (s, d), props in sorted(links.items()):
        rel = known.get((s, d)) or known.get((d, s))
        remake = bool(props & REMAKE)
        if remake and (d, s) in links and links[(d, s)] & REMAKE and (d, s) in done:
            dropped.append({"class": "R", "source_id": s, "derivative_id": d, "links": sorted(props), "reason": "reverse_of_kept"})
            continue
        done.add((s, d))
        if not rel:
            add("R" if remake else "I", s, d, props)
    for (a, b), (rel, ref) in known.items():
        cls = {"remake": "R", "influence": "I", "influence_contested": "I", "same_source": "S"}.get(rel)
        if cls:
            add(cls, a, b, links.get((a, b), ()), {"known": ref})
    linked = {frozenset(k) for k in links} | {frozenset(k) for k in known}
    s_all = 0
    for w, fs in sorted(works.items()):
        fs = sorted(fs, key=lambda x: (film.get(x, {}).get("date", ""), x))
        cand = [(a, b) for i, a in enumerate(fs) for b in fs[i + 1:] if frozenset((a, b)) not in linked]
        s_all += len(cand)
        # Two per group are enough (spec cap); taken in hash order, so a drop is replaced by the next one.
        n = 0
        for a, b in sorted(cand, key=lambda p: sha(f"sfb-v1|{p[0]}|{p[1]}")):
            before = len(kept)
            add("S", a, b, ("P144",), {"work": w})
            n += len(kept) - before
            if n == 2:
                break

    # Clusters: remake links only (mutual positives). Splits: every relation, so no film is in both.
    cl, sp = Union(), Union()
    for (s, d), props in links.items():
        if s != d and props & REMAKE:
            cl.join(s, d)
        sp.join(s, d)
    for a, b in known:
        sp.join(a, b)
        if known[(a, b)][0] == "remake":
            cl.join(a, b)
    before_s = collections.Counter(sp.find(x) for x in list(sp.p)).most_common(1)[0][1]
    for fs in works.values():
        fs = sorted(fs)
        for x in fs[1:]:
            sp.join(fs[0], x)
    size = collections.Counter(sp.find(x) for x in list(sp.p))
    dev = {sp.find(x) for x in pilot}
    seen_roots = {sp.find(x) for x in seen}
    for r in kept:
        root = sp.find(r["source_id"])
        r["cluster_id"], r["split_group"] = cl.find(r["source_id"]), root
        r["split"] = "dev" if root in dev or int(sha(f"sfb-v1|{root}")[:8], 16) / 2**32 < 0.30 else "test"
        r["scored_before"] = root in seen_roots or root in dev
        a, b = r["source"]["lang"], r["derivative"]["lang"]
        ind = {a, b} & INDIAN
        st = []
        if r["class"] == "R" and r["regime"] == "main":
            st = ["R_main"] + (["R_indian"] if ind else [])
            if a == b:
                st.append("R_same_language")
            elif {a, b} <= INDIAN:
                st.append("R_indian_cross")
            elif not ind:
                st.append("R_nonindian_cross")
        elif r["class"] == "R" and r["regime"] == "short":
            st = ["R_short"]
        elif r["class"] in "SI" and r["regime"] == "main":
            st = [r["class"]] + ([r["class"] + "_indian"] if ind else [])
        r["strata"] = st

    kept.sort(key=lambda r: sha(f"sfb-v1|{r['source_id']}|{r['derivative_id']}"))
    supply = {}
    for st in [*TARGET, "I_indian", "S_indian"]:
        rows = [r for r in kept if st in r["strata"]]
        used, capped = collections.Counter(), []
        for r in rows:
            if r["split"] == "test" and used[r["cluster_id"]] < CAP:
                used[r["cluster_id"]] += 1
                capped.append(r)
        wp = [r for r in capped if r["source"]["article"] and r["derivative"]["article"]]
        supply[st] = {"all": len(rows), "test": sum(r["split"] == "test" for r in rows), "test_capped": len(capped),
                      "test_capped_both_articles": len(wp), "test_capped_unseen": sum(not r["scored_before"] for r in capped),
                      "clusters": len(used), "target": TARGET.get(st)}
    report = {"snapshot": meta["snapshot"], "pool": con.execute("SELECT count(*) FROM fl.fr WHERE primary_reason='in_pool'").fetchone()[0],
              "wikidata": json.loads((wd / "fetch.json").read_text())["fetched_utc"], "links": len(links),
              "links_in_snapshot": sum(s in film and d in film for s, d in links), "same_source_pairs": s_all,
              "same_source_groups": sum(len(f) > 1 for f in works.values()),
              "dropped": {c: dict(collections.Counter(r["reason"] for r in dropped if r["class"] == c)) for c in "RIS"},
              "largest_split_group": {"remake_and_influence": before_s, "with_same_source": size.most_common(1)[0][1]},
              "supply": supply}
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("candidates", kept), ("dropped", dropped)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))
    (out / "supply.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "supply"}, indent=1))
    for st, v in supply.items():
        print(f"{st:18}", *(f"{k}={x}" for k, x in v.items()))


if __name__ == "__main__":
    main()
