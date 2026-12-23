#!/usr/bin/env bash
# Squash the `deploy` branch history down to its last two releases, atomically. Owner: 10 devops-security.
# docs/architecture/deployment.md section 8.1; docs/decisions/0005-two-branch-deploy.md (amendment, P2A).
#
# Incremental releases (publish_branch.sh) keep every old shard reachable, so the branch grows by each release's
# changed bytes. When it grows past the threshold in deployment.md 8.1, this rewrites it to:
#   [upload stones] -> P' (tree of deploy-previous) -> [upload stones] -> D' (tree of deploy)
# P' and D' have exactly the trees of deploy-previous and deploy (checked by tree id), so the gates they passed at
# publish still hold and rollback still works. Without deploy-previous (or with the same tree) only D' is made.
# Then, in ONE ref transaction with old-value checks: deploy <- D', deploy-previous <- P'.
#
# Push cost (honest): a squash re-uploads every blob of both trees (about one site plus one release's changes),
# because the new history shares no commit with the remote. Stones cut it into pushes of <= --chunk-mb each, sent
# to the temporary branch <branch>-upload; the final push of deploy and deploy-previous is then tiny but is NOT a
# fast-forward (the leases make it a checked force push). Unreachable old objects stay in GitHub's storage until
# GitHub garbage-collects them (timing Unverified).
#
# Local only: never pushes. Prints the push commands in order ("push:" lines).
# Usage: infra/pages/squash_branch.sh [--chunk-mb N] [--no-previous] [branch=deploy]
#   --no-previous: keep only the current tree (one site); deploy-previous then equals deploy, so there is nothing
#                  to roll back to until the next release. Use when the two trees share little (after a full rebuild).
# SF_PUBLISH_TEST_HOOK (tests only): shell command run just before the ref transaction. Leave unset.
set -euo pipefail

chunk_mb=60; keep_prev=1
while [[ ${1:-} == --* ]]; do
  case $1 in
    --chunk-mb) chunk_mb=${2:?--chunk-mb wants a number}; shift 2 ;;
    --no-previous) keep_prev=0; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
branch=${1:-deploy}
prev_branch=$branch-previous; up=$branch-upload
here=$(cd "$(dirname "$0")" && pwd)
zero=$(git hash-object --stdin </dev/null | tr '0-9a-f' '0')

cur=$(git rev-parse -q --verify "refs/heads/$branch^{commit}") || { echo "no $branch branch" >&2; exit 1; }
prev=$(git rev-parse -q --verify "refs/heads/$prev_branch^{commit}" || echo "$zero")
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

# chain <parent or -> <tree> <label> <message>: stones, then the real commit; prints the real commit id last.
: > "$tmp/stones"
chain() {
  python3 "$here/stones.py" --parent "$1" --tree "$2" --chunk-mb "$chunk_mb" --label "$3" > "$tmp/s"
  cat "$tmp/s" >> "$tmp/stones"
  local p=$1; [[ ! -s $tmp/s ]] || p=$(tail -1 "$tmp/s")
  if [[ $p == - ]]; then printf '%s' "$4" | git commit-tree "$2"; else printf '%s' "$4" | git commit-tree "$2" -p "$p"; fi
}
msg() { git log -1 --format=%B "$1" | sed '1s/^/Squashed: /'; }

base=-
new_prev=$zero
if [[ $keep_prev == 1 && $prev != "$zero" && $(git rev-parse "$prev^{tree}") != $(git rev-parse "$cur^{tree}") ]]; then
  new_prev=$(chain - "$(git rev-parse "$prev^{tree}")" previous "$(msg "$prev")")
  [[ $(git rev-parse "$new_prev^{tree}") == $(git rev-parse "$prev^{tree}") ]] || { echo "tree mismatch (previous)" >&2; exit 1; }
  base=$new_prev
  echo "$new_prev" >> "$tmp/stones"   # pushed to <branch>-upload like a stone (it may carry the last chunk)
fi
new_cur=$(chain "$base" "$(git rev-parse "$cur^{tree}")" current "$(msg "$cur")")
[[ $(git rev-parse "$new_cur^{tree}") == $(git rev-parse "$cur^{tree}") ]] || { echo "tree mismatch (current)" >&2; exit 1; }
# deploy-previous after the squash: P' if it was made, else D' itself (same tree as before, so rollback is unchanged
# in effect: with no distinct previous tree there is nothing to roll back to).
[[ $new_prev != "$zero" ]] || new_prev=$([[ $prev == "$zero" ]] && echo "$zero" || echo "$new_cur")

if [[ -n ${SF_PUBLISH_TEST_HOOK:-} ]]; then bash -c "$SF_PUBLISH_TEST_HOOK"; fi
{
  echo "start"
  echo "update refs/heads/$branch $new_cur $cur"
  if [[ $prev != "$zero" ]]; then echo "update refs/heads/$prev_branch $new_prev $prev"; fi
  echo "prepare"
  echo "commit"
} | git update-ref --stdin >/dev/null || {
  echo "$branch or $prev_branch changed since they were read; no ref moved" >&2; exit 1; }

n=$(git rev-list --count "$new_cur")
bytes=$(python3 "$here/stones.py" --parent - --tree "$new_cur" --new-bytes)
[[ $new_prev == "$zero" || $new_prev == "$new_cur" ]] || \
  bytes=$((bytes + $(python3 "$here/stones.py" --parent "$new_cur" --tree "$new_prev" --new-bytes)))
echo "squashed $branch ${cur:0:7} -> ${new_cur:0:7} ($n commits incl. $(wc -l < "$tmp/stones" | tr -d ' ') upload steps);" \
     "$prev_branch ${prev:0:7} -> ${new_prev:0:7}; upload: $bytes bytes of blobs"
lease() { [[ $2 == "$zero" ]] && echo "--force-with-lease=refs/heads/$1:" || echo "--force-with-lease=refs/heads/$1:$2"; }
last=$zero
while read -r st; do echo "push: git push $(lease "$up" "$last") origin $st:refs/heads/$up"; last=$st; done < "$tmp/stones"
if [[ $prev == "$zero" ]]; then
  echo "push: git push --atomic $(lease "$branch" "$cur") origin refs/heads/$branch"
else
  echo "push: git push --atomic $(lease "$branch" "$cur") $(lease "$prev_branch" "$prev")" \
       "origin refs/heads/$branch refs/heads/$prev_branch"
fi
[[ $last == "$zero" ]] || echo "push: git push $(lease "$up" "$last") origin :refs/heads/$up"
