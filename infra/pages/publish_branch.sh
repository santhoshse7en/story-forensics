#!/usr/bin/env bash
# Publish an assembled, checked _site/ tree to the `deploy` branch, atomically. Owner: 10 devops-security
# (written by 00 for the two-branch proof, docs/decisions/0005-two-branch-deploy.md; reviewed and taken over by 10
# in P2A, docs/agents/reports/P2A-10-devops-security.md; incremental mode added in P2A, deployment.md 8.1).
#
#   main    : source code only. Never receives data.
#   deploy  : one commit per release, holding exactly the site tree. By default the new commit's parent is the
#             current deploy tip (incremental), so `git push` sends only blobs that changed. Kept near one site's
#             size by an occasional squash (infra/pages/squash_branch.sh).
#   deploy-previous : the tip deploy had before this release (rollback: infra/pages/rollback_branch.sh).
#
# Why incremental is the default (Measured, P2A): push leaves out only objects reachable from the parents of the
# commits it sends. A parentless release commit re-sends every blob (374.7 MB for an unchanged 376 MB site), and
# uploads through this network's proxy die at ~58 s.
#
# Order:
#   0. read the current deploy and deploy-previous tips (the values this release replaces);
#   1. copy the site into a private snapshot (the input dir is never modified; what is checked is what is committed);
#   2. gate: check_site.py on the snapshot (adds .nojekyll first; check_site allows only an empty root .nojekyll);
#   3. write every file as a blob with --no-filters (no autocrlf/attribute conversion) into a private index;
#   4. verify the tree lists exactly the snapshot's files with the same blob ids;
#   5. commit: parent = old deploy tip (none on a first release or with --parentless). If the new blobs exceed
#      --chunk-mb, upload stones (infra/pages/stones.py) go between the old tip and the release commit, so each
#      push adds at most one chunk;
#   6. move deploy and deploy-previous in ONE ref transaction, checked against the values read in step 0.
# Any failure, or a concurrent change to either ref after step 0, leaves every ref untouched.
#
# Local only: this script never pushes. It prints the exact push commands, one "push:" line each, in order:
#   stones (only if any): git push --force-with-lease=refs/heads/deploy-upload:<previous stone or empty> \
#                           origin <stone>:refs/heads/deploy-upload
#   first release : git push --atomic --force-with-lease=refs/heads/deploy: origin refs/heads/deploy
#   later releases: git push --atomic --force-with-lease=refs/heads/deploy:<old deploy>
#                     --force-with-lease=refs/heads/deploy-previous:<old deploy-previous, or empty> \
#                     origin refs/heads/deploy refs/heads/deploy-previous
#   stones cleanup: git push --force-with-lease=refs/heads/deploy-upload:<last stone> origin :refs/heads/deploy-upload
# An empty lease value means "must not exist on the remote" (git-push docs). In incremental mode a normal release
# is a fast-forward of both refs; the leases stay as a compare-and-swap, not to force anything.
#
# Usage: infra/pages/publish_branch.sh [--parentless] [--chunk-mb N] <site_dir> <config> <test|public> [branch]
#   --parentless : old ADR 0005 behaviour (one parentless commit; push re-sends the whole site). Measurement only.
#   --chunk-mb N : max new blob MB per push (default 60; 0 = no stones). Decimals allowed (tests).
# SF_PUBLISH_TEST_HOOK (tests only): a shell command run just before the ref transaction, used by
# test_publish_branch.sh to simulate a concurrent publish. Leave unset.
set -euo pipefail

parentless=0; chunk_mb=60; args=()
while [[ $# -gt 0 ]]; do
  case $1 in
    --parentless) parentless=1; shift ;;
    --chunk-mb) [[ $# -ge 2 && $2 =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "--chunk-mb wants a number" >&2; exit 2; }
                chunk_mb=$2; shift 2 ;;
    --*) echo "unknown option $1" >&2; exit 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
set -- "${args[@]+"${args[@]}"}"
if [[ $# -lt 3 ]]; then
  echo "usage: $0 [--parentless] [--chunk-mb N] <site_dir> <config> <test|public> [branch]" >&2
  exit 2
fi
site_in=$(cd "$1" && pwd); config=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); mode=$3; branch=${4:-deploy}
prev_branch=$branch-previous
here=$(cd "$(dirname "$0")" && pwd)
gd=$(git rev-parse --absolute-git-dir)
zero=$(git hash-object --stdin </dev/null | tr '0-9a-f' '0')   # all-zero id in this repo's object format

# 0. The refs this release replaces. Read first, so the old-value check covers the whole run.
old=$(git rev-parse -q --verify "refs/heads/$branch^{commit}" || echo "$zero")
prev_old=$(git rev-parse -q --verify "refs/heads/$prev_branch^{commit}" || echo "$zero")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
snap=$tmp/site

# 1. Private snapshot. -P: symlinks stay links, so the gate rejects them instead of following them.
cp -RP "$site_in" "$snap"
# Pages "deploy from branch" runs Jekyll unless .nojekyll is present (Jekyll drops _-prefixed paths).
[[ -e "$snap/.nojekyll" ]] || : > "$snap/.nojekyll"

# 2. Gate. check_site.py exits non-zero on any finding.
python3 "$here/check_site.py" "$snap" --config "$config" --mode "$mode" > "$tmp/check.json" || {
  echo "check_site failed: nothing published" >&2
  python3 -c 'import json,sys;[print("  "+e,file=sys.stderr) for e in json.load(open(sys.argv[1]))["errors"][:20]]' \
    "$tmp/check.json" || true
  exit 1; }

# 3. Stage. Paths that index-info or ls-tree would quote are refused rather than escaped.
(cd "$snap" && find . -type f | sed 's#^\./##' | LC_ALL=C sort) > "$tmp/paths"
if (cd "$snap" && find . -type l | grep -q .); then echo "symlink in site; nothing published" >&2; exit 1; fi
if LC_ALL=C grep -q '[[:cntrl:]"\\]' "$tmp/paths"; then
  echo "file name with a control character, quote or backslash; nothing published" >&2; exit 1
fi
(cd "$snap" && git --git-dir="$gd" hash-object -w --no-filters --stdin-paths) < "$tmp/paths" > "$tmp/ids"
[[ $(wc -l < "$tmp/ids") == $(wc -l < "$tmp/paths") ]] || { echo "hash-object failed; nothing published" >&2; exit 1; }
paste -d ' ' "$tmp/ids" "$tmp/paths" > "$tmp/want"
awk '{ i = index($0, " "); printf "100644 %s\t%s\n", substr($0, 1, i - 1), substr($0, i + 1) }' "$tmp/want" \
  | GIT_INDEX_FILE="$tmp/index" git update-index --add --index-info
tree=$(GIT_INDEX_FILE="$tmp/index" git write-tree)

# 4. The tree must list exactly the snapshot's files, byte for byte (blob ids), and nothing else.
git -c core.quotePath=false ls-tree -r --format='%(objectname) %(path)' "$tree" | LC_ALL=C sort -k2 > "$tmp/got"
LC_ALL=C sort -k2 "$tmp/want" > "$tmp/want.sorted"
if ! cmp -s "$tmp/want.sorted" "$tmp/got"; then
  echo "tree does not match site; nothing published:" >&2
  diff "$tmp/want.sorted" "$tmp/got" | head -20 >&2
  exit 1
fi
if cut -d' ' -f2- "$tmp/want" | grep -Eiq '\.(py|sqlite|parquet|npy|pem|mjs)$|(^|/)(tests?|\.env)'; then
  echo "source, test or secret file in tree; nothing published" >&2; exit 1
fi

# 5. The release commit. Message records the data build, the main commit it was built from and the parent mode.
build_id=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["build_id"])' "$snap/data/manifest.json")
src=$(git rev-parse --short HEAD)
base=""; [[ $parentless == 1 || $old == "$zero" ]] || base=$old
python3 "$here/stones.py" --parent "${base:--}" --tree "$tree" --chunk-mb "$chunk_mb" --label "$build_id" > "$tmp/stones"
n_stones=$(wc -l < "$tmp/stones" | tr -d ' ')
parent=$base; [[ $n_stones == 0 ]] || parent=$(tail -1 "$tmp/stones")
upload=$(python3 "$here/stones.py" --parent "${base:--}" --tree "$tree" --new-bytes)
commit=$(printf 'Deploy %s from main %s\n\nfiles: %s\nparent: %s\nupload stones: %s\n' "$build_id" "$src" \
  "$(wc -l < "$tmp/want" | tr -d ' ')" "${base:-none}" "$n_stones" | git commit-tree "$tree" ${parent:+-p "$parent"})
# Belt and braces: the commit holds the verified tree, and its first-parent chain reaches the old tip.
[[ $(git rev-parse "$commit^{tree}") == "$tree" ]] || { echo "commit tree mismatch; nothing published" >&2; exit 1; }
if [[ -n $base ]] && ! git merge-base --is-ancestor "$base" "$commit"; then
  echo "old tip is not an ancestor of the new commit; nothing published" >&2; exit 1
fi

if [[ -n ${SF_PUBLISH_TEST_HOOK:-} ]]; then bash -c "$SF_PUBLISH_TEST_HOOK"; fi

# 6. Atomic ref move against the values read in step 0: a concurrent publish makes this fail, not interleave.
{
  echo "start"
  echo "update refs/heads/$branch $commit $old"
  if [[ $old != "$zero" ]]; then echo "update refs/heads/$prev_branch $old $prev_old"; fi
  echo "prepare"
  echo "commit"
} | git update-ref --stdin >/dev/null || {
  echo "$branch or $prev_branch changed since this run started (expected $old / $prev_old); no ref moved" >&2
  exit 1; }

pmode=none; [[ -z $base ]] || pmode="incremental on ${base:0:7}"
echo "published $build_id -> $branch $(git rev-parse --short "$commit") (previous: ${old:0:7}; parent: $pmode;" \
     "new blobs: $upload bytes in $((n_stones + 1)) push(es))"
lease() { [[ $2 == "$zero" ]] && echo "--force-with-lease=refs/heads/$1:" || echo "--force-with-lease=refs/heads/$1:$2"; }
# The leases assume the remote matched the local refs before this run; if not, the push is rejected (safe).
up=$branch-upload; last=$zero
while read -r st; do
  echo "push: git push $(lease "$up" "$last") origin $st:refs/heads/$up"; last=$st
done < "$tmp/stones"
if [[ $old == "$zero" ]]; then
  echo "push: git push --atomic $(lease "$branch" "$zero") origin refs/heads/$branch"
else
  echo "push: git push --atomic $(lease "$branch" "$old") $(lease "$prev_branch" "$prev_old")" \
       "origin refs/heads/$branch refs/heads/$prev_branch"
fi
[[ $n_stones == 0 ]] || echo "push: git push $(lease "$up" "$last") origin :refs/heads/$up"
