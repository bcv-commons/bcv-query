"""Checks a tanakh-analysis package: python validate.py [DIR] (default: the folder this file is in). MIT licence.

Every file against SHA256SUMS; the three tables hold the same MACULA parts, once each, with the key (book, chapter, verse,
i, part) unique and agreeing with `macula_id`; every head is a part of the same verse and its columns agree with
`head_macula_id`; a value is given its basis; the compared columns hold only the values value_sets.tsv lists; from v0.2 the
two tables carried from the Septuagint: their rows parts of the words table, their values on the fitting classes.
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
if (D / "hbo" / "greek_carried.parquet").exists():                 # from v0.2: grammar carried from the Septuagint
    G = pq.read_table(D / "hbo" / "greek_carried.parquet").to_pylist()
    N = pq.read_table(D / "hbo" / "noun_relations.parquet").to_pylist()
    cls = {r["macula_id"]: r["class"] for r in W}
    check("greek_carried, noun_relations: every row a part of words, once", all(where.get(r["macula_id"]) == key(r) for r in G + N)
          and len({r["macula_id"] for r in G}) == len(G) and len({r["macula_id"] for r in N}) == len(N))
    check("greek_carried: verb values on verb parts, with verb_p", all(
        (r["grc_tense"] is None) == (r["verb_p"] is None) and (r["grc_tense"] is None or cls[r["macula_id"]] == "verb")
        and (r["grc_tense"] is not None or (r["grc_mood"] is None and r["grc_voice"] is None)) for r in G))
    check("greek_carried: case and article on noun, pronoun and adjective parts, with nominal_p", all(
        (r["grc_case"] is None) == (r["nominal_p"] is None) == (r["grc_article"] is None)
        and (r["grc_case"] is None or cls[r["macula_id"]] in ("noun", "pron", "adj")) for r in G))
    check("greek_carried: every row has a value", all(r["grc_tense"] is not None or r["grc_case"] is not None for r in G))
    check("greek_carried: the values of the New Testament table", all(
        r["grc_tense"] in (None, "present", "imperfect", "future", "aorist", "perfect", "pluperfect")
        and r["grc_mood"] in (None, "indicative", "subjunctive", "optative", "imperative", "infinitive", "participle")
        and r["grc_voice"] in (None, "active", "middle", "passive")
        and r["grc_case"] in (None, "nominative", "genitive", "dative", "accusative", "vocative") for r in G))
    check("noun_relations: every head a part of the same verse, not the dependent itself", all(
        r["head_macula_id"] in where and where[r["head_macula_id"]][:3] == key(r)[:3] and r["head_macula_id"] != r["macula_id"]
        and where[r["head_macula_id"]][3:] == (r["head_i"], r["head_part"]) for r in N))
    check("noun_relations: form, basis and the carried flag", all(
        r["form"] in ("construct", "suffix") and r["relation"] and r["relation_basis"] == "rule"
        and r["carried_by"] in (None, "pair", "dependent") and (r["carried_by"] is None) == (r["carried_p"] is None)
        and r["relation_carried"] is None and r["carried_agree"] is None for r in N))
    share = [l.split("\t") for l in (D / "lxx_share.tsv").read_text(encoding="utf-8").splitlines()[1:]]
    per = collections.Counter(r["book"] for r in W)
    gv = collections.Counter(r["book"] for r in G if r["grc_tense"] is not None)
    check("lxx_share.tsv: its counts are the tables'", all(int(x[1]) == per[x[0]] and int(x[4]) == gv[x[0]] for x in share)
          and len(share) == len(per))
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
