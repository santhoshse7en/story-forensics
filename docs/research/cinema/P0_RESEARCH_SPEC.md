# P0 cinema research spec: what "narrative similarity" means for Story Forensics

Owner: 01 cinema-research. Status: **Planned** (research spec, nothing implemented). Date: 2026-12-22.
Claim labels: **Sourced** (citation given; web pages retrieved 2026-12-22), **Canonical** (standard published work
cited from general knowledge, not re-read for this spec), **Estimate**, **Unverified**.

Data reality (from `docs/PHASE0_AUDIT.md` §2-3): the only story text is a TMDB English overview, ~266 chars on
average (2-4 sentences), promotional, usually without endings or twists. Wikipedia plot sections are the candidate
second source. Everything below is written for that constraint.

## 1. Methods survey (short)

| Approach | Core idea | Use for us | Weakness |
|---|---|---|---|
| Fabula / syuzhet (Russian Formalism; Genette 1972, *Discours du récit*, Eng. 1980 *Narrative Discourse*) **Canonical** | Story events in chronological order (fabula) vs how they are told (syuzhet/discourse) | Compare fabula only. A synopsis is a third retelling, so syuzhet (order, point of view, structure) is invisible | Discourse-level copying cannot be seen in our data |
| Propp, *Morphology of the Folktale* (1928; Eng. 1958) **Canonical** | 31 functions in fixed order, 7 character roles (hero, villain, donor, helper…) | Role vocabulary for relationship configurations | Built for one corpus (Russian wonder tales); most films match many functions, so matches are weak evidence |
| Story grammars (Rumelhart 1975 "Notes on a schema for stories"; Mandler & Johnson 1977; Thorndyke 1977) **Canonical** | Setting → episode → goal → attempt → outcome | Element schema for extraction (setting, goal, obstacle, outcome) | Criticised as too general to separate stories; every story fits |
| Plot units (Lehnert 1981, "Plot units and narrative summarization", *Cognitive Science* 5) **Canonical** | Affect states (+, −, mental) linked per character; small patterns (loss, retaliation, betrayal) | Good fit for "relationship configuration" and arc shape | Needs event-level text; overviews give 1-3 events at most |
| Plot typologies: Polti, *Les 36 situations dramatiques* (1895); Campbell, *The Hero with a Thousand Faces* (1949); Booker, *The Seven Basic Plots* (2004) **Canonical** | Every story falls into a few master plots | Only as coarse genre-like tags | Designed so everything matches. Sharing a master plot is evidence of nothing |
| Trope catalogues (TV Tropes, a wiki) | Named recurring devices | Vocabulary of *generic* elements to down-weight | Crowd-sourced, uneven coverage, licence (CC BY-NC-SA, **Unverified**) blocks commercial reuse |
| Narrative chains / schemas (Chambers & Jurafsky 2008, ACL) **Canonical** | Event sequences sharing a protagonist, learned from text | Event extraction from Wikipedia plots | Needs longer text |
| Film personas (Bamman, O'Connor & Smith 2013, "Learning Latent Personas of Film Characters", ACL, pp. 352-361) **Sourced** [S1] | Character types from actions/attributes; released CMU Movie Summary Corpus: 42,306 Wikipedia plot summaries, CC BY-SA | Proof that Wikipedia plots are usable at scale; protagonist-type features | 2012 dump; English only |
| Remake identification (Chaturvedi, Srivastava & Roth 2018, "Where Have I Heard This Story Before? Identifying Narrative Similarity in Movie Remakes", NAACL-HLT, pp. 673-678) **Sourced** [S2] | Character-centric "story kernel" over Wikipedia plots of 577 remake films; +8% absolute over an IR baseline | Closest prior work. Remakes as ground truth is exactly our benchmark design | Long plots, not 266-char blurbs; small set |
| Story embeddings (Hatzel & Biemann 2024, "Story Embeddings — Narrative-Focused Representations of Fictional Stories", EMNLP, pp. 5931-5943; "Tell Me Again!" dataset, LREC-COLING 2024) **Sourced** [S3] | Embeddings trained so retellings of the same story are close; multiple Wikipedia-language summaries of the same work | Candidate model and evaluation design for 03/04; multilingual summaries of the same film are natural positives | Trained on longer summaries; performance on TMDB blurbs **Unverified** |
| SemEval-2026 Task 4, Narrative Story Similarity (Hatzel, Artemova, Stiemer, Gius, Biemann) **Sourced** [S4] | Triplet task: which of two stories is closer to an anchor | Triplet format is a good evaluation template | Reported system accuracies (~61-78%, from search snippets) **Unverified** |
| AIStorySimilarity (CoNLL 2024) **Sourced** (search result only) [S5] | Benchmark on structural elements from narrative theory | Element list to compare with ours | Not read in full; **Unverified** detail |

**Legal: idea vs expression and scènes à faire.** **Sourced** [S6]. Copyright protects expression, not ideas.
*Scènes à faire* are elements customary to a genre or situation; they are unprotected. Cases: *Cain v. Universal
Pictures* (S.D. Cal. 1942, term introduced; similarities flowed from the situation); *Walker v. Time Life Films*
(2d Cir. 1986; shared elements of *Fort Apache, The Bronx* were stereotyped ideas); *R.G. Anand v. Delux Films*
(Supreme Court of India 1978; no copyright in a theme, only in its form and expression). Two consequences for us:
(a) a shared trope is by definition not evidence of copying, (b) the law itself treats similarity as a matter of
degree and of *specific expressive detail*, which synopses mostly lack. Story Forensics must never output a legal
conclusion. This is not legal advice.

Takeaway: the typologies explain why almost every pair of films "matches" at some level. Useful signal lives in
**specific, rare, co-occurring** elements, and in character/relationship configurations (S1, S2).

## 2. Similarity taxonomy

Evidence units: an *element* is a typed slot extracted from text (§3). A *match* is a pair of elements judged
equivalent, each with a quoted source span. Rarity = corpus frequency of the element (§3).

| Label | Operational definition | Minimum evidence | Synopsis-only (TMDB) |
|---|---|---|---|
| **Strong narrative similarity** | Same premise **and** same protagonist situation **and** same central conflict, plus at least one rare element or rare combination | ≥ 3 core slots matched with quotes; combined rarity well above the corpus baseline for same-genre pairs (threshold set by benchmark, not by hand); no core-slot contradiction | Can support it at **premise level only**, and the label must say "premise-level". Cannot show matched turning points, ending or structure |
| **Possible creative influence** | Strong similarity **plus** external facts making contact plausible: later release, documented acknowledgement, credit, dispute, or the same creators | Strong similarity + a sourced external fact (Wikidata P144/P941, credit, cited article). Never from text similarity alone | Text alone **cannot** support it. Hidden in MVP (audit §3 Q9) until the benchmark supports it |
| **Structural similarity** | Same arc shape or relationship configuration (e.g. role inversion, two-hander, ensemble mission) with different surface content | Matched configuration with roles mapped one-to-one, ≥ 2 role relations | Weakly: overviews state setup roles, rarely the arc. Report "setup configuration", not "structure" |
| **Shared cinematic trope** | Overlap limited to elements with high corpus frequency (generic devices, scènes à faire) | ≥ 1 match, all matched elements common (above a frequency cutoff) | Fully supportable. This is the expected label for most high-embedding-score pairs |
| **Scene resemblance** | A specific described scene (place, action, participants, outcome) matches | Both sources describe the scene concretely; quote both | **Cannot be supported** by TMDB. Only from Wikipedia plot paragraphs (labelled "plot-summary event", not scene) or user-supplied/licensed material. Otherwise output "scene-level verification cannot be performed" |
| **Superficial resemblance** | Overlap in genre, setting type, keywords or wording, without matching premise/conflict | Lexical or embedding similarity with ≤ 1 core-slot match | Fully supportable |
| **Insufficient evidence** | Either text too short/boilerplate, or key slots absent | Overview < ~150 chars (audit threshold), boilerplate, or < 2 core slots extractable on either side | Default whenever in doubt. "Not in source" is never a difference |

Every label is reported with matched elements, differences (only where both sources state conflicting facts) and
"not stated" slots listed separately.

## 3. Comparison methodology

**Element slots** (extracted per film, each with source span):

| Slot | Example | Distinctiveness |
|---|---|---|
| Genre / tone | crime thriller | Generic; filter only |
| Setting (time, place, milieu) | 1990s Kerala village; underwater base | Usually generic; distinctive when very specific |
| Protagonist situation | a cable-TV operator with 4th-grade schooling; a deaf family's only hearing child | **High** when it combines role + unusual constraint |
| Inciting incident | daughter accidentally kills a blackmailer | Medium-high |
| Central conflict | father vs police investigation to protect family | Medium; must be paired with protagonist situation |
| Relationship configuration | mole in police vs mole in gang (mirror pair) | **High** when the configuration is unusual |
| Specific unusual device | anterograde amnesia managed with tattoos and photos | **Highest**; few films have it |
| Outcome / twist | — | Usually absent in TMDB; do not score absence |

**Generic signals to down-weight:** master plots (revenge, rags-to-riches, quest), stock roles (rookie cop,
mentor), common settings (small town, high school), and anything matching a trope list.

**Rarity weighting** (design for 04; **Estimate** of what will work, to be benchmarked):
1. Normalise elements into canonical phrases (LLM extraction + clustering), then compute document frequency over the
   comparable pool (~305k films with ≥ 150-char overviews). Weight w = log(N / df).
2. Score conjunctions, not just single elements: the df of the *pair* (protagonist situation × central conflict)
   measured from co-occurrence, not by multiplying (elements are correlated, e.g. "cop" and "gangster").
3. Discount within-genre baselines: compare a pair's score to the distribution for random same-genre, same-decade pairs.
4. Known common source: if both films are based on the same novel, play, myth or real event (Wikidata P144/P941),
   label as "shared source" rather than influence between the films. Example: *Qayamat Se Qayamat Tak* (1988) is
   described as a modern take on Romeo-Juliet, Laila-Majnu and Heer-Ranjha [P24], so its similarity to other
   Romeo and Juliet films is common-source, not film-to-film.
5. Exclude boilerplate overviews (4,074 identical texts, audit §2) and same-title duplicates before scoring.
6. Embedding similarity (MiniLM or multilingual) is a **candidate generator only**, never evidence (AGENTS.md).

## 4. Ground truth

**Sources** (all **Sourced**, retrieved 2026-12-22):
- Wikidata **P144 "based on"** ("the work(s) or inputs used as the basis for subject item"; aliases include
  "adapted from", "inspired by") and its inverse **P4969 "derivative work"** [W1, W2]. There is **no dedicated
  "remake of" property** found; remakes appear modelled through P144 (**Unverified** how consistently).
- **P941 "inspired by"** [W3] and **P5059 "modified version of"** [W4]: weaker/related relations; treat P941 as an
  influence signal, not a remake.
- Wikipedia lead sentences ("A remake of…") and infobox "Based on" fields; the English Wikipedia "Lists of film
  remakes" and "Category:Film remakes" exist (search result) [W5]. A page "List of Indian film remakes" returned 404.
- Official credits (TMDB `crew` "Original Story"/"Novel"; remake credits) — availability per film **Unverified**.
- Join path: TMDB → Wikidata id (284,737 films; near-complete for voted Indian films, audit §2) → P144/P4969.

Caveats: Wikidata P144 conflates adaptation of a novel with a film remake; filter by the target's instance-of
(film). Unofficial remakes are often missing or only in prose. Remake chains must be stored as a graph: all members
of a chain are positives with each other, but with different confidence for non-adjacent links.

**Pilot positive pairs** (for owner review; not a benchmark). Source = English Wikipedia article of the later film,
retrieved 2026-12-22, quoting its lead or infobox unless noted.

| # | Original → Derivative | Relation | Source quote / basis |
|---|---|---|---|
| P1 | Drishyam (ml, 2013) → Drishya (kn, 2014) | official remake | *Drishyam* article remake list |
| P2 | Drishyam (ml, 2013) → Drushyam (te, 2014) | remake | same |
| P3 | Drishyam (ml, 2013) → Papanasam (ta, 2015) | remake | same |
| P4 | Drishyam (ml, 2013) → Drishyam (hi, 2015) | remake | same |
| P5 | Drishyam (ml, 2013) → Sheep Without a Shepherd (zh, 2019) | remake | same; also lists Dharmayuddhaya (si, 2017) |
| P6 | Manichitrathazhu (ml, 1993) → Bhool Bhulaiyaa (hi, 2007) | remake | "It is a remake of the 1993 Malayalam-language film Manichitrathazhu" |
| P7 | Ramji Rao Speaking (ml, 1989) → Hera Pheri (hi, 2000) | remake | "a remake of 1989 Malayalam film Ramji Rao Speaking" |
| P8 | Arjun Reddy (te, 2017) → Kabir Singh (hi, 2019) | remake, same director | "A remake of Vanga's own Telugu film Arjun Reddy" |
| P9 | Pokiri (te, 2006) → Wanted (hi, 2009) | remake | "A remake of the Telugu film Pokiri (2006)" |
| P10 | Vikramarkudu (te, 2006) → Rowdy Rathore (hi, 2012) | remake | lead + infobox "Based on Vikramarkudu" |
| P11 | Okkadu (te, 2003) → Ghilli (ta, 2004) | remake | "a remake of the Telugu film Okkadu (2003)… with few changes" (Ghilli year from memory, **Unverified**) |
| P12 | Ghajini (ta, 2005) → Ghajini (hi, 2008) | remake, same director | "A remake of Murugadoss' 2005 Tamil film of the same name" |
| P13 | Vikram Vedha (ta, 2017) → Vikram Vedha (hi, 2022) | remake, same directors | "A remake of their 2017 Tamil film" |
| P14 | Infernal Affairs (cn/HK, 2002) → The Departed (2006) | remake | "A remake of the 2002 Hong Kong film Infernal Affairs" |
| P15 | Seven Samurai (ja, 1954) → The Magnificent Seven (1960) | remake | "a remake – in an Old West style – of… Seven Samurai" |
| P16 | Yojimbo (ja, 1961) → A Fistful of Dollars (it, 1964) | **unlicensed** remake; Toho suit settled out of court | *A Fistful of Dollars* "Legal dispute" section |
| P17 | Ring (ja, 1998) → The Ring (2002) | remake (shared novel source) | "a remake of the 1998 Japanese film" |
| P18 | Open Your Eyes (es, 1997) → Vanilla Sky (2001) | remake | "an English-language remake of the 1997 Spanish film" |
| P19 | La Famille Bélier (fr, 2014) → CODA (2021) | remake | "An English-language remake of… La Famille Bélier" |
| P20 | Let the Right One In (sv, 2008) → Let Me In (2010) | remake (shared novel source) | "a remake of the 2008 Swedish film" |

**Influence cases** (for "possible creative influence"; graded, not remakes):

| # | Pair | Basis |
|---|---|---|
| I1 | The Godfather (1972) → Nayakan (ta, 1987) | "loosely based on the life of… Varadarajan Mudaliar and… The Godfather"; makers acknowledged inspiration in specific scenes |
| I2 | The Godfather (1972) → Sarkar (hi, 2005) | director "deeply influenced by" it; page calls Sarkar an "unofficial remake" |
| I3 | Memento (2000) → Ghajini (ta, 2005) | *Ghajini (2008)* article: Tamil version "was inspired by" Memento; Aamir Khan disputed this for the Hindi film. **Contested**: good test of hedged labelling |

**Hard negatives: same trope, no derivation known.** **Unverified negatives**: chosen from general knowledge; each
must be checked against P144/P4969/P941 and both Wikipedia articles before use. Several are themselves adaptations of
*different* sources, which makes them useful negatives.

| # | Pair | Shared trope |
|---|---|---|
| N1 | Death Wish (1974) / Gladiator (2000) | revenge for murdered family |
| N2 | The Bourne Identity (2002) / Total Recall (1990) | amnesiac agent uncovers own identity (different source novels/story) |
| N3 | The Shawshank Redemption (1994) / Escape from Alcatraz (1979) | prison escape |
| N4 | Air Force One (1997) / Non-Stop (2014) | threat aboard an aircraft |
| N5 | Titanic (1997) / The Poseidon Adventure (1972) | sinking-ship disaster |
| N6 | Rocky (1976) / Chak De! India (hi, 2007) | underdog sports comeback |
| N7 | Dirty Harry (1971) / Singham (hi, 2011) | rule-bending tough cop vs crime boss |
| N8 | Jaws (1975) / Anaconda (1997) | creature hunts a group |
| N9 | Freaky Friday (2003) / Your Name (ja, 2016) | body swap |
| N10 | The Conjuring (2013) / Bhoot (hi, 2003) | haunted home, possession |

Also add "same-source" pairs (e.g. two adaptations of the same novel) as a separate class: similar but not
film-to-film influence.

## 5. Risks

- **Defamation and reputation.** Pairing a named film or creator with "influence" implies conduct. Rules: never say
  plagiarism/copying/inspired; "possible creative influence" only with a sourced external fact; always show
  differences and "not in source" gaps; legal concepts are background, never outputs. Contested cases (I3) must show
  both statements.
- **Confirmation bias.** Users arrive with a suspicion; LLM explanations will rationalise any pair. Mitigations:
  score against same-genre random baselines, show the rarity of each matched element, run the hard-negative set as a
  regression test, and have 06 review labels blind to the user's hypothesis.
- **Survivorship of famous examples.** Documented remakes are popular, recent, well-edited films (Wikipedia/Wikidata
  bias, English and Hindi over Kannada/Marathi/Odia). A benchmark of famous pairs overstates recall on obscure films.
  Stratify the benchmark by language, decade and vote count; report metrics per stratum.
- **Thin text.** Remakes of the same story can have very different TMDB blurbs, and unrelated films can share one-line
  premises. Expect low ceiling at overview level; measure it before promising labels.
- **Translation layer.** Indian overviews are English and short (audit §2); cultural specifics are lost, which inflates
  trope-level matches.

## Sources (retrieved 2026-12-22 unless marked Canonical)

- [S1] Bamman, O'Connor, Smith 2013, ACL P13-1035; CMU Movie Summary Corpus README, cs.cmu.edu/~ark/personas (search result content).
- [S2] Chaturvedi, Srivastava, Roth 2018, NAACL-HLT, ACL Anthology N18-2106.
- [S3] Hatzel & Biemann 2024, EMNLP, aclanthology.org/2024.emnlp-main.339; Tell Me Again, aclanthology.org/2024.lrec-main.1366.
- [S4] arxiv.org/abs/2604.21782 (abstract read).
- [S5] aclanthology.org/2024.conll-1.13 (search result only, not read).
- [S6] en.wikipedia.org/wiki/Scènes_à_faire.
- [W1] wikidata.org/wiki/Property:P144; [W2] Property:P4969; [W3] Property:P941; [W4] Property:P5059; [W5] web search for "Lists of film remakes".
- Film pairs: English Wikipedia articles *Drishyam*, *Bhool Bhulaiyaa*, *Hera Pheri (2000 film)*, *Kabir Singh*,
  *Wanted (2009 film)*, *Rowdy Rathore*, *Ghilli*, *Ghajini (2008 film)*, *Vikram Vedha (2022 film)*, *The Departed*,
  *The Magnificent Seven*, *A Fistful of Dollars*, *The Ring (2002 film)*, *Vanilla Sky*, *CODA (2021 film)*,
  *Let Me In (film)*, *Nayakan*, *Sarkar (2005 film)*; [P24] *Qayamat Se Qayamat Tak*.
- Canonical (not re-read): Propp 1928/1958; Genette 1972/1980; Rumelhart 1975; Mandler & Johnson 1977; Thorndyke 1977;
  Lehnert 1981; Polti 1895; Campbell 1949; Booker 2004; Chambers & Jurafsky 2008.
