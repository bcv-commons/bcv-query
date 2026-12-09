"""A vector in context for every word of the Tanakh and the two Hebrew New Testaments, on the current ids (query services, first step, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.word_vectors --out DIR [--texts tanakh heb_scg heb_mod]       # GPU

BEREL 3.0 (dicta-il/BEREL_3.0) on the unpointed verse, as in build_vector_store: the mean of a word's subwords over the last four layers. Hebrew only: no Greek, no glosses.
One row per written word; the parts of a word share it. Hebrew NT: hebrew-nt-source v0.6 words; Tanakh: tanakh-analysis v0.4 (`hbo` and `arc`).
OUT/<text>.npy       float16 [words, 768]
OUT/<text>.parquet   word (word id: a part id without its last digit), book, chapter, verse, ok (false: the word had no letters, its row is zero)
OUT/build.json
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import re
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
SRC = HERE / "data" / "releases-2026-12-07" / "hebrew-nt-source-v0.6"
TAN = HERE / "data" / "releases-2026-12-08" / "tanakh-analysis-v0.4-final"
MODEL, LAYERS, CHUNK = "dicta-il/BEREL_3.0", 4, 120
LETTERS = re.compile(r"[^א-ת\"'׳״]")


def words(text):
    """[(word id, book, chapter, verse, unpointed form)] in text order"""
    if text != "tanakh":
        rows = pq.read_table(SRC / text / "words.parquet", columns=["id", "book", "chapter", "verse", "surface"]).to_pylist()
        return [(r["id"], r["book"], r["chapter"], r["verse"], LETTERS.sub("", r["surface"] or "")) for r in rows]
    out = {}
    for f in sorted(TAN.glob("*/words.parquet")):
        for r in pq.read_table(f, columns=["macula_id", "book", "chapter", "verse", "token"]).to_pylist():
            if r["macula_id"]:
                out.setdefault(r["macula_id"][:11], (r["macula_id"][:11], r["book"], r["chapter"], r["verse"], LETTERS.sub("", r["token"] or "")))
    return sorted(out.values())


def main() -> None:
    import torch
    from transformers import AutoModel, AutoTokenizer
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--texts", nargs="+", default=["heb_scg", "heb_mod", "tanakh"])
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    tok = AutoTokenizer.from_pretrained(MODEL)
    m = AutoModel.from_pretrained(MODEL, output_hidden_states=True).to("cuda").eval().half()
    info = {"model": MODEL, "revision": getattr(m.config, "_commit_hash", None), "layers": LAYERS, "source": [SRC.name, TAN.name], "texts": {}}
    for text in a.texts:
        W, t0 = words(text), time.time()
        X, ok = np.zeros((len(W), m.config.hidden_size), np.float16), np.zeros(len(W), bool)
        for _, g in itertools.groupby(range(len(W)), key=lambda i: W[i][1:4]):
            ix = [i for i in g if W[i][4]]
            for s in range(0, len(ix), CHUNK):
                part = ix[s:s + CHUNK]
                enc = tok([W[i][4] for i in part], is_split_into_words=True, return_tensors="pt", truncation=True, max_length=510).to("cuda")
                with torch.no_grad():
                    h = torch.stack(m(**enc).hidden_states[-LAYERS:]).float().mean(0)[0]
                at = collections.defaultdict(list)
                for j, w in enumerate(enc.word_ids()):
                    if w is not None:
                        at[w].append(j)
                order = sorted(at)
                V = torch.stack([h[at[w]].mean(0) for w in order]).cpu().numpy()
                rows = [part[w] for w in order]
                X[rows], ok[rows] = V, True
        np.save(a.out / f"{text}.npy", X)
        pq.write_table(pa.table({"word": [w[0] for w in W], "book": [w[1] for w in W], "chapter": [w[2] for w in W], "verse": [w[3] for w in W], "ok": ok}),
                       a.out / f"{text}.parquet", compression="zstd")
        info["texts"][text] = {"words": len(W), "with a vector": int(ok.sum()), "seconds": round(time.time() - t0)}
        print(text, info["texts"][text], flush=True)
    (a.out / "build.json").write_text(json.dumps(info, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
