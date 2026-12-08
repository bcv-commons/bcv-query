"""shoresh — original-language anchoring service.

Anchors biblical study on the structure of the original Hebrew/Greek, not on
BCV. Current capabilities are deterministic, $0 reads over the original-
language word stores (lxx.db + spine.db):

  GET /health                       liveness
  GET /                             service descriptor + data status
  GET /verse/{book}/{chapter}/{verse}   Greek (LXX) + Hebrew/Greek (spine) interlinear
  GET /word/{strong}                concordance for a Strong's number (e.g. G2316, H7225)
  GET /structure/{book}/{ch}/{v}    clause/phrase structure (MACULA trees)
  GET /scaffold/{book}/{ch}         original-language tokens of a chapter, keyed for alignment joins
  GET /search?q=&lang=hbo           clause-level original-language semantic search
  GET /words?language=&pos=&...     filtered corpus word sampler (vocab-trainer feed)
  GET /licenses?path=               where the data of each route comes from, and its licence

Every response carries `Link: <.../licenses?path=<route>>; rel="license"` (RFC 8288 link, the registered "license"
relation), pointing to the sources and licences of the route that answered.

The service is reachable from the open internet (Caddy → uvicorn): CORS is open
for the read-only word data, and every route carries a per-IP rate limit
(ratelimit.py). The /search store + model are loaded at startup (not per-request)
so a scale-to-zero cold start doesn't load the model mid-request and 502.
"""
from __future__ import annotations

import logging
import math
import os
from urllib.parse import quote
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

import corpus
import data
import licenses
import vrsmap
from interlinear import normalization
from interlinear import serve as interlinear
from interlinear.morphology import expand_grammar
from macula_spine import read as macula
from ratelimit import limiter
from references import BOOK_NUMBERS, norm_strong

logger = logging.getLogger("shoresh")

# Legacy: the bcv-corpus URL; only reported by /health and used by the offline clause-vector builds.
CORPUS_URL = os.environ.get("CORPUS_URL", "")

# Loaded clause vector stores, keyed by language (populated at startup).
SEARCH: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    from search import store as vstore
    for lang in ("hbo", "grc"):
        if vstore.exists(lang):
            try:
                SEARCH[lang] = vstore.ClauseStore(lang)
                from search.embedder import get_encoder
                get_encoder(lang)               # warm the model at startup
                logger.info("search[%s]: %d clauses loaded + model warm",
                            lang, SEARCH[lang].count)
            except Exception as e:              # serve the rest even if search fails
                logger.warning("search[%s] failed to load: %s", lang, e)
    yield


app = FastAPI(
    title="shoresh",
    description="Original-language anchoring service (Hebrew/Greek structure).\n\n"
                "**Licences:** the data comes from several open sources under different licences. `GET /licenses` lists "
                "them with their attribution, and `GET /licenses?path=/speakers` (any route path) the ones a route draws on. "
                "Every response carries a `Link: <…/licenses?path=…>; rel=\"license\"` header pointing there.",
    version="0.2.0",
    lifespan=lifespan,
    license_info=licenses.code_license_info(),
)

# Per-IP rate limiting (blanket default from ratelimit.py) — shoresh is public.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS: read-only public word data → open to any origin (browser vocab trainers,
# etc.). GET-only, no credentials. Added last so it wraps the rate limiter and a
# preflight OPTIONS still gets CORS headers. Override origins via SHORESH_CORS_ORIGINS
# (comma-separated) to lock down to specific apps.
_cors_origins = os.environ.get("SHORESH_CORS_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_origins.split(",")] if _cors_origins else ["*"],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def license_link(request: Request, call_next):
    """Point every response at the sources and licences of the route that answered (RFC 8288 `rel="license"`)."""
    response = await call_next(request)
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if path:
        response.headers.append("Link", f'<{_public_base(request)}/licenses?path={quote(path, safe="/")}>; rel="license"')
    return response


def _public_base(request: Request) -> str:
    """The service's base URL as the client saw it (behind Caddy the app sees http on the Docker network)."""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


@app.get("/licenses")
def get_licenses(path: str | None = None) -> dict:
    """Where the data comes from and under which licence: every source with its licence and required attribution, and for
    each route the sources it draws on. `path` (a route as listed here, e.g. /speakers/at/{book}/{chapter}/{verse}, or a
    concrete URL path like /speakers/at/GEN/1/3) narrows it to that route."""
    if path is None:
        return licenses.register()
    out = licenses.for_path(path, [r.path for r in app.routes])
    if out is None:
        raise HTTPException(404, f"no route matches '{path}'")
    return out


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "shoresh"}


@app.get("/")
def root() -> dict:
    return {
        "service": "shoresh",
        "purpose": "anchor biblical study on original-language structure (not BCV)",
        "licenses": "/licenses",
        "corpus_url_configured": bool(CORPUS_URL),
        "data": data.databases_status(),
        "search": {lang: store.count for lang, store in SEARCH.items()},
        "endpoints": [
            "/licenses?path=",
            "/verse/{book}/{chapter}/{verse}",
            "/word/{strong}",
            "/gloss/{word}",
            "/concept/{word}",
            "/morph?pattern=&book=&chapter=",
            "/bridge/{strong}",
            "/lxx-lexeme/{wordid}",
            "/structure/{book}/{chapter}/{verse}",
            "/structure/{book}/{chapter}/{verse}/word/{idx}",
            "/search?q=&lang=hbo&k=10&enrich=false&translate=gloss|llm",
            "/words?language=Hebrew|Aramaic|Greek&pos=&stem=&tense=&suffix=&min_rank=&max_rank=&limit=&random=&order=&gloss_lang=",
            "/gloss-languages?language=Hebrew|Aramaic|Greek",
            "/domain/{code}?axis=sdbg|core|lex|ctx",
            "/genre/{strong}",
            "/wordstudy/{strong}",
            "/speakers",
            "/speaker/{name}  (the rest of the path is the name: /speaker/priests/Levites)",
            "/speakers/at/{book}/{chapter}/{verse}",
            "/coref/{book}/{chapter}/{verse}/word/{idx}",
            "/frame/{book}/{chapter}/{verse}/word/{idx}",
            "/framesearch?role=&arg_strong=&verb_strong=&book=",
            "/participants/{book}/{chapter}/{verse}",
            "/quotations/{book}/{chapter}/{verse}",
            "/parallels/{book}/{chapter}/{verse}",
            "/versify/{scheme}/{book}/{chapter}/{verse}  (deprecated, removal 2026-11-05: use cdn.bibel.wiki/_vrs/map)",
            "/interlinear/chapter/{book}/{chapter}",
            "/interlinear/word/{word_id}?lang=eng",
            "/interlinear/languages",
            "/interlinear/similar/{strong}",
            "/verse/{book}/{chapter}/{verse}/malbim",
            "/files",
            "/files/{name}",
        ],
        "docs": "../docs/original-language-anchoring.md",
    }


@app.get("/verse/{book}/{chapter}/{verse}")
def get_verse(book: str, chapter: int, verse: int, gloss_lang: str = "English",
              domain_gloss: bool = False, versification: str = "org", edition: str | None = None) -> dict:
    """Greek (LXX) + Hebrew/Greek (spine) words of a verse, side by side.
    `gloss_lang` localizes the per-word binyan-correct sense (e.g. German, Spanish).
    Hebrew words carry `group` (CC0 semantic group: id, Hebrew label, gloss, confidence) and `domain`,
    the group's Hebrew label; `domain_gloss=true` appends the localized gloss ("אָב · father").
    Hebrew content words also carry `setting` {id, label, via}: the topical setting the word is used in
    in this verse (e.g. "מִזְבֵּחַ, עֹלָה" = altar / burnt offering), glossed the same way.
    `versification` names the numbering scheme the reference is given in (org = Hebrew, the default; eng, rso = Russian/Slavonic, vul = Latin,
    lxx, orgw, or any scheme bibles publishes a map for). With the MACULA base the Hebrew words come back for the SAME verse in Hebrew numbering
    and the Greek words in LXX numbering, and `versification` in the response shows what was served. Ignored by the UHB base.
    `edition` (e.g. `arb/ARBVDV`, a key of https://cdn.bibel.wiki/dbt/_vrs/index.json) applies to the New Testament: the reference is read in that
    edition's numbering (its `nt` variants: for example Arabic 1TI 6:22 is English 6:21) and the Greek words come back for the corresponding verse(s)."""
    try:
        result = data.verse(book, chapter, verse, gloss_lang, domain_gloss, versification.lower(), edition)
    except ValueError as e:                    # vrsmap.UnknownScheme: no map published for that numbering scheme
        raise HTTPException(400, f"unknown versification {versification!r}: bibles publishes no map for it "
                                 f"(known: {', '.join(vrsmap.schemes())}; published at https://cdn.bibel.wiki/dbt/_vrs/index.json)") from e
    if result["lxx"] is None and result["spine"] is None:
        raise HTTPException(404, f"no original-language words for {book} {chapter}:{verse}")
    return result


@app.get("/verse/{book}/{chapter}/{verse}/malbim")
def get_verse_malbim(book: str, chapter: int, verse: int) -> dict:
    """Malbim's verse commentary in Hebrew (19th c.; on the Torah HaTorah VeHaMitzvah, on the Prophets and
    Writings Beur HaInyan): his comments on this verse in order, each {heading, text, license, edition}.
    `heading` is the words he quotes, or a section title such as השאלות (his questions on the passage)."""
    result = data.commentary(book, chapter, verse)
    if result is None:
        raise HTTPException(404, f"no Malbim commentary for {book} {chapter}:{verse}")
    return result


PUBLIC_DIR = os.environ.get("SHORESH_PUBLIC_DIR", "/data/public")


def _public_manifest() -> dict:
    """manifest.json of the published files (written by publish_files.py), re-read on each call so a
    shipped update is live without a restart."""
    import json
    path = os.path.join(PUBLIC_DIR, "manifest.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"files": []}


@app.get("/files")
def list_files(request: Request) -> dict:
    """Data files published for direct download (the original-language spines): name, bytes, sha256,
    license, source, description, url. Download one with GET /files/{name}; check its sha256 here."""
    m = _public_manifest()
    # The big files are served from a separate DNS-only host (SHORESH_FILES_BASE, e.g. https://files.qombi.com): behind the
    # Cloudflare proxy large downloads stalled intermittently and the free plan discourages them. Without the setting the URL
    # is built as the client saw it (behind Caddy the app sees http on the Docker network).
    base = (os.environ.get("SHORESH_FILES_BASE") or "").rstrip("/")
    if not base:
        base = _public_base(request)
    return {"updated": m.get("updated"),
            "files": [{**f, "url": f"{base}/files/{f['name']}"} for f in m.get("files", [])]}


@app.get("/files/{name}")
@limiter.limit(lambda: os.environ.get("SHORESH_FILES_LIMIT", "8/hour"))
def get_file(request: Request, name: str):
    """One published file (only names listed by /files; supports HTTP Range requests). Tighter per-IP limit
    than the other routes (SHORESH_FILES_LIMIT, default 8/hour): the files are up to 110 MB and the blanket
    limit counts requests, not bytes."""
    from fastapi.responses import FileResponse
    entry = next((f for f in _public_manifest().get("files", []) if f.get("name") == name), None)
    path = os.path.join(PUBLIC_DIR, name)
    if entry is None or os.path.basename(name) != name or not os.path.isfile(path):
        raise HTTPException(404, f"no published file {name!r}; see /files")
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        headers={"X-Content-SHA256": entry.get("sha256", "")})


@app.get("/word/{strong}")
def get_word(strong: str, limit: int = 200) -> dict:
    """Concordance: every occurrence of a Strong's number (G#### Greek / H#### Hebrew)."""
    result = data.concordance(strong, limit=min(limit, 1000))
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@app.get("/senses/{strong}")
def get_senses(strong: str) -> dict:
    """Sense-concordance: a Hebrew Strong's GROUPED by binyan/sense (the Hebrew linguistic core, hbo.db) —
    e.g. H6942 → piel 'consecrate' (63×) · niphal 'be shown holy' (9×) · qal 'be holy' (7×). H#### only."""
    result = data.sense_concordance(strong)
    if "error" in result:
        raise HTTPException(400 if "Hebrew-only" in result["error"] else 503, result["error"])
    return result


@app.get("/lexeme/{lex:path}")
def get_lexeme(lex: str) -> dict:
    """Lexeme profile (the granular anchor a shared Strong's conflates): every stem × sense ×
    count × sample refs. `lex` is a MACULA lexeme id (`hbo:6942`, homographs `hbo:0871a`); a Hebrew
    Strong's code (H0430) is also accepted and resolved to its lexeme(s) — if the code conflates
    multiple homograph lexemes, the response is `{strong, lexemes: [profile, ...]}` instead of a
    single profile."""
    result = data.lexeme_profile(lex)
    if "error" in result:
        if "Hebrew-only" in result["error"]:
            raise HTTPException(400, result["error"])
        raise HTTPException(404 if "no occurrences" in result["error"] else 503, result["error"])
    return result


@app.get("/gloss/{word}")
def get_gloss(word: str) -> dict:
    """Reverse gloss: English word → all Hebrew/Greek Strong's numbers behind it."""
    result = data.gloss_lookup(word)
    if not result["matches"]:
        raise HTTPException(404, f"no Strong's entries found for gloss '{word}'")
    return result


@app.get("/tw/{strong}")
def get_tw(strong: str) -> dict:
    """Translation-Words article(s) explaining a Strong's number (G#### / H####),
    ranked by occurrence. e.g. G0026 → bible/kt/love."""
    result = data.tw_articles(strong)
    if not result["articles"]:
        raise HTTPException(404, f"no Translation-Words article for Strong's '{strong}'")
    return result


@app.get("/domain/{code}")
def get_domain(code: str, axis: str = "sdbg", gloss_lang: str = "English") -> dict:
    """Every lexeme in a semantic domain, glossed — "every word in Love/Affection".
    axis=sdbg (Louw-Nida; Greek + LXX-bridged Hebrew) | lex (native SDBH) | group (CC0 Hebrew
    semantic groups, ids like c27) | setting (CC BY Hebrew settings, ids s01-s40). SDBH's core/ctx
    were retired: axis=core is an alias of group, axis=ctx of setting.
    e.g. /domain/025003 → ἀγάπη, ἀγαπάω, … + the Hebrew the LXX renders into it; /domain/c27?axis=group;
    /domain/s01?axis=setting."""
    result = data.domain_lexemes(code, axis=axis, gloss_lang=gloss_lang)
    if not result["lexemes"]:
        raise HTTPException(404, f"no lexemes in domain '{code}' (axis={axis})")
    return result


@app.get("/wordstudy/{strong}")
def get_wordstudy(strong: str, gloss_lang: str = "English") -> dict:
    """Composite word-study card for a Strong's: gloss, keyness (how distinctively
    biblical — score = zipf_bible − zipf_general, content words only; Hebrew carries
    `modern_he` + `archaic` = extinct in modern Hebrew, Greek carries `koine_general` +
    `scripture_only` = absent from secular/pagan Koine, Aramaic = score only),
    semantic domain(s) + co-domain siblings, senses (polysemy), and cross-language.
    `gloss_lang` localizes the lex_senses dominant-sense labels (per-stem gloss; e.g. German)."""
    result = data.word_study(strong, gloss_lang)
    if not result.get("domains") and not result.get("senses") and not result.get("gloss"):
        raise HTTPException(404, f"no lexical data for Strong's '{strong}'")
    return result


@app.get("/gloss-languages")
def get_gloss_languages(language: str) -> dict:
    """Gloss languages available for a source language — drives the trainer's language
    dropdown. `English` is always present (inline from the corpus); others are the
    `<Lang>.csv` files in resources/word_glosses/<src>/. Availability differs by source
    (e.g. a Hebrew/Aramaic-only set won't appear for Greek)."""
    src = {"Hebrew": "hbo_lexeme", "Aramaic": "hbo_lexeme", "Greek": "grc"}.get(language)
    if src is None:
        raise HTTPException(400, f"language must be Hebrew, Aramaic, or Greek (got '{language}')")
    return {"language": language, "languages": data.gloss_languages(src)}


@app.get("/words")
def get_words(
    language: str,
    pos: str | None = None,
    stem: str | None = None,
    tense: str | None = None,
    suffix: bool | None = None,
    min_rank: int | None = None,
    max_rank: int | None = None,
    limit: int = 50,
    random: bool = False,
    order: str | None = None,
    gloss_lang: str | None = None,
) -> dict:
    """Filtered word sample from the corpus — the vocabulary trainer feed.

    Returns up to `limit` words matching the given criteria, each with full
    morphology, frequency rank, gloss, passage ref, and the surrounding clause
    words with the target word's position marked.

    **language** (required): `Hebrew` | `Aramaic` | `Greek`

    **pos** — comma-separated part-of-speech codes.
    Hebrew/Aramaic: `subs verb prep conj art prde prin advb nmpr intj nega inrg`
    Greek: `verb noun adj adv prep conj det pron ptcl intj num`

    **stem** — comma-separated verbal-stem codes (Hebrew/Aramaic only; ignored for Greek).
    Values: `qal nif piel pual hif hof hit` etc.

    **tense** — comma-separated tense/aspect codes.
    Hebrew: `perf impf wayq impv infc infa ptca ptcp`
    Greek: `aor pres fut perf imperf plup`

    **suffix** — `true` = has pronominal suffix; `false` = no suffix (Hebrew/Aramaic only).

    **min_rank** / **max_rank** — inclusive frequency-rank band. `0` = most frequent lexeme.

    **limit** — number of results (default 50, max 500).

    **random** — if `true`, randomly sample from the filtered pool (so repeated calls vary).

    **order** — how to pick `limit` words from the matching pool:
    `frequency` (most common first — the standard vocab-learning order), `rare`
    (least common first), `random` (= the `random` flag), `pool` (corpus order,
    default). `frequency` selects the actual N most-frequent words of the pool, not
    a random sample — e.g. "the 250 most common Hebrew verbs".

    Response includes `total_pool` (how many words matched before sampling) and
    `count` (words returned). Each word carries: `node lex lexUtf8 language pos
    stem tense rank sfx gloss strong keyness priority ref clauseWords targetIndex`.

    `strong` is the Strong's number (or null where the lex→Strong's bridge has no
    mapping — rare lexemes). `keyness` = how distinctively biblical the word is
    (`{score, anchor}`; score = zipf_bible − zipf_general, higher = more distinctively
    scriptural; content words only). Hebrew (anchor 'he') also carries `modern_he` +
    `archaic` (`== 0`, extinct in modern Hebrew); Greek (anchor 'grc') carries
    `koine_general` + `scripture_only` (`== 0`, absent from secular/pagan Koine — e.g.
    ἀγάπη elevated by scripture); biblical Aramaic (anchor 'arc') carries score only (no
    presence flag — modern Hebrew is the wrong denominator). Function words have no
    keyness. Both presence flags are robust even for rare words where `score` is noisy.

    `priority` (0–100, higher = study sooner) is a ready-made study-priority score
    combining `rank` (frequency, dominant) with `keyness` (distinctiveness, a bonus) —
    a transparent heuristic; clients can re-derive their own from the raw fields.

    **gloss_lang** — return each word's `gloss` already resolved in this language
    (e.g. `Danish`); omitted or `English` keeps the inline corpus gloss. Resolution:
    a verb uses its stem column (qal/nif/…), else the first non-empty stem; a non-verb
    uses `default`, else the first non-empty column — returned as the FULL string
    (synonyms intact, e.g. "sige, tænke"). When set, the pool is restricted to lexemes
    that have a gloss in that language, and the response adds `gloss_lang` + `gloss_pool`
    (distinct lexemes the language covers). See `/gloss-languages` for what's available.
    """
    if limit < 1 or limit > 500:
        raise HTTPException(400, "limit must be 1..500")
    order = (order or ("random" if random else "pool")).lower()
    if order not in ("pool", "random", "frequency", "rare"):
        raise HTTPException(400, "order must be one of: frequency, rare, random, pool")

    lang_to_corpus = {"Hebrew": "hebrew", "Aramaic": "hebrew", "Greek": "greek"}
    corpus = lang_to_corpus.get(language)
    if corpus is None:
        raise HTTPException(400, f"language must be Hebrew, Aramaic, or Greek (got '{language}')")

    pos_list = [p.strip() for p in pos.split(",")] if pos else None
    stem_list = [s.strip() for s in stem.split(",")] if stem else None
    tense_list = [t.strip() for t in tense.split(",")] if tense else None

    # Multilingual glosses (server-side): when gloss_lang is a non-English language,
    # resolve each word's gloss from resources/word_glosses and restrict the pool to
    # lexemes that have a gloss in it (so total_pool stays accurate). Omitted/English
    # keeps the inline corpus gloss.
    gloss_src = "hbo_lexeme" if corpus == "hebrew" else "grc"
    use_glang = bool(gloss_lang) and gloss_lang.strip().lower() != "english"
    lex_filter = None
    if use_glang:
        if gloss_lang not in data.gloss_languages(gloss_src):
            raise HTTPException(400, f"no '{gloss_lang}' glosses for {language} "
                                     f"(available: {data.gloss_languages(gloss_src)})")
        lex_filter = data.gloss_lexemes(gloss_src, gloss_lang)

    try:
        import words_macula as engine
        result = engine.list_words_filtered(
            corpus=corpus,
            language=language if corpus == "hebrew" else None,
            pos=pos_list,
            stem=stem_list,
            tense=tense_list,
            suffix=suffix,
            min_rank=min_rank,
            max_rank=max_rank,
            limit=limit,
            random_sample=random,
            order=order,
            lex_filter=lex_filter,
        )
    except Exception as exc:
        raise HTTPException(503, f"corpus unavailable: {exc}") from exc

    # Per word, via its Strong's: attach keyness (distinctiveness), repair dash/empty
    # per-occurrence glosses (Nestle1904 marks some tokens "-", incl. ὁ) from the lemma's
    # authoritative Strong's gloss, and compute a study-priority score.
    for w in result.get("words", []):
        strong = w.get("strong")
        w["keyness"] = data.keyness_of(strong) if strong else None
        if use_glang:
            import words_macula
            stem_name = words_macula.STEM_NAME.get(w.get("stem"), w.get("stem"))     # hbo_lexeme columns carry MACULA stem names
            g = data.resolve_word_gloss(gloss_src, gloss_lang, w.get("lex", ""), stem_name)
            if g:
                w["gloss"] = g
        elif strong and (corpus == "hebrew" or (w.get("gloss") or "").strip() in ("", "-")):       # MACULA token glosses are inflected phrases ("you.will.consecrate"): use the lexeme's
            lexg = data.resolve_word_gloss("hbo_lexeme", "English", w.get("lex", ""), None) if corpus == "hebrew" else None     # a lexeme's own gloss first: a Strong's number is shared by homographs and prefixes (H0871 is "Atharim", the prefix בְּ is hbo:0871a "in")
            g = {"gloss": lexg} if lexg else data.gloss_of(strong)
            if g and g.get("gloss"):
                w["gloss"] = g["gloss"]
        w["priority"] = _study_priority(w.get("rank"), w["keyness"])

    out = {"language": language, **result}
    if use_glang:
        out["gloss_lang"] = gloss_lang
        out["gloss_pool"] = len(lex_filter)   # distinct lexemes this language glosses
    return out


def _study_priority(rank: int | None, keyness: dict | None) -> float:
    """Study-priority 0–100 (higher = learn sooner). Frequency-dominant: a log map of
    `rank` (rank 0 → 100, ~rank 10000 → 0) gives the standard vocab-learning order; a
    distinctiveness bonus of up to +15 from `keyness` nudges distinctively-biblical words
    up among similarly-frequent ones. A heuristic — re-derivable from rank + keyness."""
    r = 9999 if rank is None else rank
    freq = max(0.0, 100.0 * (1.0 - math.log10(r + 1) / 4.0))
    score = (keyness or {}).get("score") or 0.0
    bonus = max(0.0, min(score, 6.0)) / 6.0 * 15.0
    return round(min(100.0, freq + bonus), 1)


@app.get("/coref/{book}/{chapter}/{verse}/word/{idx}")
def get_coref(book: str, chapter: int, verse: int, idx: int) -> dict:
    """Coreference: who/what the word at this reference points to — "who is 'he/his'
    here". Resolves MACULA referent (Greek) / participantref (Hebrew) / subjref token
    pointers to the entity (lemma, gloss, Strong's). CC BY 4.0."""
    if not macula.available():
        raise HTTPException(503, "macula-spine.db not loaded")
    return macula.coref(book, chapter, verse, idx)


@app.get("/frame/{book}/{chapter}/{verse}/word/{idx}")
def get_frame(book: str, chapter: int, verse: int, idx: int) -> dict:
    """Semantic frame of the verb at this reference — PropBank roles (A0 agent, A1
    patient, …) resolved to their argument tokens. E.g. GEN 1:1 בָּרָא → A0 God,
    A1 heavens + earth. CC BY 4.0."""
    if not macula.available():
        raise HTTPException(503, "macula-spine.db not loaded")
    result = macula.frame(book, chapter, verse, idx)
    if not result.get("verb"):
        raise HTTPException(404, f"no verb frame at {book.upper()} {chapter}:{verse} word {idx}")
    return result


@app.get("/framesearch")
def get_framesearch(
    role: str | None = None,
    arg_strong: str | None = None,
    arg_lemma: str | None = None,
    verb_strong: str | None = None,
    verb_lemma: str | None = None,
    book: str | None = None,
    limit: int = 50,
) -> dict:
    """Search semantic frames — discovery, not just lookup. Find every clause matching
    a role-filler / verb / book filter, each returned as a resolved frame (verb + roles).

    Examples:
    - `?arg_strong=H0430&role=A0` → every clause where **God is the agent** ("what God does")
    - `?arg_strong=G2424&role=A1` → where **Jesus is the patient** ("what is done to Jesus")
    - `?verb_strong=G0025` → the frames of **ἀγαπάω** (who loves whom)
    - add `&book=GEN` to scope. Roles: A0 agent, A1 patient, A2, AA adjunct.

    `arg_*`/`verb_*` take a Strong's (any form: H0430/G0026) or a lemma. Returns
    `{total, count, results}`; `total` is the full match count, `results` up to `limit`.
    CC BY 4.0 (MACULA frames)."""
    if not macula.available():
        raise HTTPException(503, "macula-spine.db not loaded")
    if limit < 1 or limit > 200:
        raise HTTPException(400, "limit must be 1..200")
    result = macula.frame_search(role=role, arg_strong=arg_strong, arg_lemma=arg_lemma,
                                 verb_strong=verb_strong, verb_lemma=verb_lemma,
                                 book=book, limit=limit)
    if result.get("error"):
        raise HTTPException(400, result["error"])
    return result


@app.get("/participants/{book}/{chapter}/{verse}")
def get_participants(book: str, chapter: int, verse: int) -> dict:
    """Participant chain of a verse — every referring word and the entity it points
    to (MACULA participant/referent links). CC BY 4.0."""
    if not macula.available():
        raise HTTPException(503, "macula-spine.db not loaded")
    return macula.participants(book, chapter, verse)


@app.get("/speakers")
def get_speakers() -> dict:
    """All quotation speakers with range counts + divine (red-letter) flag."""
    return data.speakers_list()


@app.get("/speaker/{name:path}")
def get_speaker(name: str, limit: int = 1000) -> dict:
    """Every quotation span a speaker speaks — "what did Jesus say": verse range, word span (MACULA word ids) and
    whether it covers its first/last verse only in part. `divine` marks red-letter speakers (God / Jesus / Holy Spirit)."""
    result = data.speaker_ranges(name, limit=min(limit, 5000))
    if not result["ranges"]:
        raise HTTPException(404, f"no quotations found for speaker '{name}'")
    return result


@app.get("/speakers/at/{book}/{chapter}/{verse}")
def get_speakers_at(book: str, chapter: int, verse: int) -> dict:
    """Who speaks at a verse — the speaker(s) whose quotation covers it. Each hit has its word span (MACULA word
    ids) and `partial`: True when the quotation covers only part of the verse (e.g. "And God said" before it)."""
    return data.speakers_at(book, chapter, verse)


@app.get("/concept/{word}")
def get_concept(word: str, limit: int = 5) -> dict:
    """English concept → Strong's numbers + top occurrences for each."""
    gloss = data.gloss_lookup(word)
    if not gloss["matches"]:
        raise HTTPException(404, f"no Strong's entries found for '{word}'")
    entries = []
    for m in gloss["matches"][:limit]:
        conc = data.concordance(m["strong"], limit=10)
        # CC0 data-derived semantic field (synonyms/same-field + antonyms) — the MARBLE-free
        # 'related words' signal from the semantic-neighbors pack (see /field).
        sf = data.semantic_field(m["strong"])
        entry = {
            "strong": m["strong"], "gloss": m["gloss"],
            "translit": m["translit"], "lang": m["lang"],
            "total_occurrences": conc["count"],
            "sample": conc["occurrences"][:5],
            "field": sf["field"],
        }
        # Homograph-precise split (when this Strong's conflates >1 lexeme) so a caller can pick the
        # sense matching the queried concept instead of the blurred merge.
        if len(sf.get("lexemes", [])) > 1:
            entry["field_by_lexeme"] = sf["lexemes"]
        entries.append(entry)
    return {"concept": word, "entries": entries}


@app.get("/field/{strong}")
def get_field(strong: str, limit: int = 12) -> dict:
    """Semantic field for a Strong's: data-derived (CC0) related codes — synonyms/same-field words
    plus antonyms, each with gloss + relation + confidence. A MARBLE-free alternative to /domain
    (Louw-Nida). Hebrew for now (from the semantic-neighbors pack). Homograph-aware: when a
    Strong's conflates several lexemes it returns them split under `lexemes` (each with its own
    field); `field` stays a flat merged list."""
    return data.semantic_field(strong, limit=min(limit, 30))


@app.get("/genre/{strong}")
def get_genre_context(strong: str, limit: int = 12) -> dict:
    """Words sharing a Strong's per-book occurrence PROFILE — register/setting (Priesthood, Warfare,
    Sanctuary, ...), CC BY 4.0, derived from MACULA Hebrew occurrence counts. NOT a synonym list
    (see /field for that) — two words can share a setting without meaning the same thing, and vice
    versa. Hebrew only."""
    return data.genre_context(strong, limit=min(limit, 30))


@app.get("/quotations/{book}/{chapter}/{verse}")
def get_quotations(book: str, chapter: int, verse: int) -> dict:
    """Tanakh quotations in the NT (X1) for a verse, both directions: `quotes` = Tanakh verses an NT verse quotes
    (via Septuagint Strong's overlap); `quoted_by` = NT verses that quote this Tanakh verse. Each link carries a
    confidence tier + shared Strong's. Empty lists where none."""
    return data.quotations(book, chapter, verse)


@app.get("/parallels/{book}/{chapter}/{verse}")
def get_parallels(book: str, chapter: int, verse: int) -> dict:
    """Synoptic Gospel parallels (X2) for a verse — the same passage in the other Gospels, by shared
    content Greek Strong's. Each carries a confidence tier + shared Strong's. Empty where none."""
    return data.parallels(book, chapter, verse)


@app.get("/versify/{scheme}/{book}/{chapter}/{verse}")
def get_versify(scheme: str, book: str, chapter: int, verse: int, response: Response) -> dict:
    """DEPRECATED, removal on 2026-11-05. Normalize a verse ref to the KJV standard, given its tradition
    `scheme` (`hebrew` = Masoretic, `lxx` = Septuagint, `kjv` = identity). Returns `standard_ref` (→ KJV) and
    `from_standard_ref` (KJV → this scheme), as before, plus `deprecated`, `sunset` and `see`.

    Verse numbering per edition and the maps between schemes belong to the bcv-commons/bibles project, which
    publishes them as pinned files: https://cdn.bibel.wiki/_vrs/map/<scheme>-to-eng.json (`org` = our
    `hebrew`). From STEPBible TVTMS."""
    result = data.versify(scheme, book, chapter, verse)
    url = f"https://cdn.bibel.wiki/_vrs/map/{VERSIFY_CDN_SCHEME.get(scheme, scheme)}-to-eng.json"
    response.headers["Deprecation"] = "true"
    response.headers["Sunset"] = VERSIFY_SUNSET_HTTP
    response.headers["Link"] = f'<{url}>; rel="successor-version"'
    return {**result, "deprecated": True, "sunset": VERSIFY_SUNSET, "see": url,
            "note": "Verse maps are published by bcv-commons/bibles; this endpoint will be removed."}


VERSIFY_SUNSET = "2026-11-05"
VERSIFY_SUNSET_HTTP = "Thu, 05 Nov 2026 00:00:00 GMT"
VERSIFY_CDN_SCHEME = {"hebrew": "org"}          # bibles' name for the Hebrew (Masoretic) scheme


@app.get("/morph")
def morph_search(pattern: str, book: str | None = None,
                 chapter: int | None = None, limit: int = 100) -> dict:
    """Search Hebrew words by morphology pattern (e.g. imperative, participle, verb)."""
    result = data.morph_search(pattern, book=book, chapter=chapter,
                               limit=min(limit, 500))
    if "error" in result:
        raise HTTPException(500, result["error"])
    return result


@app.get("/bridge/{strong}")
def lxx_bridge(strong: str, limit: int = 50) -> dict:
    """Hebrew<->Greek bridge via LXX: how does the Septuagint translate a Hebrew word, or which
    Hebrew word(s) does a given Greek word translate? Accepts either an H#### or G#### Strong's."""
    result = data.lxx_bridge(strong, limit=min(limit, 200))
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@app.get("/lxx-lexeme/{wordid}")
def lxx_lexeme(wordid: str, limit: int = 200) -> dict:
    """LXX-only Greek lexeme lookup — for words with no Strong's number (never occur in the NT, so
    Strong's numbering has no code for them, e.g. Genesis 1:2's ἀκατασκεύαστος). `wordid` is the
    field /verse returns on those words in place of `strong`. Citation form + all attested inflected
    variants; see resources/lxx_orphan_lexemes/README.md."""
    result = data.lxx_lexeme(wordid, limit=min(limit, 1000))
    if "error" in result:
        raise HTTPException(404, result["error"])
    return result


@app.get("/structure/context/batch")
def get_context_batch(refs: str, idx: int = 0) -> dict:
    """Batch word-context lookup in one request: `refs` = comma-separated `CODE/CH/V`
    (e.g. `GEN/1/1,JHN/3/16`). Resolves all in-process, avoiding N sequential
    `/structure/{…}/word/{idx}` round-trips. Returns `{results: {"CODE/CH/V": <context>}}`."""
    parsed: list[tuple[str, int, int]] = []
    for r in refs.split(","):
        r = r.strip()
        if not r:
            continue
        try:
            code, ch, v = r.split("/")
            parsed.append((code, int(ch), int(v)))
        except ValueError:
            raise HTTPException(422, f"bad ref '{r}' (want CODE/CH/V)")
    return {"results": corpus.context_batch(parsed, idx)}


@app.get("/structure/{book}/{chapter}/{verse}")
def get_structure(book: str, chapter: int, verse: int) -> dict:
    """Morphological view of a verse (MACULA tokens)."""
    result = corpus.passage(book, chapter, verse)
    if "error" in result:
        raise HTTPException(503 if "CORPUS_URL" in result["error"] else 404,
                            result["error"])
    return result


@app.get("/structure/{book}/{chapter}/{verse}/syntax")
def get_structure_syntax(book: str, chapter: int, verse: int) -> dict:
    """Whole-verse clause→phrase SYNTAX tree (who-did-what: phrase function Subj / Pred / Objc / …),
    one graph traversal. Hebrew and Greek (MACULA lowfat trees) — the corpus is chosen from the book."""
    result = corpus.syntax(book, chapter, verse)
    if "error" in result:
        raise HTTPException(503 if "not found for" in result["error"] else 404, result["error"])
    return result


@app.get("/syntax/search")
def get_syntax_search(function: str | None = None, strong: str | None = None,
                      lex: str | None = None, book: str | None = None,
                      corpus_id: str | None = None, limit: int = 50, head_only: bool = False) -> dict:
    """Who-did-what search across the MACULA trees: clauses where a lexeme fills a
    phrase function. Identify the word by **strong** (`H0430` / `G0026`) or **lex** (MACULA lexeme id / Greek lemma); filter by **function** (`Subj`/`Subject`/`s`, `Objc`/`Object`/`o`,
    `Pred`, `Adju`/`Adverbial` … — omit to match any). Corpus is pinned by **book** (USFM code,
    optional scope) if given, else inferred from the Strong's prefix. e.g.
    `/syntax/search?strong=H0430&function=Subject` → clauses where *God* is the subject.
    Every hit has `head` (true: the word is a direct part of the phrase or alone;
    false: nested inside it, "the tent OF GOD"); **head_only**=true drops the nested ones."""
    if not strong and not lex:
        raise HTTPException(422, "provide strong= or lex=")
    result = corpus.syntax_search(function=function, strong=strong, lex=lex,
                                  book=book, corpus=corpus_id, limit=limit, head_only=head_only)
    if "error" in result:
        raise HTTPException(404, result["error"])
    data = result.get("data", {})
    if isinstance(data, dict) and "error" in data:
        raise HTTPException(404, data["error"])
    return result


@app.get("/verse/{book}/{chapter}/{verse}/tree")
def get_verse_tree(book: str, chapter: int, verse: int) -> dict:
    """Full syntactic tree of a verse: sentence → clause → phrase → word (superset of
    `/structure/{…}/syntax`, adding the sentence grouping). Hebrew + Greek (MACULA)."""
    result = corpus.tree(book, chapter, verse)
    if "error" in result:
        raise HTTPException(503 if "not found for" in result["error"] else 404, result["error"])
    data = result.get("data", {})
    if isinstance(data, dict) and "error" in data:
        raise HTTPException(404, data["error"])
    return result


@app.get("/scaffold/{book}/{chapter}")
def get_scaffold(book: str, chapter: int, gloss_lang: str | None = None) -> dict:
    """The original-language side of an interlinear, one chapter: every Hebrew/Greek token in text order, keyed by its MACULA token key
    (the key lexeme-aligner publishes in `_index/<BOOK>_keys.json` / `_fn_keys.json`; `content` follows its flag but differs on about 130 tokens of the 440,000 (Psalm titles and ten single tokens, a spine version difference): number `srcOrd` from the aligner's own `_keys.json`, and use this for the token data looked up by key).
    Each token has text, lemma, `lexeme`, Strong's, `gloss`, `sp`, morphology and points to its `clause` and `phrase` by id; `clauses` and `phrases`
    carry the role (`function`), type and clause nesting. Independent of the translation: a client combines it with a compact alignment and the
    edition's text. `gloss_lang` (e.g. German) localizes Hebrew glosses; default is MACULA's English."""
    result = corpus.scaffold(book, chapter, gloss_lang)
    if "error" in result:
        raise HTTPException(404, result["error"])
    return result


@app.get("/structure/{book}/{chapter}/{verse}/word/{idx}")
def get_word_structure(book: str, chapter: int, verse: int, idx: int) -> dict:
    """Clause/phrase/sentence hierarchy for one word, from the MACULA syntax trees."""
    result = corpus.context(book, chapter, verse, word_index=idx)
    if "error" in result:
        raise HTTPException(503 if "CORPUS_URL" in result["error"] else 404,
                            result["error"])
    return result


@app.get("/search")
def search(q: str, lang: str = "hbo", k: int = 10,
           enrich: bool = False,
           translate: str | None = None) -> dict:
    """Clause-level original-language semantic search (e.g. Hebrew via BEREL).

    - translate=gloss: $0 deterministic English→Hebrew via reverse gloss (Mode A)
    - translate=llm: near-$0 LLM translation to Hebrew (Mode B/C, needs API key)
    - enrich=true: include word-level breakdown per result
    """
    store = SEARCH.get(lang)
    if store is None:
        raise HTTPException(503, f"no clause vectors loaded for lang '{lang}' "
                                 f"(loaded: {list(SEARCH) or 'none'} — run search.build)")
    original_query = q
    if translate == "gloss":
        from search.translate import gloss_translate
        q = gloss_translate(q)
    elif translate == "llm":
        from search.translate import llm_translate
        q = llm_translate(q)
    from search.embedder import get_encoder
    qvec = get_encoder(lang).encode([q])[0]
    results = store.search(qvec, k=min(k, 50))
    if enrich and results:
        import re
        ref_re = re.compile(r"^(\S+)\s+(\d+):(\d+)$")
        for r in results:
            m = ref_re.match(r["ref"])
            if not m:
                continue
            v = data.verse(m.group(1), int(m.group(2)), int(m.group(3)))
            spine = v.get("spine")
            if spine and spine.get("words"):
                r["words"] = [
                    {"surface": w["surface"], "strong": w.get("strong", ""),
                     "gloss": w.get("gloss", ""), "lemma": w.get("lemma", "")}
                    for w in spine["words"] if w.get("strong")
                ]
    resp = {"query": q, "lang": lang, "clauses": store.count,
            "results": results}
    if translate and q != original_query:
        resp["original_query"] = original_query
        resp["translate"] = translate
    return resp


@app.get("/interlinear/chapter/{book}/{chapter}")
def get_interlinear_chapter(book: str, chapter: int) -> dict:
    """Per-occurrence Hebrew/Greek interlinear words + English (Berean Standard Bible) translation
    lines for a chapter — a Python port of the gbt-data-api /chapter endpoint. `hebrewGreekWords`/
    `translationLines` match the data-api contract's field names exactly; `book` deliberately stays
    the 3-letter USFM code (not the contract's numeric book id) for consistency with every other
    shoresh route — see shoresh/interlinear/README.md."""
    book_id = BOOK_NUMBERS.get(book.upper())
    if book_id is None:
        raise HTTPException(400, f"unknown book '{book}'")
    words = interlinear.get_chapter(book_id, chapter)
    if words is None:
        raise HTTPException(503, "interlinear hebrew_greek.db not built — see shoresh/interlinear/README.md")
    return {
        "book": book.upper(),
        "chapter": chapter,
        "hebrewGreekWords": words,
        "translationLines": interlinear.get_translation_chapter(book_id, chapter),
    }


@app.get("/interlinear/word/{word_id}")
def get_interlinear_word(word_id: int, lang: str = "eng") -> dict:
    """A single interlinear word: text, Strong's code + root, grammar code (raw + human-readable
    expansion), sense-level lexicon meanings (from shoresh's own in-house UBS-derived senses/
    resources — see data.lexicon_meanings_for_strongs), and its CONTEXTUAL (per-occurrence, human-
    edited) gloss in `lang` — distinct from /gloss's dictionary-level gloss. `lang` defaults to eng;
    null gloss if that language has no db built or no gloss recorded here."""
    word = interlinear.get_word(word_id)
    if word is None:
        raise HTTPException(404, f"word id '{word_id}' not found")
    return {
        "id": word_id,
        "text": word["text"],
        "strongsCode": word["strongsCode"],
        "strongsRoot": word["strongsRoot"],
        "grammar": word["grammar"],
        "grammarExpanded": expand_grammar(word["grammar"]),
        "isRtl": word["strongsCode"].startswith("H"),
        "lexiconMeanings": data.lexicon_meanings_for_strongs(word["strongsCode"], lemma=word["strongsRoot"]),
        "gloss": interlinear.get_gloss(lang, word_id),
        "lang": lang,
    }


@app.get("/interlinear/languages")
def get_interlinear_languages() -> dict:
    """{code, name} for every language with a built per-occurrence gloss db (globalbibletools/data
    coverage) — name falls back to the raw code where no display name is confirmed."""
    return {"languages": interlinear.list_languages()}


@app.get("/interlinear/similar/{strong}")
def get_interlinear_similar(strong: str, mode: str = "root", text: str = "", limit: int = 200) -> dict:
    """Up to `limit` deduplicated verses matching `strong`, plus the true total count and each
    verse's full word sequence with the match highlighted. Two modes:
    - `root` (default): every word sharing `strong`'s Strong's code, regardless of surface form.
    - `exact`: every word whose text exactly matches `text` (required), ignoring punctuation/case —
      independent of Strong's code. `strong` is still used for the response's `root` field either way.
    Complements /word/{strong}'s full per-occurrence concordance with a lighter, verse-deduplicated,
    in-context view."""
    limit = min(limit, 200)
    if mode == "exact":
        if not text:
            raise HTTPException(400, "mode=exact requires a non-empty text= query param")
        verse_ids = interlinear.get_verse_ids_for_text(text, limit)
        total = interlinear.count_verses_for_text(text)
        norm_text = normalization.remove_punctuation(text)
    else:
        mode = "root"
        code = norm_strong(strong)
        verse_ids = interlinear.get_verse_ids_for_strongs(strong, limit)
        total = interlinear.count_verses_for_strongs(strong)
        norm_text = None

    verses = []
    for verse_id in verse_ids:
        ref = interlinear.extract_reference_from_verse_id(verse_id)
        ref["words"] = [
            {
                "id": w["id"],
                "text": w["text"],
                "highlighted": (w["strongsCode"] == code) if mode == "root" else (w["noPunctuation"] == norm_text),
            }
            for w in interlinear.get_verse_words(verse_id)
        ]
        verses.append(ref)

    return {
        "root": interlinear.get_strong_root(strong),
        "total": total,
        "verses": verses,
        "strong": strong,
        "mode": mode,
    }


UPLOAD_SECRET = os.environ.get("UPLOAD_SECRET", "")


@app.post("/upload/{filename}")
async def upload_file(filename: str, request: Request,
                      secret: str = "", chunk: int = -1):
    if not UPLOAD_SECRET or secret != UPLOAD_SECRET:
        raise HTTPException(403, "forbidden")
    if filename not in ("clauses_hbo.npy", "clauses_hbo.sqlite",
                        "clauses_grc.npy", "clauses_grc.sqlite"):
        raise HTTPException(400, "invalid filename")
    from pathlib import Path
    dest = Path("/data") / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    if chunk == 0:
        dest.write_bytes(body)
    elif chunk > 0:
        with open(dest, "ab") as f:
            f.write(body)
    else:
        dest.write_bytes(body)
    total = dest.stat().st_size
    return {"wrote": str(dest), "chunk": chunk, "chunk_bytes": len(body), "total_bytes": total}


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))


if __name__ == "__main__":
    main()
