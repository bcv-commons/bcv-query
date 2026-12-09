"""Mean vectors per lexeme, UBS sense and concept, on current ids, from word-vectors-2026-12-08 (for anaf's grammar-facts plan, 2026-12-09). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.key_vectors --out DIR

A word's vector (BEREL 3.0 in its verse, 768 dimensions) is shared by all its parts, so a prefix or a suffix part carries its host word's
vector: only CONTENT parts (noun, proper noun, verb, adjective, adverb) count towards a mean, and each written word counts once per key.
OUT/means.npy     float32 [keys, 768], NOT centred
OUT/keys.parquet  row (index into means.npy), kind (lexeme | sense | concept), key, text (tanakh | heb_scg | heb_mod), words (how many written
                  words stand behind the mean), parts
OUT/centres.npy   float32 [3, 768]: each text's mean over all its words with a vector (order tanakh, heb_scg, heb_mod). Subtract the text's
                  centre before a cosine across texts: the texts' vectors sit apart (place_similarity does the same)
OUT/build.json
Keys: lexeme hbo:<strong> (all three texts); sense = UBS Hebrew sense (the Tanakh only; the Hebrew NTs have none); concept = hebrew-word-concepts-model
code (Tanakh v0.6 tokens; heb_scg: our local labels of 2026-12-07; heb_mod: none). Parts from clause-flat-2026-12-09b/part-context-5 (Tanakh, heb_scg)
and hebrew-nt-source v0.6 (heb_mod). Hebrew only; no Greek, no glosses.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
VEC = DATA / "word-vectors-2026-12-08"
PARTS = DATA / "clause-flat-2026-12-09b" / "part-context-5" / "parts.parquet"
SRC_MOD = DATA / "releases-2026-12-07" / "hebrew-nt-source-v0.6" / "heb_mod" / "parts.parquet"
CONTENT = {"noun", "propn", "verb", "adj", "adv"}
TEXTS = ("tanakh", "heb_scg", "heb_mod")


def word_of(text, part_id):
    return part_id[:-1]          # the word id is the part id without its last digit (both id kinds)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    parts = collections.defaultdict(list)          # text -> [(part_id, class, lexeme, sense, concept)]
    for r in pq.read_table(PARTS, columns=["side", "part_id", "class", "lexeme", "ubs_sense", "concept"]).to_pylist():
        parts["tanakh" if r["side"] == "tanakh" else "heb_scg"].append((r["part_id"], r["class"], r["lexeme"], r["ubs_sense"], r["concept"]))
    for r in pq.read_table(SRC_MOD, columns=["part_id", "level", "class", "lexeme"]).to_pylist():
        if r["level"] == 1 and r["lexeme"]:
            parts["heb_mod"].append((r["part_id"], r["class"], r["lexeme"], None, None))
    classes = collections.Counter(c for t in parts for _, c, *_ in parts[t])
    means, keys, centres, count = [], [], [], collections.Counter()
    for text in TEXTS:
        vec = np.load(VEC / f"{text}.npy").astype(np.float32)
        meta = pq.read_table(VEC / f"{text}.parquet", columns=["word", "ok"]).to_pylist()
        row = {m["word"]: i for i, m in enumerate(meta) if m["ok"]}
        centres.append(vec[[i for i in row.values()]].mean(axis=0))
        groups = collections.defaultdict(lambda: [set(), 0])      # (kind, key) -> [word rows, parts]
        for pid, cls, lex, sense, concept in parts[text]:
            if cls not in CONTENT:
                continue
            i = row.get(word_of(text, pid))
            if i is None:
                count[text, "content parts without a word vector"] += 1
                continue
            for kind, k in (("lexeme", lex), ("sense", sense), ("concept", concept)):
                if k:
                    g = groups[kind, k]
                    g[0].add(i)
                    g[1] += 1
        for (kind, k), (rows_, n) in sorted(groups.items()):
            idx = sorted(rows_)
            keys.append({"row": len(means), "kind": kind, "key": k, "text": text, "words": len(idx), "parts": n})
            means.append(vec[idx].mean(axis=0))
            count[text, kind] += 1
            count[text, kind + " with 1 word"] += len(idx) == 1
    np.save(a.out / "means.npy", np.stack(means).astype(np.float32))
    np.save(a.out / "centres.npy", np.stack(centres).astype(np.float32))
    pq.write_table(pa.Table.from_pylist(keys), a.out / "keys.parquet", compression="zstd")
    info = {"version": "key-vectors 0.1, 2026-12-09", "model": json.loads((VEC / "build.json").read_text())["model"],
            "word vectors": str(VEC), "parts": [str(PARTS), str(SRC_MOD)], "content classes": sorted(CONTENT),
            "part classes seen": dict(classes.most_common()),
            "counts": {f"{t}: {k}": v for (t, k), v in sorted(count.items())},
            "licence": "local, not published; vectors from MACULA (CC BY 4.0) and public-domain Hebrew NTs; concept keys CC BY-SA 4.0",
            "not evidence": "concept means: not for the 28 languages whose translations formed the concepts; lexeme and sense means: source only"}
    (a.out / "build.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(info["counts"], indent=1), json.dumps(info["part classes seen"]))


if __name__ == "__main__":
    main()
