#!/usr/bin/env bash
# Assemble the GitHub Pages tree. Owner: 10 devops-security.
#   web/                      -> _site/            (08's static page; site files only, no build step assumed)
#   data/site/<build_id>/     -> _site/data/       (07's export, backend.md 2.2; copied whole)
#   --noindex                 -> writes _site/robots.txt "Disallow: /" (test deploys)
# Usage: infra/pages/assemble.sh <web_dir> <data_build_dir> <out_dir> [--noindex]
#
# web/ is copied by an include list (file types a browser loads) minus an exclude list (tests, docs, dotfiles).
# Everything skipped is printed to stderr, so a new file type shows up instead of silently shipping or vanishing.
# Symlinks are followed and their contents copied (cp -L), never copied as links. Bash 3.2 compatible (macOS).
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

# Decide whether a web/ path (relative, no leading ./) is a site file. Prints the reason when it is not.
skip_reason() {
  local rel=$1 name lower
  name=${rel##*/}
  lower=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
  # Excluded directories anywhere in the path; dot-directories and dotfiles at any depth.
  case "/$rel/" in
    */test/*|*/tests/*|*/__tests__/*|*/node_modules/*|*/coverage/*) echo "test or tooling dir"; return ;;
    # Dev-only UI preview (pilot Story DNA failed QC; quotes can pass the 600-char cap) and build scripts (M7).
    */ui-preview/*|*/tools/*) echo "dev-only preview or tooling dir"; return ;;
    */.*) echo "dotfile or dot-directory"; return ;;
  esac
  # Excluded file names (tests, docs, tooling).
  case "$lower" in
    *.test.*|*.spec.*) echo "test file"; return ;;
    *.mjs) echo ".mjs (test/tooling script; site modules are .js)"; return ;;
    *.py) echo "python tooling"; return ;;
    *sidecar*) echo "dev-only preview sidecar"; return ;;
    readme*|*.md|changelog*|package.json|package-lock.json|*.map) echo "docs or tooling"; return ;;
  esac
  # Include list: types the page serves. Fonts and their OFL licence texts (.txt) included.
  case "$lower" in
    *.html|*.css|*.js|*.svg|*.ico|*.png|*.webp|*.jpg|*.jpeg|*.woff2|*.txt|*.webmanifest|*.json|*.wasm) return ;;
  esac
  echo "type not on the include list"
}

mkdir -p "$out/data"
copied=0; skipped=0
# find -L follows symlinks so linked files are copied as real files (old cp -RL semantics).
while IFS= read -r -d '' src; do
  rel=${src#"$web"/}
  reason=$(skip_reason "$rel")
  if [[ -n "$reason" ]]; then
    echo "skip web/$rel ($reason)" >&2
    skipped=$((skipped + 1))
    continue
  fi
  mkdir -p "$out/$(dirname "$rel")"
  cp -L "$src" "$out/$rel"
  copied=$((copied + 1))
done < <(find -L "$web" -type f -print0)

# -L: copy file contents, never symlinks (Pages Actions artifacts and our checker reject links).
cp -RL "$data"/. "$out/data"/
# Drop macOS metadata that a tarball made on the Mac may carry.
find "$out" \( -name '.DS_Store' -o -name '._*' \) -type f -delete

if [[ "$noindex" == "--noindex" ]]; then
  printf 'User-agent: *\nDisallow: /\n' > "$out/robots.txt"
fi
echo "web: $copied files copied, $skipped skipped" >&2
echo "assembled $out: $(find "$out" -type f | wc -l | tr -d ' ') files, $(du -sk "$out" | cut -f1) KiB on disk"
