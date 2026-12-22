#!/usr/bin/env bash
# Tests for publish_branch.sh and rollback_branch.sh. Owner: 10 devops-security.
# Runs in throwaway git repos (and a throwaway bare "origin"); never touches this repository's refs or remotes.
# Usage: infra/pages/test_publish_branch.sh <web_dir> <data_build_dir> <config>
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
web=$(cd "$1" && pwd); data=$(cd "$2" && pwd); config=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
pass=0; fail=0
ok()  { echo "ok   $1"; pass=$((pass + 1)); }
bad() { echo "FAIL $1"; fail=$((fail + 1)); }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }
publish() { bash "$here/publish_branch.sh" "$1" "$config" test; }
rollback() { bash "$here/rollback_branch.sh"; }
listing() { git ls-tree -r "$1" | LC_ALL=C sort; }
site() { bash "$here/assemble.sh" "$web" "$data" "$work/$1" --noindex >/dev/null 2>&1 && echo "<!-- $1 -->" >> "$work/$1/index.html"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
unset SF_PUBLISH_TEST_HOOK

repo=$work/repo; mkdir -p "$repo"; cd "$repo"
git init -q -b main && git commit -q --allow-empty -m init
main_before=$(git rev-parse main)
site site1 || { bad "assemble"; exit 1; }

# 1. First publish creates deploy as a parentless commit; main, the index and the input dir are untouched.
check "first publish" 'publish "$work/site1" > "$work/out1"'
d1=$(git rev-parse -q --verify deploy) && ok "deploy exists" || bad "deploy exists"
check "deploy is one parentless commit" '[[ $(git rev-list --count deploy) == 1 ]]'
check "main unchanged" '[[ $(git rev-parse main) == "$main_before" ]]'
check "caller index untouched" '[[ -z $(git ls-files) ]]'
check "no deploy-previous yet" '! git rev-parse -q --verify deploy-previous >/dev/null'
check "input site dir not modified (no .nojekyll written into it)" '[[ ! -e "$work/site1/.nojekyll" ]]'
check "first-release push command has empty lease, pushes deploy only" \
  'grep -qx "push: git push --atomic --force-with-lease=refs/heads/deploy: origin refs/heads/deploy" "$work/out1"'

# 2. Tree equals the assembled site byte for byte, plus .nojekyll, and holds no source/test files.
n_site=$(find "$work/site1" -type f | wc -l | tr -d ' ')
n_tree=$(git ls-tree -r --name-only deploy | wc -l | tr -d ' ')
check "tree has all $n_site site files + .nojekyll" '[[ $((n_site + 1)) == "$n_tree" ]]'
check "no source/test files" '! git ls-tree -r --name-only deploy | grep -Eq "\.(py|mjs)$|/test/"'
check ".nojekyll present and empty" '[[ $(git cat-file -s deploy:.nojekyll) == 0 ]]'
check "index + manifest at root" 'git cat-file -e deploy:data/manifest.json && git cat-file -e deploy:index.html'
(cd "$work/site1" && find . -type f | sed 's#^\./##' | LC_ALL=C sort) > "$work/paths1"
(cd "$work/site1" && git --git-dir="$repo/.git" hash-object --no-filters --stdin-paths) < "$work/paths1" \
  | paste -d ' ' - "$work/paths1" > "$work/want1"
git ls-tree -r --format='%(objectname) %(path)' deploy | grep -v ' \.nojekyll$' | LC_ALL=C sort -k2 > "$work/got1"
check "every blob equals the site file bytes" 'LC_ALL=C sort -k2 "$work/want1" | cmp -s - "$work/got1"'

# 3. Second publish replaces deploy, keeps the old tip as deploy-previous. Filters must not rewrite bytes:
#    autocrlf and a text attribute are switched on, and the site has a CRLF file.
git config core.autocrlf true; mkdir -p "$(git rev-parse --git-dir)/info"
echo '* text eol=lf' > "$(git rev-parse --git-dir)/info/attributes"
site site2; printf 'crlf\r\n' >> "$work/site2/index.html"
check "second publish" 'publish "$work/site2" > "$work/out2"'
check "deploy-previous = old tip" '[[ $(git rev-parse deploy-previous) == "$d1" ]]'
check "deploy still parentless" '[[ $(git rev-list --count deploy) == 1 ]]'
check "CRLF bytes kept despite autocrlf/attributes" 'git cat-file blob deploy:index.html | cmp -s - "$work/site2/index.html"'
check "later push command leases both refs" \
  'grep -qx "push: git push --atomic --force-with-lease=refs/heads/deploy:$d1 --force-with-lease=refs/heads/deploy-previous: origin refs/heads/deploy refs/heads/deploy-previous" "$work/out2"'
git config --unset core.autocrlf; rm "$(git rev-parse --git-dir)/info/attributes"
d2=$(git rev-parse deploy)

# 4. A site that fails the gate publishes nothing.
site site3; echo "secret" > "$work/site3/data/leak.sqlite"
check "bad site rejected" '! publish "$work/site3" >/dev/null 2>&1'
check "refs untouched after failure" '[[ $(git rev-parse deploy) == "$d2" && $(git rev-parse deploy-previous) == "$d1" ]]'

# 5. A shard edited after export (manifest hash mismatch) is rejected too.
site site4; f=$(find "$work/site4/data" -name '*.gz' | head -1); printf 'x' >> "$f"
check "corrupt shard rejected" '! publish "$work/site4" >/dev/null 2>&1'
check "deploy untouched after corrupt shard" '[[ $(git rev-parse deploy) == "$d2" ]]'

# 6. Third publish (re-publishing site1's dir, which a pre-P2A version could not do) rotates deploy-previous.
check "third publish (same input dir as the first)" 'publish "$work/site1" >/dev/null'
d3=$(git rev-parse deploy)
check "rotation: deploy-previous = second tip" '[[ $(git rev-parse deploy-previous) == "$d2" ]]'
check "rotation: deploy is new and parentless" '[[ $d3 != "$d2" && $(git rev-list --count deploy) == 1 ]]'
check "rotation: first tip no longer referenced by either ref" '[[ $d1 != $(git rev-parse deploy-previous) && $d1 != "$d3" ]]'
check "re-published tree equals the first tree" '[[ $(git rev-parse "$d3^{tree}") == $(git rev-parse "$d1^{tree}") ]]'
list_d2=$(listing "$d2"); list_d3=$(listing "$d3")

# 7. Stale ref: deploy (or deploy-previous) changes after publish read it -> publish fails, no ref moves.
site site5
SF_PUBLISH_TEST_HOOK="git update-ref refs/heads/deploy $d1" publish "$work/site5" >/dev/null 2>"$work/err7" \
  && bad "stale deploy: publish failed" || ok "stale deploy: publish failed"
check "stale deploy: deploy keeps the concurrent value, deploy-previous unchanged" \
  '[[ $(git rev-parse deploy) == "$d1" && $(git rev-parse deploy-previous) == "$d2" ]]'
check "stale deploy: error says no ref moved" 'grep -q "no ref moved" "$work/err7"'
git update-ref refs/heads/deploy "$d3" "$d1"
SF_PUBLISH_TEST_HOOK="git update-ref refs/heads/deploy-previous $d1" publish "$work/site5" >/dev/null 2>&1 \
  && bad "stale deploy-previous: publish failed" || ok "stale deploy-previous: publish failed"
check "stale deploy-previous: deploy unchanged" '[[ $(git rev-parse deploy) == "$d3" && $(git rev-parse deploy-previous) == "$d1" ]]'
git update-ref refs/heads/deploy-previous "$d2" "$d1"
# update-ref semantics the scripts rely on: one wrong old value aborts the whole transaction.
printf 'start\nupdate refs/heads/deploy %s %s\nupdate refs/heads/deploy-previous %s %s\nprepare\ncommit\n' \
  "$d1" "$d3" "$d3" "$d1" | git update-ref --stdin >/dev/null 2>&1 \
  && bad "transaction with one stale old value rejected" || ok "transaction with one stale old value rejected"
check "transaction all-or-nothing: neither ref moved" '[[ $(git rev-parse deploy) == "$d3" && $(git rev-parse deploy-previous) == "$d2" ]]'

# 8. Rollback swaps deploy <-> deploy-previous; the restored tree is intact and passes the gate.
check "rollback" 'rollback > "$work/out8"'
check "after rollback deploy = previous tip" '[[ $(git rev-parse deploy) == "$d2" ]]'
check "after rollback deploy-previous = withdrawn tip" '[[ $(git rev-parse deploy-previous) == "$d3" ]]'
check "restored tree listing identical (paths, modes, blob ids)" '[[ $(listing deploy) == "$list_d2" ]]'
mkdir "$work/x8" && git archive deploy | tar -xf - -C "$work/x8"
check "restored tree passes check_site" 'python3 "$here/check_site.py" "$work/x8" --config "$config" --mode test >/dev/null'
check "rollback push command leases withdrawn and restored tips" \
  'grep -qx "push: git push --atomic --force-with-lease=refs/heads/deploy:$d3 --force-with-lease=refs/heads/deploy-previous:$d2 origin refs/heads/deploy refs/heads/deploy-previous" "$work/out8"'
check "second rollback rolls forward" 'rollback >/dev/null && [[ $(git rev-parse deploy) == "$d3" && $(git rev-parse deploy-previous) == "$d2" ]]'
check "rolled-forward tree identical" '[[ $(listing deploy) == "$list_d3" ]]'
SF_PUBLISH_TEST_HOOK="git update-ref refs/heads/deploy $d1" rollback >/dev/null 2>&1 \
  && bad "stale rollback failed" || ok "stale rollback failed"
check "stale rollback: deploy-previous unchanged" '[[ $(git rev-parse deploy) == "$d1" && $(git rev-parse deploy-previous) == "$d2" ]]'
git update-ref refs/heads/deploy "$d3" "$d1"
check "main still unchanged" '[[ $(git rev-parse main) == "$main_before" ]]'

# 9. Rollback refuses when there is nothing to roll back to, or the target is not a site commit.
r2=$work/repo2; git init -q -b main "$r2"; cd "$r2"; git commit -q --allow-empty -m init
check "rollback with no deploy refused" '! rollback >/dev/null 2>&1'
publish "$work/site1" >/dev/null
check "rollback after first release (no deploy-previous) refused" '! rollback >/dev/null 2>&1'
git update-ref refs/heads/deploy-previous main
check "rollback to a non-site commit refused" '! rollback >/dev/null 2>&1 && [[ $(git rev-parse deploy-previous) == $(git rev-parse main) ]]'

# 10. The printed push commands work against a bare remote: first release, rotation, rollback; stale lease rejected.
site site3ok
r3=$work/repo3; git init -q --bare "$work/origin.git"; git init -q -b main "$r3"; cd "$r3"
git commit -q --allow-empty -m init; git remote add origin "$work/origin.git"
run_push() { local cmd; cmd=$(sed -n 's/^push: //p' "$1"); [[ -n $cmd ]] && eval "$cmd" >/dev/null 2>&1; }
remote() { git ls-remote origin "refs/heads/$1" | cut -f1; }
publish "$work/site1" > "$work/p1"; check "push first release" 'run_push "$work/p1"'
a=$(git rev-parse deploy)
check "remote: deploy = A, no deploy-previous" '[[ $(remote deploy) == "$a" && -z $(remote deploy-previous) ]]'
publish "$work/site2" > "$work/p2"; check "push second release" 'run_push "$work/p2"'
b=$(git rev-parse deploy)
check "remote: deploy = B, previous = A" '[[ $(remote deploy) == "$b" && $(remote deploy-previous) == "$a" ]]'
publish "$work/site5" > "$work/p3"; check "push third release" 'run_push "$work/p3"'
c=$(git rev-parse deploy)
check "remote: deploy = C, previous = B" '[[ $(remote deploy) == "$c" && $(remote deploy-previous) == "$b" ]]'
rollback > "$work/p4"; check "push rollback" 'run_push "$work/p4"'
check "remote after rollback: deploy = B, previous = C" '[[ $(remote deploy) == "$b" && $(remote deploy-previous) == "$c" ]]'
# A new local release, pushed with a stale command (release 2's leases expect remote deploy = A): rejected.
# (Replaying it while local == remote would be a no-op push that git reports as success, so the refs must differ.)
publish "$work/site3ok" > "$work/p5" 2>/dev/null || true
check "stale lease (release 2 command) rejected" '! run_push "$work/p2"'
check "remote unchanged after rejected push" '[[ $(remote deploy) == "$b" && $(remote deploy-previous) == "$c" ]]'
check "fresh command for the same release accepted" 'run_push "$work/p5" && [[ $(remote deploy) == $(git rev-parse deploy) && $(remote deploy-previous) == "$b" ]]'
check "remote has no main (scripts push deploy refs only)" '[[ -z $(remote main) ]]'

echo "passed $pass, failed $fail"
[[ $fail == 0 ]]
