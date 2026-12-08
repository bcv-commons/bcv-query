"""Verse numbers of our Septuagint store (GLAUx) where they are not the standard Septuagint's (2026-12-08).

The lxx scheme (resources/versification/schemes/lxx.tsv) describes the standard numbering (Rahlfs; data/vrs/lxx.vrs). GLAUx's text is another edition: in some chapters
it is numbered as the English Bible, in a few places a verse is joined or split. There the scheme must not be used. `standard(book, chapter, verse)` gives the KJV
verse for these places and None everywhere else (use the scheme). Found by matching every verse of the store to the Masoretic verse whose words it translates (Hebrew
lexemes through lxx_bridge.tsv) and read where the match left a doubt. Single odd verses in Exodus 36-40, Joshua 15 and Nehemiah 7 are not covered.
"""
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
    **{("EXO", 28, v): ("EXO", 28, v + 4) for v in range(26, 40)},
    ("EXO", 40, 7): ("EXO", 40, 9), ("EXO", 40, 8): ("EXO", 40, 10), ("EXO", 40, 9): ("EXO", 40, 10), ("EXO", 40, 26): ("EXO", 40, 29),
    **{("EXO", 40, v): ("EXO", 40, v + 2) for v in range(10, 26)}, **{("EXO", 40, v): ("EXO", 40, v + 6) for v in range(27, 33)},
    **{("EXO", 35, v): ("EXO", 35, t) for v, t in {8: 9, 9: 10, 10: 11, 11: 12, 12: 17, 13: 18, 14: 8, 15: 13, 16: 14, 17: 16, 18: 19}.items()},
    **{("EXO", 36, v): ("EXO", 39, v - 7 if v < 24 else v - 8 if v < 39 else v - 9) for v in range(9, 41)},
    **{("EXO", 39, v): ("EXO", 39, t) for v, t in {14: 33, 15: 35, 17: 37, 18: 36, 19: 41, 20: 40, 21: 34}.items()},
    **{("NUM", 27, v): ("NUM", 27, v + 1) for v in range(4, 8)},
    ("NUM", 21, 20): ("NUM", 21, 21), ("NUM", 21, 21): ("NUM", 21, 22),
    ("DEU", 5, 17): ("DEU", 5, 17), ("DEU", 5, 18): ("DEU", 5, 18),     # murder, adultery: the order of the Hebrew
    ("1KI", 5, 1): ("1KI", 4, 21), ("1KI", 5, 5): ("1KI", 4, 29),
}


def standard(book: str, chapter: int, verse: int):
    chapter, verse = int(chapter), int(verse)
    return (book, chapter, verse) if (book, chapter) in AS_KJV else VERSES.get((book, chapter, verse))
