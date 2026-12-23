#!/usr/bin/env bash
# 09 P2A: per-request timings against the live synthetic Pages site (real CDN). Read-only GETs, modest volume.
# Usage: bash tests/e2e/p2a_live_curl.sh <base-url-with-trailing-slash> <reps> > out.tsv
# For each rep it fetches the file set of: landing (index.html + manifest), a pool film page (films index + shard,
# neighbours index + shard, cards, genres), a title lookup (titles index + 1 leaf), a 3-term synopsis query
# (bm25 index, docs, 3 term shards). Paths come from the live manifest and kind indexes.
# Mode "new": one curl per file (new TCP+TLS each). Mode "reuse": one curl for all files (HTTP/2 connection reuse).
# Columns: rep mode path http_code bytes dns connect tls ttfb total x-cache (seconds; ttfb = time_starttransfer).
set -euo pipefail
BASE="$1"; REPS="${2:-3}"
D="${BASE}data/"
py() { python3 -I -c "$1"; }
MAN=$(curl -fsS "${D}manifest.json")
k() { printf '%s' "$MAN" | py "import json,sys;m=json.load(sys.stdin)['kinds'];print(m['$1'].get('$2',''))"; }
FI=$(k films index); NI=$(k neighbours index); TI=$(k titles index); BI=$(k bm25 index); CF=$(k cards file); GF=$(k lookup file)
first_shard() { curl -fsS "${D}$1" | py "import json,sys;i=json.load(sys.stdin);p=i['pattern'];h=i['hashes'];import re
w=len(re.search(r'\{(s+|n+)\}',p).group(1));print(re.sub(r'\{(s+|n+)\}',str($2).zfill(w),p).replace('{h16}',h[$2]))"; }
DOCS=$(curl -fsS "${D}${BI}" | py "import json,sys;print(json.load(sys.stdin)['docs'])")
FILES=("" "data/manifest.json"
  "data/${FI}" "data/$(first_shard "$FI" 0)" "data/${NI}" "data/$(first_shard "$NI" 0)" "data/${CF}" "data/${GF}"
  "data/${TI}" "data/$(first_shard "$TI" 3)"
  "data/${BI}" "data/${DOCS}" "data/$(first_shard "$BI" 7)" "data/$(first_shard "$BI" 51)" "data/$(first_shard "$BI" 122)")
FMT='%{http_code}\t%{size_download}\t%{time_namelookup}\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}\t%{time_total}\t%header{x-cache}\n'
for rep in $(seq 1 "$REPS"); do
  for f in "${FILES[@]}"; do
    printf '%s\tnew\t/%s\t' "$rep" "$f"; curl -sS -o /dev/null --compressed -w "$FMT" "${BASE}${f}"
  done
  args=(); for f in "${FILES[@]}"; do args+=(-o /dev/null "${BASE}${f}"); done
  curl -sS --compressed -w "${rep}\treuse\t%{url_effective}\t${FMT}" "${args[@]}" | sed "s#${BASE}#/#"
done
