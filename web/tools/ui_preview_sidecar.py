"""Build the UI preview sidecar: pilot Story DNA (and, for builds without `p`, poster paths) for one site build.

Preview only. Not part of the static data contract (ADR 0003); poster_path is proposed for P2 as field `p`.
Reads the TMDB snapshot read-only and 04's P1 Story DNA pilot (prompt v1, single-reader review).

Usage: python3 web/tools/ui_preview_sidecar.py <site_build_dir> <out.json>
"""
import glob
import os
import gzip
import json
import sqlite3
import sys
from pathlib import Path

# Repo root holding the gitignored data/ (override with SF_REPO when run from a worktree).
REPO = Path(os.environ.get("SF_REPO", Path(__file__).resolve().parents[2]))
DB = REPO.parent / "cinematic-universe/data/tmdb/cinematic.sqlite"
DNA_DIR = REPO / "data/p1/story_dna_sample"


def main(build_dir: str, out: str) -> None:
    cards_file = glob.glob(f"{build_dir}/v1/cards/*.json.gz")[0]
    ids = json.load(gzip.open(cards_file))["id"]
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    posters = {}
    for chunk in range(0, len(ids), 900):
        part = ids[chunk:chunk + 900]
        q = f"SELECT tmdb_id, poster_path FROM movies WHERE tmdb_id IN ({','.join('?' * len(part))})"
        for tid, path in con.execute(q, part):
            if path:
                posters[str(tid)] = path
    review = json.load(open(DNA_DIR / "review.json"))
    dna = {}
    for f in sorted((DNA_DIR / "dna").glob("*.json")):
        d = json.load(open(f))
        if d["tmdb_id"] in set(ids):
            dna[str(d["tmdb_id"])] = {
                "extractor": d["extractor"],
                "source": d["source"],
                "dna": d["dna"],
                "review": review["films"].get(str(d["tmdb_id"]), []),
            }
    doc = {
        "kind": "ui-preview-sidecar",
        "note": "Preview only; not in the data contract. Posters hot-linked from image.tmdb.org (owner, 2026-12-22).",
        "review_meta": {k: review[k] for k in ("reviewer", "date", "prompt", "verdicts")},
        "posters": posters,
        "dna": dna,
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    print(f"films {len(ids)} posters {len(posters)} dna {len(dna)} -> {out} ({Path(out).stat().st_size} B)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
