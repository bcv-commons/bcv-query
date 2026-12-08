"""Verse numbers of our Septuagint store (GLAUx) where they are not the standard Septuagint's (2026-12-08).

The lxx scheme (resources/versification/schemes/lxx.tsv) describes the standard numbering (Rahlfs). GLAUx's text is another edition: in some chapters
it is numbered as the English Bible, in a few places a verse is joined or split. There the scheme must not be used. `standard(book, chapter, verse)` gives the KJV
verse for these places and None everywhere else (use the scheme). Found by matching every verse of the store to the Masoretic verse whose words it translates (Hebrew
lexemes through lxx_bridge.tsv) and read where the match left a doubt. Single odd verses in Exodus 36-40, Joshua 15 and Nehemiah 7 are not covered.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

AS_KJV = {("GEN", 32), ("EXO", 22), ("2SA", 19), ("2CH", 2), ("2CH", 14), ("EZK", 21), ("ISA", 64), ("JER", 9), ("NEH", 10)}
VERSES = {
    **{("1SA", 21, v): ("1SA", 21, v) for v in range(4, 16)},           # 21:4 of the standard edition is joined to 21:3
    **{("ISA", 9, v): ("ISA", 9, v) for v in range(1, 15)},
    ("GEN", 42, 39): ("GEN", 43, 1), ("GEN", 35, 21): ("GEN", 35, 22),
    **{("GEN", 43, v): ("GEN", 43, v + 1) for v in range(1, 34)},
    **{("AMO", 6, v): ("AMO", 6, v - 1) for v in range(11, 16)},
    **{("JER", 25, v): ("JER", 49, v + 21) for v in range(14, 19)},
    **{("JER", 29, v): ("JER", 49, v) for v in range(7, 23)},
    **{("JER", 30, v): ("JER", 49, v if v < 6 else v + 22 if v < 12 else v + 11) for v in range(1, 17)},
    **{("JER", 32, v): ("JER", 25, v + 14) for v in range(1, 25)},
    ("NUM", 13, 1): ("NUM", 12, 16), **{("NUM", 13, v): ("NUM", 13, v - 1) for v in range(2, 35)},
    **{("EXO", 25, v): ("EXO", 25, v + 1) for v in range(6, 35)},
    ("EXO", 28, 23): ("EXO", 28, 29), **{("EXO", 28, v): ("EXO", 28, v + 4) for v in range(26, 40)},
    ("EXO", 40, 7): ("EXO", 40, 9), ("EXO", 40, 8): ("EXO", 40, 10), ("EXO", 40, 9): ("EXO", 40, 10), ("EXO", 40, 26): ("EXO", 40, 29),
    **{("EXO", 40, v): ("EXO", 40, v + 2) for v in range(10, 26)}, **{("EXO", 40, v): ("EXO", 40, v + 6) for v in range(27, 33)},
    **{("EXO", 35, v): ("EXO", 35, t) for v, t in {8: 9, 9: 10, 10: 11, 11: 12, 12: 17, 13: 18, 14: 15, 15: 13, 16: 14, 17: 16, 18: 19}.items()},
    **{("EXO", 36, v): ("EXO", 39, v - 7 if v < 24 else v - 8 if v < 39 else v - 9) for v in range(9, 41)},
    **{("EXO", 39, v): ("EXO", 39, t) for v, t in {11: 32, 13: 1, 14: 33, 15: 35, 17: 37, 18: 36, 19: 41, 20: 40, 21: 34}.items()},
    **{("NUM", 27, v): ("NUM", 27, v + 1) for v in range(4, 8)},
    ("NUM", 21, 20): ("NUM", 21, 21), ("NUM", 21, 21): ("NUM", 21, 22),
    ("DEU", 5, 17): ("DEU", 5, 17), ("DEU", 5, 18): ("DEU", 5, 18),     # murder, adultery: the order of the Hebrew
    ("MAL", 4, 4): ("MAL", 4, 5), ("MAL", 4, 5): ("MAL", 4, 6), ("MAL", 4, 6): ("MAL", 4, 4),      # the standard edition: 3:22-24
    ("1KI", 5, 1): ("1KI", 4, 21), ("1KI", 5, 5): ("1KI", 4, 29),
}

# KJV verses that stand inside another verse of the store, or in two (read 2026-12-08)
JOINED = {
    ("GEN", 35, 21): [("GEN", 35, 16)], ("EXO", 39, 38): [("EXO", 39, 16)], ("EXO", 39, 39): [("EXO", 39, 15)], ("EXO", 40, 8): [("EXO", 40, 6)],
    ("EXO", 37, 5): [("EXO", 38, 4)], **{("EXO", 38, v): [("EXO", 38, 24)] for v in (4, 5, 6, 7)}, ("EXO", 38, 27): [("EXO", 39, 4), ("EXO", 39, 5)],
    **{("EXO", 40, v): [("EXO", 38, 27)] for v in (30, 31, 32)}, ("PSA", 13, 5): [("PSA", 12, 6)],
    ("NUM", 21, 20): [("NUM", 21, 19)], ("NUM", 27, 4): [("NUM", 27, 3)], ("1SA", 21, 3): [("1SA", 21, 3)], ("1KI", 4, 27): [("1KI", 5, 1)], ("1KI", 4, 28): [("1KI", 5, 2)],
    ("ISA", 9, 15): [("ISA", 9, 14)], ("JER", 47, 7): [("JER", 29, 7)], ("JER", 25, 13): [("JER", 25, 13)], ("JER", 49, 34): [("JER", 25, 14)], ("AMO", 6, 10): [("AMO", 6, 10), ("AMO", 6, 11)],
}
_BACK: dict = {}
for _own, _kjv in VERSES.items():
    _BACK.setdefault(_kjv, []).append(_own)


def standard(book: str, chapter: int, verse: int):
    chapter, verse = int(chapter), int(verse)
    return (book, chapter, verse) if (book, chapter) in AS_KJV else VERSES.get((book, chapter, verse))


@lru_cache(maxsize=1)
def _scheme() -> tuple[dict, set]:
    """({KJV verse: its verses in the standard Septuagint}, the verses that have a row) from resources/versification/schemes/lxx.tsv; a title is verse 0"""
    root = Path(os.environ.get("BCV_RESOURCES_DIR") or Path(__file__).resolve().parents[2] / "resources")
    back: dict = {}
    for line in (root / "versification" / "schemes" / "lxx.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(("#", "source_ref")):
            (sb, sc), (tb, tc) = (r.split(" ") for r in line.split("\t")[:2])
            own, kjv = ((b, int(c), 0 if v == "title" else int(v)) for b, (c, v) in ((sb, sc.split(":")), (tb, tc.split(":"))))
            back.setdefault(kjv, []).append(own)
    return back, {o for v in back.values() for o in v}


def store_refs(kjv: list) -> list:
    """The store's verses for KJV references, all (book, chapter, verse). Own table only: the `lxx` scheme of the bibles project is Brenton's numbering (since
    2026-12-08), another edition than the store's."""
    back, rows = _scheme()
    out = []
    for ref in kjv:
        std = sorted(back.get(ref) or ([] if ref in rows else [ref]))
        own = JOINED.get(ref) or _BACK.get(ref) or ([ref] if ref[:2] in AS_KJV else [])
        if not own and any(r[:2] in AS_KJV for r in std) and standard(*ref) is None:      # 2 Samuel 18:33 = standard 19:1: the store has it under the KJV number
            own = [ref]
        out += [r for r in own or [r for r in std if standard(*r) is None] if r not in out]          # a verse with its own number is another verse's text
    return out
