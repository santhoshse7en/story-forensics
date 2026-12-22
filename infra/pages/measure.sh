#!/usr/bin/env bash
# Post-deploy measurements of a live Pages site. Owner: 10 devops-security.
# Records, per URL: HTTP status, Content-Type, Content-Encoding, Cache-Control, ETag, Age, bytes on the wire
# (encoded body, not decoded) and total time. Run it from a network without TLS interception (the Actions
# runner, or a non-Zscaler network): Zscaler may rewrite headers and compression.
# Usage: infra/pages/measure.sh <base_url> <site_dir>   e.g. https://<owner>.github.io/<repo>/ _site
# Picks: index.html, robots.txt, manifest.json, the audit file, and the first .json.gz and .bin.gz found.
set -euo pipefail
base=${1%/}; site=$2
ca_args=()
[[ -n "${SSL_CERT_FILE:-}" ]] && ca_args=(--cacert "$SSL_CERT_FILE")

paths=("" "robots.txt" "data/manifest.json")
audit=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["audit"]["file"])' "$site/data/manifest.json")
paths+=("data/$audit")
for pat in '*.json.gz' '*.bin.gz' '*.js' '*.css'; do
  f=$(cd "$site" && find . -type f -name "$pat" | sort | head -1 | sed 's#^\./##')
  [[ -n "$f" ]] && paths+=("$f")
done

printf 'url\tstatus\tcontent_type\tcontent_encoding\tcache_control\tetag\tage\twire_bytes\tlocal_bytes\ttime_s\n'
for p in "${paths[@]}"; do
  url="$base/$p"
  hdr=$(mktemp)
  # Ask for compression but do not decode, so size_download = bytes over the wire.
  stats=$(curl -sS ${ca_args[@]+"${ca_args[@]}"} -H 'Accept-Encoding: br, gzip' -D "$hdr" -o /dev/null \
          -w '%{http_code}\t%{size_download}\t%{time_total}' "$url")
  h() { grep -i "^$1:" "$hdr" | head -1 | cut -d' ' -f2- | tr -d '\r' || true; }
  local_bytes=$( [[ -f "$site/${p:-index.html}" ]] && wc -c < "$site/${p:-index.html}" | tr -d ' ' || echo -)
  IFS=$'\t' read -r code wire t <<< "$stats"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$url" "$code" "$(h content-type)" "$(h content-encoding)" \
    "$(h cache-control)" "$(h etag)" "$(h age)" "$wire" "$local_bytes" "$t"
  rm -f "$hdr"
done
echo "# site files: $(find "$site" -type f | wc -l | tr -d ' '); site bytes: $(find "$site" -type f -exec cat {} + | wc -c | tr -d ' ')"
