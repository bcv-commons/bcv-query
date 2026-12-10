"""Which Tanakh verses may not serve as evidence for each other: parallel passages and near repeats (the Hebrew Bible's
counterpart of nt_parallels.py, asked for by anaf 2026-12-10 for its rule pool's split). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.tanakh_parallels --out DIR

Verses are numbered as MACULA Hebrew (the Hebrew text's own numbering: Psalm titles are verse 1). OUT/parallels.tsv, both
directions of every pair, the same columns as nt_parallels:
  verse, other    the two verses
  by              every rule that names the pair, `,` joined:
    list          the two verses lie in two passages the BSB's section headings give as parallel ("(2 Samuel 5:1-10)"; public
                  domain, shoresh/interlinear/data/bsb) and share Hebrew content lexemes: IDF cosine >= 0.3 and two lexemes or more.
                  The headings also cite passages that are only alike in theme (Genesis 14 and Psalm 110): the word test keeps those out
    hebrew        the verses share Hebrew content lexemes (noun, verb, adjective, numeral; lemma + Strong's): IDF cosine >= 0.7, four
                  lexemes or more, and each verse has five content lexemes or more. Stricter than the New Testament's (0.4, two): the
                  Tanakh's formulas (וַיְדַבֵּר יְהוָה אֶל־מֹשֶׁה לֵּאמֹר) tie short verses everywhere, and at 0.4 one connected group held
                  19,720 of the 23,213 verses
    near          within two verses of a `list` pair that has a second `list` pair within three verses (a run: the same passage). Only
                  from `list`: grown from `hebrew` pairs too, the runs of the laws chained the Torah and the histories into one group
    passage       the two passages stand together in tanakh_parallels_check.tsv (written by a model from general knowledge, no human check)
  sim             that cosine
OUT/check.json: how many verses of the known passages find a partner in the other passage, rule by rule, without `passage`, and
  how many verses each verse loses. OUT/components.tsv: verse, component (the connected groups of the whole table, for dealing
  whole groups into one part of a split; a verse with no partner has none and is not listed).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sqlite3
from pathlib import Path

import numpy as np

from macula.build_parallel_substitutions import passage_pairs

HERE = Path(__file__).resolve().parent
SPINE = HERE / "macula-spine.db"
KNOWN = HERE / "tanakh_parallels_check.tsv"
CONTENT = ("noun", "verb", "adj", "num")
MIN_SIM, MIN_SHARED, MIN_LEX, LIST_SIM, LIST_SHARED, RUN, WIDEN = 0.7, 4, 5, 0.3, 2, 3, 2
RULES = ("list", "hebrew", "near", "passage")
REF = re.compile(r"^(\w{3}) (\d+):(\d+)(?:-(?:(\d+):)?(\d+))?$")


def bags():
    """verse -> its Hebrew content lexemes; verses in book order"""
    b, order = collections.defaultdict(set), {}
    con = sqlite3.connect(SPINE)
    for key, book, c, v, lemma, strong, cls in con.execute(
            "select key, book, chapter, verse, lemma, strong, class from macula_words where lang = 'hbo' order by key"):
        ref = f"{book} {c}:{v}"
        order.setdefault(ref, len(order))
        if cls in CONTENT and lemma:
            b[ref].add(f"{lemma}|{strong}")
    return [r for r, _ in sorted(order.items(), key=lambda x: x[1])], b


def vectors(verses, b):
    df = collections.Counter(x for s in b.values() for x in s)
    col = {x: i for i, x in enumerate(sorted(df))}
    n = len(verses)
    X, B = np.zeros((n, len(col)), np.float32), np.zeros((n, len(col)), np.float32)
    for i, v in enumerate(verses):
        for x in b.get(v, ()):
            X[i, col[x]], B[i, col[x]] = math.log(n / df[x]), 1
    X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
    return X, B


def pairs_above(X, B, min_sim, block=2000):
    """{(i, j): sim} for i != j with sim >= min_sim and LIST_SHARED shared lexemes or more"""
    out = {}
    for s in range(0, len(X), block):
        S, C = X[s:s + block] @ X.T, B[s:s + block] @ B.T
        for a, j in zip(*np.nonzero((S >= min_sim) & (C >= LIST_SHARED))):
            if s + a != j:
                out[(s + int(a), int(j))] = float(S[a, j])
    return out


def span(at, book, c1, v1, c2, v2):
    return [i for r, i in at.items() if r.startswith(book + " ") and (c1, v1) <= tuple(map(int, r[4:].split(":"))) <= (c2, v2)]


def parse(ref):
    m = REF.match(ref)
    b, c1, v1 = m.group(1), int(m.group(2)), int(m.group(3))
    c2 = int(m.group(4)) if m.group(4) else c1
    v2 = int(m.group(5)) if m.group(5) else v1
    return b, c1, v1, c2, v2


def passages(at):
    out = []
    for line in KNOWN.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, *refs = line.split("\t")
        out.append((name, refs, [span(at, *parse(r)) for r in refs]))
    return out


def neighbours(verses, k):
    key = [(r[:3], *map(int, r[4:].split(":"))) for r in verses]
    ix = {x: i for i, x in enumerate(key)}
    return [[ix[(b, c, v + d)] for d in range(-k, k + 1) if (b, c, v + d) in ix] for b, c, v in key]


def build():
    verses, b = bags()
    at = {v: i for i, v in enumerate(verses)}
    X, B = vectors(verses, b)
    P = {r: set() for r in RULES}
    sims = pairs_above(X, B, LIST_SIM)
    n_lex = B.sum(1)
    P["hebrew"] = {p for p, s in sims.items() if s >= MIN_SIM and float(B[p[0]] @ B[p[1]]) >= MIN_SHARED
                   and min(n_lex[p[0]], n_lex[p[1]]) >= MIN_LEX}
    for ba, sa, ea, bb, sb, eb in passage_pairs():
        A, Bv = span(at, ba, *sa, *ea), span(at, bb, *sb, *eb)
        for i in A:
            for j in Bv:
                if (i, j) in sims:
                    P["list"] |= {(i, j), (j, i)}
    seed = P["list"]
    run, wide = neighbours(verses, RUN), neighbours(verses, WIDEN)
    for a, c in seed:
        if sum((x, y) in seed for x in run[a] for y in run[c]) >= 2:
            P["near"] |= {(x, y) for x in wide[a] for y in wide[c] if x != y}
    P["near"] -= P["list"] | P["hebrew"]
    known = passages(at)
    for _, _, ps in known:
        for i, A in enumerate(ps):
            for j, Bv in enumerate(ps):
                if i != j:
                    P["passage"] |= {(x, y) for x in A for y in Bv if x != y}
    return verses, X, P, known


def found(pairs, known):
    part = collections.defaultdict(set)
    for a, c in pairs:
        part[a].add(c)
    ok = [bool(part[v] & set(B)) for _, _, ps in known for i, A in enumerate(ps) for j, B in enumerate(ps) if i != j for v in A]
    return [sum(ok), len(ok), round(sum(ok) / max(1, len(ok)), 3)]


def per_verse(pairs, n):
    c = np.zeros(n, int)
    for a, _ in pairs:
        c[a] += 1
    return [float(np.median(c)), round(float(c.mean()), 1), int(c.max()), int((c == 0).sum())]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    verses, X, P, known = build()
    every = set().union(*P.values())
    with open(a.out / "parallels.tsv", "w", encoding="utf-8") as f:
        f.write("verse\tother\tby\tsim\n")
        for i, j in sorted(every):
            f.write(f"{verses[i]}\t{verses[j]}\t{','.join(r for r in RULES if (i, j) in P[r])}\t{float(X[i] @ X[j]):.3f}\n")
    parent = list(range(len(verses)))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, j in every:
        parent[root(i)] = root(j)
    groups = collections.defaultdict(list)
    for i in {x for p in every for x in p}:
        groups[root(i)].append(i)
    comp = sorted(groups.values(), key=lambda g: min(g))
    with open(a.out / "components.tsv", "w", encoding="utf-8") as f:
        f.write("verse\tcomponent\n")
        for k, g in enumerate(comp, 1):
            for i in sorted(g):
                f.write(f"{verses[i]}\tc{k:05d}\n")
    check, acc = {}, set()
    for r in RULES[:-1]:
        acc |= P[r]
        check[f"up to {r}"] = {"known passages [found, of, share]": found(acc, known),
                               "left out per verse: median, mean, most, verses without": per_verse(acc, len(verses))}
    sizes = sorted((len(g) for g in comp), reverse=True)
    check["the whole table"] = {"pairs, both directions": len(every), "verses": len(verses),
                                "left out per verse: median, mean, most, verses without": per_verse(every, len(verses)),
                                "components": len(comp), "largest components": sizes[:10]}
    check["settings"] = {"min_sim": MIN_SIM, "min_shared": MIN_SHARED, "min_lexemes": MIN_LEX, "list_sim": LIST_SIM, "list_shared": LIST_SHARED,
                         "run": RUN, "widen": WIDEN,
                         "content classes": CONTENT, "known passages": len(known)}
    (a.out / "check.json").write_text(json.dumps(check, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(check, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
