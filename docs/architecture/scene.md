# Scene comparison: architecture and limits

Owner: 05 (scene-analysis). Status: **Planned** (design only, no code). Date: 2026-12-22.
Inputs: ADR 0002, `docs/data/P0_DATASET_AUDIT.md` §5-6, `docs/architecture/narrative.md` (04),
`docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` (06 §2), `docs/architecture/licensing.md`,
`docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md` (03).

## 1. What the data allows

| Source | Scene text? | What 05 can do |
|---|---|---|
| TMDB overview | **No.** Hard cap of 1,000 chars: max `length(overview)` = 1,000, 87,502 overviews ≥ 600, 133 ≥ 1,000 (**Measured**, query below). 6.7% of long pool overviews reveal an ending (audit §5, **Estimate**) | Nothing. Synopsis-level comparison belongs to 03/04 |
| Wikipedia Plot section (only if the owner approves the source) | **No.** It is a summary written by editors. ~40% of sampled pool films with a Wikidata id have one ≥ 500 bytes (audit §6, **Estimate**) | Ordered **plot events**, offline only. Never called scenes |
| Text the user pastes in the browser | Maybe. We cannot check where it came from | Scene units, or plot events if the user does not mark scenes. Labelled user-supplied and unverified |
| Screenplays, subtitles | Not licensed | Nothing. Not collected |

`sqlite3 -readonly cinematic.sqlite "select count(*), sum(length(overview)>=600), sum(length(overview)>=1000),
max(length(overview)) from movies where overview is not null;"` → `1088976|87502|133|1000`.

Consequence: **no catalogue film has scene-level data.** The `scene resemblance` label can only appear when the user
supplies scene text for both sides. A comparison of Wikipedia plot events can feed 06's *structural similarity*
(ordered events, ≥ 3), never *scene resemblance*.

## 2. The no-invention rule

1. A unit exists only if its text is a span of a source. `source_text[start:end] == quote`, checked by code
   (same rule as 04 §1.2 rule 1 and 06 rule 1.2). No model or code writes unit text.
2. Nothing is split, expanded or rewritten from a TMDB overview into a "scene". Overview sentences are never units.
3. A field nobody stated is `not_in_source`. It is never a difference and never a match.
4. Wikipedia units are always `unit_kind = "plot_event"`. The UI says "plot event (Wikipedia summary), not a scene".
5. User units are `unit_kind = "scene"` only if the user marked the boundaries (§3.2). Otherwise they are
   `plot_event`.

## 3. Scene representation

### 3.1 Unit (same shape for both sources)

```json
{"unit_id": "u3", "unit_kind": "scene|plot_event", "order": 3,
 "source": {"kind": "user|wikipedia", "text_md5": "<32 hex>",
            "wiki": {"title": "...", "lang": "en", "revid": 0, "licence": "CC BY-SA 4.0"}},
 "span": {"start": 812, "end": 1040, "quote": "..."},
 "setting":      {"status": "stated|not_in_source|not_extracted", "items": [{"norm": "prison", "span": {}}]},
 "participants": {"status": "...", "items": [{"name": "Andy", "role_noun": null, "span": {}}]},
 "actions":      {"status": "...", "items": [{"lemma": "escape", "event_class": "escape", "span": {}}]},
 "function":     {"status": "not_extracted"}}
```

- `text_md5`: MD5 of the normalised text, using 02's rule (NFC, CR/NBSP to space, whitespace collapsed, trimmed).
  Offsets are code points into that text. `wiki` is present only for Wikipedia units; it pins the revision.
- `order` is text order. For plot summaries this is close to story order, but not guaranteed (01 §1, fabula vs
  syuzhet). The UI says "in the order the text tells it".
- `function` (narrative function: inciting incident, reversal, climax ...) needs an LLM. In the browser it is always
  `not_extracted`. Offline, for Wikipedia units, `qwen2.5:7b` may fill it with a span, using 04's prompt and
  validation rules.

### 3.2 Segmentation

- **User text.** Scene boundaries are a blank line, a slugline (`INT.`/`EXT.`/`INT./EXT.` at line start) or a line
  `---`. If the user marks none, units are sentences (`Intl.Segmenter`, sentence granularity) and the kind is
  `plot_event`. Units shorter than 40 chars merge into the next unit.
- **Wikipedia.** Offline. Wikitext stripped to plain text, then paragraphs, then sentences. One unit per sentence
  with at least one action. Section heading, revision id and URL are kept.

### 3.3 Minimum text before comparison is attempted (Estimate, calibrate in P2)

Per side: total ≥ 500 chars normalised (about 1.7x a 300-char overview; the same 500 used in the audit's Wikipedia
count), **and** ≥ 3 units that each have ≥ 1 action and ≥ 1 participant or setting. Fewer than 3 units is too
little to separate a shared event from a shared trope, and 06 requires ≥ 3 ordered events for structural similarity.
Below the minimum, no score is computed and message M2 is shown.

### 3.4 Scoring (design)

1. **Unit pair score** = IDF-weighted overlap of `event_class` + overlap of setting nouns + overlap of participant
   role nouns. IDF comes from the shipped BM25 vocabulary (03). Classes on 06's trope list get weight 0 for the
   "distinctive" count.
2. **Order-preserving alignment** across the two unit lists (Smith-Waterman style, gap penalty). The result is
   matched pairs with both quotes, plus `in_order` (true if the matches keep the same order).
3. **Differences**: the same event class is aligned but the stated participants or setting differ, or an aligned
   run has an event on one side that conflicts with the other. Each difference quotes both spans.
4. Output feeds 06's evidence record. 05 does not pick the label. Scores are "relative score, not a probability"
   until 09 calibrates them.

## 4. What runs where

| Capability | Static site, no model | Opt-in browser embedder (03: MiniLM int8 23 MB or Qwen3 q4f16 567 MB, **Sourced** sizes) | Offline only |
|---|---|---|---|
| Segmentation, span checks | Yes | Yes | Yes |
| Lexical event matching (English) | Yes. Needs a shipped verb lexicon: inflection → lemma → event class, plus role-noun and place-noun lists. Size **Estimate** < 150 KB gzip, unmeasured | Yes | Yes |
| Paraphrase-robust unit similarity ("breaks out" ≈ "escapes") | Only as far as the lexicon covers it | Yes, cosine between unit embeddings. Similarity only, no extraction | Yes |
| Non-English text | No (lexicon is English) → M6 | Only with a multilingual model | Yes |
| Narrative function | No | No (no LLM in the browser, ADR 0002) | Yes, `qwen2.5:7b` |
| User text vs user text | Yes | Yes | n/a |
| User text vs a catalogue film | **No.** TMDB has no scenes. Wikipedia plot text is not published (licensing.md: "Plot text, full or long: No") → M4 | No | n/a |
| Wikipedia vs Wikipedia plot events | Only if precomputed pairs with short attributed excerpts are approved (licensing.md, owner decision) | n/a | Yes, for 03's neighbour pairs |

## 5. Data-gap messages (exact UI text)

| Id | When | Text |
|---|---|---|
| M1 | A film has only a TMDB overview | "Scene-level comparison cannot be performed. We only have a short synopsis for this film, not its scenes. We do not create scenes from synopses." |
| M2 | Pasted or source text below §3.3 minimum | "Not enough text for scene comparison. Each side needs at least 500 characters and 3 described events. This side has {chars} characters and {n} events." |
| M3 | Wikipedia plot used | "These are plot events from a Wikipedia summary (revision {revid}, CC BY-SA 4.0), not scenes from the film." |
| M4 | User text vs a catalogue film | "Your text can only be compared with the film's synopsis, not its scenes. That comparison is synopsis-level; see the similarity report." |
| M5 | Every user-supplied comparison | "This compares the text you pasted. We cannot check that it matches the film. Your text stays in this browser and is not sent anywhere." |
| M6 | Text not in English, no multilingual model loaded | "Scene matching without a model works for English text only. Turn on the optional model to compare text in other languages." |
| M7 | Scene-level match found | "Matching scenes are evidence of similar situations, not of copying or influence." |
| M8 | A field is `not_in_source` on one side | "Not described in {side}'s text. This is not a difference." |

## 6. Open issues and dependencies

- 06: agree that Wikipedia plot events feed structural similarity only, and that user-vs-user scene matches carry
  the "user-supplied, unverified" qualifier.
- 10 / owner: whether short attributed Wikipedia excerpts and derived plot-event features may be published.
- 08: segmentation and lexical matcher run in the browser; M1-M8 copy goes in the UI.
- 03: share the BM25 vocabulary df for IDF. 09: test set of user-text scene pairs (none exists).
- Not done: the verb lexicon, its size, and any measured accuracy of lexical event matching.
