#!/usr/bin/env bash
# Tests for publish_branch.sh. Runs in a throwaway git repo; never touches this repository's refs.
# Usage: infra/pages/test_publish_branch.sh <web_dir> <data_build_dir> <config>
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
web=$(cd "$1" && pwd); data=$(cd "$2" && pwd); config=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
pass=0; fail=0
ok()  { echo "ok   $1"; pass=$((pass + 1)); }
bad() { echo "FAIL $1"; fail=$((fail + 1)); }

repo=$work/repo; mkdir -p "$repo"; cd "$repo"
git init -q -b main && git -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
main_before=$(git rev-parse main)

bash "$here/assemble.sh" "$web" "$data" "$work/site1" --noindex >/dev/null 2>&1 || { bad "assemble"; exit 1; }

# 1. First publish creates deploy as a parentless commit; main and the index are untouched.
if bash "$here/publish_branch.sh" "$work/site1" "$config" test >/dev/null; then ok "first publish"; else bad "first publish"; fi
d1=$(git rev-parse -q --verify deploy) && ok "deploy exists" || bad "deploy exists"
[[ $(git rev-list --count deploy) == 1 ]] && ok "deploy is one parentless commit" || bad "parentless"
[[ $(git rev-parse main) == "$main_before" ]] && ok "main unchanged" || bad "main unchanged"
[[ -z $(git ls-files) ]] && ok "caller index untouched" || bad "caller index untouched"
! git rev-parse -q --verify deploy-previous >/dev/null && ok "no deploy-previous yet" || bad "deploy-previous early"

# 2. Tree equals the assembled site and holds no source/test files.
n_site=$(find "$work/site1" -type f | wc -l | tr -d ' ')
n_tree=$(git ls-tree -r --name-only deploy | wc -l | tr -d ' ')
[[ $n_site == "$n_tree" ]] && ok "tree has all $n_tree site files" || bad "tree $n_tree vs site $n_site"
git ls-tree -r --name-only deploy | grep -Eq '\.(py|mjs)$|/test/' && bad "source in deploy" || ok "no source/test files"
git cat-file -e deploy:.nojekyll 2>/dev/null && ok ".nojekyll present" || bad ".nojekyll"
git cat-file -e deploy:data/manifest.json && git cat-file -e deploy:index.html && ok "index + manifest at root" || bad "root files"

# 3. Second publish replaces deploy and keeps the old tip as deploy-previous (rollback).
bash "$here/assemble.sh" "$web" "$data" "$work/site2" --noindex >/dev/null 2>&1
echo "<!-- rebuild -->" >> "$work/site2/index.html"
bash "$here/publish_branch.sh" "$work/site2" "$config" test >/dev/null && ok "second publish" || bad "second publish"
[[ $(git rev-parse deploy-previous) == "$d1" ]] && ok "deploy-previous = old tip" || bad "deploy-previous"
[[ $(git rev-list --count deploy) == 1 ]] && ok "deploy still parentless" || bad "deploy history grew"

# 4. A site that fails the gate publishes nothing.
d2=$(git rev-parse deploy)
bash "$here/assemble.sh" "$web" "$data" "$work/site3" --noindex >/dev/null 2>&1
echo "secret" > "$work/site3/data/leak.sqlite"
bash "$here/publish_branch.sh" "$work/site3" "$config" test >/dev/null 2>&1 && bad "bad site was published" || ok "bad site rejected"
[[ $(git rev-parse deploy) == "$d2" && $(git rev-parse deploy-previous) == "$d1" ]] && ok "refs untouched after failure" || bad "refs moved"

# 5. A shard edited after the checks (manifest hash mismatch) is rejected too.
bash "$here/assemble.sh" "$web" "$data" "$work/site4" --noindex >/dev/null 2>&1
f=$(find "$work/site4/data" -name '*.gz' | head -1); printf 'x' >> "$f"
bash "$here/publish_branch.sh" "$work/site4" "$config" test >/dev/null 2>&1 && bad "corrupt shard published" || ok "corrupt shard rejected"
[[ $(git rev-parse deploy) == "$d2" ]] && ok "deploy untouched after corrupt shard" || bad "deploy moved"

echo "passed $pass, failed $fail"
[[ $fail == 0 ]]
