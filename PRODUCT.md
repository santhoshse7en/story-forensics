# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Static site on GitHub Pages, no backend (ADR 0002). Plain ES modules, no UI framework, no build step required
(matches the proof-slice `web/`). Search runs in a module Web Worker over static shards (ADR 0003). Self-hosted
SIL OFL fonts allowed (owner, 2026-12-22). No third-party scripts, analytics or font services. Data fetched by the
browser: same-origin shards, plus TMDB poster images hot-linked from `image.tmdb.org` (owner, 2026-12-22).

## Users

Both, at researcher grade (owner, 2026-12-22):
- Curious viewers who noticed two films feel alike and want to check. They need a guided entry and plain words.
- Critics, journalists, film students and scholars who need quotes, sources and stated limits. They need the full
  evidence one step deeper, never hidden.

## Purpose

Story Forensics investigates narrative similarity across the TMDB film catalogue. A visitor brings a film or a story
text; the site finds films whose synopses describe similar stories and shows, with quoted source text, why they are
similar and where they differ. Headline: "Find films that tell a similar story, and see the evidence." (Changed
2026-12-22 by owner decision on 06's UI wording review, item M1: the earlier tagline claimed Story DNA, which is not
published, and coverage of every story, which no build has.)

## What makes it different

It reports evidence, not verdicts. Every comparison quotes both synopses, separates documented facts from model
interpretation, separates shared tropes from distinctive overlap, and states what the data cannot show. It never
declares plagiarism, copying or proven inspiration.

## Capabilities (what is true in the browser)

- Find a film by title; "films like this film" from precomputed neighbour lists (k = 50).
- Free-text keyword search (BM25) over English synopses. Results explain matched words.
- Comparison reports for listed pairs come from offline Story DNA extraction (pending P2+). Until shipped, the UI says
  so plainly.
- Not possible in the browser: Story DNA or a label for the visitor's own text (needs a 7B model offline); scene-level
  comparison (the catalogue has no scene text); dense multilingual search unless the visitor opts into a ~0.6 GB
  model download.

## Evidence rules (non-negotiable)

- Labels only: strong narrative similarity, possible creative influence, structural similarity, shared cinematic
  trope, scene resemblance, superficial resemblance, insufficient evidence.
- No percentages, confidence numbers, score bars or gauges while scores are uncalibrated. Rank and "how found" only.
- Label chips use neutral colours. No red/green, no warning icons on similarity labels.
- Banned words in every UI string: plagiarism, copied, stolen, ripped off, lifted from, knock-off, theft,
  infringement, proven/confirmed inspiration, "inspired by".
- "Not in source" is never shown as a difference. No scene descriptions invented from synopses.
- Quotes point into the published overview excerpt (≤ 600 characters); every quote cites TMDB and the snapshot date.

## Constraints

- TMDB attribution in every footer. Data is non-commercial and not redistributed in bulk.
- The visitor's text never leaves the browser (kept in the URL fragment, local history only if saved).
- First visit ≤ 5 MB; shell target ≤ 300 KB gzip. Fragment routing (`#/film/…`). DOM built with `textContent` only.
- Accessibility: WCAG 2.2 AA; highlights readable without colour; reduced motion respected.

## Voice

Plain short sentences. Say what was and wasn't checked. Investigative, calm, exact; never sensational.
