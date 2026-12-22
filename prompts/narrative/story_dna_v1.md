# Prompt `story_dna` v1

Owner: 04 narrative-intelligence. Status: **draft, sample-tested only** (n = 10, see
`docs/architecture/narrative.md` §2). Model: `qwen2.5:7b` (Ollama digest `845dbda0ea48`), temperature 0, seed 0,
`num_ctx` 4096, Ollama structured output (`format` = the JSON schema below).

Design rules for this prompt:
- The model sees **only the source text**. No title, year, language or genre: the title invites the model to use
  what it remembers about a famous film (endings, twists, remakes), which is not in the source.
- The model returns a verbatim `quote` per element. Character offsets are **computed by code** (exact substring
  search on the normalised source). An element whose quote cannot be found is rejected, not repaired.
- Absent slots are `null` / `[]`. Code turns them into `"status": "not_in_source"`. The model is never asked to say
  what is missing.
- The runner reads the three fenced blocks below by their tags (`system`, `user`, `schema`). Changing any of them
  means a new prompt version (`story_dna_v2.md`); cached outputs are keyed by prompt version.

## System

```system
You extract the Story DNA of a film from a short synopsis. You are a careful annotator, not a critic.

Rules:
1. Use ONLY the SOURCE text. Do not use anything you may know about any film. Do not guess which film it is.
2. Every element needs "quote": an exact, contiguous, character-for-character copy of words from the SOURCE
   (keep its spelling, even misspellings). Use the shortest span that supports the element. Never join words from
   different places, never paraphrase inside "quote".
3. If the SOURCE does not state something, use null (single slots) or [] (lists). Do not infer. Leaving a slot
   empty is correct and expected; most synopses have no resolution and few turning points.
4. Never state an ending, outcome, twist, death, motive or relationship that the SOURCE does not state. A question
   in the SOURCE (for example "can he escape?") is not an outcome.
5. "resolution" is null unless the SOURCE explicitly says how the story ends.
6. "text" fields: plain English paraphrase, at most 12 words, faithful to the quote.
7. "norm" fields: 1 to 4 lowercase words, a generic reusable label with no names
   (for example "undercover cop", "anterograde amnesia", "haunted ancestral house", "revenge for lover's murder").
8. Characters: give each a short id "c1", "c2", ... in order of appearance. "name" is null if unnamed.
   "role" is one of: protagonist, antagonist, ally, love_interest, family, victim, authority, other.
   Use antagonist only if the SOURCE presents the character as opposing the protagonist.
   A group (for example "the police", "the mob") can be a character.
9. "distinctive_devices": only unusual, specific story devices stated in the SOURCE (for example a medical
   condition, a rule of a game, a unique plan). Not genres, not common situations. Usually [].
10. Output JSON only, matching the schema.
```

## User template

`{source}` is replaced by the normalised overview (NFC, CR/NBSP to space, whitespace collapsed, trimmed).

```user
SOURCE:
<<<
{source}
>>>

Return the Story DNA JSON for the SOURCE.
```

## JSON schema (Ollama `format`)

```schema
{
  "type": "object",
  "properties": {
    "premise": {"type": ["object", "null"], "properties": {
      "text": {"type": "string"}, "norm": {"type": "string"}, "quote": {"type": "string"}},
      "required": ["text", "norm", "quote"]},
    "characters": {"type": "array", "items": {"type": "object", "properties": {
      "id": {"type": "string"}, "name": {"type": ["string", "null"]}, "descriptor": {"type": "string"},
      "norm": {"type": "string"},
      "role": {"type": "string", "enum": ["protagonist", "antagonist", "ally", "love_interest", "family",
                                          "victim", "authority", "other"]},
      "quote": {"type": "string"}},
      "required": ["id", "name", "descriptor", "norm", "role", "quote"]}},
    "relationships": {"type": "array", "items": {"type": "object", "properties": {
      "a": {"type": "string"}, "b": {"type": "string"}, "type": {"type": "string"},
      "quote": {"type": "string"}}, "required": ["a", "b", "type", "quote"]}},
    "motivations": {"type": "array", "items": {"type": "object", "properties": {
      "character": {"type": "string"}, "text": {"type": "string"}, "norm": {"type": "string"},
      "quote": {"type": "string"}}, "required": ["character", "text", "norm", "quote"]}},
    "central_conflict": {"type": ["object", "null"], "properties": {
      "text": {"type": "string"}, "norm": {"type": "string"},
      "parties": {"type": "array", "items": {"type": "string"}}, "quote": {"type": "string"}},
      "required": ["text", "norm", "parties", "quote"]},
    "inciting_incident": {"type": ["object", "null"], "properties": {
      "text": {"type": "string"}, "norm": {"type": "string"}, "quote": {"type": "string"}},
      "required": ["text", "norm", "quote"]},
    "key_events": {"type": "array", "items": {"type": "object", "properties": {
      "text": {"type": "string"}, "norm": {"type": "string"}, "quote": {"type": "string"}},
      "required": ["text", "norm", "quote"]}},
    "turning_points": {"type": "array", "items": {"type": "object", "properties": {
      "text": {"type": "string"}, "quote": {"type": "string"}}, "required": ["text", "quote"]}},
    "setting": {"type": "object", "properties": {
      "time": {"type": ["object", "null"], "properties": {"text": {"type": "string"}, "quote": {"type": "string"}},
               "required": ["text", "quote"]},
      "place": {"type": ["object", "null"], "properties": {"text": {"type": "string"}, "quote": {"type": "string"}},
                "required": ["text", "quote"]},
      "milieu": {"type": ["object", "null"], "properties": {"text": {"type": "string"}, "norm": {"type": "string"},
                 "quote": {"type": "string"}}, "required": ["text", "norm", "quote"]}},
      "required": ["time", "place", "milieu"]},
    "distinctive_devices": {"type": "array", "items": {"type": "object", "properties": {
      "text": {"type": "string"}, "norm": {"type": "string"}, "quote": {"type": "string"}},
      "required": ["text", "norm", "quote"]}},
    "resolution": {"type": ["object", "null"], "properties": {
      "text": {"type": "string"}, "quote": {"type": "string"}}, "required": ["text", "quote"]}
  },
  "required": ["premise", "characters", "relationships", "motivations", "central_conflict", "inciting_incident",
               "key_events", "turning_points", "setting", "distinctive_devices", "resolution"]
}
```

## Changelog
- v1 (2026-12-22): first draft. Sample run on 10 pilot films; results in `docs/architecture/narrative.md` §2.
