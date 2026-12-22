#!/usr/bin/env bash
# Roll the local `deploy` branch back to `deploy-previous`, atomically. Owner: 10 devops-security.
# docs/architecture/deployment.md section 8; docs/decisions/0005-two-branch-deploy.md.
#
# Swaps the two refs in ONE ref transaction with old-value checks:
#   deploy          <- old deploy-previous (the last good release)
#   deploy-previous <- old deploy          (the release being withdrawn; running this again rolls forward)
# Refuses if either ref is missing, if they are equal, or if the target is not a parentless commit holding
# index.html and data/manifest.json. A concurrent change to either ref after it is read moves nothing.
#
# Local only: never pushes. Prints the exact push command, with leases equal to the remote values it expects:
#   git push --atomic --force-with-lease=refs/heads/deploy:<withdrawn tip> \
#     --force-with-lease=refs/heads/deploy-previous:<restored tip> origin refs/heads/deploy refs/heads/deploy-previous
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
[[ $cur != "$prev" ]] || { echo "$branch already equals $prev_branch; nothing to do" >&2; exit 1; }

# The target must look like a site commit made by publish_branch.sh.
[[ $(git rev-list --count "$prev") == 1 ]] || { echo "$prev_branch is not a parentless commit; refusing" >&2; exit 1; }
for f in index.html data/manifest.json; do
  git cat-file -e "$prev:$f" 2>/dev/null || { echo "$prev_branch has no $f; refusing" >&2; exit 1; }
done

if [[ -n ${SF_PUBLISH_TEST_HOOK:-} ]]; then bash -c "$SF_PUBLISH_TEST_HOOK"; fi

{
  echo "start"
  echo "update refs/heads/$branch $prev $cur"
  echo "update refs/heads/$prev_branch $cur $prev"
  echo "prepare"
  echo "commit"
} | git update-ref --stdin >/dev/null || {
  echo "$branch or $prev_branch changed since they were read; no ref moved" >&2; exit 1; }

build_id=$(git show "$prev:data/manifest.json" | python3 -c 'import json,sys;print(json.load(sys.stdin)["build_id"])')
echo "rolled back $branch ${cur:0:7} -> ${prev:0:7} ($build_id); $prev_branch is now ${cur:0:7}"
echo "push: git push --atomic --force-with-lease=refs/heads/$branch:$cur" \
     "--force-with-lease=refs/heads/$prev_branch:$prev origin refs/heads/$branch refs/heads/$prev_branch"
