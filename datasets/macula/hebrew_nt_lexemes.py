"""Tanakh lexemes for Hebrew NT parts the tagger left without a Strong's number (hebrew-nt-source v0.4, 2026-12-03).

The tagger's table gives a lemma to every part but a Strong's number only where it could place the lemma. A part with no
Strong's number used to get a key of its own per written form (`hbo:new-<n>`), so one word could stand under several keys
(תלמידי hbo:new-51, תלמידים hbo:new-244, and תלמיד under hbo:8527). Two rules give such a part a Tanakh lexeme; a part
neither rule reaches keeps a minted key.

1. `tanakh_lemma`: the consonants of the tagger's lemma, in the tagger's class, are a MACULA Hebrew lemma (tanakh-analysis
   v0.3, hbo/words.parquet) with one Strong's number on 90% or more of its Tanakh parts.
   Measured on the parts the tagger itself gave a Strong's number by model (basis `model`, heb_scg): this rule names the
   same number on 10,745 of 11,246 (95.5%).
2. `nt_plural`: a noun whose lemma is a plural or construct form (ends in ים or י, as the tagger left תלמידי) where the
   lemma without the ending is a lemma the same edition's table already gives one Strong's number on 3 parts or more (90%
   or more of them), and the whole lemma is not itself a Tanakh lemma (פרי stays פרי). Read by hand on heb_scg: 212 parts,
   149 of them תלמידי -> תַּלְמִיד, right on about nine in ten parts (wrong: אדני -> אֶדֶן, רחמי -> רֶחֶם).
   Wider rules were measured and left out: any ending and the Tanakh's lemmas (17 of 40 wrong), the stem piece (87%), the
   written form (86%).

`basis` of the result: `tanakh_lemma` or `nt_plural`. The tagger's own Strong's numbers are not changed.
"""
from __future__ import annotations

import collections
import unicodedata as ud
from pathlib import Path

import pyarrow.parquet as pq

from macula import build_hebrew_nt_parts as bnp
from macula import build_hebrew_parts as hp

HERE = Path(__file__).resolve().parent
TANAKH = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo" / "words.parquet"
SHARE = 0.9
PLURAL_ENDINGS = ("ים", "י")
PLURAL_MIN = 3


def skel(s):
    return hp.skel(bnp.CANT.sub("", ud.normalize("NFC", s or "")).replace("־", ""))


def _one(c: collections.Counter, minn: int = 1):
    if not c:
        return None
    s, n = c.most_common(1)[0]
    return s if n >= minn and n / sum(c.values()) >= SHARE else None


def tanakh_lemmas(path: Path = TANAKH) -> dict:
    lem = collections.defaultdict(collections.Counter)
    for r in pq.read_table(path, columns=["class", "lemma", "strong"]).to_pylist():
        if r["strong"]:
            lem[(r["class"], skel(r["lemma"]))][r["strong"]] += 1
    return lem


def resolve(rows: list[dict], tanakh: dict) -> dict:
    """{(book, chapter, verse, i, part): (strong, basis)} for the rows with no Strong's number that a rule reaches"""
    own = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["strong"] and r["class"] != "verse-number":
            own[(r["class"], skel(r["lemma"]))][r["strong"]] += 1
    tanakh_skels = {k[1] for k in tanakh}
    out = {}
    for r in rows:
        if r["strong"] or r["class"] == "verse-number":
            continue
        key = (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
        L = skel(r["lemma"] or r["text"])
        s = _one(tanakh.get((r["class"], L)))
        if s:
            out[key] = (s, "tanakh_lemma")
            continue
        if r["class"] != "noun" or L in tanakh_skels:
            continue
        best = None
        for e in PLURAL_ENDINGS:
            if L.endswith(e) and len(L) - len(e) >= 2:
                c = own.get(("noun", L[:-len(e)]))
                s = _one(c, PLURAL_MIN) if c else None
                if s and (best is None or c[s] > best[1]):
                    best = (s, c[s])
        if best:
            out[key] = (best[0], "nt_plural")
    return out
