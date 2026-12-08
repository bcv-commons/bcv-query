"""Two inputs of the local statement tables carried onto the part ids of a later hebrew-nt-analysis release, by letters (2026-12-07). Nothing is judged again.

    cd datasets && ../shoresh/.venv/bin/python -m macula.carry_part_tables --old RELEASE --new RELEASE --old-source SOURCE --out DIR

  OUT/bridge/<edition>/links.parquet     hebrew-nt-bridge's word links (data/hebrew-nt-bridge, keyed as --old, by i and part); hebrew_class is the new part's
  OUT/concepts/<edition>/labels.parquet  the concept labels (data/nt-hebrew-concepts, level-1 part ids of --old-source)
A row goes to the one new part k1_parts.best names (the same place in the word where no boundary moved by more than a letter, else the part with most of its
letters); a row with none is left out and counted. --new must have part_id in words.parquet (v0.20 or later). OUT/build.json has the counts.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula.build_text_ids import TEXTS, wid
from macula.k1_parts import best

HERE = Path(__file__).resolve().parent
K = ("book", "chapter", "verse", "i")


def by_word(rows, ed):
    """{word id: [(part id, text)]} of the parts with letters; a part without letters (an unwritten article) apart"""
    full, empty = collections.defaultdict(list), collections.defaultdict(list)
    for w, n, t in rows:
        (full if t else empty)[w].append((n, t))
    return full, empty


def mapping(old, new, ed):
    (o, oe), (n, ne) = by_word(old, ed), by_word(new, ed)
    out = {}
    for w, ps in o.items():
        ps, qs = sorted(ps), sorted(n.get(w, []))
        for (p, _), j in zip(ps, best([t for _, t in ps], [t for _, t in qs])):
            if j is not None:
                out[w + str(p)] = w + str(qs[j][0])
    for w, ps in oe.items():                                    # unwritten articles: only where the word has one in both
        if len(ps) == len(ne.get(w, [])) == 1:
            out[w + str(ps[0][0])] = w + str(ne[w][0][0])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("old", "new", "old-source", "out"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    fig = {}
    for ed in ("heb_scg", "heb_mod"):
        c = fig[ed] = collections.Counter()
        words = lambda d: [(wid(TEXTS[ed], *(r[k] for k in K)), r["part"] + 1, r["text"]) for r in pq.read_table(d / ed / "words.parquet", columns=[*K, "part", "text", "class"]).to_pylist() if r["class"] != "verse-number"]
        nw = words(a.new)
        cls = {r["part_id"]: r["class"] for r in pq.read_table(a.new / ed / "words.parquet", columns=["part_id", "class"]).to_pylist() if r["part_id"]}
        m = mapping(words(a.old), nw, ed)
        t = pq.read_table(HERE / "data" / "hebrew-nt-bridge" / ed / "links.parquet")
        rows, seen = [], set()
        for r in t.to_pylist():
            q = m.get(wid(TEXTS[ed], *(r[k] for k in K)) + str(r["part"] + 1))
            if q is None:
                c["links left out"] += 1
                continue
            c["links whose part number changes"] += int(q[-1]) - 1 != r["part"]
            c["links whose class changes"] += cls[q] != r["hebrew_class"]
            r["part"], r["hebrew_class"] = int(q[-1]) - 1, cls[q]
            if (r["greek_id"], q) not in seen:
                seen.add((r["greek_id"], q))
                rows.append(r)
        (a.out / "bridge" / ed).mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), a.out / "bridge" / ed / "links.parquet")
        src = [(p["word_id"], p["n"], p["text"]) for p in pq.read_table(a.old_source / ed / "parts.parquet", columns=["word_id", "level", "n", "text"]).to_pylist() if p["level"] == 1]
        m = mapping(src, nw, ed)
        t = pq.read_table(HERE / "data" / "nt-hebrew-concepts" / ed / "labels.parquet")
        rows = []
        for r in t.to_pylist():
            q = m.get(r["part_id"])
            c["labels left out"] += q is None
            c["labels whose id changes"] += q is not None and q != r["part_id"]
            if q:
                rows.append({**r, "part_id": q})
        (a.out / "concepts" / ed).mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), a.out / "concepts" / ed / "labels.parquet")
        if len({r["part_id"] for r in rows}) != len(rows):
            raise SystemExit(f"{ed}: two labels on one part")
    (a.out / "build.json").write_text(json.dumps({"inputs": {k: str(v) for k, v in vars(a).items()}, "counts": fig}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1))


if __name__ == "__main__":
    main()
