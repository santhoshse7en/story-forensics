# P2B: UI wording review before any deploy (06)

Reviewer: 06 evidence-verification. Date: 2026-12-23. Branch `main`, HEAD `61842f1` plus the uncommitted working
tree (08's poster-timeout change in `web/js/util.js`, `web/ui/components.js`, `web/test/run.mjs`). Line numbers are
for that working tree. I did not edit `web/`; 00 routes the fixes to 08.

Owner request (2026-12-23): review all user-facing wording for unsupported claims before anything is deployed. Owner
note passed on by 00: wsrv.nl must not be used until its licensing is resolved.

Scope read in full: `web/index.html`, `web/ui/copy.js`, `web/ui/components.js`, `web/ui/views/film.js`,
`explore.js`, `home.js`, `read.js`; string-bearing lines of `investigate.js` and `compare.js`; `web/js/strings.js`
(only `S.how*` and `S.howLegend*` are rendered by the current UI, Measured by grep; the rest is the old page's copy and
is checked for consistency only); user-visible strings in `web/ui/app.js` and `data.js`. Not re-reviewed:
`web/ui/dna.js` and the pilot Story DNA strings (they only render with the dev sidecar, which assembly and
`check_site.py` block; see M7 re-check).

Facts checked against: `pipelines/corpus/p1/pool_flags.sql` (pool rule), `docs/data/P2A_CORPUS_S50000.md` (tiers),
`docs/agents/reports/P2A-03-nlp-retrieval.md` (BM25 covers all sample films with overview >= 40: 40,478 docs =
11,485 pool + 28,993 non-pool; neighbour lists for the 11,485 pool films only), `web/js/engine/titles.js` (title
search is a prefix match on normalised title keys), `web/js/engine/store.js` (term shards chosen by CRC32 of the word;
title leaves by key range), `docs/architecture/deployment.md` §9a (who receives what).

## 1. Verdict

No banned word, no copying or influence claim, no percentage or score (Measured, §5). Similarity is never presented
as evidence of influence. "Not in source" is never presented as a difference. The new "Outside the analysed pool"
texts are fair: they say it is a data rule, not a finding. All seven P1S must-fix items are still fixed (§4).

**Not releasable as worded: 3 must-fix.** (M1) The poster privacy notice names wsrv.nl, which will be wrong once the
fallback is disabled, and it leaves out that TMDB receives the poster addresses (which show the films a visitor
looked at). (M2) Two passages say every synopsis was indexed two ways; on the schema-2 build only the 11,485 pool films
have meaning-search lists. (M3) The About page says the site shows "the differences", which this build does not.

## 2. Must fix (blocking)

| # | Where | Text now | Why it breaks a rule | Replacement |
|---|---|---|---|---|
| M1 | `web/index.html:46`; `web/ui/copy.js:164` (`footPosters`, also shown on About via `read.js:33`); `web/js/strings.js:77` (`posterNotice`, not rendered but tested); `web/ui/views/read.js:40` (About, Privacy) | "Posters load from TMDB's image server, or from the wsrv.nl image cache if TMDB fails; either sees your IP address. ..." / "Posters are loaded from TMDB's image servers, which therefore see your IP address when a poster loads. If a poster fails to load from TMDB, it and later posters in the same visit load through the wsrv.nl image cache instead, which then sees your IP address and the poster address." | (a) The owner has said wsrv.nl must not be used until its licensing is resolved. With the fallback off, every sentence naming wsrv.nl is false. (b) Even today the footer is incomplete: `deployment.md` §9a says TMDB's CDN receives the IP, the User-Agent **and the poster URLs**, and "together with the IP it shows which films a visitor looked at". The footer says only "IP address". (c) The About text says the switch happens when a poster "fails to load"; since 08's timeout change it also happens when TMDB is slow (4 s), so it is already inaccurate. (d) GitHub, the host, also receives every visitor's IP (`deployment.md` §9a) and is not named. | Footer (`index.html:46`, `copy.js:164`): **"Posters load directly from TMDB's image server, which receives your IP address and the addresses of the posters shown. Posters remain © their rights holders."** `strings.js:77`: same first sentence. About, Privacy (`read.js:40`): **"This site is hosted on GitHub Pages. GitHub receives your IP address and the files your browser requests, as for any website. Posters load directly from TMDB's image servers, which receive your IP address, your browser type and the poster addresses, so they can tell which films you looked at. No referrer is sent. If a poster does not load, a title card is shown instead."** Same change set (not wording, for 00 to route): 08 disables the wsrv.nl fallback in `web/js/util.js`/`components.js` and updates the footer test in `web/test/run.mjs`; `https://wsrv.nl` comes out of `img-src` in `index.html:7` (10's checker allow-list too). If the owner later approves wsrv.nl, use the §9a wording, which names both recipients and the poster addresses, and say "fails or is slow". |
| M2 | `web/ui/views/read.js:45` (Methodology, Finding candidates); `web/ui/views/home.js:139` (engine step "Find") | "Every synopsis in the published set was indexed two ways. ... The two lists are merged; each similar film is marked with how it was found." / "Candidates come from two searches run offline over every synopsis: shared words (BM25) and similar meaning (a local embedding model)." | False on the schema-2 build. Meaning-search vectors and similar-films lists exist for the 11,485 pool films only; BM25 covers 40,478 of 50,000 published films (synopsis >= 40 characters); films with no or short synopses are in neither (P2A-03, Measured by 03, re-checked by 00). At full scale the gap is larger (279,624 pool of 1,219,849 explorable). A method statement must not overstate what was analysed. | `read.js:45`: **"Films in the analysed pool were indexed two ways. Keyword search (BM25) rewards rare words that two synopses share. Search by meaning (a local embedding model) finds synopses that say similar things in different words. The two rankings are merged into each pool film's similar-films list, and each film in it is marked with how it was found. Films outside the pool have no such list."** `home.js:139`: **"Candidates come from two searches run offline over the synopses of the analysed pool: shared words (BM25) and similar meaning (a local embedding model). In your browser, keyword search runs live on your own text."** |
| M3 | `web/ui/views/read.js:28` (About, What it is) | "It finds films whose synopses tell similar stories and shows the evidence: the shared text, the differences, and what the data cannot show." | "The differences": the comparison page says story differences are not available (`copy.js:125`); only documented facts are compared. Same rule as P1S M4 (do not promise what the page does not do). "Tell similar stories" is the overclaim fixed in the hero lede (P1S S10) but not here. | **"It finds films whose synopses share words or describe similar things, and shows the evidence: the shared words, quoted from both synopses, the documented facts, and what the data cannot show."** |

## 3. Should fix

| # | Where | Text now | Problem | Replacement |
|---|---|---|---|---|
| S1 | `copy.js:39` (`privacy`, under every console); `read.js:35`; `read.js:39` | "Your text stays in this browser. It is never sent to a server." / "no text you type leaves your browser" / "Your text is kept in the page address after the # sign, which browsers do not send to servers." | True word for word, but not the whole picture. The search downloads term shards chosen by a hash of each word (`store.js:278`) and title leaves by key range (`store.js:189`), so the host's logs show which shards and leaves were fetched, a coarse trace of the words and title letters typed. The text also stays in browser history, and a copied link carries it. | `copy.js:39`: **"Your text is not sent to any server. The search runs in this browser on index files downloaded from this site."** `read.js:39` add: **"The text stays in your browser history, and a link you copy contains it. Searching downloads index files whose names depend on your words, so the host's logs could show roughly which words or title letters were searched, never the text itself."** `read.js:35`: **"... and the text you type is not sent anywhere."** |
| S2 | `copy.js:81` (`outsidePoolNote`, film page and chip tooltip in search rows) | "... No similar-films list is computed for it, and it is never listed as similar to another film. ..." | True for similar-films lists, but the same chip appears on keyword search results (`investigate.js:221`), where the film *is* listed, e.g. after "Investigate this synopsis" on a pool film. Readers can take the two as a contradiction. | **"This film is outside the analysed pool, so only its TMDB record is shown. It has no similar-films list and is not in any other film's list. Keyword search can still find it if its synopsis has 40 characters or more. This is a data rule, not a finding about the film."** |
| S3 | `copy.js:82` (`poolRule`) | "The pool holds narrative films with a recorded runtime over 40 minutes and a synopsis of at least 150 characters. Documentaries, duplicates and boilerplate synopses are left out." | Incomplete against `pool_flags.sql`: concerts, stand-up, wrestling events, making-of and workout titles are also left out (`r_nonnarr`), and "documentaries" means the TMDB Documentary genre tag, not a judgement. "Narrative films" reads as a finding about each film. | **"The pool holds films with a recorded runtime over 40 minutes and a TMDB synopsis of at least 150 characters. Films tagged Documentary on TMDB, concert, stand-up and similar recordings, duplicates and boilerplate synopses are left out."** |
| S4 | `copy.js:15` (`testBuild`); `read.js:66` (via `read.js:22`); `home.js:181` (via `home.js:176`) | "Results are computed among these films only." / "This build is a sample of 50,000 films; lists are computed among them only." / "It holds a sample of 50,000 films, not the full catalogue of 1.29 million." | On schema 2 the lists are computed among the 11,485 pool films, not the 50,000; keyword search covers 40,478. Understates the limit. | When `schema_version >= 2`, add the pool count from the manifest: `read.js:66` **"This build is a sample of 50,000 films. Similar-films lists cover the 11,485 films of the analysed pool and are computed among them only."**; `home.js:181` append **"Similar-films lists cover the 11,485 films of the analysed pool."**; `copy.js:15` **"... Similar-films lists are computed among the analysed pool of this sample only."** (counts from manifest, not hard-coded). |
| S5 | `investigate.js:59`; `copy.js:47` (`noResults`) | "Struck words appear in no synopsis of this build." / "No synopsis in this build shares these words. ..." | Absence claims wider than the check: the index holds synopses of 40+ characters only (40,478 of 50,000), English words only. Same principle as P1S M6: absence of a check is not absence. | `investigate.js:59`: **"Struck words appear in no indexed synopsis of this build."** `copy.js:47`: **"No indexed synopsis in this build shares these words. That does not mean no similar film exists: keyword search only finds shared words, and synopses under 40 characters are not indexed."** |
| S6 | `copy.js:155` (`titleNoMatch`, Explore and compare picker) | "No film in this build has a title that matches." | Title search is a prefix match on title, original title and article-stripped keys (`titles.js:79`); a title containing the words later ("Return of Jaws") is not found. The sentence claims more than was searched. | **"No title in this build starts with these letters. Search matches the start of a title or original title, with a leading 'The', 'A' and similar skipped."** (08 to confirm the article list wording.) |
| S7 | `copy.js:99` (`tier.dense_dna`, completeness table) | "Full: comparable, searchable, eligible for Story DNA" | "Comparable" suggests a comparison is ready; no label or Story DNA exists. P1S optional note, now on every pool film page. | **"In the analysed pool: similar-films list, keyword and meaning search. Story DNA planned, not yet extracted."** (and `dense`: **"In the analysed pool: similar-films list, keyword and meaning search"**) |
| S8 | `copy.js:170` (label "Possible creative influence") | "... a documented external link, such as a credited remake or a cited statement." | "Credited" was removed from Methodology in P1S S13 because Wikidata links are not screen credits; the label definition still says it. | **"... a documented external link, such as a remake link recorded in Wikidata or a cited statement. Never from text alone."** |
| S9 | `copy.js:84` (`coverageOutside`) | "Title and keyword search (outside the analysed pool)" | Keyword search reads English words only; a non-English synopsis is "searchable" in name only. Minor. | **"Title search, and keyword search on English words (outside the analysed pool)"** |

Optional (no rule broken): `copy.js:101` "Load details of all 20 films to filter and sort" could add "(up to 20 data
files)" so researchers on slow links know the cost; `film.js:96` counts characters as UTF-16 units while the coverage
rule counts code points, so the two can differ by a few on titles with rare scripts.

Checked and fine: `titleTooShort` (3, or 2 for CJK, matches `minTitleChars`); `titlePartial` and the "+" in
`titleCount` say honestly that only part of the list was searched; `rowLoading` "Loading film details…" and
`lazyRowsNote`; "Details did not load" + retry; `noSynopsis` (does not say why; a withheld and a missing overview read
the same, which is acceptable, it claims nothing); `dnaOutside`; `noListOutsidePool`; `noListFor`; compare picker for
a non-pool film (`compare.js:225`); `exploreLedePool`; completeness rows "Ending described: Unknown", "Scene text: None
in the data"; poster `alt` text and title card; `data.js` "Language not recorded", "Year not recorded".

## 4. P1S items re-checked (2026-12-23, working tree)

| P1S | Status | Evidence |
|---|---|---|
| M1 headline | Fixed | `copy.js:7` HEADLINE; `index.html:12` same; About lede uses `C.tagline` (`read.js:26`); UI test checks they match (14 pass) |
| M2 "Official remake" | Fixed | `casebook.js:5,8,11,14,17` all "Remake (Wikidata)" (also resolves S2) |
| M3 "30 rarest words" | Fixed | `copy.js:25-26`, `read.js:46`, `investigate.js:59` (but see S5 for :59) |
| M4 principles | Fixed | `home.js:164-165` |
| M5 casebook lede | Fixed | `home.js:133` |
| M6 "None recorded" | Fixed | `copy.js:128-129` "Not checked" |
| M7 sidecar gate | Fixed | `assemble.sh:33,41` skip `ui-preview/`, `tools/`, `*sidecar*`; `check_site.py` rule; `PreviewSidecarTest`; `python3 -m unittest discover -s infra/pages -p "test_check_site*.py"` -> 45 OK |
| S1-S17 | Fixed | S1 `copy.js:127`; S3 `home.js:87`; S4 `copy.js:130`; S5 `:106`; S6 `:110`; S7 `:125`; S8 `:119`; S9 `:20,49`; S10 `home.js:198`; S11 `investigate.js:250`; S12 `copy.js:171`; S13 `read.js:59` (label text still says "credited", see S8 above); S14 manifest counts `home.js:176`, `read.js:22`; S15 `chip-status` `film.js:141`, `investigate.js:222`; S16 `howChips` + legend; S17 `read.js:49` |

## 5. Commands (Measured)

```
set -- web/index.html web/js/strings.js web/ui/copy.js web/ui/casebook.js web/ui/components.js web/ui/dna.js web/ui/views/*.js
grep -n -iE "plagiar|\bcopied\b|\bstolen\b|ripped off|lifted from|knock-?off|\btheft\b|infring|proven inspiration|confirmed inspiration|inspired by" "$@" | grep -v BANNED
  -> no hits outside the BANNED list itself
grep -n -iE "influen|copying|inspir|borrow|derived from|wsrv|IP address" "$@"
  -> influence only in negations/definitions (index.html:31, copy.js:129,160,170, read.js:57, strings.js:39,83);
     "copying" only negated (home.js:142,160); wsrv.nl in index.html:7,46, copy.js:164, strings.js:77, read.js:40
grep -n -iE "[0-9]\s*%|percent|confiden|probab|likel|certain" "$@"
  -> only "not a percentage" disclaimers, CSS widths, and "compared for certain" (copy.js:125, facts only)
grep -rhoE "\bS\.[a-zA-Z]+" web/ui web/js | sort | uniq -c   -> only S.how* keys rendered
cd web && node test/run.mjs          -> 1062 passed, 0 failed
cd web && node --test ui/test/ui.test.mjs -> 14 pass, 0 fail
```

Not checked: rendering in a browser (I read source only); wording on the live `pages-test` site (synthetic data);
whether the 08 tests pin any string I propose to change (08 will see that when editing).

## 6. Re-review (06, 2026-12-23, after 08's "P2B poster proxy flag" changes)

Read in the working tree: `web/index.html`, `web/ui/copy.js`, `web/js/strings.js`, `web/ui/views/read.js`,
`home.js`, `investigate.js`, `web/js/poster-proxy.js`, `web/js/util.js`, `web/ui/components.js`; the article list in
`src/storyforensics/export/titles.py:32` and the s50000 build's `v2/titles/index.*.json`. Source only; no browser.

| Item | Result | Evidence (current line) |
|---|---|---|
| M1 poster privacy | **Pass** | `index.html:46`, `copy.js:164` `footPosters`, `strings.js:77` `posterNotice`, About Privacy `read.js:45`: my text word for word. CSP `index.html:7` is `img-src 'self' https://image.tmdb.org`. |
| M2 indexing scope | **Pass** | `read.js:50`, `home.js:139`: my text word for word. |
| M3 About "differences" | **Pass** | `read.js:33`: my text word for word. |
| S1 privacy of typed text | **Pass** | `copy.js:39`, `read.js:40`, `read.js:44`: my text. |
| S2 outside-pool note | **Pass** | `copy.js:81`. |
| S3 pool rule | **Pass** | `copy.js:82`. |
| S4 list scope | **Pass** | `copy.js:15`; `read.js:23-27` and `home.js:176-185` take `counts.pool_films` from the manifest when `schema_version >= 2`; schema 1 keeps the old wording, which is true there (all films were pool films). |
| S5 absence claims | **Pass, one leftover** | `copy.js:47`, `investigate.js:59` fixed. Leftover N1 below. |
| S6 title no-match | **Pass (deviation accepted)** | `copy.js:155`: "No title in this build starts with these letters. Search matches the start of a title or original title, also with a leading article such as 'The', 'A', 'Le' or 'Der' skipped." Checked: the build's article list has 22 entries (the, a, an, le, la, les, l, el, los, las, der, die, das, il, lo, gli, un, una, une, o, os, as; `titles.py:32`, same in the manifest), keys are built from both title and original title (`titles.js:14-16`). "such as" does not claim the list is complete, and naming two non-English articles is more accurate than my text, which implied English only. Not claimed: articles in other languages (e.g. Dutch "De") are not skipped, and the text does not say they are. |
| S7 tier text | **Pass** | `copy.js:99`. |
| S8 influence label | **Pass** | `copy.js:170`. |
| S9 outside-pool coverage | **Pass** | `copy.js:84`. |

wsrv.nl and slow-load switch: **Pass.** `grep -rln -i wsrv web | grep -v /test/` -> only `web/js/poster-proxy.js`, where
it is a code comment and the `POSTER_PROXY_BASE` constant (`POSTER_PROXY_ENABLED = false`, line 14); no rendered string
names it. `grep -n -i "wsrv|image cache|proxy|slow|switch|fallback"` over `index.html`, `copy.js`, `strings.js`,
`views/*.js`, `components.js`, `app.js`, `data.js` -> hits only in code identifiers and comments; the slow state
is a `data-poster-state` attribute, not text. The visitor sees only the title card, which About describes ("If a poster
does not load, a title card is shown instead"), true with the flag off.

Banned words and scores (same commands as §5): no hits outside the BANNED list; percentages only in "never a
percentage/probability" disclaimers.

New issues (not blocking):
- **N1** (should fix, S5 leftover): `investigate.js:56` screen-reader text " (in no synopsis)" for struck words still
  makes the wider claim. Replace with **" (in no indexed synopsis)"** to match line 59.
- **N2** (note for 00, not wording): `node web/test/run.mjs` now stops with `DataError: manifest has no kind cards`
  on the newest build `data/site/2026-12-15-9d570d72-s50000-dirty/` (created 2026-12-23 13:06, not by 08's
  change; the test picks the newest build). 08 reported 1,088 passed before that build existed. `node --test
  web/ui/test/ui.test.mjs` -> 14 pass, 0 fail (Measured). 00 should ask 07/08 which build the suite should use.
- Not 06's files, already noted by 08: `docs/architecture/deployment.md` §6/§9a and `licensing.md` still describe
  wsrv.nl as active; `config/site.toml` names the wrong flag file. 10 to align so docs match the site.

Verdict: all 3 must-fix and 9 should-fix items pass. Wording is releasable from 06's side once N1 is fixed (or
accepted by 00 as minor). This does not cover browser rendering or the Story DNA strings (still sidecar-only).

## 7. Review of 08's P2B reader strings (06, 2026-12-23)

Scope: the four strings and N1 listed in `P2B-08-frontend-ux.md`, the code that renders them, and `git diff web/ui
web/js web/index.html` for unlisted strings. Line numbers are for the working tree at HEAD `69a63b7` plus uncommitted
changes. Read from source; no browser and no test suite (09 was timing). **No must-fix. 3 should-fix (U1-U3).**

### 7.1 Listed strings

| String | Verdict | Why |
|---|---|---|
| `copy.js:103` `labelRowsNote` | **Pass** | Rendered only while labels are pending (`investigate.js:182-184`). Rows wait for their label before the films record is read (`waitLabels`), and that read starts near the screen. If a labels shard fails, the note gives way to `lazyRowsNote`, which is true for the rows left. Never shown on builds without labels. |
| `copy.js:158` `exploreLedePages` | **Should fix (U1)** | {pool} = labels index `pool_records` (11,472), {all} = manifest `published_films` (50,000): right. Filters and sorting do work on loaded pages only (`explore.js` `apply()` filters `all`, which only `loadPages()` fills). "Any of the {all} films ... by title" is not true for very short titles. |
| `copy.js:160` `exploreCountLoaded`, unfiltered | **Pass** | {loaded} = pool films read so far. It can exceed the tiles on screen (48 at a time, 97-167 pool films per shard); the text says "loaded", not "shown". If a filter happens to match every loaded film this variant shows, and is still true. |
| `copy.js:160` `exploreCountLoaded`, filtered | **Pass** | {match} and {loaded} are counts over loaded pages. 0 and 1 read correctly ("0 of 148 loaded films match", "1 of 148 loaded films match"). It does not claim the pool has no match. |
| `investigate.js:56` N1 | **Pass as text; condition is U2** | " (in no indexed synopsis)" is my exact text. |
| "Outside the analysed pool" on search rows (`investigate.js:251`) | **Pass** | Shown only when `pool === false`, i.e. the label's `tr` is not in `pool_tiers`; before the label arrives nothing is claimed. In the build, the labels pool ids equal the poollabels ids (11,472, Measured), and films and labels indexes name the same tiers. |

Older builds: schema 1 and the 2.8 cards build do not use the new strings (`exploreLede`, `exploreLedePool`,
`exploreCount`). Both labels-only interim builds carry `pool_records` (11,485), so {pool} is never 0 there.

### 7.2 Should fix

| # | Where | Problem | Replacement |
|---|---|---|---|
| U1 | `copy.js:158`; same claim in `copy.js:150` (`exploreLedePool`) | Title search needs 3 characters, 2 with Chinese, Japanese or Korean script (`titles.js:56`). In build 1ab339b2, 103 films have only shorter keys ("Go", "PK", "OK") and 1 has no key, so 104 of 50,000 (24 of them pool films) cannot be found by title. | Last sentence of :158: **"Title search covers the ${all} films in this build, except very short titles."** `:150`: **"Browse the ${pool} films of the analysed pool. Filter by language and decade. Title search covers the ${all} films in this build, except very short titles."** (keep `toLocaleString`). |
| U2 | `investigate.js:48-59` (N1 and the "Struck words" line) | `used` holds only words whose shard loaded and matched. A word whose shard failed is in `res.failed`, not in `indexTerms` (`store.js` `bm25Search`), so it is struck and declared absent although it was never looked up. The results panel then says the search is incomplete, which contradicts it. Older than this change, but N1's text is false in this state. | Leave `res.failed` words out of `miss` (both lines). Give them the hidden text **" (could not be searched)"** and, when there are any, add the line **"Not searched because of a network problem: ${failed.join(", ")}."** |
| U3 | `film.js:138-145` (`neighbourRow`), and the compare pick list (`compare.js:28-31`, `renderList`) | New with poollabels: `withLabels` drops the `failed` list and sets t, y, l to null when a shard does not load. The row then reads "Film 123 / Year not recorded / Language not recorded". In the pick list the title is blank. That blames the record for a network failure. Before, a failed cards file raised an error. | When a row's label did not load, show `Film ${id}` and **"Details did not load."** (wording already in `investigate.js`) instead of year and language, with a retry if cheap. |

### 7.3 Unlisted changes and notes

- No other new user-visible text in the diff. The remaining copy changes are my §2-§3 fixes, already passed in §6. The
  new `FormatError` / `DataError` messages can reach a visitor inside `fetchError`; they are technical and make no claim
  about films.
- Behaviour, not wording: if a visitor clicks "Show more films" and types a title before the page arrives, the
  click handler calls `apply()` and replaces the title results with the wall while the query stays in the box
  (`explore.js`, `more` handler). 08 to guard with `searching`. From reading the code; not reproduced.
- Optional: the default sort "Casebook first, then newest" orders loaded pages only, so page 1 may show few or no
  casebook films. The lede says so.
- Banned words, influence claims, scores: none in the new strings.

### 7.4 Checks (Measured)

One read-only Python pass over `data/site/2026-12-22-1ab339b2-s50000-dirty/v2/{labels,poollabels,titles}`, using
`keys_of` from `src/storyforensics/export/titles.py`:

```
all 50000 pool 11472 ==poollabels True pages 84 97 136.5 167        (pool films per page: min, median, max)
title films 49999 not in index 1 only short keys 103 ... pool short 24
```

Not checked: browser rendering; the failure states of U2 and U3 (from code only); whether tests pin the lede text
(a grep for the string keys in `web/test/run.mjs` and `web/ui/test/` found none).

## 8. Re-check of U1-U3 and the Explore race (06, 2026-12-23)

Working tree at HEAD `69a63b7` plus uncommitted changes, after 08's addendum in `P2B-08-frontend-ux.md`. Source
reading only: I ran no browser and no tests. 08 reports web 1236 and UI 21 passed.

**Overall: U1-U3 and the Explore fix pass. No must-fix. Nothing here blocks the P2B commit. One should-fix (R1) is
due before any deploy.**

| Fix | Verdict | Evidence |
|---|---|---|
| U1 very short titles | **Pass** | `copy.js:151,159`: my text word for word. |
| U2 words not searched | **Pass** | `investigate.js:49-65`: `res.failed` words are left out of `isMiss`, so neither the strike nor the "Struck words" line covers them. Hidden text and added line are mine word for word. |
| U3 labels that did not load | **Pass** | `store.js` `labelsFor` lists every failed shard, 404 included; `search.js` `withLabels` marks those rows `labelFailed`; `film.js` `neighbourRow` and `compare.js:218-219` then show "Film {id}" and "Details did not load." with no year or language. `pages.js` `titleNeighbourRows` retries marked rows. |
| Genuinely missing year or language | **Pass** | A loaded label with null values has no `labelFailed`, so it still goes to `filmMeta` / `yearText`: "Year not recorded", "Language not recorded". |
| Reused strings | **Pass** | "Details did not load." (`copy.js:101`) and "Try again" describe the load, not the film. "Film {id}" is the TMDB id, also on the title card, so a failed row no longer says "Untitled". |
| Explore race | **Pass** | `explore.js`: a late page, page error or first load checks `searching` before painting; a filter change raises `t`, which drops late title results; "Show more films" hides when a title search starts. Loaded pages stay in `all`, so the counts are right when the search is cleared. |

### Left open by 08

| # | Where | Severity | Blocks commit? | Fix |
|---|---|---|---|---|
| R1 | `investigate.js:49-52`: words typed while a search runs are struck as "in no indexed synopsis" when it finishes | **Should-fix, before deploy** | No | False claim about the index, and it needs no failure: `renderRead(res)` reads the current text box, and `show()` runs again when the labels arrive, so on a slow connection the window is seconds. The words were never looked up. Strike only searched words: `const searched = new Set(res ? res.queryTerms : []);` and `const isMiss = (w) => used && searched.has(w) && !used.has(w) && !failed.includes(w);`. Other words stay plain, as before a search. No new text. |
| R2 | `investigate.js:211`: "1 words could not be searched (network)." | **Should-fix, minor** | No | Grammar only; the statement is true. Use `${res.failed.length === 1 ? "word" : "words"}`, as line 149 does. |
| R3 | `investigate.js:243`: title card says "Untitled" while a search row loads | **Optional** | No | Brief, and hidden from screen readers, but it reads as a fact about the film. ``t: lazyRow ? `Film ${r.id}` : r.t``. |

R1 has the same severity as U2 and S5: an absence claim wider than the check. It does not block the commit because a
commit publishes nothing. It should be fixed before a public build.

Accepted limits: "network problem" also covers a damaged index file (`bm25Search` catches both); a failed poollabels
index gives the full-page error, which makes no claim about films; if "Try again" fails again, the row stays the same
without an announcement.

Not checked: browser rendering, screen reader, 08's test and browser results (reported by 08, not re-run). R1 is from
code, not reproduced.

## 9. Re-check of R1 and R2, and the earlier neighbours request (06, 2026-12-23)

`git diff 29f7fe5 -- web` in the working tree. Source reading only: no browser, no tests run (08 reports web 1248, UI 22).

**Overall: R1 and R2 pass. No must-fix; nothing blocks a commit.** One new minor should-fix (R4).

| Item | Verdict | Evidence |
|---|---|---|
| R1 words typed during a search | **Pass** | `investigate.js:52-54`: only words in `res.queryTerms` can be struck, and the "Struck words" line uses the same test. `views.mjs:176-204` covers a late word (plain) and a searched, absent word (still struck). |
| R2 plural | **Pass** | `investigate.js:213`: "1 word" / "2 words"; both tested. |
| Neighbours shard requested early | **Pass** | No false statement found; paths below. |
| Other visible text in the diff | **None** | Only the R2 string changed. |

**Early request, paths read** (`pages.js`, `store.js`, `net.js`, `data.js`):
- Pool film, early request fails: `neighbours(id)` joins it or reads the shard again. A final failure rejects and gives
  the error state. It never becomes "No similar-films list is published for this film", which needs a null list from a
  shard that loaded or an empty hash in the index.
- Non-pool film: the request is cancelled and any failure is swallowed. "Outside the analysed pool" still comes from the
  record's tier, not from whether the shard loaded.
- Two films sharing a shard: once `neighbours()` asks for it, `early.delete(path)` stops the other page from cancelling
  it. If the cancel comes first, the path is freed in both caches and the shard is requested again.
- A record that fails to load cancels the early request and still gives the error state.

**R4 (should-fix, minor; does not block). Can a late word read as searched and found? Yes, mildly.** It sits under
"What the engine read" and "Keyword search sees only these words", and is counted in "N index words". When another word
is struck, "Struck words appear in no indexed synopsis" suggests the rest do appear. Found words carry a number and the
late word does not, but the number is `aria-hidden`, so a screen reader gets no difference. My R1 fix left this gap. It
lasts until the next edit or search. Fix in `renderRead`, after the `failed` line:

    const late = res ? words.filter((w) => !searched.has(w)) : [];
    if (late.length) read.append(h("p", { class: "tiny faint" }, `Not in this search: ${late.join(", ")}. Search again to include ${late.length === 1 ? "it" : "them"}.`));

R3 ("Untitled" on a card still loading) stays open and optional.

Not checked: browser rendering, screen reader, performance (00), 08's test results. The cancellation paths are from code.
