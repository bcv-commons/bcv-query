"""Accuracy per value of the Hebrew NT layer tagger's labels (make-tanakh-research's ask 4 of 2026-12-03).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_value_accuracy --out DIR

hebrew-nt-analysis gives one figure per label (sem_role 78%, ref_status 67%, ...). A trust rule needs to know which values
can be read. The same tagger (hebrew_nt_layers, both models: pointed for heb_scg, unpointed for heb_mod) tags the Tanakh's
test chapters it never saw (clause_tagger's split: Gen 37-45, Ruth, Jonah, 1 Sam 1-10, Deut 5-11) against the MACULA-based
training format (k1), and per value counts:

  gold        pieces (clauses for marks) whose reference value is this
  predicted   pieces the model gives this value
  right       both
  precision   right / predicted: how often the value is right where the model writes it (what a reader of the NT table needs)
  recall      right / gold
  and precision per band of the model's own probability (the `_p` column): <0.5, 0.5-0.8, 0.8-0.9, 0.9-0.95, 0.95-0.99, >=0.99

Labels: per piece sem_role, ref_status, who_kind (constituent heads; `-` = none, counted as a value too), per clause
segment the ten marks. A reference value outside the model's vocabulary counts as `other`, as hebrew_nt_layers.metrics does.

Writes OUT/values.parquet (model, label, value, band, gold, predicted, right, precision, recall; band `all` = the whole
value), OUT/summary.json, OUT/build.json (model files' sha256). Referents (entity links) are scored by their own build
(hebrew_nt_referents); see the note in summary.json.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import hebrew_nt_layers as L

BANDS = [(0, .5), (.5, .8), (.8, .9), (.9, .95), (.95, .99), (.99, 1.01)]
PIECE = ("sem_role", "ref_status", "who_kind")


def band(p):
    for a, b in BANDS:
        if a <= p < b:
            return f"{a}-{min(b, 1)}"
    return "0.99-1"


def count(plain):
    model, bat, device, ck = L.load_model(plain)
    gold = L.load("test", plain)
    pred = L.predict(model, bat, gold, device)
    voc = ck["vocab"]
    c = collections.defaultdict(collections.Counter)      # (label, value, band) -> gold/predicted/right
    for v, p in zip(gold, pred):
        gp = [q for w in v["words"] for q in w["pieces"]]
        for g, r in zip(gp, p["pieces"]):
            for h in PIECE:
                gv = g[h] if g[h] in voc[h] else "other"
                pv, pp = r[h], r[h + "_p"]
                c[(h, gv, "all")]["gold"] += 1
                for bb in ("all", band(pp)):
                    c[(h, pv, bb)]["predicted"] += 1
                    c[(h, pv, bb)]["right"] += pv == gv
        for cl, r in zip(v["clauses"], p["clauses"]):
            if r is None:
                continue
            for k in L.MARKS:
                gv = cl["marks"][k] if cl["marks"][k] in voc[k] else "other"
                pv, pp = r[k]
                c[(k, gv, "all")]["gold"] += 1
                for bb in ("all", band(pp)):
                    c[(k, pv, bb)]["predicted"] += 1
                    c[(k, pv, bb)]["right"] += pv == gv
    return c, L.model_path(plain)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists():
        raise SystemExit(f"{a.out} exists")
    a.out.mkdir(parents=True)
    rows, summary, build = [], {}, {}
    for plain, name in ((False, "pointed (heb_scg)"), (True, "unpointed (heb_mod)")):
        c, path = count(plain)
        build[name] = {"model": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for (lab, val, bb), x in sorted(c.items()):
            g = c[(lab, val, "all")]["gold"] if bb == "all" else None
            rows.append({"model": name, "label": lab, "value": val, "band": bb, "gold": g, "predicted": x["predicted"],
                         "right": x["right"], "precision": round(x["right"] / x["predicted"], 3) if x["predicted"] else None,
                         "recall": round(x["right"] / g, 3) if g else None})
        s = summary[name] = {}
        for lab in PIECE + tuple(L.MARKS):
            vals = sorted({v for (l, v, b) in c if l == lab and b == "all"},
                          key=lambda v: -c[(lab, v, "all")]["gold"])
            s[lab] = {v: {"gold": c[(lab, v, "all")]["gold"], "predicted": c[(lab, v, "all")]["predicted"],
                          "precision": round(c[(lab, v, "all")]["right"] / c[(lab, v, "all")]["predicted"], 3) if c[(lab, v, "all")]["predicted"] else None,
                          "recall": round(c[(lab, v, "all")]["right"] / c[(lab, v, "all")]["gold"], 3) if c[(lab, v, "all")]["gold"] else None}
                      for v in vals}
        print(name, {lab: len(s[lab]) for lab in s}, flush=True)
    summary["note"] = ("Test chapters of the Tanakh only; values counted on every piece (`-` included). The NT tables' values "
                       "are this model's on another text: the figures are the Tanakh's, not measured on the NT.")
    pq.write_table(pa.Table.from_pylist(rows), a.out / "values.parquet", compression="zstd")
    (a.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (a.out / "build.json").write_text(json.dumps({"models": build, "bands": [band(x) for x, _ in BANDS]}, indent=1) + "\n")


if __name__ == "__main__":
    main()
