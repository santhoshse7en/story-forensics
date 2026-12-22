#!/usr/bin/env bash
# Assemble the GitHub Pages tree. Owner: 10 devops-security.
#   web/                      -> _site/            (08's static page; copied as-is, no build step assumed)
#   data/site/<build_id>/     -> _site/data/       (07's export, backend.md 2.2)
#   --noindex                 -> writes _site/robots.txt "Disallow: /" (test deploys)
# Usage: infra/pages/assemble.sh <web_dir> <data_build_dir> <out_dir> [--noindex]
set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "usage: $0 <web_dir> <data_build_dir> <out_dir> [--noindex]" >&2
  exit 2
fi
web=$1; data=$2; out=$3; noindex=${4:-}

[[ -f "$web/index.html" ]] || { echo "no index.html in $web" >&2; exit 1; }
[[ -f "$data/manifest.json" ]] || { echo "no manifest.json in $data" >&2; exit 1; }
[[ -e "$out" ]] && { echo "refusing to overwrite existing $out" >&2; exit 1; }
[[ -e "$web/data" ]] && { echo "$web/data exists; data must come only from the build dir" >&2; exit 1; }

mkdir -p "$out/data"
# -L: copy file contents, never symlinks (Pages Actions artifacts and our checker reject links).
cp -RL "$web"/. "$out"/
cp -RL "$data"/. "$out/data"/
# Drop macOS metadata that a tarball made on the Mac may carry.
find "$out" \( -name '.DS_Store' -o -name '._*' \) -type f -delete

if [[ "$noindex" == "--noindex" ]]; then
  printf 'User-agent: *\nDisallow: /\n' > "$out/robots.txt"
fi
echo "assembled $out: $(find "$out" -type f | wc -l | tr -d ' ') files, $(du -sk "$out" | cut -f1) KiB on disk"
