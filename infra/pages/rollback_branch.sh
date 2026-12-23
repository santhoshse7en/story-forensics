#!/usr/bin/env bash
# Roll the local `deploy` branch back to the release in `deploy-previous`, atomically. Owner: 10 devops-security.
# docs/architecture/deployment.md section 8.1; docs/decisions/0005-two-branch-deploy.md.
#
# Roll-forward commit (P2A; replaces the earlier ref swap): a new commit R whose tree is deploy-previous's tree and
# whose parents are the current deploy tip (first parent) and deploy-previous. Then, in ONE ref transaction with
# old-value checks:
#   deploy          <- R                (serves the last good release's tree)
#   deploy-previous <- old deploy tip   (the release being withdrawn; running this again restores its tree)
# Why: both refs only move forward, so the push is a fast-forward and needs no force; both parents are edges for
# `git push`, so it sends one commit object and no blobs (the swap also sent none, but moved deploy backwards and
# left releases reachable only from deploy-previous). History keeps a record of the rollback.
# Refuses if either ref is missing, if they hold the same tree, or if the target lacks index.html or
# data/manifest.json. A concurrent change to either ref after it is read moves nothing.
#
# Local only: never pushes. Prints the exact push command, with leases equal to the remote values it expects:
#   git push --atomic --force-with-lease=refs/heads/deploy:<withdrawn tip> \
#     --force-with-lease=refs/heads/deploy-previous:<restored release> origin refs/heads/deploy refs/heads/deploy-previous
#
# Usage: infra/pages/rollback_branch.sh [branch=deploy]
# SF_PUBLISH_TEST_HOOK (tests only): shell command run just before the ref transaction. Leave unset.
set -euo pipefail

branch=${1:-deploy}
prev_branch=$branch-previous
git rev-parse --git-dir >/dev/null

cur=$(git rev-parse -q --verify "refs/heads/$branch^{commit}") || {
  echo "no $branch branch; nothing to roll back" >&2; exit 1; }
prev=$(git rev-parse -q --verify "refs/heads/$prev_branch^{commit}") || {
  echo "no $prev_branch branch (first release?); nothing to roll back to" >&2; exit 1; }
tree=$(git rev-parse "$prev^{tree}")
[[ $tree != $(git rev-parse "$cur^{tree}") ]] || { echo "$branch already holds $prev_branch's tree; nothing to do" >&2; exit 1; }

# The target must look like a site tree made by publish_branch.sh.
for f in index.html data/manifest.json; do
  git cat-file -e "$prev:$f" 2>/dev/null || { echo "$prev_branch has no $f; refusing" >&2; exit 1; }
done
if git log -1 --format=%s "$prev" | grep -q '^Upload stone '; then echo "$prev_branch is an upload stone; refusing" >&2; exit 1; fi

build_id=$(git show "$prev:data/manifest.json" | python3 -c 'import json,sys;print(json.load(sys.stdin)["build_id"])')
commit=$(printf 'Rollback to %s (tree of %s)\n\nwithdrawn: %s\n' "$build_id" "${prev:0:12}" "${cur:0:12}" \
  | git commit-tree "$tree" -p "$cur" -p "$prev")

if [[ -n ${SF_PUBLISH_TEST_HOOK:-} ]]; then bash -c "$SF_PUBLISH_TEST_HOOK"; fi

{
  echo "start"
  echo "update refs/heads/$branch $commit $cur"
  echo "update refs/heads/$prev_branch $cur $prev"
  echo "prepare"
  echo "commit"
} | git update-ref --stdin >/dev/null || {
  echo "$branch or $prev_branch changed since they were read; no ref moved" >&2; exit 1; }

echo "rolled back $branch ${cur:0:7} -> ${commit:0:7} (tree of ${prev:0:7}, $build_id); $prev_branch is now ${cur:0:7}"
echo "push: git push --atomic --force-with-lease=refs/heads/$branch:$cur" \
     "--force-with-lease=refs/heads/$prev_branch:$prev origin refs/heads/$branch refs/heads/$prev_branch"
