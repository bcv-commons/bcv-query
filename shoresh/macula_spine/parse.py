"""Build macula-spine.db from MACULA's CC-BY per-token layers (frames / coreference).

  python -m macula_spine.parse            # fetch both TSVs (LFS) + build
  MACULA_GRC_TSV=… MACULA_HBO_TSV=… python -m macula_spine.parse   # use local files

Ingests ONLY the CC BY 4.0 columns (frame, subjref, participantref, referent,
role/class, lemma/strong/gloss). MACULA's copies of the UBS domain/sense columns
(lexdomain/coredomain/contextualdomain/sensenumber/domain/ln) are skipped: they came
"used with permission" (MARBLE). Since 2026-09 UBS publishes its dictionaries as
CC BY-SA 4.0; senses and domains are taken from that release instead
(macula.build_ubs_open, macula.ubs, macula.build_word_senses_ubs), into share-alike outputs.

Pointer ids: Greek token-ids carry an `n` prefix, Hebrew an `o`, and the in-cell
frame/ref pointers drop the prefix (Hebrew) or keep it (Greek). We normalize every
id to its digits (`_key`) as the join key, so resolution is prefix-agnostic and the
two corpora share one namespace without collision (Greek 11 digits / book ≥40,
Hebrew 12 digits / book ≤39).

Tables:
  macula_words(key PK, xml_id, lang, book, chapter, verse, word, lemma, strong,
               gloss, text, role, class, stem,
               person, number, gender, case, tense, voice, mood, degree, state)
  frames(verb_key, role, arg_key)              -- one row per (verb, role, argument)
  refs(src_key, tgt_key, kind)                 -- referent / subjref / participantref

Per-word language (2026-10-07): `wlang` is H/A for Hebrew rows (Aramaic: Daniel, Ezra, Jeremiah 10:11, Genesis 31:47), `after` what follows a
token (space, maqqef). Both are additive columns at the end of macula_words; older databases without them still work (verse_hebrew checks).

Structured morphology (wishlist #2): both MACULA TSVs carry person/number/gender as decomposed
columns already — no code-string parsing needed, just selection. Greek additionally has
case/tense/voice/mood/degree; Hebrew additionally has `state` (construct/absolute). Grammatical
fields (CC-BY), not MACULA's copies of the UBS sense/domain columns.
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stores  # noqa: E402
from references import BOOK_NUMBERS  # noqa: E402  (USFM code → number)

# in a checkout the workshop's folder (its builders read the database there), in the image macula/ beside the app
DB_PATH = (stores.WORKSHOP if stores.WORKSHOP.is_dir() else stores.IMAGE) / "macula-spine.db"

# Greek TSV is a regular file (raw); the Hebrew TSV is Git-LFS (media endpoint).
GRC_URL = "https://raw.githubusercontent.com/Clear-Bible/macula-greek/main/Nestle1904/tsv/macula-greek-Nestle1904.tsv"
HBO_URL = "https://media.githubusercontent.com/media/Clear-Bible/macula-hebrew/main/WLC/tsv/macula-hebrew.tsv"

_REF = re.compile(r"^(\w+)\s+(\d+):(\d+)!(\d+)")   # "GEN 1:1!2" → GEN, 1, 1, 2


def _key(token_id: str) -> str:
    """Normalize a token-id / pointer to its digits (drop the n/o prefix)."""
    return re.sub(r"\D", "", token_id or "")


def _src(url: str, env: str) -> Path:
    p = os.environ.get(env)
    if p:
        return Path(p)
    cache = Path(tempfile.gettempdir()) / Path(url).name
    if not cache.exists():
        print(f"  downloading {url} → {cache}", file=sys.stderr)
        urllib.request.urlretrieve(url, cache)
    return cache


def _rows(path: Path):
    import csv
    with path.open(encoding="utf-8") as fh:
        yield from csv.DictReader(fh, delimiter="\t")


def _parse_ref(ref: str):
    m = _REF.match(ref or "")
    if not m:
        return None
    book, ch, vs, word = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    if book not in BOOK_NUMBERS:
        return None
    return book, ch, vs, word


# Per-language column aliases (the two TSVs name a few fields differently).
# `stem` = verbal stem (Hebrew binyan) — a CC-BY grammatical field, distinct from MACULA's copies of the UBS
# domain/sense columns we skip. Carried so downstream can key senses on (lexeme, stem) with a clean
# (non-BHSA) binyan. Greek has no binyan; its `stem` is empty/NA there.
COLS = {
    "grc": {"lemma": "lemma", "strong": "strong", "gloss": "gloss", "text": "text",
            "role": "role", "class": "class", "stem": "stem",
            "refcols": ["referent", "subjref"]},
    "hbo": {"lemma": "lemma", "strong": "strongnumberx", "gloss": "gloss", "text": "text",
            "role": "role", "class": "class", "stem": "stem",
            "refcols": ["participantref", "subjref"]},
}

# Structured morphology fields: `person`/`number`/`gender` are named identically in both TSVs;
# case/tense/voice/mood/degree exist only in Greek, `state` only in Hebrew — r.get(...) yields ""
# on the other language, which is the correct "not applicable" value (not a parse failure).
MORPH_FIELDS = ("person", "number", "gender", "case", "tense", "voice", "mood", "degree", "state")


def _ingest(con: sqlite3.Connection, path: Path, lang: str) -> tuple[int, int, int]:
    c = COLS[lang]
    nw = nf = nr = 0
    words, frames, refs = [], [], []
    for r in _rows(path):
        parsed = _parse_ref(r.get("ref", ""))
        if not parsed:
            continue
        book, ch, vs, word = parsed
        k = _key(r.get("xml:id", ""))
        if not k:
            continue
        words.append((k, r.get("xml:id", ""), lang, book, ch, vs, word,
                      r.get(c["lemma"], ""), r.get(c["strong"], ""), r.get(c["gloss"], ""),
                      r.get(c["text"], ""), r.get(c.get("role", ""), "") or "",
                      r.get(c.get("class", ""), "") or "",
                      r.get(c.get("stem", ""), "") or "",
                      *(r.get(f, "") or "" for f in MORPH_FIELDS),
                      (r.get("lang", "") or "") if lang == "hbo" else "",     # wlang: per-WORD language, H (Hebrew) / A (Aramaic)
                      r.get("after", "") or ""))                                # what follows the token: space, maqqef, ...
        nw += 1
        # frame: "A0:<id>;<id> A1:<id>" → one row per (role, arg)
        for token in (r.get("frame", "") or "").split():
            if ":" not in token:
                continue
            role, _, args = token.partition(":")
            for a in args.split(";"):
                ak = _key(a)
                if ak:
                    frames.append((k, role, ak)); nf += 1
        # coreference / subject pointers
        for kind in c["refcols"]:
            for a in (r.get(kind, "") or "").split():
                ak = _key(a)
                if ak:
                    refs.append((k, ak, kind)); nr += 1
    con.executemany("INSERT OR IGNORE INTO macula_words VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", words)
    con.executemany("INSERT INTO frames VALUES (?,?,?)", frames)
    con.executemany("INSERT INTO refs VALUES (?,?,?)", refs)
    return nw, nf, nr


def build() -> None:
    grc = _src(GRC_URL, "MACULA_GRC_TSV")
    hbo = _src(HBO_URL, "MACULA_HBO_TSV")
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
        CREATE TABLE macula_words(key TEXT PRIMARY KEY, xml_id TEXT, lang TEXT,
            book TEXT, chapter INT, verse INT, word INT,
            lemma TEXT, strong TEXT, gloss TEXT, text TEXT, role TEXT, class TEXT, stem TEXT,
            person TEXT, number TEXT, gender TEXT, case_ TEXT, tense TEXT, voice TEXT,
            mood TEXT, degree TEXT, state TEXT, wlang TEXT, after TEXT);
        CREATE TABLE frames(verb_key TEXT, role TEXT, arg_key TEXT);
        CREATE TABLE refs(src_key TEXT, tgt_key TEXT, kind TEXT);
    """)
    for path, lang in [(grc, "grc"), (hbo, "hbo")]:
        nw, nf, nr = _ingest(con, path, lang)
        print(f"  {lang}: {nw} tokens, {nf} frame-args, {nr} ref-pointers", file=sys.stderr)
    con.executescript("""
        CREATE INDEX ix_words_ref ON macula_words(book, chapter, verse, word);
        CREATE INDEX ix_words_strong ON macula_words(strong);
        CREATE INDEX ix_frames_verb ON frames(verb_key);
        CREATE INDEX ix_frames_arg ON frames(arg_key);
        CREATE INDEX ix_refs_src ON refs(src_key);
    """)
    con.commit()
    con.close()
    print(f"\nWrote {DB_PATH} ({DB_PATH.stat().st_size // 1024} KB)", file=sys.stderr)


if __name__ == "__main__":
    print("building macula-spine.db ...", file=sys.stderr)
    build()
    print("done.", file=sys.stderr)
