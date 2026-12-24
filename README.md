<div align="center">

# Story Forensics

**Find films that tell a similar story, and see the evidence.**

An indie cinema research tool: one human, a crew of AI agents, 1.29 million films and no backend.

[![Status: in development](https://img.shields.io/badge/status-in_development-bf9b5a)](PROJECT_STATUS.md)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-141517)](LICENSE)
![Backend: none](https://img.shields.io/badge/backend-none-141517)
![Framework: none](https://img.shields.io/badge/framework-none-141517)
![Trackers: none](https://img.shields.io/badge/trackers-none-141517)

[What it does](#what-it-does) · [How it works](#how-it-works) · [How it's built](#how-its-built) · [Get started](#get-started) · [Roadmap](#roadmap) · [Data and licence](#data-and-licence)

<img src="docs/images/home.jpg" alt="Story Forensics home page: the headline 'Find films that tell a similar story, and see the evidence' above a box for typing a synopsis" width="820">

</div>

---

You know the feeling: twenty minutes into a film, you're sure you've seen this story before. Different actors,
different country, same bones.

Story Forensics is for checking that hunch. Pick a film, or type a plot in your own words, and it finds films whose
synopses describe something similar. Then it shows its working: which words matched, how each film was found, and what
the data can't tell you.

It reports evidence. It never says a film was copied, and it never claims to prove that one film inspired another.

> **There is no live site yet.** It runs on my machine with a 50,000-film sample. The full catalogue comes after two
> things: a benchmark that shows the search is good, and a clear answer on data licensing.
> Follow along in [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## What it does

| | Works today | Details |
|---|:---:|---|
| **Films like this one** | ✅ | Up to 50 similar films per title, ranked offline by combining keyword and meaning-based search |
| **Search by plot** | ✅ | Type a story; keyword search runs in your browser and marks the words that matched |
| **Side-by-side comparison** | ✅ | Two synopses next to each other, with their shared words lined up and the gaps stated |
| **Explore** | ✅ | Browse the films in the build by language and decade, including those too thin to compare |
| **Story DNA** | 🚧 | Compare premise, characters, conflict and turning points, with quotes. The first version failed its quality check |
| **Search by meaning, in any language** | 🚧 | An optional download, because the model is over 500 MB |

**House rules**

- No similarity percentages. The scores aren't calibrated, so an "87% match" would be made up.
- Similar is not the same as influenced. Every comparison says where two films differ, too.
- A shared trope is called a shared trope. Plenty of films have a shark.
- What you type stays in your browser. There are no accounts and no analytics.

## How it works

All the heavy work happens once, offline, on a laptop. The website is only files.

```mermaid
flowchart LR
  subgraph L["Offline, on my laptop"]
    A[("TMDB snapshot<br>read-only")] --> B["Clean film list"]
    B --> C["Qwen3 vectors"]
    B --> D["Keyword index"]
    C --> E["50 similar films<br>per title"]
    D --> E
    D --> F["Small compressed files<br>checked before use"]
    E --> F
  end
  subgraph W["In your browser"]
    G["Plain JavaScript"] --> H["Search, compare, explore"]
  end
  F -->|"static hosting"| G
```

- **No server to run.** The planned host is GitHub Pages. Search runs in a Web Worker on your device.
- **No framework and no build step** for the interface. It's plain ES modules, HTML and CSS.
- **Local models only.** The catalogue is never sent to a paid API.
- **Posters** load straight from TMDB and are never re-hosted.

| Number | Value |
|---|---|
| Films in the source snapshot (22 December 2026) | 1,290,468 |
| Films with a synopsis good enough to compare | 280,123 |
| Films in the current test build | 50,000 |
| Size of that build's data | about 19 MB |
| Time to the 10th similar film, nothing cached | 1.06 s |

The time is a median of 20 loads in emulated Chrome at 10 Mbit/s, not on a real phone. The full design is in
[`docs/architecture/OVERVIEW.md`](docs/architecture/OVERVIEW.md).

## How it's built

Yes, this is vibe coded. It's also tested, measured and written down.

I make the product decisions and approve what ships. [Claude Code](https://claude.com/claude-code) writes most of the
code, organised as [one orchestrator and ten specialists](AGENTS.md): research, data, retrieval, narrative, scenes,
evidence, backend, frontend, QA and DevOps. A few rules keep the vibes honest:

- **Every claim has a label:** Measured, Sourced, Estimate or Unverified.
- **Agents don't mark their own homework.** Key results are checked again by a different agent.
- **Decisions are written down** as short [decision records](docs/decisions/).
- **The repository is the memory.** If it isn't in the files, it didn't happen.

### Things that didn't work

- **The scores can't tell a remake from a trope.** In an early test, *Anaconda* came up 10th for *Jaws*. That's why you
  see labels and quotes instead of a match score.
- **Story DNA version 1 never found the premise**, in 10 films out of 10. It's back in the workshop.
- **An unchanged release re-uploaded the whole site**, all 375 MB of it. After a fix, the same release sends 248 bytes.
- **Wikidata barely covers Indian remakes.** It gave 32 usable test pairs between Indian languages. Reading Wikipedia
  as well brought that to 493 candidates, which still need checking.

## Get started

**The film data isn't in this repository**, because TMDB's data isn't mine to hand out. You can read all of the code and
run many of the tests from a fresh clone. Building the site needs your own copy of the data.

### Without the data

You need Node.js 24 and Python 3.14. There is nothing to install.

```bash
git clone https://github.com/santhoshse7en/story-forensics.git && cd story-forensics
```

```bash
node web/test/run.mjs
```

```bash
node --test web/ui/test/*.test.mjs
```

```bash
python3 -m unittest infra/pages/test_check_site.py infra/pages/test_serve.py
```

```bash
python3 benchmarks/sfb_v1/test_sfb_v1.py
```

Tests that need a real build are skipped.

### With the data

You also need `pandas` and `pyarrow`, the source database under `../cinematic-universe/data/`, and a film sample with its
search index, made by the scripts in `pipelines/corpus/` and `experiments/retrieval/`. The commands below use the Python
environment at `../cinematic-universe/.venv-embed/`.

Build the site data. This creates `data/site/<build_id>/`:

```bash
PYTHONPATH=src ../cinematic-universe/.venv-embed/bin/python -m storyforensics.export all --slice proof-s50000-2026-12-22 --allow-test
```

Combine it with the interface, using the build id from the last step:

```bash
infra/pages/assemble.sh web data/site/<build_id> data/_site_preview --noindex
```

Check the result:

```bash
python3 infra/pages/check_site.py data/_site_preview
```

Then serve it at <http://localhost:8731>:

```bash
python3 infra/pages/serve.py data/_site_preview --port 8731
```

The remaining tests:

```bash
python3 -m unittest infra/pages/test_synth_site.py
```

```bash
PYTHONPATH=src ../cinematic-universe/.venv-embed/bin/python -m unittest tests/unit/export/test_export.py
```

### Find your way around

| Path | What's there |
|---|---|
| [`web/`](web/) | The site: interface, search engine, styles and fonts |
| [`src/storyforensics/export/`](src/storyforensics/export/) | Turns the film data into small static files and validates them |
| [`pipelines/corpus/`](pipelines/corpus/) | Chooses and cleans the films |
| [`experiments/retrieval/`](experiments/retrieval/) | Vectors, keyword index, similar-film lists and tests of them |
| [`benchmarks/`](benchmarks/) | The search-quality benchmark, in progress |
| [`infra/pages/`](infra/pages/) | Assemble, check, serve, publish and roll back the site |
| [`docs/`](docs/) | Architecture, decisions, research, test results and agent reports |

## Roadmap

- [x] Prove the idea on 5,000 films, then on 50,000
- [x] Rehearse deploys and rollbacks with made-up data
- [x] Speed up the film page
- [ ] Finish the search benchmark: remakes, films from the same source, and lookalikes that aren't related
- [ ] Compare all 280,123 films
- [ ] Story DNA version 2
- [ ] Test on real phones, Safari and Firefox
- [ ] Settle the data licence, then launch

The detailed version is in [`PROJECT_ROADMAP.md`](PROJECT_ROADMAP.md).

## Contributing

Issues and ideas are welcome. The most useful things right now:

- **You speak Hindi, Tamil, Telugu or Malayalam.** I need native speakers to check test searches.
- **You know a remake or a documented influence** that most people miss, ideally with a source.
- **You found a bug.** Please say what you did, what you expected and what happened.

Before you send code, read the rules in [`AGENTS.md`](AGENTS.md). They apply to humans too.

## Data and licence

This product uses the TMDB API but is not endorsed or certified by TMDB.

- **Code and docs:** [MIT](LICENSE).
- **Film data and posters** stay under TMDB's terms and are not in this repository. The docs and tests do contain film
  ids, some titles and years, and short synopsis quotes.
- **Fonts** in `web/fonts/` are under the SIL Open Font License, included next to them.
- **Models** keep their own licences.

This is a non-commercial project. The full catalogue won't go public until the
[licensing review](docs/architecture/licensing.md) is settled.

---

<div align="center">

Made by [M Santhosh Kumar](https://github.com/santhoshse7en), with a lot of films and a lot of tokens.

</div>
