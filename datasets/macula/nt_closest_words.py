"""For Tanakh words the Hebrew New Testaments do not have: the closest words they do have (make-tanakh-research, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_closest_words --books GEN,DEU --out DIR

Hebrew evidence only: no glosses, no model verdicts, no Greek words. (Greek is used once, to measure how good each kind of evidence is: see `score`.)
words.parquet    one row per noun, verb, adjective of the books whose lexeme has fewer than 3 uses in an edition: edition, book, chapter, verse, part_id, lexeme, class,
                 nt_uses (0, 1, 2), name (proper noun: no neighbours given), neighbours (how many rows closest.parquet has)
closest.parquet  edition, lexeme, class, rank, nt_lexeme, nt_uses (3 or more), score, evidence, cosine
  evidence, "+"-joined:  metzudat = explained by it in Metzudat Zion;  shorashim = explained by it in Radak's Sefer ha-Shorashim;  ubs = synonym in the UBS Dictionary of
              Biblical Hebrew;  parallel = exchanged in a parallel passage;  root = the same root (BDB);  vector = among its 10 nearest words of the same class
  cosine      of the two lexemes' mean vectors (BEREL 3.0, Tanakh and Hebrew NTs), centred
  score       how often pairs with such evidence share one of their two commonest Septuagint equivalents, measured on Tanakh lexemes with 10 or more uses (calibration.json).
              A share of pairs, not the chance that this pair is right; rare words may do worse
Lexemes are compared without their letter (0871a = 0871). At most TOP neighbours, best score first, then cosine.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from macula.nt_example_verses import D, LOCAL, NT, RES, TAN, base, read, table

TOP, NEAR, MIN = 8, 10, 3
CLASSES = ("noun", "verb", "adj")
BANDS = (0.75, 0.65, 0.55, 0.45, 0.0)
num = lambda s: f"hbo:{int(re.sub('[^0-9]', '', s)):04d}"


def evidence():
    """{(a, b): {kind}} both ways, on lexemes without letters"""
    E = collections.defaultdict(set)

    def add(a, b, kind):
        if a != b:
            E[(a, b)].add(kind)
            E[(b, a)].add(kind)
    for kind, f in (("metzudat", "metzudat_zion/candidate_pairs.tsv"), ("shorashim", "sefer_hashorashim/candidate_pairs.tsv"), ("parallel", "parallel_substitutions/candidate_pairs.tsv")):
        for r in table(RES / f):
            add(num(r["strong_a"]), num(r["strong_b"]), kind)
    for r in table(RES / "lexical_relations/hbo.tsv"):
        if r["relation"] == "synonym":
            for o in re.findall(r"H\d+", r["other_strongs"] or ""):
                add(num(r["strong"]), num(o), "ubs")
    roots = collections.defaultdict(set)
    for r in table(RES / "bdb_roots/root_groups.tsv"):
        roots[r["root_id"]].add(num(r["strong"]))
    for g in roots.values():
        for a in g:
            for b in g:
                add(a, b, "root")
    return E


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--books", default="GEN,DEU")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    E = evidence()
    names = {base(r["lexeme"]) for r in table(LOCAL / "animacy/noun-type-v4/noun_type.tsv") if r["type"] == "proper"}
    cls, uses = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    tan = [r for r in read(TAN / "words.parquet", ["book", "chapter", "verse", "class", "lexeme", "macula_id"]) if r["class"] in CLASSES and (r["lexeme"] or "").startswith("hbo:")]
    for r in tan:
        cls[base(r["lexeme"])][r["class"]] += 1
        uses["tanakh"][base(r["lexeme"])] += 1
    for ed in ("heb_scg", "heb_mod"):
        for r in read(NT / ed / "words.parquet", ["class", "lexeme"]):
            if r["class"] in CLASSES and r["lexeme"]:
                cls[base(r["lexeme"])][r["class"]] += 1
                uses[ed][base(r["lexeme"])] += 1
    main_class = {k: c.most_common(1)[0][0] for k, c in cls.items()}
    meta = json.loads((D / "vector-store/lexemes.json").read_text())
    ix = {num(k): i for i, k in enumerate(meta["keys"]) if re.fullmatch(r"h\d+", k)}
    ix = {k: i for k, i in ix.items() if k in main_class}
    X = np.asarray(np.load(D / "vector-store/lexemes.npy", mmap_mode="r")[list(ix.values())], dtype=np.float32)
    X -= X.mean(0)
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-9
    row = {k: i for i, k in enumerate(ix)}
    partners = collections.defaultdict(set)
    for x, y in E:
        partners[x].add(y)

    def near(lex, pool, mat):
        """{neighbour: (evidence kinds, cosine)} of one lexeme among pool (list of lexemes; mat = their rows of X, zero where there is no vector)"""
        out = {}
        cos = mat @ X[row[lex]] if lex in row else None
        if cos is not None:
            for j in np.argsort(-cos)[:NEAR + 1]:
                if pool[j] != lex and pool[j] in row:
                    out[pool[j]] = ({"vector"}, float(cos[j]))
        for p in partners[lex] & set(pool):
            c = float(X[row[lex]] @ X[row[p]]) if lex in row and p in row else None
            out[p] = (out.get(p, (set(), c))[0] | E[(lex, p)], c)
        return out

    def key(kinds, c):
        band = next(i for i, b in enumerate(BANDS) if (c if c is not None else 0) >= b) if c is None or c >= 0 else len(BANDS) - 1
        strong = len(kinds & {"metzudat", "shorashim", "ubs", "parallel"})
        return f"{'2+' if strong > 1 else next(iter(kinds & {'metzudat', 'shorashim', 'ubs', 'parallel'}), 'none')}|{'root' if 'root' in kinds else '-'}|{band}"

    pools = {}
    for where in ("heb_scg", "heb_mod", "tanakh"):
        for c in CLASSES:
            p = sorted(k for k, n in uses[where].items() if n >= (MIN if where != "tanakh" else 10) and main_class[k] == c and k not in names)
            pools[(where, c)] = (p, np.stack([X[row[k]] if k in row else np.zeros(X.shape[1], np.float32) for k in p]))
    # calibration: Tanakh lexemes with 10 or more uses against each other, judged by a shared Septuagint equivalent
    g = collections.defaultdict(list)
    for r in table(RES / "lxx_bridge.tsv"):
        g[num(r["hebrew_strong"])].append((int(r["count"]), r["greek_strong"]))
    greek = {k: {x for n, x in sorted(v, reverse=True)[:2] if n >= 2} for k, v in g.items()}
    hit, n, kinds_n, kinds_hit = (collections.Counter() for _ in range(4))
    for c in CLASSES:
        p, m = pools[("tanakh", c)]
        for lex in p:
            for q, (kinds, cos) in near(lex, p, m).items():
                if greek.get(lex) and greek.get(q):
                    ok = bool(greek[lex] & greek[q])
                    k = key(kinds, cos)
                    for kk in (k, k.rsplit("|", 1)[0], "all"):
                        n[kk] += 1
                        hit[kk] += ok
                    for x in kinds:
                        kinds_n[x] += 1
                        kinds_hit[x] += ok

    def score(kinds, cos):
        k = key(kinds, cos)
        k = k if n[k] >= 30 else k.rsplit("|", 1)[0] if n[k.rsplit("|", 1)[0]] >= 30 else "all"
        return round(hit[k] / n[k], 3)

    fig = {"pairs of the calibration": n["all"], "share right by kind of evidence": {k: [round(kinds_hit[k] / kinds_n[k], 3), kinds_n[k]] for k in kinds_n}}
    words, closest = [], []
    books = set(a.books.split(","))
    for ed in ("heb_scg", "heb_mod"):
        rare, count = {}, collections.Counter()
        for r in tan:
            lex = base(r["lexeme"])
            if r["book"] in books:
                count["content words"] += 1
                if uses[ed][lex] < MIN:
                    rare.setdefault(lex, main_class[lex])
        made = {}
        for lex, c in sorted(rare.items()):
            made[lex] = 0
            if lex in names:
                continue
            p, m = pools[(ed, c)]
            rr = sorted(((score(k, cos), cos if cos is not None else -1, q, k) for q, (k, cos) in near(lex, p, m).items()), key=lambda x: (-x[0], -x[1], x[2]))[:TOP]
            made[lex] = len(rr)
            closest += [{"edition": ed, "lexeme": lex, "class": c, "rank": i, "nt_lexeme": q, "nt_uses": uses[ed][q], "score": s, "evidence": "+".join(sorted(k)), "cosine": round(cos, 4) if cos != -1 else None}
                        for i, (s, cos, q, k) in enumerate(rr, 1)]
        for r in tan:
            lex = base(r["lexeme"])
            if r["book"] in books and lex in made:
                words.append({"edition": ed, "book": r["book"], "chapter": r["chapter"], "verse": r["verse"], "part_id": r["macula_id"], "lexeme": lex, "class": r["class"], "nt_uses": uses[ed][lex],
                              "name": lex in names, "neighbours": made[lex]})
                count[f"{'name' if lex in names else 'other'}, {uses[ed][lex] or 'no'} NT uses"] += 1
        best = {x["lexeme"]: x["score"] for x in closest if x["edition"] == ed and x["rank"] == 1}
        fig[ed] = {"words": count, "lexemes without names": sum(x not in names for x in made), "of them without a neighbour": sum(v == 0 and k not in names for k, v in made.items()),
                   "lexemes by score of the best neighbour": {f">= {b}": sum(v >= b for v in best.values()) for b in (0.6, 0.4, 0.2, 0.0)}}
    pq.write_table(pa.Table.from_pylist(words), a.out / "words.parquet", compression="zstd")
    pq.write_table(pa.Table.from_pylist(closest), a.out / "closest.parquet", compression="zstd")
    (a.out / "calibration.json").write_text(json.dumps({k: [round(hit[k] / n[k], 3), n[k]] for k in sorted(n)}, indent=1) + "\n", encoding="utf-8")
    (a.out / "build.json").write_text(json.dumps(fig, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1))


if __name__ == "__main__":
    main()
