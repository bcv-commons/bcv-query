"""Checks a tanakh-analysis package: python validate.py [DIR] (default: the folder this file is in). MIT licence.

Every file against SHA256SUMS; the three tables hold the same MACULA parts, once each, with the key (book, chapter, verse,
i, part) unique and agreeing with `macula_id`; every head is a part of the same verse and its columns agree with
`head_macula_id`; a value is given its basis; the compared columns hold only the values value_sets.tsv lists.
"""
import collections
import hashlib
import sys
from pathlib import Path

import pyarrow.parquet as pq

D = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
ok = True


def check(name, good, detail=""):
    global ok
    ok &= bool(good)
    print(("PASS " if good else "FAIL ") + name + (f": {detail}" if detail and not good else ""))


bad = []
for line in (D / "SHA256SUMS").read_text().splitlines():
    h, n = line.split("  ", 1)
    if hashlib.sha256((D / n).read_bytes()).hexdigest() != h:
        bad.append(n)
check("SHA256SUMS", not bad, str(bad[:5]))

W = pq.read_table(D / "hbo" / "words.parquet").to_pylist()
F = pq.read_table(D / "hbo" / "features.parquet").to_pylist()
P = pq.read_table(D / "hbo" / "pieces.parquet").to_pylist()
key = lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
ids = [r["macula_id"] for r in W]
check("words: macula_id unique", len(set(ids)) == len(ids))
check("words: key unique", len({key(r) for r in W}) == len(W))
check("features and pieces: the same parts as words", ids == [r["macula_id"] for r in F] == [r["macula_id"] for r in P])
check("key agrees with macula_id", all(r["macula_id"][8:11] == f"{r['i']:03d}" and int(r["macula_id"][11]) == r["part"] + 1
                                       for t in (W, F, P) for r in t))
check("features and pieces: the key of their words row", all(key(a) == key(b) == key(c) for a, b, c in zip(W, F, P)))
where = {r["macula_id"]: (r["book"], r["chapter"], r["verse"], r["i"], r["part"]) for r in W}
heads = [r for r in P if r["head_macula_id"] is not None]
check("pieces: every head is a part of the same verse",
      all(r["head_macula_id"] in where and where[r["head_macula_id"]][:3] == key(r)[:3]
          and where[r["head_macula_id"]][3:] == (r["head_i"], r["head_part"]) for r in heads))
check("pieces: a root has no head columns", all(r["head_i"] is None and r["head_part"] is None for r in P if r["head_macula_id"] is None))
check("pieces: no part is its own head", all(r["head_macula_id"] != r["macula_id"] for r in heads))
check("features: a value has its basis, a basis its value",
      all(bool(r[f]) == bool(r[f + "_basis"]) for r in F for f in ("person", "number", "gender", "state", "stem", "definite")))
check("words: form and person only on verbs, person only with a form",
      all((r["form"] is None or r["class"] == "verb") and (r["person"] is None or r["form"] is not None) for r in W))
check("pieces: sem_role and ref_status only on a piece that heads a constituent: at most one per word",
      all(c <= 1 for c in collections.Counter((key(r)[:4]) for r in P if r["sem_role"] != "-" or r["ref_status"] != "-").values()))
allowed = collections.defaultdict(set)
for line in (D / "value_sets.tsv").read_text(encoding="utf-8").splitlines()[1:]:
    t, c, v, null, *_ = line.split("\t")
    allowed[(t, c)].add(None if null == "True" else v)
for t, rows in (("words", W), ("features", F), ("pieces", P)):
    for (tt, c), vals in allowed.items():
        if tt == t:
            seen = {r[c] for r in rows}
            check(f"{t}.{c}: only the values listed", seen <= vals, str(sorted(map(str, seen - vals))[:5]))
rels = set((D / "rel_set.tsv").read_text(encoding="utf-8").split("\n")[1:]) - {""}
check("pieces.rel: in the New Testament tagger's label set", {r["rel"] for r in P} <= rels)
check("pieces.rel_full maps to rel", all(r["rel"] == (r["rel_full"] if r["rel_full"] in rels else "other") for r in P))
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
