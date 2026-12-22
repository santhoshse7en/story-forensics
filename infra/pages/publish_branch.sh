#!/usr/bin/env bash
# Publish an assembled, checked _site/ tree to the `deploy` branch, atomically. Owner: 10 devops-security
# (written by 00 for the two-branch proof, docs/decisions/0005-two-branch-deploy.md).
#
#   main    : source code only. Never receives data.
#   deploy  : one parentless commit holding exactly the site tree. Replaced on every release.
#   deploy-previous : the tip deploy had before this release (rollback = push it back as deploy).
#
# Order: gate (check_site.py) -> stage into a private index (never the working tree) -> write tree + commit ->
# verify the commit's file list equals the site's file list -> move deploy and deploy-previous in ONE ref
# transaction with old-value checks. Any failure before the last step leaves every ref untouched.
# Local only: this script never pushes. The owner pushes with
#   git push --atomic --force-with-lease=deploy:<old> origin deploy deploy-previous
#
# Usage: infra/pages/publish_branch.sh <site_dir> <config> <mode:test|public> [branch=deploy]
set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "usage: $0 <site_dir> <config> <test|public> [branch]" >&2
  exit 2
fi
site=$(cd "$1" && pwd); config=$2; mode=$3; branch=${4:-deploy}
here=$(cd "$(dirname "$0")" && pwd)
git rev-parse --git-dir >/dev/null

# 1. Gate. check_site.py exits non-zero on any finding; set -e stops here.
python3 "$here/check_site.py" "$site" --config "$config" --mode "$mode" >/dev/null || {
  echo "check_site failed: nothing published" >&2; exit 1; }

# Pages "deploy from branch" runs Jekyll unless .nojekyll is present (drops _-prefixed paths).
[[ -f "$site/.nojekyll" ]] || : > "$site/.nojekyll"

# 2. Stage into a throwaway index; the caller's index and working tree are never touched.
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export GIT_INDEX_FILE="$tmp/index"
git --git-dir="$(git rev-parse --absolute-git-dir)" --work-tree="$site" -C "$site" add -A --force .
tree=$(git write-tree)
unset GIT_INDEX_FILE

# 3. Verify the tree lists exactly the site's files (catches ignore rules, symlinks, case folding).
(cd "$site" && find . -type f | sed 's#^\./##' | LC_ALL=C sort) > "$tmp/want"
git ls-tree -r --name-only "$tree" | LC_ALL=C sort > "$tmp/got"
if ! cmp -s "$tmp/want" "$tmp/got"; then
  echo "tree does not match site; nothing published:" >&2
  diff "$tmp/want" "$tmp/got" | head -20 >&2
  exit 1
fi
if git ls-tree -r --name-only "$tree" | grep -Eiq '\.(py|sqlite|parquet|npy|pem|mjs)$|(^|/)(tests?|\.env)'; then
  echo "source, test or secret file in tree; nothing published" >&2; exit 1
fi

# 4. One parentless commit. Message records the data build and the main commit it was built from.
build_id=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["build_id"])' "$site/data/manifest.json")
src=$(git rev-parse --short HEAD)
commit=$(printf 'Deploy %s from main %s\n\nfiles: %s\n' "$build_id" "$src" "$(wc -l < "$tmp/want" | tr -d ' ')" \
  | git commit-tree "$tree")

# 5. Atomic ref move. Old values are checked, so a concurrent publish makes this fail rather than interleave.
zero=0000000000000000000000000000000000000000
old=$(git rev-parse -q --verify "refs/heads/$branch" || echo $zero)
prev_old=$(git rev-parse -q --verify "refs/heads/$branch-previous" || echo $zero)
{
  echo "start"
  echo "update refs/heads/$branch $commit $old"
  [[ $old != "$zero" ]] && echo "update refs/heads/$branch-previous $old $prev_old"
  echo "prepare"
  echo "commit"
} | git update-ref --stdin
echo "published $build_id -> $branch $(git rev-parse --short "$commit") (previous: ${old:0:7})"
