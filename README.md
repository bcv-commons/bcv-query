# geza

**The Bible's original languages as open data, and the services on top of it.**

*Geza* (גֶּזַע) is the trunk of a tree. This repository takes the Hebrew, Aramaic and Greek text word by word, builds open datasets from it
(clauses, speakers, senses, word parts, links between Hebrew and Greek), and serves them.

**The guiding idea:** anchor the data on the most granular *original* unit — the
Hebrew lexeme and each individual word as it occurs — and *derive* everything
coarser from it: Strong's numbers, glosses in many languages, and per-word
senses. Granular original first; everything else falls out of it.

> New here? Start with **[What it is](#what-it-is)**, then read the deep-dive for
> whichever service interests you: **[alim](docs/alim.md)** (search & Q&A)
> or **[shoresh](docs/shoresh.md)** (original languages). Building an app on top?
> See the **[Client Integration Guide](docs/client-guide.md)** (REST). Want to help build it? Jump to
> the **[ROADMAP](docs/ROADMAP.md)** — it's written for new contributors.

---

## What it is

Four sections share one idea: every piece of data hangs on an original-language word, by its token, its lexeme or its **Strong's number**.

| Section | Name | What it is |
|---|---|---|
| **[shoresh](shoresh/)** | root | The original-language service |
| **[alim](alim/)** | leaves | Search and Q&A over translations and study resources (formerly bcv-RAG); not running publicly at the moment |
| **[datasets](datasets/)** | | The workshop: builders, checks and release scripts of the [open datasets](https://huggingface.co/bcv-commons) |
| **[anaf-query](anaf-query/)** | branch | Planned, no code yet: questions over the word links of the sibling project anaf (formerly lexeme-aligner) |

geza is the **source side**: everything here is about the Hebrew, Aramaic and Greek text itself. Translations are handled by sibling
repositories in the same [bcv-commons](https://github.com/bcv-commons) organisation:

| Repository | What it does |
|---|---|
| **[anaf](https://github.com/bcv-commons/anaf)** (branch) | Links the words of hundreds of Bible translations to the Hebrew and Greek words, and publishes the links |
| **[lashon](https://github.com/bcv-commons/lashon)** (tongue) | New (2026-12-11), early draft: one versioned "language kit" per target language (word cut, grammar, learned lists, measured trust); it pins geza's tables and never copies them |
| **[bibles](https://github.com/bcv-commons/bibles)** | The catalogue of Bible editions (where each text is found) and their versification maps |
| **[spine-releases](https://github.com/bcv-commons/spine-releases)** | Every build of the word spines as an immutable, sha256-pinned release |

The two services in more detail:

| Service | What it does | Docs |
|---|---|---|
| **[alim](alim/)** | Retrieval-augmented Q&A over Bible translations + study resources. 13 retrievers fused with Reciprocal Rank Fusion, plus multi-step expansion strategies. Three cost modes — from $0 keyword/vector search to full LLM-synthesized answers. | **[docs/alim.md](docs/alim.md)** |
| **[shoresh](shoresh/)** | The original-language engine: interlinear, concordance, morphology search, a vocab-trainer feed, a word-study card, a Hebrew→Greek (LXX) bridge, and clause-level semantic search over 88k Hebrew + 8k Greek clauses. Most endpoints cost $0. | **[docs/shoresh.md](docs/shoresh.md)** |

Both read from a shared, **[`resources/`](resources/)** folder of Strong's-keyed
data (glosses, word-alignments, analyzer configs, book names) — the same data
that makes the multilingual support work.

```
                 your question (any of 11 languages)
                              │
                  ┌───────────▼───────────┐
                  │          alim          │   13 retrievers + RRF fusion
                  │  search · Q&A · MCP    │   3 modes: A ($0) · B (rerank) · C (LLM)
                  └───────────┬───────────┘
                              │ asks for original-language detail
                  ┌───────────▼───────────┐
                  │        shoresh         │   interlinear · concordance · morphology
                  │ original-language core │   LXX bridge · clause semantic search
                  └───────────┬───────────┘
                              │
                  ┌───────────▼───────────┐
                  │      resources/        │   Strong's-keyed shared data
                  │  glosses · aligned_lex │   (11 languages)
                  └────────────────────────┘
```

**Languages today:** English, Spanish, French, Portuguese, Chinese, Russian,
Arabic, Hindi, Bengali, Assamese, Hausa — with **per-binyan (verbal-stem)**
detail for Hebrew verbs. Book names are locale-aware; internally everything is
keyed by USFM book codes + Strong's numbers.

## Open datasets

The workshop in [`datasets/`](datasets/) builds the open datasets of [bcv-commons on Hugging Face](https://huggingface.co/bcv-commons).
Every row is keyed on a MACULA word or word part, and every dataset card names its sources, licence and pinned inputs. The main families:

| Family | Datasets |
|---|---|
| Word parts and ids | [word-parts](https://huggingface.co/datasets/bcv-commons/word-parts) (prefix / stem / suffix cuts for Hebrew and Greek), [hebrew-function-parts](https://huggingface.co/datasets/bcv-commons/hebrew-function-parts) |
| Clauses and speech | [hebrew-clause-layout](https://huggingface.co/datasets/bcv-commons/hebrew-clause-layout), [greek-nt-clause-layout](https://huggingface.co/datasets/bcv-commons/greek-nt-clause-layout), [hebrew-speaker-layer](https://huggingface.co/datasets/bcv-commons/hebrew-speaker-layer), [addressees](https://huggingface.co/datasets/bcv-commons/addressees), [clause-columns](https://huggingface.co/datasets/bcv-commons/clause-columns), [tanakh-clause-scheme](https://huggingface.co/datasets/bcv-commons/tanakh-clause-scheme) |
| Clause and word facts | [argument-roles](https://huggingface.co/datasets/bcv-commons/argument-roles), [clause-connectives](https://huggingface.co/datasets/bcv-commons/clause-connectives), [time-aspect](https://huggingface.co/datasets/bcv-commons/time-aspect), [reference-status](https://huggingface.co/datasets/bcv-commons/reference-status), [noun-relations](https://huggingface.co/datasets/bcv-commons/noun-relations), [inclusive-we](https://huggingface.co/datasets/bcv-commons/inclusive-we), [passage-facts](https://huggingface.co/datasets/bcv-commons/passage-facts) |
| Senses | [word-senses](https://huggingface.co/datasets/bcv-commons/word-senses), [hebrew-word-senses](https://huggingface.co/datasets/bcv-commons/hebrew-word-senses) |
| Hebrew New Testaments | [hebrew-nt-source](https://huggingface.co/datasets/bcv-commons/hebrew-nt-source) and [hebrew-nt-analysis](https://huggingface.co/datasets/bcv-commons/hebrew-nt-analysis) (the Salkinson-Ginsburg and Delitzsch translations analysed like the Tanakh), [hebrew-nt-bridge](https://huggingface.co/datasets/bcv-commons/hebrew-nt-bridge) |
| Hebrew and Greek together | [hebrew-greek-cf](https://huggingface.co/datasets/bcv-commons/hebrew-greek-cf) (one Context-Fabric corpus bridging Tanakh, Septuagint, Greek NT and the Hebrew NTs), [tanakh-analysis](https://huggingface.co/datasets/bcv-commons/tanakh-analysis), [tanakh-lxx-part-links](https://huggingface.co/datasets/bcv-commons/tanakh-lxx-part-links), [aramaic-hebrew-equivalents](https://huggingface.co/datasets/bcv-commons/aramaic-hebrew-equivalents) |

Two naming rules: a name ending in **`-model`** marks data a language model made (the model is credited; no person has checked it), and
one ending in **`-similar`** marks a vector-similarity table. The published data carries no English content values and no Greek words
on Hebrew tables; codes and the cards are in English.

## What's new / coming next

- **Multilingual glosses, 11 languages.** Short glosses keyed by Strong's number,
  with **per-binyan (verbal-stem)** detail for Hebrew verbs — these feed
  shoresh's `/words` vocab-trainer.
- **A per-occurrence sense layer.** Every Hebrew word carries a
  context-derived sense, powering a binyan-conditioned, homograph-precise
  concordance (the `morphology_concordance` MCP tool) and the multilingual sense
  breakdown on the `/wordstudy` card. How it's built:
  [`docs/sense-layer-pipeline.md`](docs/sense-layer-pipeline.md).
- **Open data published.** The Strong's→words tables are now a standalone,
  provenance-marked open dataset for people who want *just the data* (not the
  services): **[huggingface.co/datasets/bcv-commons/strongs](https://huggingface.co/datasets/bcv-commons/strongs)**
  (full, with a browsable viewer) and **[github.com/bcv-commons/strongs](https://github.com/bcv-commons/strongs)**
  (samples + pointer). It lives under the **[`bcv-commons`](https://github.com/bcv-commons)**
  org — home for the reusable Bible datasets and the services that produce them,
  among them **[`bibles`](https://github.com/bcv-commons/bibles)** (Bible editions and their versification maps) and
  **[`spine-releases`](https://github.com/bcv-commons/spine-releases)** (every build of the word spines as an immutable,
  sha256-pinned release). Dataset card + build: [`resources/strongs/`](resources/strongs).
- **Hosting moved to Hetzner.** The services are now self-hosted on a Hetzner
  server via Docker Compose (they previously ran on Railway; the Railway configs
  are still in the repo for portability). Hosting specifics are kept in
  operator-only notes, not in this public repo.
- **An interlinear for any edition.** The sibling project
  [`anaf`](https://github.com/bcv-commons/anaf) (formerly lexeme-aligner) word-aligns hundreds of
  translations to the Hebrew/Greek original and publishes the alignments (on Hugging Face as
  `bcv-commons/compact-alignments`, and per word part as `bcv-commons/part-alignments`). shoresh supplies the other half, the original-language
  **scaffold** (`GET /scaffold/{book}/{chapter}`: every token of a chapter keyed by its MACULA token key, with
  lemma, gloss, morphology and clause/phrase structure). A client joins the two with the edition's text
  (e.g. from helloAO) in the browser; a working example in JavaScript is in
  **[docs/examples/interlinear](docs/examples/interlinear)**.
- **A living roadmap.** Lots of the value here comes from *derived* data tables
  (speaker/red-letter index, semantic domains, Tanakh quotations in the NT, …). The plan
  and the open datasets to build them from are catalogued in
  **[docs/ROADMAP.md](docs/ROADMAP.md)**.

## Quick start

Each service runs on its own. You only need Python 3.12+ and `pip`.

```bash
# ── alim: build a tiny index and ask a question ──
cd alim
pip install -r indexer/requirements.txt -r ingest/requirements.txt \
            -r query/requirements.txt  -r server/requirements.txt
python -m ingest.cli  --source door43 --book TIT --lang eng  # fetch one book (ISO 639-3)
python -m indexer.build --source ingest/_staging --reset      # index it
GROQ_API_KEY=... python -m query.ask "what does Titus 1:1 say?"   # ask (Mode C)
#  …or run the API:  uvicorn server.app:app --port 8000

# ── shoresh: build the data and serve it ──
cd shoresh
pip install -r requirements.txt
python -m spine.parse                                  # build spine.db (the Septuagint store: python -m lxx.build_glaux)
SHORESH_DATA=./data uvicorn app:app --port 8080
```

Full setup, endpoint references, and environment variables are in each service's
deep-dive: **[docs/alim.md](docs/alim.md)** · **[docs/shoresh.md](docs/shoresh.md)**.

## Repository layout

```
geza/
├── README.md            ← you are here
├── docs/                ← start here as a new reader
│   ├── alim.md             the RAG / Q&A service, explained
│   ├── shoresh.md          the original-language service, explained
│   ├── ROADMAP.md          the vision + how to contribute
│   ├── examples/interlinear  JavaScript example: scaffold + alignment + edition text
│   └── multilingual-glosses.md
├── shoresh/             ← service: original languages (its own README + docs/)
├── alim/                ← service: retrieval + Q&A (its own README + docs/)
├── datasets/            ← workshop: builds, checks and packages the open datasets
├── anaf-query/          ← planned: questions over the word links
├── deploy/              ← deploy scripts for the two services
└── resources/           ← shared Strong's-keyed data (ISO 639-3 codes)
    └── strongs/            the published open dataset → bcv-commons/strongs
                            (data git-ignored & re-derivable; card + LICENSE kept)
```

> Until 2026-12-08 this repository was called `bcv-query`, alim was `bcv-RAG` and the workshop was `shoresh/macula`.
> Dataset cards and commits from before then use those names.

## Contributing

This repo is meant to be **walked into**. If you care about Bible software, open
data, multilingual NLP, or original-language tooling, there's a clear on-ramp:

1. Read this README and the two service deep-dives in `docs/`.
2. Read the **[ROADMAP](docs/ROADMAP.md)** — it lays out the work in ordered
   phases, with the cheapest, highest-leverage items first and the open datasets
   to build each one from.
3. Pick something. Many roadmap items are self-contained "project an existing
   table through Strong's, commit it, ship it" tasks — friendly first
   contributions that don't require touching the serving path.

Issues, ideas, and pull requests are welcome.

## License

Code: **MIT** (`LICENSE`). Content and data retain their source licenses — Door43/unfoldingWord
CC BY-SA 4.0, STEPBible CC BY 4.0, MACULA CC BY 4.0, GLAUx CC BY-SA 4.0, and others per source (each
`resources/` subfolder and data table records its own `source` / `license`).
Since 2026-10-10 the deployed service reads no non-commercial data (the earlier BHSA / ETCBC, Open Hebrew Bible and CATSS sources remain only in the git history under their
own terms). Attribute, and keep share-alike-derived data under a compatible license (`shoresh/spine/ATTRIBUTION.md`, `resources/LICENSES.md`).

**For API clients:** shoresh serves the register at `GET /licenses`, alim at `GET /api/licenses`: every source
with its licence and required attribution, and the sources of each route (`?path=/speakers/at/GEN/1/3` for one route).
Every response of both carries `Link: <…licenses?path=…>; rel="license"`. The sources are in
`resources/licenses/sources.json`, the routes in `shoresh/licenses.json` and `alim/server/licenses.json`; a test fails
when a route has no entry.
