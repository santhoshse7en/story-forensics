#!/usr/bin/env bash
# Tests for publish_branch.sh, rollback_branch.sh, squash_branch.sh and stones.py. Owner: 10 devops-security.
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
# A throwaway bare remote. Auto gc is off: it runs in the background after a push and can delete an object folder the
# next push is writing to ("unable to migrate objects to permanent storage"), which made this test flaky.
bare() { git init -q --bare "$1" && git --git-dir="$1" config receive.autogc false; }
publish() { local s=$1; shift; bash "$here/publish_branch.sh" "$@" "$s" "$config" test; }
pk() { printf '%s\n' "$@" | git pack-objects --revs --thin --stdout -q | wc -c | tr -d ' '; }  # pack bytes for new ^old
parents() { git log -1 --format=%P "$1"; }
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

# 3. Second publish (incremental) adds a commit on top of deploy, keeps the old tip as deploy-previous. Filters must not rewrite bytes:
#    autocrlf and a text attribute are switched on, and the site has a CRLF file.
git config core.autocrlf true; mkdir -p "$(git rev-parse --git-dir)/info"
echo '* text eol=lf' > "$(git rev-parse --git-dir)/info/attributes"
site site2; printf 'crlf\r\n' >> "$work/site2/index.html"
check "second publish" 'publish "$work/site2" > "$work/out2"'
check "deploy-previous = old tip" '[[ $(git rev-parse deploy-previous) == "$d1" ]]'
check "incremental: deploy's only parent is the previous tip" '[[ $(parents deploy) == "$d1" ]]'
check "incremental: commit message records the parent" 'git log -1 --format=%B deploy | grep -qx "parent: $d1"'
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
check "rotation: deploy is new, parent = second tip" '[[ $d3 != "$d2" && $(parents deploy) == "$d2" ]]'
check "re-publish of an earlier tree: pack is small (< 64 KB; only index.html differs)" '[[ $(pk "$d3" "^$d2") -lt 65536 ]]'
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

# 8. Rollback = a new commit with the previous release's tree, parents (current tip, previous release); both refs
#    move forward. The restored tree is intact and passes the gate.
check "rollback" 'rollback > "$work/out8"'
r8=$(git rev-parse deploy)
check "after rollback deploy is a new commit with the previous release's tree" \
  '[[ $r8 != "$d3" && $(git rev-parse "deploy^{tree}") == $(git rev-parse "$d2^{tree}") ]]'
check "rollback commit parents = withdrawn tip, restored release" '[[ $(parents deploy) == "$d3 $d2" ]]'
check "after rollback deploy-previous = withdrawn tip" '[[ $(git rev-parse deploy-previous) == "$d3" ]]'
check "rollback is a fast-forward of both refs" 'git merge-base --is-ancestor "$d3" deploy && git merge-base --is-ancestor "$d2" deploy-previous'
check "rollback push sends no blob (pack < 4 KB)" '[[ $(pk deploy "^$d3" "^$d2") -lt 4096 ]]'
check "restored tree listing identical (paths, modes, blob ids)" '[[ $(listing deploy) == "$list_d2" ]]'
mkdir "$work/x8" && git archive deploy | tar -xf - -C "$work/x8"
check "restored tree passes check_site" 'python3 "$here/check_site.py" "$work/x8" --config "$config" --mode test >/dev/null'
check "rollback push command leases withdrawn and restored tips" \
  'grep -qx "push: git push --atomic --force-with-lease=refs/heads/deploy:$d3 --force-with-lease=refs/heads/deploy-previous:$d2 origin refs/heads/deploy refs/heads/deploy-previous" "$work/out8"'
check "second rollback rolls forward (tree of the withdrawn release)" \
  'rollback >/dev/null && [[ $(listing deploy) == "$list_d3" && $(git rev-parse deploy-previous) == "$r8" ]]'
r8b=$(git rev-parse deploy)
SF_PUBLISH_TEST_HOOK="git update-ref refs/heads/deploy $d1" rollback >/dev/null 2>&1 \
  && bad "stale rollback failed" || ok "stale rollback failed"
check "stale rollback: deploy-previous unchanged" '[[ $(git rev-parse deploy) == "$d1" && $(git rev-parse deploy-previous) == "$r8" ]]'
git update-ref refs/heads/deploy "$r8b" "$d1"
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
r3=$work/repo3; bare "$work/origin.git"; git init -q -b main "$r3"; cd "$r3"
git commit -q --allow-empty -m init; git remote add origin "$work/origin.git"
# Runs every "push:" line in order; fails on the first failing push (or if there is none).
run_push() { local line n=0; while IFS= read -r line; do n=$((n + 1)); eval "$line" >/dev/null 2>&1 || return 1
  done < <(sed -n 's/^push: //p' "$1"); [[ $n -gt 0 ]]; }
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
rb=$(git rev-parse deploy)
check "remote after rollback: deploy = rollback commit (tree of B), previous = C" \
  '[[ $(remote deploy) == "$rb" && $(git rev-parse "$rb^{tree}") == $(git rev-parse "$b^{tree}") && $(remote deploy-previous) == "$c" ]]'
# A new local release, pushed with a stale command (release 2's leases expect remote deploy = A): rejected.
# (Replaying it while local == remote would be a no-op push that git reports as success, so the refs must differ.)
publish "$work/site3ok" > "$work/p5" 2>/dev/null || true
check "stale lease (release 2 command) rejected" '! run_push "$work/p2"'
check "remote unchanged after rejected push" '[[ $(remote deploy) == "$rb" && $(remote deploy-previous) == "$c" ]]'
check "fresh command for the same release accepted" 'run_push "$work/p5" && [[ $(remote deploy) == $(git rev-parse deploy) && $(remote deploy-previous) == "$rb" ]]'
check "remote history is linear on first parents (no force needed so far)" \
  '[[ $(git rev-list --first-parent --count deploy) == 5 ]]'
check "remote has no main (scripts push deploy refs only)" '[[ -z $(remote main) ]]'

# 11. Push sizes (git pack-objects --revs --thin --stdout for new ^old, i.e. what git push sends).
r4=$work/repo4; git init -q -b main "$r4"; cd "$r4"; git commit -q --allow-empty -m init
pubb() { local b=$1; shift; bash "$here/publish_branch.sh" "$@" "$config" test "$b"; }
pubb deploy "$work/site1" >/dev/null; f1=$(git rev-parse deploy)
full=$(pk "$f1"); t1=$(git rev-parse "$f1^{tree}")
pubb deploy --parentless "$work/site1" > "$work/o11a"; p1=$(git rev-parse deploy)
check "--parentless: new commit has no parent" '[[ -z $(parents "$p1") ]] && grep -q "parent: none" "$work/o11a"'
pl=$(pk "$p1" "^$f1")
check "parentless re-publish of the same site re-sends it (pack $pl B >= 90 % of first $full B)" '[[ $pl -ge $((full * 9 / 10)) ]]'
pubb deploy "$work/site1" > "$work/o11b"; i1=$(git rev-parse deploy)
inc=$(pk "$i1" "^$p1")
check "incremental re-publish of the same site: pack $inc B < 4 KB" '[[ $inc -lt 4096 ]]'
check "incremental summary reports 0 new blob bytes in 1 push" 'grep -q "new blobs: 0 bytes in 1 push(es)" "$work/o11b"'
python3 "$here/touch_shards.py" "$work/site1" "$work/site1t" --count 1 > "$work/touch1"
pubb deploy "$work/site1t" >/dev/null; i2=$(git rev-parse deploy)
one=$(pk "$i2" "^$i1")
git diff --name-only "$i1" "$i2" > "$work/diff11"
exp=0; while IFS= read -r f; do exp=$((exp + $(git cat-file -s "$i2:$f" 2>/dev/null || echo 0))); done < "$work/diff11"
shard=$(grep -E '/[0-9]+\.[0-9a-f]{16}\.(json|bin)\.gz$' "$work/diff11" | head -1)
check "one shard changed: diff = the shard (old+new name), its kind index (old+new), audit, manifest" \
  '[[ $(wc -l < "$work/diff11") -le 6 && -n $shard ]]'
check "one shard changed: pack $one B <= changed files $exp B + 16 KB, and < 25 % of full $full B" \
  '[[ $one -le $((exp + 16384)) && $one -lt $((full / 4)) ]]'
# Fast-forward only: a plain push (no force, no lease) of an incremental release is accepted.
bare "$work/o4.git"; git push -q "$work/o4.git" "$p1:refs/heads/deploy" 2>/dev/null
check "incremental release is a fast-forward (plain git push accepted)" 'git push -q "$work/o4.git" "$i2:refs/heads/deploy" 2>/dev/null'

# 12. Upload stones: a release larger than --chunk-mb is split; each push adds at most one chunk; final tree = site.
r5=$work/repo5; bare "$work/o5.git"; git init -q -b main "$r5"; cd "$r5"
git commit -q --allow-empty -m init; git remote add origin "$work/o5.git"
remote() { git ls-remote origin "refs/heads/$1" | cut -f1; }
pubb deploy --chunk-mb 1 "$work/site1" > "$work/o12"; s1=$(git rev-parse deploy)
n_st=$(grep -Ec 'origin [0-9a-f]{40}:refs/heads/deploy-upload$' "$work/o12" || true)
check "stones made for a 4.8 MB site at 1 MB chunks ($n_st)" '[[ $n_st -ge 3 ]]'
check "release tree equals the site (same tree id as a plain publish)" '[[ $(git rev-parse "deploy^{tree}") == "$t1" ]]'
check "stones are ancestors of the release, marked as stones, and hold no path outside the site tree" \
  '[[ $(git log --format=%s deploy | grep -c "^Upload stone ") == "$n_st" &&
     -z $(LC_ALL=C comm -13 <(git ls-tree -r --name-only deploy | LC_ALL=C sort) <(git ls-tree -r --name-only deploy~1 | LC_ALL=C sort)) ]]'
maxp=0; prevc=""
for c in $(git rev-list --reverse deploy); do
  sz=$( [[ -z $prevc ]] && pk "$c" || pk "$c" "^$prevc" ); [[ $sz -gt $maxp ]] && maxp=$sz; prevc=$c
done
check "every push step <= 1 MB chunk + 0.75 MB (largest single blob: audit) ($maxp B)" '[[ $maxp -le 1750000 ]]'
check "stones pushed one by one, then the release, then the temp branch deleted" 'run_push "$work/o12"'
check "remote deploy = local; no deploy-upload left" '[[ $(remote deploy) == "$s1" && -z $(remote deploy-upload) ]]'

# 13. Squash: after several incremental releases, collapse to (stones ->) previous -> current, same trees.
for k in 1 2 3; do
  python3 "$here/touch_shards.py" "$work/site1" "$work/site1s$k" --fraction 0.2 --seed $k >/dev/null
  pubb deploy "$work/site1s$k" > "$work/o13p$k"; run_push "$work/o13p$k" || bad "push release s$k"
done
cur13=$(git rev-parse deploy); prev13=$(git rev-parse deploy-previous)
blobs() { git rev-list --objects "$@" | cut -d' ' -f1 | git cat-file --batch-check='%(objecttype) %(objectsize)' | awk '$1=="blob"{s+=$2} END{print s+0}'; }
before=$(blobs deploy)
SF_PUBLISH_TEST_HOOK="git update-ref refs/heads/deploy $s1" bash "$here/squash_branch.sh" --chunk-mb 1 >/dev/null 2>&1 \
  && bad "stale squash failed" || ok "stale squash failed"
check "stale squash: no ref moved (deploy = concurrent value, previous unchanged)" \
  '[[ $(git rev-parse deploy) == "$s1" && $(git rev-parse deploy-previous) == "$prev13" ]]'
git update-ref refs/heads/deploy "$cur13" "$s1"
check "squash" 'bash "$here/squash_branch.sh" --chunk-mb 1 > "$work/o13"'
check "squash keeps both trees" '[[ $(git rev-parse "deploy^{tree}") == $(git rev-parse "$cur13^{tree}") &&
  $(git rev-parse "deploy-previous^{tree}") == $(git rev-parse "$prev13^{tree}") ]]'
check "squashed history: deploy-previous is the parent chain's root release, no old release reachable" \
  'git merge-base --is-ancestor deploy-previous deploy && ! git merge-base --is-ancestor "$s1" deploy'
after=$(blobs deploy); two=$(blobs "$cur13^{tree}" "$prev13^{tree}")
check "reachable blob bytes drop ($before -> $after) to the two trees' union ($two)" '[[ $after == "$two" && $after -lt $before ]]'
check "squash push (stones, then leased force push, then cleanup) accepted by the remote" 'run_push "$work/o13"'
check "remote = local after squash; no deploy-upload left" \
  '[[ $(remote deploy) == $(git rev-parse deploy) && $(remote deploy-previous) == $(git rev-parse deploy-previous) && -z $(remote deploy-upload) ]]'
check "rollback after squash" 'rollback > "$work/o13r" && [[ $(git rev-parse "deploy^{tree}") == $(git rev-parse "$prev13^{tree}") ]] && run_push "$work/o13r"'

check "squash --no-previous keeps one tree; deploy-previous = deploy; rollback then refused" \
  'c0=$(git rev-parse "deploy^{tree}"); bash "$here/squash_branch.sh" --chunk-mb 1 --no-previous > "$work/o13n" &&
   [[ $(git rev-parse "deploy^{tree}") == "$c0" && $(git rev-parse deploy-previous) == $(git rev-parse deploy) &&
      $(blobs deploy) == $(blobs "$c0") ]] && ! rollback >/dev/null 2>&1'
check "squash --no-previous push accepted; remote = local" \
  'run_push "$work/o13n" && [[ $(remote deploy) == $(git rev-parse deploy) && $(remote deploy-previous) == $(git rev-parse deploy) ]]'

echo "passed $pass, failed $fail"
[[ $fail == 0 ]]
