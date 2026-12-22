# P1 evaluation pairs: validation of the pilot set and a multilingual expansion

Owner: 01 cinema-research. Date: 2026-12-22. Status: **In progress** (validation done by 01; "Actual retrieval"
columns wait for 03; independent re-check by 00/09 not done). Movies only. Not a frozen benchmark: 09 freezes it.

Claim labels: **[M] Measured** (command in §7), **[S] Sourced** (page fetched 2026-12-22, quote given),
**[E] Estimate**, **[U] Unverified**. "WD" = Wikidata, live SPARQL endpoint, queried 2026-12-22. "WP" = English
Wikipedia article, fetched via the MediaWiki API 2026-12-22. "ov" = TMDB overview length in characters.
"Pool" = narrative pool (runtime > 40, not adult, not genre 99, ov ≥ 150; `video = 1` excluded per ADR 0002).

## 0. Summary

- All 33 pilot items (20 remakes, 3 influence, 10 negatives) resolve to one TMDB id each [M]. Ghilli's year is 2004
  per TMDB `release_date` [M]; this closes a P0 "Unverified".
- **The snapshot holds Wikidata QIDs only, no Wikidata claims** (`external_ids` has `wikidata_id`; no P144/P4969
  table) [M]. All relation evidence below therefore comes from live WD or WP, not from the DB.
- 13 of 20 remake pairs have a direct WD film-to-film link (P144 and/or P4969) [M]. The other 7 (Drishya, Drushyam,
  Hera Pheri, Kabir Singh, Wanted, Ghilli, and Dharmayuddhaya if added) have none; all 7 are Indian; each is backed by
  a WP lead sentence [S]. **WD under-covers Indian remakes**, so a WD-only benchmark would be biased against them.
- None of the 3 influence cases has a WD P941 "inspired by" claim [M]. Evidence is WP prose only [S].
- No WD P144/P4969/P941/P5059 link exists between the two members of any hard-negative pair [M]. That is absence of
  evidence in WD and a few WP pages, not proof of independence. Status: **checked, no link found**.
- **Corrections needed** (detail in §4): two remake pairs (P7, P15) and one negative (N5) have an overview under
  150 chars, so a partner is outside the pool; Dharmayuddhaya and Singam → Singham should be added; N7's Singham has
  its own source film (Singam) that must count as a positive; I3 must use the Tamil Ghajini; in 03's list,
  *The Girl with the Dragon Tattoo* (2009 → 2011) is a same-novel adaptation, not a remake, and 9 of 27 pairs have a
  side under 150 chars.
- **Copied overviews (added 2026-12-22, P1S).** 2 of the 179 encoded pairs have the same or near-same TMDB overview
  text [M]: X31 (identical) and 03's *Shall We Dance?* 11239 → 4380 (one job title differs). Rule 6 in §1 takes them
  out of recall metrics; they are reported in a separate "copied overview" stratum.
- Expansion (§6): live WD gives **1,653 directed film-to-film links with both films in the snapshot**, of which
  **1,495 are P144/P4969** and **241 involve an Indian language** [M]. Only **1 P941 link** has an Indian-language
  side [M]. Candidates are listed, not validated.

## 1. Evaluation protocol (what "expected behaviour" means)

| Class | Query | Expected | Pass/fail? |
|---|---|---|---|
| R remake | overview of each side, both directions, against the pool | partner in top-10 (k to be fixed by 09) | yes: Recall@10, MRR |
| I influence | same | rank recorded; **no pass/fail on retrieval**. Text alone may at most support "structural similarity" or "shared trope"; "possible creative influence" only with the sourced fact attached | label check only |
| N hard negative | same | partner **not** in top-10; also report its score vs the R score distribution | yes: false-positive rate |

Rules that apply to every row: (1) index overview text only, or report results with and without titles (several
pairs share a title); (2) a known remake of either side is a positive, never a false positive for an N query;
(3) chains are graphs: all members are positives with each other, but report chain pairs as one stratum so one film
(Drishyam) does not dominate; (4) **a remake retrieved does not show the system detects uncredited influence**:
remakes keep premise and character set, influence usually keeps neither; (5) all overviews are TMDB English text,
often written by contributors from one language community; Indian overviews are short [M: P0 audit], so cultural
detail is lost and trope-level matches are inflated; (6) **copied overviews are excluded from recall** (below).

**Rule 6: copied-overview pairs (added 2026-12-22, P1S).** TMDB contributors sometimes paste one film's overview into
a remake or another adaptation. Such a pair is found by any retriever, so it tests nothing. Criterion, computed on the
TMDB `overview` of both films:

- `n(x)` = NFC, CR and NBSP to space, collapse whitespace, trim (02's `norm()`, the basis of `text_md5`).
- `l(x)` = `n(x)` NFKC-normalised, casefolded, every non-word non-space character replaced by a space, whitespace
  collapsed.
- **identical_overview**: `md5(n(a)) == md5(n(b))` (same `text_md5`).
- **near_identical_overview**: not identical, and Python `difflib.SequenceMatcher(None, l(a), l(b),
  autojunk=False).ratio() >= 0.90`.

Either tag: keep the relation as it is (it is still a remake or remake candidate, and still a positive under rule 2
for other queries and chains), but **drop the pair from Recall@k / MRR and from the false-positive rate**, and report
its rank in a separate "copied overview" stratum. If such a pair were a hard negative, it is not a valid negative and
must be replaced. The 0.90 threshold is set on the gap in the current set: highest ratios are 1.000, 0.973, then 0.715
(a same-source *Devdas* pair with different text) [M]. It is not tuned on a larger set [U]; 09 may re-check it
when freezing `sfb-v1`. Chains: the other members of a chain stay in recall; only the copied edge is dropped.

## 2. Remake pairs (R)

### 2a. Identity and evidence

| # | Source → derivative | tmdb_ids | QIDs | ov (chars) | Evidence for the relation | Type |
|---|---|---|---|---|---|---|
| P1 | Drishyam (ml 2013) → Drishya (kn 2014) | 244049 → 328370 | Q15401703 → Q17052094 | 176 / 168 | WD: none [M]. WP *Drishya*: "It is a remake of the 2013 Malayalam film Drishyam" [S] | official remake |
| P2 | Drishyam (ml) → Drushyam (te 2014) | 244049 → 279450 | → Q16248158 | 176 / 194 | WD: none [M]. WP *Drushyam*: "A remake of the 2013 Malayalam film Drishyam"; rights acquired [S] | official remake |
| P3 | Drishyam (ml) → Papanasam (ta 2015) | 244049 → 330421 | → Q18129183 | 176 / 208 | WD: Q15401703 P4969 Q18129183 [M] | official remake |
| P4 | Drishyam (ml) → Drishyam (hi 2015) | 244049 → 352173 | → Q19824636 | 176 / 194 | WD: Q19824636 P144 Q15401703 [M] | official remake |
| P5 | Drishyam (ml) → Sheep Without a Shepherd (zh 2019) | 244049 → 652783 | → Q79325356 | 176 / 343 | WD: P144 and P4969 [M] | remake |
| P5b *(add)* | Drishyam (ml) → Dharmayuddhaya (si 2017) | 244049 → 506576 | → Q30647147 | 176 / 704 | WD: none [M]. WP: "a shot-for-shot remake of the Indian Malayalam-language film Drishyam (2013)" [S] | remake |
| P6 | Manichitrathazhu (ml 1993) → Bhool Bhulaiyaa (hi 2007) | 84368 → 19025 | Q3530081 → Q3764588 | 372 / 319 | WD: P144 [M] | official remake |
| P7 | Ramji Rao Speaking (ml 1989) → Hera Pheri (hi 2000) | 150768 → 21614 | Q13114403 → Q5732486 | **123** / 159 | WD: none [M]. WP: "a remake of 1989 Malayalam film Ramji Rao Speaking which itself was inspired by the 1971 American TV film See The Man Run" [S] | official remake (source itself influenced) |
| P8 | Arjun Reddy (te 2017) → Kabir Singh (hi 2019) | 473234 → 577328 | Q28419404 → Q58411760 | 170 / 154 | WD: none [M]. WP: "A remake of Vanga's own Telugu film Arjun Reddy (2017)" [S] | remake, same director |
| P9 | Pokiri (te 2006) → Wanted (hi 2009) | 23381 → 22717 | Q3630260 → Q2622347 | 326 / 257 | WD: none [M]. WP: "A remake of the Telugu film Pokiri (2006)" [S] | official remake |
| P10 | Vikramarkudu (te 2006) → Rowdy Rathore (hi 2012) | 40909 → 102632 | Q7929598 → Q7371867 | 170 / 152 | WD: P144 [M] | official remake |
| P11 | Okkadu (te 2003) → Ghilli (ta 2004) | 94965 → 63647 | Q3524809 → Q3104859 | 298 / 313 | WD: none [M]. WP: "It is a remake of the Telugu film Okkadu (2003)… with few changes made to the story" [S] | official remake (rights procured, WP) |
| P12 | Ghajini (ta 2005) → Ghajini (hi 2008) | 69636 → 14070 | Q2737320 → Q531340 | 281 / 192 | WD: P144 [M] | remake, same director |
| P13 | Vikram Vedha (ta 2017) → Vikram Vedha (hi 2022) | 432139 → 851783 | Q27963176 → Q110550806 | 218 / 336 | WD: P144 [M] | remake, same directors |
| P14 | Infernal Affairs (cn 2002) → The Departed (en 2006) | 10775 → 1422 | Q714057 → Q172975 | 311 / 319 | WD: P144 and P4969 [M] | official remake |
| P15 | Seven Samurai (ja 1954) → The Magnificent Seven (en 1960) | 346 → 966 | Q189540 → Q19069 | 261 / **88** | WD: P144 and P4969 [M]; WD also links the 2016 film 333484 (ov 472) [M] | official remake |
| P16 | Yojimbo (ja 1961) → A Fistful of Dollars (it 1964) | 11878 → 391 | Q20475 → Q76479 | 414 / 399 | WD: P144 and P4969 [M]; both also P144 *Red Harvest* (Q1935469, Hammett novel) [M]. Unlicensed; lawsuit settled (P0, WP *A Fistful of Dollars* [S]) | unlicensed remake; partial shared source |
| P17 | Ring (ja 1998) → The Ring (en 2002) | 2671 → 565 | Q531328 → Q212804 | 200 / 356 | WD: P144 and P4969; both also P144 novel *Ring* (Q1344207) [M] | remake + same novel |
| P18 | Open Your Eyes (es 1997) → Vanilla Sky (en 2001) | 1902 → 1903 | Q1136400 → Q110278 | 274 / 303 | WD: P144 and P4969 [M] | official remake |
| P19 | La Famille Bélier (fr 2014) → CODA (en 2021) | 304410 → 776503 | Q18214711 → Q104686893 | 378 / 234 | WD: P144 [M] | official remake |
| P20 | Let the Right One In (sv 2008) → Let Me In (en 2010) | 13310 → 41402 | Q144756 → Q264869 | 273 / 173 | WD: P144 and P4969; both also P144 novel (Q628410) [M] | remake + same novel |
| P21 *(add)* | Singam (ta 2010) → Singham (hi 2011) | 62756 → 70590 | Q3072954 → Q905129 | 522 / 174 | WD: none [M]. WP *Singham*: "A remake of the 2010 Tamil film Singam by Hari" [S] | official remake |

All ids: one row each in `movies`, all `video = 0`, `adult = 0`, runtime > 40 [M]. Year and language as in TMDB.

### 2b. Expected behaviour, limits, actual results

| # | Expected | Limitations / notes | Actual retrieval (03 fills) | Verdict |
|---|---|---|---|---|
| P1-P5b | each pair in top-10; all chain members mutual positives | One chain = 6 pairs; score as one stratum. P4 shares the title "Drishyam" (title leak if titles indexed). Overviews all distinct [M]. WP also reports the original "said to be inspired by" the novel *The Devotion of Suspect X* [S], so the chain is not a pure film-only origin | | keep; add P5b |
| P6 | in top-10 | Bhool Bhulaiyaa is comedy-horror vs psychological thriller-drama; tone shift is a good stress case. Also WD-linked to Chandramukhi (ta) and Apthamitra (kn), Rajmohol (bn) [M] | | keep |
| P7 | in top-10 | **Source ov 123 < 150, outside pool.** Move to a "short overview" stratum or add a pool exception | | keep, restratify |
| P8 | in top-10 | Same director; Hindi ov 154 is borderline | | keep |
| P9 | in top-10 | — | | keep |
| P10 | in top-10 | Derivative ov 152, borderline | | keep |
| P11 | in top-10 | Overviews share the word "Kabaddi" [M]: one rare-word lexical hook | | keep |
| P12 | in top-10 | Same title (title leak); same director; Hindi version also claimed influence-free by Aamir Khan (see I3) | | keep |
| P13 | in top-10 | **Overviews share character names "Vikram", "Vedha" and the title** [M]: trivial for BM25. Report as "easy" | | keep, flag easy |
| P14 | in top-10 | Setting fully changed (Hong Kong → Boston); good cross-culture test | | keep |
| P15 | in top-10 | **Derivative ov 88 < 150, outside pool.** Keep in short-overview stratum; add 346 → 333484 (2016, ov 472, WD-linked [M]) to the main set | | correct (add 2016) |
| P16 | in top-10 | Also shares a source novel (WD), so it is not a pure film-to-film case; unlicensed | | keep |
| P17, P20 | in top-10 | Same-novel source too (WD); similarity could come via the novel | | keep, tag "also same-source" |
| P18, P19 | in top-10 | — | | keep |
| P21 | in top-10 | New. Needed because N7 uses Singham | | add |

## 3. Influence cases (I)

| # | Pair | tmdb_ids | ov | Evidence | Type | Expected | Limitations | Actual (03) |
|---|---|---|---|---|---|---|---|---|
| I1 | The Godfather (en 1972) → Nayakan (ta 1987) | 238 → 29971 (Q47703 → Q3181879) | 307 / **136** | WD: no P941/P144 [M]. WP *Nayakan*: "loosely based on the life of the Bombay underworld don Varadarajan Mudaliar and the American film The Godfather (1972)" [S] | documented influence (also real-life source) | rank recorded; label at most "structural similarity" from text; "possible creative influence" only with the WP quote attached | Nayakan ov < 150, outside pool. Mixed sources (real person + film) | |
| I2 | The Godfather → Sarkar (hi 2005) | 238 → 20968 (→ Q717788) | 307 / 169 | WD: none [M]. WP *Sarkar*: "An unofficial remake of The Godfather"; director "deeply influenced by" it, "which he mentions in the opening credits" [S] | documented influence / acknowledged unofficial remake | same as I1; may be retrievable because premise is close | Strongest of the three; borderline remake | |
| I3 | Memento (en 2000) → Ghajini (ta 2005) | 77 → 69636 (Q190525 → Q2737320) | 371 / 281 | WD: none [M]. WP *Ghajini (2005)*: "The film's story takes inspiration from… Memento (2000) and the 1951 film Happy Go Lovely"; Murugadoss: "I had written half the story of Ghajini when I saw Memento" [S] | documented influence, **contested** in degree | rank recorded; output must show both statements | Use the Tamil film. For the Hindi remake (14070) WP quotes Aamir Khan: "Ghajini is not a remake or even slightly inspired by Memento" [S]; treat 77 ↔ 14070 as contested, transitive only | |

## 4. Hard negatives (N)

Check done for every pair [M]: no P144/P4969/P941/P5059 claim on either QID points to the other. Extra WP checks
where fetched [S]. "Known positives" lists remakes WD links to one side; these must be excluded when scoring N.

| # | Pair | tmdb_ids | ov | Checks beyond WD | Type | Known positives to exclude | Expected | Limitations | Actual (03) |
|---|---|---|---|---|---|---|---|---|---|
| N1 | Death Wish (1974) / Gladiator (2000) | 13939 / 98 | 169 / 283 | WP *Gladiator* lists influences One Flew Over the Cuckoo's Nest, La Dolce Vita, The Conformist; no Death Wish [S] | unrelated, trope-sharing (revenge) | Death Wish 2018 (395990, WD P4969) | out of top-10 | Different genre/era; may be too easy | |
| N2 | The Bourne Identity (2002) / Total Recall (1990) | 2501 / 861 | 363 / 299 | WD: different sources (novel Q592078 vs short story Q1811390) [M] | unrelated (different sources), amnesiac agent | Total Recall 2012 (64635, WD P4969) | out | Good hard case | |
| N3 | The Shawshank Redemption (1994) / Escape from Alcatraz (1979) | 278 / 10734 | 392 / 256 | WD: different source books [M]. WP *Escape from Alcatraz* cites The Great Escape as scene inspiration, not Shawshank (which is later) [S] | unrelated, prison escape | — | out | Also in 03's negatives | |
| N4 | Air Force One (1997) / Non-Stop (2014) | 9772 / 225574 | 277 / 308 | WP *Non-Stop* extract: no mention of Air Force One [S] | unrelated, aircraft threat | — | out | — | |
| N5 | Titanic (1997) / The Poseidon Adventure (1972) | 597 / 551 | 360 / **86** | WD: Poseidon P144 its novel (Q1821318) [M] | unrelated, ship disaster | — | out | **Poseidon ov 86, outside pool**: the test is vacuous in the main pool. Replace or move to short stratum | |
| N6 | Rocky (1976) / Chak De! India (hi 2007) | 1366 / 14163 | 284 / 362 | WP *Chak De!*: script inspired by the 2002 Commonwealth Games women's hockey win; no Rocky mention [S] | unrelated, underdog sport | — | out | Cross-language negative (useful) | |
| N7 | Dirty Harry (1971) / Singham (hi 2011) | 984 / 70590 | 196 / 174 | WP *Singham*: remake of Singam (2010) [S]; no Dirty Harry link in WD [M] | unrelated, tough cop | **Singam (62756)** for Singham | out | Without P21, retrieving Singam would wrongly count as noise or be missed | |
| N8 | Jaws (1975) / Anaconda (1997) | 578 / 9360 | 248 / 161 | WD only | unrelated, creature hunts group | Anaconda 2025 (1234731, WD P4969) | out | — | |
| N9 | Freaky Friday (2003) / Your Name. (ja 2016) | 10330 / 372058 | 287 / 279 | WP *Your Name*: Shinkai cites Interstellar; no Freaky Friday mention [S] | unrelated (FF based on novel Q2558373 [M]), body swap | — | out | Animation vs live action | |
| N10 | The Conjuring (2013) / Bhoot (hi 2003) | 138843 / 107937 | 236 / 240 | WP *Bhoot*: "a remake of Raat in some sense", The Exorcist "a huge influence" [S]; Bhoot predates The Conjuring | unrelated, haunting | Raat (1992) is a loose positive for Bhoot (tmdb id not resolved [U]) | out | Cross-language negative | |

## 5. Cross-check of 03's pilot list (`experiments/retrieval/p0/pilot_pairs.py`, read only)

03 uses 27 positives and 5 negatives; 13 positives overlap with §2 [M]. Findings [M] unless marked:

| Issue | Pairs (tmdb_ids) | Action for 03/09 |
|---|---|---|
| **Not a remake: same-novel adaptation.** WD: both P144 the Larsson novel (Q678288), no film-to-film link. WP 2011 film: "It is based on the 2005 novel" [S] | 15472 → 65754 | Move to a "same source" class; drop from remake recall |
| WD has no film-to-film link; both films P144 Krabbé's *The Golden Egg* (Q2428779). WP: "a remake of Sluizer's 1988… film" [S] | 8740 → 1644 | Keep as remake (WP), tag same-source |
| No WD link; WP-backed [S] | 11239 → 4380 ("A remake of the 1996 Japanese film"); 587030 → 965606 ("a remake of the 2019 Tamil film Kaithi") | Keep |
| **Near-identical overviews** (rule 6): 11239 → 4380 ratio 0.973; the texts differ only in "A bored accountant" vs "A bored estate lawyer" [M] | 11239 → 4380 | Keep as remake; tag `near_identical_overview`; exclude from recall, report separately |
| WD-linked (P144/P4969) | 10775→1422, 2671→565, 13310→41402, 11878→391, 432139→851783, 346→966, 1902→1903, 11838→1970, 8329→13812, 26610→320, 670→87516, 69636→14070, 158773→73582, 84368→19025, 84368→53122, 77338→440472, 4484→11000, 18079→14198, 47848→9475, 244049→330421, 244049→352173 | Keep |
| WP-backed, no WD | 473234→577328, 23381→22717 | Keep |
| **A side has ov < 150 (outside pool)** | 8740→1644 (86), 8329→13812 (148), 26610→320 (149), 670→87516 (123), 84368→53122 (112), 18079→14198 (118), 47848→9475 (95), 587030→965606 (119), 346→966 (88) | 9 of 27: report separately or retrieval numbers mix two regimes |
| Negatives: no WD link between members | all 5 | Keep; still [U] beyond WD |

## 6. Expansion candidates (multilingual and Indian). Candidates only, not validated

### 6a. What the data can give [M]

| Count | Value |
|---|---|
| WD film-to-film links with a TMDB movie id (P4947) on both ends: P144 / P4969 / P941 rows | 1,626 / 629 / 161 |
| Distinct directed (derivative, source) TMDB pairs, all three properties | 1,810 |
| … both films present in the snapshot | 1,653 (157 missing) |
| … WD's P4947 disagrees with the snapshot's `wikidata_id` | 40 (exclude) |
| Remake-type (P144 or P4969) / P941-only | 1,495 / 158 |
| Remake-type, cross-language | 837 |
| Remake-type, both films in pool | 827 |
| Remake-type with an Indian-language side (hi ta te ml kn bn mr pa gu or as) | 241 |
| … both sides Indian / both Indian and cross-language | 138 / 126 |
| … QID-consistent and both in pool / of which both Indian and cross-language | 132 / 71 |
| Remake-type derivatives by language (QID-consistent): hi / ta / te / kn / bn / ml | 99 / 41 / 28 / 14 / 16 / 3 |
| P941 links with an Indian-language side | **1** (Baby's Day Out → Sisindri) |
| Data errors: derivative released before source / self-pairs | 14 / 6 |
| Remake-type links whose two overviews are identical text | 5 of 1,455 |
| Same non-film source (P144 → a work with no P4947): groups with ≥ 2 snapshot films / pairs / groups with an Indian film | 2,128 / 24,142 / 104 |
| TMDB "remake"-family keywords (9714, 315841, 325286, 337284), films: hi / ta / te / ml / kn / bn / mr; all languages | 108 / 65 / 42 / 11 / 9 / 4 / 1; 1,415 (keyword does not name the source film) |

Caveats [M unless marked]: (1) film-to-film P144 is not always a remake: it includes making-of documentaries
(e.g. *6-18-67* ← *Mackenna's Gold*), parodies and inverted claims (*Little Nicholas* 2009 ← *The Little Prince*
2015; *Sagara Sangamam* 1983 ← *Kamaladalam* 1992). Share of non-remakes is **[U]**; every candidate needs a WP check.
(2) the "non-film source" filter is imperfect: *The Invisible Guest* (Q28114432) and *Miss Granny* (Q15708907)
are films whose WD items lack P4947 [M], so film-to-film counts are lower bounds. (3) TMDB copies overviews across
same-novel adaptations: 13 *Oliver Twist* records share one overview, 10 *Les Misérables* records share one [M].
Same-source pairs must be de-duplicated on overview text or they leak; rule 6 (§1) gives the criterion. (4) Malayalam is the most-remade source
language in our pilot but has only 3 WD-linked derivatives [M]; WD coverage is uneven by language. (5) *Naache
Mayuri* is tagged `en` in TMDB though WD links it from a Telugu film; probably a Hindi film (general knowledge, [U]).

### 6b. Indian cross-language remake candidates (test: **remake detection**)

All: WD link [M], QID-consistent, both in pool, derivative not earlier than source. Format: tmdb_id title (lang year, ov).

| # | Source | Derivative | WD | Note |
|---|---|---|---|---|
| X1 | 595165 Chhadmabeshi (bn 1971, 263) | 21459 Chupke Chupke (hi 1975, 189) | P144 | bn → hi |
| X2 | 407984 Ramudu Bheemudu (te 1964, 188) | 306370 Ram Aur Shyam (hi 1967, 751) | P144 | twins plot |
| X3 | 262331 Kalyana Parisu (ta 1959, 596) | 308230 Nazrana (hi 1961, 907) | P144 | chain with X4 |
| X4 | 262331 Kalyana Parisu | 319782 Pelli Kanuka (te 1960, 939) | P144 | siblings X3/X4 |
| X5 | 304281 Munthanai Mudichu (ta 1983, 194) | 463321 Masterji (hi 1985, 178) | P144+P4969 | also → 891095 Halli Meshtru (kn 1992) |
| X6 | 37941 Vinnaithaandi Varuvaayaa (ta 2010, 151) | 91310 Ekk Deewana Tha (hi 2012, 524) | P144 | same director [U] |
| X7 | 146671 Mouna Guru (ta 2011, 200) | 404579 Akira (hi 2016, 162) | P144 | gender-swapped lead [U] |
| X8 | 242911 Stalin (te 2006, 272) | 244237 Jai Ho (hi 2014, 219) | P144 | |
| X9 | 73583 Ready (te 2008, 299) | 65946 Ready (hi 2011, 298) | P144 | same title; chain → 423343 Raam (kn), 69511 Uthama Puthiran (ta) |
| X10 | 485789 Bhaagamathie (te 2018, 419) | 702550 Durgamati (hi 2020, 313) | P144 | |
| X11 | 277953 Postmortem (ml 1982, 178) | 537571 Tahqiqaat (hi 1993, 164) | P144 | |
| X12 | 676792 Forensic (ml 2020, 181) | 915867 Forensic (hi 2022, 174) | P144 | same title |
| X13 | 706872 Drishyam 2 (ml 2021, 230) | 1029827 Drishyam 2 (hi 2022, 222) | P144 | sequel chain |
| X14 | 20453 3 Idiots (hi 2009, 483) | 69537 Nanban (ta 2012, 207) | P144 | hi → ta |
| X15 | 44425 Dabangg (hi 2010, 200) | 78847 Osthe (ta 2011, 200) | P144 | |
| X16 | 38022 Amar Akbar Anthony (hi 1977, 181) | 66325 Shankar Salim Simon (ta 1978, 194) | P144 | also → 331543 Ram Robert Rahim (te) |
| X17 | 158773 Bodyguard (ml 2010, 178) | 58723 Kaavalan (ta 2011, 207) | P144 | chain with pilot (hi) + 1512165 (kn), 86719 (te) |
| X18 | 135212 Salt N' Pepper (ml 2011, 190) | 270781 Un Samayal Arayil (ta 2014, 193) | P144 | |
| X19 | 372297 Charlie (ml 2015, 178) | 751858 Maara (ta 2021, 167) | P144 | |
| X20 | 31626 Bommarillu (te 2006, 409) | 63813 Santosh Subramaniam (ta 2008, 233) | P144 | also → 787261 Bhalobasa Bhalobasa (bn) |
| X21 | 82322 Varsham (te 2004, 197) | 63822 Mazhai (ta 2005, 467) | P144 | |
| X22 | 69504 Vettai (ta 2012, 185) | 204395 Tadakha (te 2013, 305) | P144 | |
| X23 | 240214 Thenkasipattanam (ml 2000, 192) | 66520 Hanuman Junction (te 2001, 192) | P144 | |
| X24 | 84368 Manichitrathazhu (ml 1993, 372) | 282554 Apthamitra (kn 2004, 311) | P144 | extends P6 chain; also 609956 Rajmohol (bn) |
| X25 | 49029 Saamy (ta 2003, 184) | 1499044 Ayya (kn 2005, 175) | P144 | |
| X26 | 297125 Poojai (ta 2014, 236) | 512866 Anjaniputra (kn 2017, 294) | P144 | |
| X27 | 31629 Arundhati (te 2009, 193) | 407675 Arundhati (bn 2014, 272) | P144 | same title |
| X28 | 80880 Aarya (te 2004, 223) | 912021 Badha (bn 2005, 769) | P144 | also → 69512 Kutty (ta), 1095950 Pagala Premi (or) |
| X29 | 40909 Vikramarkudu (te 2006, 170) | 961133 Bikram Singha (bn 2012, 813) | P144 | extends P10 chain |
| X30 | 378227 Natsamrat (mr 2016, 227) | 699966 Natsamrat (gu 2018, 400) | P144 | mr → gu |
| X31 | 369865 Chhello Divas (gu 2015, 224) | 496635 Days of Tafree (hi 2016, 224) | P144 | gu → hi. **Overviews identical** (same `text_md5`; both begin "The movie revolves around the lives of eight friends…") [M]. Tag `identical_overview`; keep as remake candidate, exclude from recall (rule 6) |

### 6c. International ↔ Indian and international cross-language (test: **remake detection**)

| # | Source | Derivative | WD |
|---|---|---|---|
| Y1 | 411088 The Invisible Guest (es 2017, 195) | 581361 Badla (hi 2019, 206) | P144+P4969 |
| Y2 | 411088 The Invisible Guest | 607310 Evaru (te 2019, 286) | P144+P4969 (Badla/Evaru = sibling pair) |
| Y3 | 79070 Sleepless Night (fr 2011, 200) | 363178 Thoongaavanam (ta 2015, 206) | P144+P4969; also → 1014390 Bloody Daddy (hi) |
| Y4 | 77338 The Intouchables (fr 2011, 154) | 369925 Oopiri (te 2016, 190) | P144; sibling of 03's The Upside |
| Y5 | 13 Forrest Gump (en 1994, 238) | 601635 Laal Singh Chaddha (hi 2022, 316) | P144 |
| Y6 | 313108 Ode to My Father (ko 2014, 184) | 569594 Bharat (hi 2019, 214) | P144 |
| Y7 | 12102 Kramer vs. Kramer (en 1979, 242) | 16894 Akele Hum Akele Tum (hi 1995, 396) | P144+P4969 |
| Y8 | 1824 50 First Dates (en 2004, 361) | 308279 Ormayundo Ee Mukham (ml 2014, 153) | P4969 |
| Y9 | 244049 Drishyam (ml 2013) | 1699756 Ayah, Aku Mau Cerita.... (id 2026, 194) | P144 |
| Y10 | 79660 3 (ta 2012, 194) | 375784 Delibal (tr 2015, 464) | P144 |
| Y11 | 3782 Ikiru (ja 1952, 179) | 760099 Living (en 2022, 409) | P144+P4969 |
| Y12 | 348678 A Man Called Ove (sv 2015, 333) | 937278 A Man Called Otto (en 2022, 208) | P144+P4969 |
| Y13 | 25376 The Secret in Their Eyes (es 2009, 275) | 290751 Secret in Their Eyes (en 2015, 196) | P144+P4969 |
| Y14 | 4552 A Tale of Two Sisters (ko 2003, 259) | 14254 The Uninvited (en 2009, 342) | P144+P4969 |
| Y15 | 144 Wings of Desire (de 1987, 422) | 795 City of Angels (en 1998, 304) | P144+P4969 |
| Y16 | 204 The Wages of Fear (fr 1953, 223) | 38985 Sorcerer (en 1977, 313) | P144+P4969 |
| Y17 | 252822 In Order of Disappearance (no 2014, 366) | 438650 Cold Pursuit (en 2019, 375) | P144+P4969 |
| Y18 | 8265 Welcome to the Sticks (fr 2008, 483) | 48415 Welcome to the South (it 2010, 366) | P144 (non-English target) |

### 6d. Same-source, not film-to-film (test: **"shared source" labelling**, not influence)

Groups of films whose P144 points to the same non-film work [M]; pairs inside a group must be labelled "shared
source", never influence between the films. De-duplicate identical overviews first.

| Source (QID) | Indian-language members (tmdb_id) | Other members (examples) |
|---|---|---|
| *Devdas*, novel (Q11169650) | 848451 bn 1935, 320262 hi 1936, 306373 te 1953, 136627 hi 1955, 1230713 bn 1979, 685057 bn 1982, 1115734 ml 1989, 15917 hi 2002, 15977 Dev.D hi 2009 | — |
| *Macbeth* (Q130283) | 21265 Maqbool hi 2003, 413637 Veeram ml 2017 | 3777 Throne of Blood ja 1957, 96171 Men of Respect en 1990 |
| *Othello* (Q26833) | 14705 Omkara hi 2006, 285259 Kaliyattam ml 1997 | 11065 O en 2001 |
| *Hamlet* (Q41567) | 280795 Haider hi 2014, 401948 Karmayogi ml 2012 | 10549 Hamlet en 1996 |
| *Twelve Angry Men*, story (Q13709586) | 55658 Ek Ruka Hua Faisla hi 1986, 272676 Vaaimai ta 2016 | 389 12 Angry Men en 1957, 20714 12 ru 2007 |
| *The Count of Monte Cristo*, novel (Q191838) | 277952 Padayottam ml 1982, 262408 Vanjikottai Valiban ta 1958, 279299 Veta te 1986 | 11362 en 2002 |
| *Cyrano de Bergerac*, play (Q1048916) | 49031 Duet ta 1994 (ov 84, outside pool) | 11584 Roxanne en 1987 |

### 6e. Influence candidates (test: **influence labelling**; retrieval not expected)

WD P941 is too sparse for an Indian influence set (1 link) [M]. Candidates from WD P941 (international) [M] and WP
prose (Indian) [S]; all need 01 review before use:

| # | Pair | Basis |
|---|---|---|
| Z1 | 9323 Ghost in the Shell (ja 1995) → 603 The Matrix (1999) | WD P941 |
| Z2 | 103 Taxi Driver (1976) and 262 The King of Comedy (1982) → 475557 Joker (2019) | WD P941 |
| Z3 | 4917 A Boy and His Dog (1975) → 8810 Mad Max 2 (1981) | WD P941 |
| Z4 | 829 Chinatown (1974) → 414906 The Batman (2022) | WD P941 (tests that influence ≠ narrative similarity) |
| Z5 | Raat (1992) → 107937 Bhoot (hi 2003) | WP *Bhoot*: "a remake of Raat in some sense" [S]; Raat tmdb_id not resolved [U] |
| Z6 | See the Man Run (1971 TV film) → 150768 Ramji Rao Speaking | WP *Hera Pheri* [S]; TV film presence in snapshot not checked [U] |
| — | I1, I2, I3 (§3) | WP |

### 6f. Hard negatives for the multilingual set (test: **trope false positives**). Planned, none proposed yet

Not hand-picked, to avoid unverified pairs. Proposed procedure [E]: for each X/Y positive, take same-language,
same-primary-genre films from the pool that rank high on the current retriever but have no WD link, no remake
keyword and no shared P144 source with the query; 01 then checks both WP articles and keeps pairs with no stated
relation. Target ≥ 1 negative per positive, stratified by language.

## 7. Commands (all read-only on the DB)

```bash
# DB tables: no Wikidata claims, only QIDs
sqlite3 -readonly ../cinematic-universe/data/tmdb/cinematic.sqlite ".tables" ".schema external_ids"
# Resolve pilot items (abridged; full id list in §2-4)
sqlite3 -readonly .../cinematic.sqlite "select m.tmdb_id,m.title,m.original_language,substr(m.release_date,1,4),
  m.vote_count,length(m.overview),m.runtime,m.adult,m.video,e.wikidata_id
  from movies m left join external_ids e on e.tmdb_id=m.tmdb_id where m.tmdb_id in (...);"
# Remake keywords
sqlite3 -readonly .../cinematic.sqlite "select keyword_id,name from keywords where name like '%remake%' ...;"
sqlite3 -readonly .../cinematic.sqlite "select m.original_language,count(distinct m.tmdb_id) from movies m
  join movie_keywords k using(tmdb_id) where k.keyword_id in (9714,325286,337284,315841) group by 1;"
```

```bash
# Rule 6 check (P1S, 2026-12-22): all 179 pairs in 02's data/corpus/proof-s5000/pairs.csv, overviews read with
# sqlite3.connect("file:.../cinematic.sqlite?mode=ro", uri=True); n(), l() and the ratio as defined in §1.
# Output: X31 exact (ratio 1.000); 11239->4380 near (0.973); next 0.715, 0.592, 0.590, 0.580. 02's same_overview
# column (exact md5) flags only X31.
```

SPARQL (POST to `https://query.wikidata.org/sparql` with curl; Python's TLS store fails on the proxy, so scripts
call curl). Pilot claims:
`SELECT ?s ?p ?o ?otmdb WHERE { VALUES ?s { <pilot QIDs> } VALUES ?p { wdt:P144 wdt:P4969 wdt:P941 wdt:P5059 } ?s ?p ?o . OPTIONAL { ?o wdt:P4947 ?otmdb } }`
→ 86 rows. Film-to-film links, one query per property:
`SELECT ?a ?ta ?b ?tb WHERE { ?a wdt:P144 ?b . ?a wdt:P4947 ?ta . ?b wdt:P4947 ?tb . }` (P941 likewise;
P4969 as `?b wdt:P4969 ?a`). Same-source: `SELECT ?a ?ta ?s WHERE { ?a wdt:P4947 ?ta . ?a wdt:P144 ?s . }`
(18,312 rows after dropping targets that are themselves film items with P4947). Joins to the snapshot used
`sqlite3.connect("file:...cinematic.sqlite?mode=ro", uri=True)`. Pool flag = runtime > 40, adult = 0, video = 0,
no genre 99, ov ≥ 150. WP extracts: `api.php?action=query&prop=extracts&explaintext=1&redirects=1`, quoted
sentences found by keyword grep. Scripts and CSVs were in the session scratchpad only (not committed, no data in git).

Not checked: WP pages for P3-P6, P10, P12-P20 were checked in P0, not re-fetched (WD now covers them). TMDB credits
("Original Story") not used. Wikidata snapshot date = live on 2026-12-22, not the TMDB snapshot date.
