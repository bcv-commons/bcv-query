"""Which New Testament verses may not serve as evidence for each other: parallels, shared quotations, near repeats (query services, first step, test (b), 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_parallels --out DIR

Verses are numbered as the Greek New Testament (greek_verses of hebrew-nt-source v0.6: a Hebrew word -> its verse here). OUT/parallels.tsv, both directions of every pair:
  verse, other    the two verses
  by              every rule that names the pair, `,` joined:
    list          resources/synoptic_parallels (Gospels; shared Greek vocabulary)
    quotation     both quote the same Tanakh verse (resources/ot_nt_quotations, confidence high)
    hebrew        the verses share Hebrew content lexemes: IDF cosine >= 0.4 and two lexemes or more, in one of the two Hebrew NTs
    near          within two verses of a `list` / `hebrew` pair that has a second such pair within three verses (a run: the same passage, in other words)
    passage       the two passages stand together in nt_parallels_check.tsv (written by a model from general knowledge, no human check)
  sim             that cosine, the larger of the two editions
OUT/check.json: how many verses of the known passages find a partner in the other passage, rule by rule, without `passage`. The thresholds were chosen on these same passages,
  so for passages nobody listed the true share is somewhat lower. John's parallels are told in other words and are found least; `passage` covers the listed ones only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import re
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = HERE / "data" / "releases-2026-12-07" / "hebrew-nt-source-v0.6"
LIST = ROOT / "resources" / "synoptic_parallels" / "parallels.tsv"
QUOTES = ROOT / "resources" / "ot_nt_quotations" / "quotations.tsv"
KNOWN = HERE / "nt_parallels_check.tsv"
REF = re.compile(r"([1-3A-Z]{3}) (\d+):(\d+)")
MIN_SIM, MIN_SHARED, RUN, WIDEN = 0.4, 2, 3, 2
RULES = ("list", "quotation", "hebrew", "near", "passage")


def tsv(path):
    with open(path, encoding="utf-8") as f:
        yield from csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t", quoting=csv.QUOTE_NONE)


def bags(edition):
    """Greek verse -> its Hebrew content lexemes"""
    b = collections.defaultdict(set)
    for w in pq.read_table(SRC / edition / "words.parquet", columns=["greek_verses", "lexeme", "is_content"]).to_pylist():
        for m in REF.finditer(w["greek_verses"] or ""):
            s = b[m.group(0)]
            if w["is_content"] and w["lexeme"]:
                s.add(w["lexeme"])
    return b


def similarity(verses, editions):
    at, n = {v: i for i, v in enumerate(verses)}, len(verses)
    sim, shared = np.zeros((n, n), np.float32), np.zeros((n, n), np.float32)
    for b in editions:
        df = collections.Counter(x for s in b.values() for x in s)
        col = {x: i for i, x in enumerate(sorted(df))}
        X, B = np.zeros((n, len(col)), np.float32), np.zeros((n, len(col)), np.float32)
        for v, s in b.items():
            for x in s:
                X[at[v], col[x]], B[at[v], col[x]] = math.log(n / df[x]), 1
        X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
        sim, shared = np.maximum(sim, X @ X.T), np.maximum(shared, B @ B.T)
    np.fill_diagonal(sim, 0)
    return sim, shared


def neighbours(verses, k):
    key = [(m.group(1), int(m.group(2)), int(m.group(3))) for m in map(REF.match, verses)]
    ix = {x: i for i, x in enumerate(key)}
    return [[ix[(b, c, v + d)] for d in range(-k, k + 1) if (b, c, v + d) in ix] for b, c, v in key]


def passages(at):
    """[(name, [verse numbers of each passage])]"""
    out = []
    for line in KNOWN.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, *refs = line.split("\t")
        ps = []
        for r in refs:
            b, c, a, z = re.fullmatch(r"(\w{3}) (\d+):(\d+)(?:-(\d+))?", r).groups()
            ps.append([at[f"{b} {c}:{i}"] for i in range(int(a), int(z or a) + 1) if f"{b} {c}:{i}" in at])
        out.append((name, refs, ps))
    return out


def build():
    ed = [bags("heb_scg"), bags("heb_mod")]
    verses = sorted(set().union(*ed), key=lambda v: (v[:3], *map(int, v[4:].split(":"))))
    at, n = {v: i for i, v in enumerate(verses)}, len(verses)
    sim, shared = similarity(verses, ed)
    M = {r: np.zeros((n, n), bool) for r in RULES}
    for r in tsv(LIST):
        if r["ref_a"] in at and r["ref_b"] in at:
            a, b = at[r["ref_a"]], at[r["ref_b"]]
            M["list"][a, b] = M["list"][b, a] = True
    q = collections.defaultdict(set)
    for r in tsv(QUOTES):
        if r["confidence"] == "high" and r["nt_ref"] in at:
            q[r["ot_ref"]].add(at[r["nt_ref"]])
    for s in q.values():
        M["quotation"][np.ix_(sorted(s), sorted(s))] = True
    M["hebrew"] = (sim >= MIN_SIM) & (shared >= MIN_SHARED)
    seed, run, wide = M["list"] | M["hebrew"], neighbours(verses, RUN), neighbours(verses, WIDEN)
    for a, b in zip(*np.nonzero(seed)):
        if seed[np.ix_(run[a], run[b])].sum() >= 2:
            M["near"][np.ix_(wide[a], wide[b])] = True
    M["near"] &= ~seed
    known = passages(at)
    for _, _, ps in known:
        for i, a in enumerate(ps):
            for j, b in enumerate(ps):
                if i != j:
                    M["passage"][np.ix_(a, b)] = True
    for m in M.values():
        np.fill_diagonal(m, False)
    return verses, sim, M, known


def found(m, known, john):
    ok = [bool(m[v][b].any()) for _, refs, ps in known for i, a in enumerate(ps) for j, b in enumerate(ps) if i != j
          and ("JHN" in refs[i] + refs[j]) == john for v in a]
    return [sum(ok), len(ok), round(sum(ok) / max(1, len(ok)), 3)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    verses, sim, M, known = build()
    every = np.logical_or.reduce([M[r] for r in RULES])
    with open(a.out / "parallels.tsv", "w", encoding="utf-8") as f:
        f.write("verse\tother\tby\tsim\n")
        for i, j in zip(*np.nonzero(every)):
            f.write(f"{verses[i]}\t{verses[j]}\t{','.join(r for r in RULES if M[r][i, j])}\t{sim[i, j]:.3f}\n")
    check, acc = {}, np.zeros_like(every)
    for r in RULES[:-1]:
        acc = acc | M[r]
        check[f"up to {r}"] = {"without John [found, of, share]": found(acc, known, False), "with John": found(acc, known, True),
                               "left out per verse: median, mean, most": [float(np.median(acc.sum(1))), round(float(acc.sum(1).mean()), 1), int(acc.sum(1).max())]}
    c = every.sum(1)
    check["the whole table"] = {"pairs, both directions": int(every.sum()), "verses": len(verses), "verses without a partner": int((c == 0).sum()),
                                "left out per verse: median, mean, most": [float(np.median(c)), round(float(c.mean()), 1), int(c.max())]}
    check["settings"] = {"min_sim": MIN_SIM, "min_shared": MIN_SHARED, "run": RUN, "widen": WIDEN, "known passages": len(known)}
    (a.out / "check.json").write_text(json.dumps(check, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(check, indent=1))


if __name__ == "__main__":
    main()
