"""Which part of a Hebrew NT word table a part of the source examples (k1) is (2026-12-07).

k1 was built on the first word tables of hebrew-nt-analysis; the word tables have since been cut again (hebrew-nt-source v0.2 to v0.6), so "the n-th part
with letters of the word" is no longer the same part everywhere. `part_map(ed, rows)` goes by the letters instead. With as many parts as before and no boundary moved
by more than one letter (תלמיד|יו, now תלמידי|ו) it is the n-th part. Else a k1 part is the part that covers most
of its letters, if that is more than half of them; when two k1 parts fall on one part (the new table joined them), the one with more letters keeps it and the
other has none.
"""
from __future__ import annotations

import collections
from pathlib import Path

import pyarrow.parquet as pq

K1 = Path(__file__).resolve().parent / "data" / "source-examples" / "k1"


def n_letters(t):
    return sum("א" <= c <= "ת" for c in t or "")


def spans(texts):
    """[(start, end)] in letters"""
    out, at = [], 0
    for t in texts:
        out.append((at, at + n_letters(t)))
        at = out[-1][1]
    return out


def best(old, new):
    """per old part the index of its new part, or None; old, new: lists of texts of one word"""
    so, sn = spans(old), spans(new)
    if len(old) == len(new) and all(abs(x[1] - y[1]) <= 1 for x, y in zip(so, sn)):
        return list(range(len(old)))
    got = []
    for s, e in so:
        ov = [max(0, min(e, y) - max(s, x)) for x, y in sn]
        j = max(range(len(sn)), key=lambda q: ov[q], default=None)
        got.append(j if j is not None and e > s and ov[j] * 2 > e - s else None)
    for j in set(got) - {None}:
        same = [q for q, g in enumerate(got) if g == j]
        keep = max(same, key=lambda q: so[q][1] - so[q][0])
        for q in same:
            if q != keep:
                got[q] = None
    return got


def part_map(ed: str, rows) -> dict[tuple, int]:
    """(book, chapter, verse, i, k1's n) -> part; rows: the word table's rows (book, chapter, verse, i, part, text, source)"""
    an = collections.defaultdict(list)
    for r in rows:
        if r["source"] is not None and r["text"]:
            an[(r["book"], r["chapter"], r["verse"], r["i"])].append((r["part"], r["text"]))
    words = {w["t"]: (w["book"], w["chapter"], w["verse"], w["w"] - 1) for w in pq.read_table(K1 / ed / "words.parquet", columns=["t", "book", "chapter", "verse", "w"]).to_pylist()}
    k = collections.defaultdict(list)
    for p in pq.read_table(K1 / ed / "pieces.parquet", columns=["t", "n", "text"]).to_pylist():
        if p["t"] in words:
            k[words[p["t"]]].append((p["n"], p["text"]))
    out = {}
    for w, ps in k.items():
        ps, qs = sorted(ps), sorted(an.get(w, []))
        for (n, _), j in zip(ps, best([t for _, t in ps], [t for _, t in qs])):
            if j is not None:
                out[w + (n,)] = qs[j][0]
    return out
