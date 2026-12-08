"""How close every Hebrew New Testament verse is to every verse of a Tanakh book, by vectors, Hebrew to Hebrew (for nt_example_verses, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_example_similarity --book DEU --out DIR [--edition heb_scg]

Vectors: data/vector-store (BEREL 3.0 on both Hebrew texts, one vector per word part in its context; built 2026-11-17 on the word tables of that day, so only the verse
of a part is used here, never its id). No Greek, no map, no glosses. Content words = noun, verb, adjective, adverb; each text centred on its own mean.
OUT/rows.tsv, cols.tsv   n, book, chapter, verse: the Tanakh verses (Masoretic numbers) and the NT verses
OUT/sim_verse.npy        [rows, cols] cosine of the two verses' mean vectors: theme and vocabulary of the whole verse
OUT/sim_words.npy        [rows, cols] for each content word of the Tanakh verse its closest word in the NT verse (cosine), averaged with the weight ln(N / (1 + NT verses with
                         the lexeme)): is there something close for every word, rare words first. Not symmetric; long NT verses have the advantage
A verse without content words has -1 everywhere.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from macula.build_clauses_similar import CONTENT, STORE, norm

TEXT = {"heb_scg": "salkinson", "heb_mod": "delitzsch"}


def load(text, book=None):
    meta = pq.read_table(STORE / f"{text}.parquet").to_pylist()
    X = np.load(STORE / f"{text}.npy", mmap_mode="r")
    use = np.array([r["pos"] in CONTENT and r["has_vector"] for r in meta])
    mean = np.asarray(X[np.flatnonzero(use)[::7]], dtype=np.float32).mean(0)
    verses = list(dict.fromkeys((r["book"], r["chapter"], r["verse"]) for r in meta if not book or r["book"] == book))
    at = {v: i for i, v in enumerate(verses)}
    ix = [i for i in np.flatnonzero(use) if (meta[i]["book"], meta[i]["chapter"], meta[i]["verse"]) in at]
    V = np.asarray(X[ix], dtype=np.float32) - mean
    return verses, np.array([at[(meta[i]["book"], meta[i]["chapter"], meta[i]["verse"])] for i in ix]), V, [meta[i]["key"] for i in ix]


def main() -> None:
    import torch
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--book", required=True)
    ap.add_argument("--edition", default="heb_scg", choices=list(TEXT))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    tv, ti, TX, tk = load("tanakh", a.book)
    nv, ni, NX, nk = load(TEXT[a.edition])

    def means(n, idx, X):
        M = np.zeros((n, X.shape[1]), dtype=np.float32)
        np.add.at(M, idx, X)
        return norm(M)

    S = means(len(tv), ti, TX) @ means(len(nv), ni, NX).T
    S[np.bincount(ti, minlength=len(tv)) == 0] = -1
    S[:, np.bincount(ni, minlength=len(nv)) == 0] = -1
    df = collections.Counter(k for k, _ in set(zip(nk, ni.tolist())))
    w = np.array([math.log(len(nv) / (1 + df[k])) for k in tk], dtype=np.float32)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    N = torch.from_numpy(norm(NX)).to(dev)
    col = torch.from_numpy(ni).to(dev)
    T = torch.from_numpy(norm(TX))
    Q = np.full((len(tv), len(nv)), -1, dtype=np.float32)
    for v in range(len(tv)):
        sel = np.flatnonzero(ti == v)
        if not len(sel):
            continue
        sim = T[sel].to(dev) @ N.T
        best = torch.full((len(sel), len(nv)), -1.0, device=dev).scatter_reduce_(1, col.expand(len(sel), -1), sim, "amax")
        ww = torch.from_numpy(w[sel]).to(dev)
        Q[v] = ((best * ww[:, None]).sum(0) / ww.sum()).cpu().numpy()
    np.save(a.out / "sim_verse.npy", S.astype(np.float16))
    np.save(a.out / "sim_words.npy", Q.astype(np.float16))
    for f, vs in (("rows", tv), ("cols", nv)):
        (a.out / f"{f}.tsv").write_text("n\tbook\tchapter\tverse\n" + "".join(f"{i}\t{b}\t{c}\t{v}\n" for i, (b, c, v) in enumerate(vs)), encoding="utf-8")
    fig = {"book": a.book, "edition": a.edition, "rows": len(tv), "cols": len(nv), "content words": [len(ti), len(ni)], "empty rows": int((np.bincount(ti, minlength=len(tv)) == 0).sum()),
           "median of the best verse": {"sim_verse": float(np.median(S.max(1))), "sim_words": float(np.median(Q.max(1)))}, "median of all": {"sim_verse": float(np.median(S)), "sim_words": float(np.median(Q))}}
    (a.out / "build.json").write_text(json.dumps(fig, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1))


if __name__ == "__main__":
    main()
