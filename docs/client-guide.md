# Client Integration Guide

How to connect to and use the Bible-study services from a client application. This is a
practical integration guide; per-field detail lives in each service's OpenAPI (`/openapi.json`).

## The two services

| Service | Purpose | You call it for |
|---|---|---|
| **bcv-RAG** | Retrieval + RAG over Bible study content | Ask a question → a cited answer, plus study **cards** and **branches** |
| **shoresh** | Original-language (Hebrew/Greek) data | Per-word glosses, senses, lexemes, verse structure — the **drill-in** target behind cards |

The normal flow: your client sends a question to **bcv-RAG**; the response includes
`cards[]`, each with a relative `drill` path into **shoresh**; your client fetches those
paths (with the reader's language) to render deeper study views.

> Building an **AI assistant** rather than a REST client? bcv-RAG also speaks **MCP** at `/mcp`.

## Connecting

Both services are plain HTTP + JSON. Use the base URLs your deployment gives you:

```
{BCV_RAG_BASE}     e.g. https://api.example.org
{SHORESH_BASE}     e.g. https://shoresh.example.org
```

- Every response is JSON; send `Content-Type: application/json` on POST bodies.
- Health checks: `GET {BCV_RAG_BASE}/api/health`, `GET {SHORESH_BASE}/health`.
- If your deployment only exposes bcv-RAG publicly, ask the operator to also expose (or
  proxy) shoresh — the card `drill` links are shoresh paths.

### Authentication

Only the **synthesis (LLM) + MCP + write** paths need a key; everything else is open
(anonymous, rate-limited). Send the key on the gated calls as a header:

```
X-API-Key: <your key>
# or
Authorization: Bearer <your key>
```

**Requires a key:**
- `POST /api/ask`, `POST /api/ask/branched` — the LLM-synthesized answer.
- the whole **MCP** surface (`/mcp`).
- any write method (PUT/PATCH/DELETE).

**Open (no key)** — everything else, including **semantic search** (embedding is Cloudflare
BGE-M3, $0): `GET /api/search` (incl. `?semantic=true`), `GET /api/search/branched`,
`POST /api/study`, `/api/concordance/*`, `/api/cross-references/*`, `/api/topics`,
`/api/entities`, trees, chunk, `/api/health`, `/` — and **all shoresh endpoints**.

All requests (open included) are **rate-limited** per key (or per IP when anonymous):
`429 + Retry-After` when exceeded; gated paths get a tighter cap.

## Quick start

```bash
curl -X POST {BCV_RAG_BASE}/api/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $KEY" \
  -d '{"question": "What does John 3:16 teach about God'\''s love?"}'
```

## REST quick start (no key)

Everything below is open (anonymous, rate-limited to about 120 requests a minute per IP) and was checked against the live services. `S` is shoresh, `R` is bcv-RAG; add `?gloss_lang=German` (a display name) for localized glosses.

```bash
S=https://shoresh.qombi.com; R=https://bcv-query.qombi.com

# 1. A verse, in the numbering the reader's Bible uses (English Psalm 3:1 is Hebrew 3:2):
curl "$S/verse/PSA/3/1?versification=eng"

# 2. One Hebrew word: card, occurrences, senses by binyan, lexeme profile, Greek equivalents
curl "$S/wordstudy/H6942?gloss_lang=German"
curl "$S/word/H6942"          # every occurrence (ref, surface, morph, sense)
curl "$S/senses/H6942"        # lexeme x stem x sense, counts, sample refs
curl "$S/lexeme/H6942"        # lexeme profile (a Strong's code fans out to its homographs)
curl "$S/bridge/H6942"        # how the Septuagint translates it

# 3. Semantic neighbours and groups
curl "$S/domain/c27?axis=group"          # every word in a Hebrew semantic group

# 4. Syntax of a verse
curl "$S/structure/PSA/3/1"

# 5. bcv-RAG: search the indexed content (keyword), then look things up
curl "$R/api/search?q=sanctify&top_k=5"
curl "$R/api/concordance/shepherd?limit=5"
curl "$R/api/cross-references/45003024"  # Romans 3:24, 8-digit ref bbcccvvv
```

Both services answer JSON; errors are `{"detail": "..."}` with the HTTP status. A rare `502` from the edge is transient: retry. Semantic search (`/api/search?semantic=true`) and `/api/ask` need a key and have their own tighter limit. Two shapes to know: `/lexeme` and `/senses` return BHSA lexeme ids (`QDC[`) until the service switches to MACULA lexeme ids (`hbo:6942`), which a client should treat as opaque. Only `/verse` takes `?versification=`; with the MACULA switch, the references in `/word` and `/senses` are in Hebrew numbering.

## The main endpoint — `POST /api/ask`

### Request

```jsonc
{
  "question": "What does John 3:16 teach about God's love?",  // required
  "lang": "en",                 // optional — omit to auto-detect from the question
  "scope": { "source": "all", "book": null },  // optional; source: all | door43 | aquifer
  "top_k": 10,                  // optional, 1..50
  "expand": []                  // optional
}
```

### Response

```jsonc
{
  "question": "...",
  "answer": "...",              // cited prose, in the resolved language
  "citations": [ { "passage": "John 3:16", ... } ],
  "confidence": "high",         // overall answer confidence
  "lang": "eng",                // resolved language (ISO 639-3)
  "word_study": { ... },        // original-language enrichment for cited words
  "cards": [ ... ],             // study cards — see "Cards"
  "branches": [ ... ],          // results grouped by branch — see "Branches"
  "suggested_layout": "hero",   // layout hint: hero | deck | tree | explore
  "analysis": { ... }           // how the query was interpreted
}
```

## Languages

`lang` is optional on `/api/ask`:

- **Omit it** → the server detects the language from the question and answers in it.
- **Pass it** to force the language. Accepts **ISO 639-1** (`en`, `es`, `de`, `id`, `fr`, `pt`,
  `ru`, `ar`, `hi`, …) or **ISO 639-3** (`eng`, `spa`, `deu`, `ind`, …).
- The response echoes the **resolved** language in `lang` (639-3). Use it for display.

All content localizes to the resolved language: the answer prose, book names, per-word
glosses, binyan (Hebrew stem) senses, semantic domains, and Translation-Words articles.
Coverage varies by language — anything without a localized value falls back to English
gracefully.

## Cards

`cards[]` is a never-exclusive set of study cards. Render all of them (they are drill-downs,
not competing claims); rank by `featured` then `confidence`.

```jsonc
{
  "kind": "passage",            // passage | concept | entity | speaker | cross-ref
  "headline": "PASSAGE John 3:16 (grc) [Jesus, red-letter] — agapaō=love · pisteuō=believe …",
  "anchor": "John 3:16",        // localized display label
  "drill": "/verse/JHN/3/16",   // relative shoresh path — prepend {SHORESH_BASE}
  "confidence": 1.0,            // 0..1
  "featured": true,             // confidence ≥ 0.7

  // passage-only extras:
  "syntax": "/structure/JHN/3/16/syntax",
  "domains": ["agapaō: Love, Affection, Compassion", "pisteuō: Be a Believer", …],
  "lxx": [ ... ], "frame": null
}
```

- **`drill`** is a **relative shoresh path**. Prepend `{SHORESH_BASE}` and append the reader's
  language (see "Following drill links"). By kind: passage → `/verse/{USFM}/{ch}/{v}`,
  concept → `/wordstudy/{STRONG}`, speaker/entity → `/speaker/{name}` (or `null`).
- Always build shoresh URLs from `drill`/`syntax` — **not** from `anchor` (localized display text).

## Branches

`branches[]` groups results by dimension of study; `suggested_layout` is a rendering hint.

```jsonc
"branches": [
  { "kind": "passage", "label": "Passage", "featured": true, "n": 1,
    "leads": [ { "kind": "passage", "headline": "...", "excerpt": "...", "tags": [...], "score": 0.9 } ] }
],
"suggested_layout": "hero"
```

Each **lead** carries three scores (from RRF fusion, k=60) so the **client owns the front cutoff**:
- **`score`** — raw fused score (implementation detail; kept for transparency).
- **`confidence`** ∈ [0,1] — `score ÷ branch-top` (**relative**): how strong within its branch. A flat
  cluster sits near `1.0`; a peaked query shows one near `1.0` and the rest low. Threshold this for
  per-branch front density.
- **`agreement`** ∈ [0,1] — `score ÷ fixed-reference` (**absolute, universal**): fraction of maximal
  cross-retriever agreement, on a query-independent scale — so one fixed threshold behaves the same
  across every query (and across branches). Use it to feature only genuinely-strong leads.
- **`featured`** — a server **default hint** only (top few near a branch's top); recompute your own
  front set from `confidence`/`agreement` if you want different density. Keep the full `n` behind a
  "browse all" affordance regardless.

See **[Rendering leads](lead-rendering.md)** for the full recipe — the front-cutoff algorithm,
tunable knobs, worked examples, and layout mapping.

- **branch** = a study dimension; **leads** = pointers to go deeper.
- `suggested_layout`: **hero** (one dominant result) · **deck** (one branch, many leads) ·
  **tree** (several branches) · **explore** (weak / no strong lead). The client owns the final
  layout; this is only a hint.
- The same `{kind, label, featured, n, leads}` + `suggested_layout` contract is returned by
  `POST /api/ask/branched` and `POST /api/search/branched`.

## Following drill links → shoresh

The card `drill`/`syntax` paths point at shoresh. To localize per-word data, append
`?gloss_lang=<DisplayName>`.

> **Naming note:** bcv-RAG's `lang` is an **ISO code** (`ind`); shoresh's `gloss_lang` is a
> **display name** (`Indonesian`). The drill links don't carry it — you append it. Get valid
> names from `GET {SHORESH_BASE}/gloss-languages`, or map ISO → name (`eng`→`English`,
> `spa`→`Spanish`, `deu`→`German`, `ind`→`Indonesian`, …).

**`GET {SHORESH_BASE}/verse/{USFM}/{chapter}/{verse}?gloss_lang=Indonesian`**

```jsonc
{ "book": "JHN", "chapter": 3, "verse": 16, "lxx": [ ... ],
  "spine": { "language": "grc", "words": [
    { "idx": 3, "surface": "ἠγάπησεν", "lemma": "ἀγαπάω", "strong": "G25",
      "morph": "...", "translit": "...",
      "gloss": "cinta",                     // localized per-word gloss (Hebrew + Greek)
      "sense": "...",                       // Hebrew only: binyan-correct localized sense
      "domain": "Love, Affection, Compassion" // Greek: Louw-Nida semantic domain
    } ] } }
```

**Numbering follows the reader.** Hebrew words are numbered as in the Hebrew text (Psalm titles are verse 1) and Greek (LXX) words as in the LXX. If your reader's Bible numbers differently, pass its scheme with `?versification=` (`eng`, `rso`, `vul`, `org`, `orgw`, `lxx`, or any scheme bibles publishes a map for): the reference is read in that numbering and the same verse comes back in Hebrew numbering, with `versification` in the response giving the requested scheme, the resolved Hebrew and LXX references and the map revision. `lxx` follows the bibles project's `lxx` scheme (the numbering of Brenton's Septuagint); where our Greek text numbers the verse otherwise, `lxx_text` says where the words stand in it (an empty list: the Greek text does not have the verse). English Psalm 3:1 is Hebrew 3:2; a two-verse Hebrew title such as Psalm 51 comes back whole, each word carrying its own `verse`. An unknown scheme gives `400` and lists the valid ones. bcv-RAG passage cards pick the scheme from the reader's language and carry it as `numbering`.

Hebrew words carry a **semantic group** instead of a Louw-Nida domain (CC0, built from our own
semantic-neighbour data; it replaced SDBH's non-redistributable `core` axis in 2026-10). The group is
named by a Hebrew exemplar word, and `domain` holds that Hebrew label. Add `domain_gloss=true` to append
the exemplar's gloss in `gloss_lang`:

```jsonc
// GET {SHORESH_BASE}/verse/GEN/22/2?domain_gloss=true
{ "surface": "בִּנְךָ", "strong": "H1121", "gloss": "son",
  "domain": "בֵּן · son",                  // "בֵּן" without domain_gloss
  "group": { "id": "c33", "label": "בֵּן", "label_strong": "H1121", "gloss": "son",
             "size": 1, "confidence": "high", "share": 0.967 } }
```

`confidence` is `high` when the word's membership is confirmed by its usage in the text and `extended`
when it rests on lexical evidence only (shared roots, scholarly synonym lists, LXX renderings). Clients
that want the most precise labels can show `high` only. The full membership of a group is
`/domain/{id}?axis=group`.

Hebrew content words also carry a **setting**: the topical setting the word is used in *in this verse*
(a ritual, legal, military, household, wisdom or other setting), the stand-in for SDBH's contextual
domains. Settings are found in the Hebrew text itself (topics over the Leningrad Codex's own paragraphs)
and named by their two most characteristic Hebrew words. The same word can sit in different settings in
different verses. `via` is `word` when the word itself places the verse in that setting and `passage`
when the word is too common or too rare to tell and the passage's main setting is shown. CC BY 4.0
(derived from MACULA Hebrew and the Open Scriptures Hebrew Bible paragraph marks).

```jsonc
// GET {SHORESH_BASE}/verse/LEV/1/9?domain_gloss=true
{ "surface": "הַמִּזְבֵּחָה", "strong": "H4196", "gloss": "altar",
  "setting": { "id": "s01", "label": "מִזְבֵּחַ · altar, עֹלָה · burnt offering", "via": "word" } }
// without domain_gloss: "label": "מִזְבֵּחַ, עֹלָה"
```

Every word used in a setting: `/domain/{id}?axis=setting`.

In the Prophets and Writings, Hebrew words can also carry **explanations**: how the classical Hebrew
commentators explain that word in that verse, in Hebrew. Two sources: Metzudat Zion (18th c.), which often
names the sense directly with ענין ("in the sense of") and sometimes corrects a misleading English gloss
(Isa 36:2 בְּחֵיל "rampart": ענין צבאות עם, an army), and Malbim's Beur HaMilot (19th c.), which explains
words and how they differ from near-synonyms. `short` is the first sentence or the explanation without its
cross-references, `text` the full comment; `explained_by` (Metzudat Zion) gives the biblical word it
explains with, when that is unambiguous; `license` is Sefaria's label for the edition; `via` (Malbim)
marks a comment that only pointed elsewhere ("see there"), shown with the text it points to.

```jsonc
// GET {SHORESH_BASE}/verse/PSA/23/2
{ "surface": "בִּנְאוֹת", "strong": "H4999", "gloss": "habitation",
  "explanations": [ { "source": "Metzudat Zion", "heading": "בנאות", "short": "ענין מדור",
                      "text": "ענין מדור כמו נאות השלום (ירמיה כ״ה)", "license": "Public Domain",
                      "explained_by": { "strong": "H4070", "gloss": "dwelling", "translit": "me.dor" } } ] }
```

**`GET {SHORESH_BASE}/wordstudy/{STRONG}?gloss_lang=Indonesian`** — a composite word study:
localized headline `gloss`, `keyness` (how distinctively biblical), `stems` (per-binyan
senses for Hebrew verbs), `lex_senses`, `senses`, `sense_distribution`, `domains`, `group` (Hebrew
semantic group, as in `/verse`), `siblings`, and `tw[]` (Translation-Words articles, each with `title` +
`definition`). Hebrew `domains[]` rows with `axis: "group"` carry the group id, Hebrew label, gloss and
confidence; `settings[]` lists the settings the word is used in, with counts and shares. Hebrew words
also carry `relations` (UBS synonyms/antonyms per dictionary sense, CC BY-SA 4.0) and `distinctions`:
Malbim's (19th c.) explanations of how the word differs from a near-synonym it stands beside in a verse
(צְדָקָה / מִשְׁפָּט: "justice between people, righteousness between a person and God"), in Hebrew, each with
the verse, the partner word and Sefaria's licence label for the edition (Beur HaMilot on the Prophets and
Writings, and Malbim's Torah commentary for Torah words). `menahem` gives Mahberet
Menahem's (10th c., the first Hebrew dictionary of the Bible) sense divisions for the roots the word is
cited under: each division's sense (its ענין phrase, when it has one), an example citation and the cited
verses; `cites_this_word` marks the divisions that cite this word. In `/verse`, a word Menahem cites
carries `menahem` {root, division, of, sense, example}: which of the root's senses this occurrence is.
Hebrew text Public Domain (London 1854, via Sefaria).

**`GET {SHORESH_BASE}/structure/{USFM}/{chapter}/{verse}/syntax`** — the clause→phrase syntax
tree (the passage card's `syntax` link).

## Endpoint reference

### bcv-RAG (`{BCV_RAG_BASE}`)

Key required only on `/api/ask`, `/api/ask/branched` (LLM), `/mcp`, and writes; everything else is open.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/ask` | Question → cited answer + cards + branches |
| POST | `/api/ask/branched` | Same, results as the branch/lead tree |
| GET | `/api/search` | Keyword / structured retrieval; `?semantic=true` adds vector (open, $0) |
| GET | `/api/search/branched` | Search results as branches |
| POST | `/api/study` | Build a study packet for a query |
| GET | `/api/concordance/{word}` | Occurrences of a word |
| GET | `/api/cross-references/{bbcccvvv}` | Cross-references for a verse (8-digit ref) |
| GET | `/api/entities`, `/api/entity/{id}` | Biblical people/places |
| GET | `/api/topics`, `/api/topic/{id}` | Topical index |
| GET | `/api/trees`, `/api/tree/{name}[/{path}]` | Browsable trees (entities, topics) |
| GET | `/api/chunk/{chunk_id}` | Raw source chunk behind a citation |
| GET | `/api/health` · `GET /` | Liveness / discovery (open) |
| POST/GET | `/mcp` | MCP tool surface |

### shoresh (`{SHORESH_BASE}`) — all accept `?gloss_lang=` where a gloss is returned

| Path | Purpose |
|---|---|
| `/verse/{book}/{ch}/{v}` | Interlinear: per-word gloss, sense, domain (+ Septuagint parallel for Tanakh verses). Add `?versification=<scheme>` (the reader's numbering, see below) |
| `/wordstudy/{strong}` | Composite word study (gloss, stems, senses, domains, TW articles) |
| `/word/{strong}` | Concordance for a Strong's number |
| `/senses/{strong}` | Sense distribution for a Strong's number |
| `/lexeme/{lex}` | Lexeme profile (stems × senses × counts × sample refs); `lex` is a MACULA lexeme id (`hbo:6942`) or a Strong's code |
| `/concept/{word}` | Words sharing a concept |
| `/domain/{code}` | Every lexeme in a semantic domain: `axis=sdbg` (Louw-Nida, default), `axis=group` (Hebrew semantic group, ids like `c27`), `axis=setting` (Hebrew setting, ids `s01`-`s40`); `axis=core` is an alias of `group`, `axis=ctx` of `setting` |
| `/tw/{strong}` | Translation-Words article(s) for a Strong's number |
| `/bridge/{strong}` | Hebrew ↔ Greek (LXX) equivalents |
| `/lxx-lexeme/{wordid}` | LXX-only Greek lexeme lookup (words with no Strong's number — `/verse` returns `wordid` on these in place of `strong`) |

| `/morph` | Morphology search |
| `/structure/{book}/{ch}/{v}[/syntax]`, `/verse/{book}/{ch}/{v}/tree` | Verse clause/phrase structure (MACULA) |
| `/scaffold/{book}/{ch}` | Chapter scaffold for an interlinear: every Hebrew/Greek token keyed by its MACULA token key, with language (hbo/arc/grc), lemma, lexeme, gloss (`?gloss_lang=`, Hebrew), morphology and clause/phrase ids; clauses carry `parent` and `depth`. Join it in the client to a lexeme-aligner compact alignment and the edition text: see [examples/interlinear](examples/interlinear) |
| `/speakers`, `/speakers/at/{book}/{ch}/{v}`, `/speaker/{name}` | Speaker / red-letter index |
| `/participants/{book}/{ch}/{v}`, `/coref/…`, `/frame/…` | Coreference / semantic-role data |
| `/gloss-languages` | Languages available for `gloss_lang` (display names) |
| `/words`, `/gloss/{word}` | Vocabulary lookups for a trainer |
| `/health` | Liveness |

Note for the Septuagint words in `/verse` `lxx.words[]` once the GLAUx store is in use (see `shoresh/lxx/README.md`): `strong` is the lemma-level number, an optional `strong_form` carries the classic number of the form, `gloss` follows `strong_form`, an optional `morph_inferred` marks a name whose case/number/gender was filled from its context, and gaps inside `morph` are written `-`.

## Notes & good practices

- **Don't hard-code English** — either omit `lang` (auto-detect) or pass the reader's UI
  language; pass `"lang": "en"` only where you specifically need English.
- **Read the resolved `lang`** from each answer and use it consistently for display and for
  the `gloss_lang` you append to drill links.
- **Treat cards as additive** — new `kind`s may appear; render what you recognize, ignore
  the rest. Same for extra fields on existing objects.
- **8-digit refs** (`bbcccvvv`) encode book·chapter·verse (`43003016` = John 3:16); shoresh
  paths use the 3-letter USFM code + numeric chapter/verse instead.
- **Errors** are standard HTTP: `401` (missing/invalid key), `400` (bad parameters), `422`
  (validation). Endpoints are best-effort — enrichment that can't be produced is simply
  omitted rather than failing the whole response.
