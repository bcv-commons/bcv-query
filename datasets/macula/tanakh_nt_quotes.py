"""Which New Testament verses may not serve as evidence for a Tanakh verse: they quote it, or repeat its words (query services, test from the Tanakh to the NT, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.tanakh_nt_quotes --out DIR

OUT/quotes.tsv: tanakh (verse, Masoretic numbers), nt (verse, Greek NT numbers), by, sim. `by`, every rule that names the pair:
  list      resources/ot_nt_quotations (shared Greek vocabulary with the Septuagint), confidence high and med
  follows   hebrew-nt-bridge v0.4 quotes/: the Hebrew wording of one of the two Hebrew NTs follows the Tanakh verse
  hebrew    the verses share Hebrew content lexemes: IDF cosine >= 0.4 and two lexemes or more, in one of the two Hebrew NTs (the rule of nt_parallels)
  near      the verse before or after, on either side, of a `follows` pair or a `list` pair of confidence high
  known     well-known quotations and the verses around them (tanakh_nt_quotes_known.tsv, written by a model from general knowledge, no human check)
build.json says how many of the 62 checked ones the other rules find.
sim = that cosine, the larger of the two editions. No target language, no glosses.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from macula.nt_example_verses import masoretic
from macula.nt_parallels import MIN_SHARED, MIN_SIM, QUOTES, REF, SRC, bags, tsv
from macula.place_similarity import TAN

BRIDGE = SRC.parents[1] / "releases-2026-12-03" / "hebrew-nt-bridge-v0.4" / "quotes"
KNOWN = Path(__file__).with_name("tanakh_nt_quotes_known.tsv")
CONTENT = {"noun", "verb", "adj", "adv"}
name = lambda t: f"{t[0]} {t[1]}:{t[2]}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    T, N, count = collections.defaultdict(set), {e: bags(e) for e in ("heb_scg", "heb_mod")}, collections.Counter()
    for w in pq.read_table(TAN / "hbo" / "words.parquet", columns=["book", "chapter", "verse", "class", "lexeme"]).to_pylist():
        s = T[f"{w['book']} {w['chapter']}:{w['verse']}"]
        if w["class"] in CONTENT and w["lexeme"]:
            s.add(w["lexeme"])
    tv, nv = list(T), sorted(set().union(*N.values()))
    ti, ni = {v: i for i, v in enumerate(tv)}, {v: i for i, v in enumerate(nv)}
    sim, by = np.zeros((len(tv), len(nv)), np.float32), collections.defaultdict(set)
    for b in N.values():
        df = collections.Counter(x for s in (*T.values(), *b.values()) for x in s)
        use = {x for s in T.values() for x in s} & {x for s in b.values() for x in s}
        col, total = {x: i for i, x in enumerate(sorted(use))}, len(T) + len(b)

        def matrix(bag, at):
            X, B, full = np.zeros((len(at), len(col)), np.float32), np.zeros((len(at), len(col)), np.float32), np.zeros(len(at), np.float32)
            for v, s in bag.items():
                for x in s:
                    w = math.log(total / df[x])
                    full[at[v]] += w * w                              # the length counts the lexemes the other text lacks too
                    if x in col:
                        X[at[v], col[x]], B[at[v], col[x]] = w, 1
            return X / np.maximum(np.sqrt(full)[:, None], 1e-9), B
        (X, XB), (Y, YB) = matrix(T, ti), matrix(b, ni)
        s = X @ Y.T
        for i, j in zip(*np.nonzero((s >= MIN_SIM) & (XB @ YB.T >= MIN_SHARED))):
            by[tv[i], nv[j]].add("hebrew")
        sim = np.maximum(sim, s)
    seeds = set()
    for r in tsv(QUOTES):
        if not REF.fullmatch(r["ot_ref"]) or not REF.fullmatch(r["nt_ref"]):
            count["list: a reference without a plain verse"] += 1
            continue
        p = (name(masoretic(r["ot_ref"])), r["nt_ref"])
        if p[0] not in ti or p[1] not in ni:
            count["list: verse not in the texts"] += 1
            continue
        by[p].add("list")
        if r["confidence"] == "high":
            seeds.add(p)
    for e in N:
        own = collections.defaultdict(set)
        for w in pq.read_table(SRC / e / "words.parquet", columns=["book", "chapter", "verse", "greek_verses"]).to_pylist():
            own[f"{w['book']} {w['chapter']}:{w['verse']}"].update(REF_ALL.findall(w["greek_verses"] or ""))
        for r in tsv(BRIDGE / f"{e}.tsv"):
            if r["tanakh_ref"] not in ti:
                count["follows: verse not in the text"] += 1
                continue
            for v in own[r["nt_ref"]]:
                by[r["tanakh_ref"], v].add("follows")
                seeds.add((r["tanakh_ref"], v))

    def around(v, at):
        b, c, n = REF.match(v).groups()
        return [x for x in (f"{b} {c}:{int(n) + d}" for d in (-1, 0, 1)) if x in at]
    for t, n in sorted(seeds):
        for x in around(t, ti):
            for y in around(n, ni):
                if not by.get((x, y)):
                    by[x, y].add("near")
    known = list(tsv(KNOWN))
    check = [bool(by.get((r["tanakh"], r["nt"]))) for r in known if r["check"] == "1"]
    for r in known:
        if r["tanakh"] not in ti or r["nt"] not in ni:
            raise SystemExit(f"{KNOWN.name}: {r['tanakh']} {r['nt']}: no such verse")
        for x in around(r["tanakh"], ti):
            for y in around(r["nt"], ni):
                by[x, y].add("known")
    with open(a.out / "quotes.tsv", "w", encoding="utf-8") as f:
        f.write("tanakh\tnt\tby\tsim\n")
        for t, n in sorted(by, key=lambda p: (ti[p[0]], ni[p[1]])):
            f.write(f"{t}\t{n}\t{','.join(x for x in ('list', 'follows', 'hebrew', 'near', 'known') if x in by[t, n])}\t{sim[ti[t], ni[n]]:.3f}\n")
    per = collections.Counter(t for t, _ in by)
    info = {"pairs": len(by), "by rule": dict(collections.Counter(x for s in by.values() for x in s)), "Tanakh verses with a pair": len(per), "of": len(tv), "most for one verse": max(per.values()), "known quotations the other rules find [found, of]": [sum(check), len(check)], **count}
    (a.out / "build.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(json.dumps(info, indent=1))


REF_ALL = re.compile(r"[1-3A-Z]{3} \d+:\d+")

if __name__ == "__main__":
    main()
