"""How sure a Hebrew NT clause's parent is: `parent_p` for the clause scheme (make-tanakh-research's ask 2 of 2026-12-03).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_parent_p --out DIR [--editions heb_scg,heb_mod]
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_parent_p --fill-scheme SCHEME_DIR --parent-p DIR --out NEW_SCHEME_DIR

The scheme's `parent` of a Hebrew NT clause is the clause tagger's `parent` head on the clause's first segment: where the
parent clause stands in the verse, in segments from this one (clause_tagger.PARENTS). The head's own probability (its
softmax, clause_tagger.predict `parent_p`) is not a measure of being right by itself, so it is calibrated here on the
Tanakh chapters the tagger never saw (its `test` split, the layout's clauses as gold):

1. Tanakh. The tagger (the same model file as the edition's export) tags the test split. A segment counts where the
   whole verse is cut into exactly the gold segments (an offset in segments means nothing when the cut differs) and the
   tagger names a parent (not `none`). Right = the gold parent offset. Counted per node rule the tagger gives the
   segment (`rule`: ClCl, CLaCL, relCL, ...; the relation the tree draws between the two clauses) and per band of the
   head's probability.
2. Each edition. The tagger runs again on the edition's verses exactly as `clause_tagger export` does; each segment must
   come out as in the published clauses.parquet (first_i, last_i, parent, rule), else it gets no `parent_p` (counted).
   `parent_p` = the Tanakh share right in the cell (rule, band) when the cell has MIN_CELL segments or more, else in the
   band over all rules.

Writes OUT/calibration.json (the Tanakh tables per model), OUT/<edition>.parquet (clause, book, chapter, verse, seg,
parent, rule, parent_head_p, parent_p, parent_p_cell) and OUT/build.json. Nothing in the analysis is changed here; the
clause scheme reads OUT (hebrew_nt_clauses, HNT_PARENT_P).

--fill-scheme copies a built scheme folder (<edition>/clauses.parquet ...) to NEW_SCHEME_DIR and fills clauses.parquet's
`parent_p` from DIR, nothing else: a clause's row is its first segment's (clause id = cl:<edition>:<book>.<ch>.<v>.<seg>),
and only a clause with a parent gets one, as hebrew_nt_clauses does with HNT_PARENT_P. Every other file is copied as it is.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import clause_tagger as T

HERE = Path(__file__).resolve().parent
MODELS = {"heb_scg": T.OUT / "model-dictabert.pt", "heb_mod": T.OUT / "model-dictabert-unpointed.pt"}
CLAUSES = {ed: HERE / "data" / "releases-2026-12-02" / "hebrew-nt-analysis-v0.17" / ed / "clauses.parquet" for ed in MODELS}
BANDS = [(0, .5), (.5, .8), (.8, .9), (.9, .95), (.95, .99), (.99, 1.01)]
MIN_CELL = 40


def band(p: float) -> str:
    for a, b in BANDS:
        if a <= p < b:
            return f"{a}-{min(b, 1)}"
    return "0.99-1"


def tanakh(model_path: Path) -> dict:
    model, bat, device, ck = T.load_model(model_path)
    plain = bool(ck.get("unpointed"))
    T.VOCAB_SEEN.update(ck["vocab"])
    gold = T.load("test", plain)
    pred = T.predict(model, bat, gold, device)
    cell, bnd, rule_n = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.Counter()
    n = collections.Counter()
    for g, p in zip(gold, pred):
        gw, pw = g["words"], p["words"]
        gs, ps = T.segments([w["start"] for w in gw]), T.segments([w["start"] for w in pw])
        n["verses"] += 1
        if gs != ps:
            continue
        n["verses cut exactly"] += 1
        for a, _ in gs:
            if "seg" not in gw[a] or "seg" not in pw[a]:
                continue
            pp, gp = pw[a]["seg"]["parent"], gw[a]["seg"]["parent"]
            n["segments"] += 1
            if pp == "none":
                n["segments the tagger gives no parent"] += 1
                continue
            r, b = pw[a]["seg"]["rule"], band(pw[a]["parent_p"])
            ok = pp == gp
            for c in (cell[(r, b)], bnd[b]):
                c["n"] += 1
                c["right"] += ok
            rule_n[r] += 1
            n["segments with a parent"] += 1
            n["of them right"] += ok
    return {"model": model_path.name, "sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(), "counts": dict(n),
            "band": {b: dict(c) for b, c in bnd.items()},
            "cell": {f"{r}|{b}": dict(c) for (r, b), c in cell.items()}, "rules": dict(rule_n.most_common())}


def calibrate(cal: dict, rule: str, p: float) -> tuple[float | None, str]:
    b = band(p)
    c = cal["cell"].get(f"{rule}|{b}")
    if c and c["n"] >= MIN_CELL:
        return round(c["right"] / c["n"], 3), f"{rule}|{b}"
    c = cal["band"].get(b)
    return (round(c["right"] / c["n"], 3), f"*|{b}") if c and c["n"] else (None, "")


def edition_probs(ed: str, model_path: Path) -> dict:
    """{(book, chapter, verse, seg): (first_i, last_i, parent, rule, parent_head_p)}, as clause_tagger.export reads the text"""
    sys.path.insert(0, str(HERE / "vendor_bibles"))
    import bcv_tokenize
    import helloao_to_usj
    import verse_text
    model, bat, device, ck = T.load_model(model_path)
    form = T.unpointed if ck.get("unpointed") else T.pointed
    by_book = collections.defaultdict(list)
    for f in (HERE / "data" / "helloao" / ed).glob("*_*.json"):
        by_book[f.stem.rsplit("_", 1)[0]].append(json.loads(f.read_text()))
    out = {}
    for b, chs in sorted(by_book.items()):
        chs.sort(key=lambda d: d["chapter"]["number"])
        vt = verse_text.extract_usj(helloao_to_usj.merge_book_usj(b, chs))
        verses = {(int(c), int(x["verse"])): x["text"] for c, vs in vt.items() for x in vs}
        rows, words_in = [], []
        for (c, v), text in sorted(verses.items()):
            toks = bcv_tokenize.tokenize(text)
            pts = T.pointed_tokens(text)
            label = bool(toks) and toks[0] == T.heb_numeral(v) and pts[0] == toks[0]
            rows.append((c, v, int(label)))
            words_in.append({"ref": f"{b} {c}:{v}", "words": [{"text": form(t)} for t in pts[int(label):]]})
        pred = T.predict(model, bat, words_in, device)
        for (c, v, off), p in zip(rows, pred):
            ws = p["words"]
            for k, (a, z) in enumerate(T.segments([w["start"] for w in ws]), start=1):
                sg = ws[a].get("seg", {})
                out[(b, c, v, k)] = (a + off, z - 1 + off, sg.get("parent"), sg.get("rule"), ws[a].get("parent_p"))
        print(f"[nt_parent_p] {ed} {b}: {len(rows)} verses", flush=True)
    return out


def fill_scheme(src: Path, pp_dir: Path, out: Path) -> None:
    import shutil
    if out.exists():
        raise SystemExit(f"{out} exists")
    shutil.copytree(src, out)
    for ed_dir in sorted(d for d in out.iterdir() if d.is_dir()):
        pp = {r["clause"]: r["parent_p"] for r in pq.read_table(pp_dir / f"{ed_dir.name}.parquet", columns=["clause", "parent_p"]).to_pylist()}
        t = pq.read_table(ed_dir / "clauses.parquet")
        rows = t.to_pylist()
        n = collections.Counter()
        for r in rows:
            n["clauses"] += 1
            if r["parent"]:
                n["clauses with a parent"] += 1
                p = pp.get(r["clause"])
                if r.get("parent_p") is not None and r["parent_p"] != p:
                    raise SystemExit(f"{r['clause']}: parent_p {r['parent_p']} already set")
                r["parent_p"] = p
                n["of them with parent_p"] += p is not None
        pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), ed_dir / "clauses.parquet", compression="zstd")
        print(f"[nt_parent_p] {ed_dir.name}: {dict(n)}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--editions", default="heb_scg,heb_mod")
    ap.add_argument("--fill-scheme", type=Path)
    ap.add_argument("--parent-p", type=Path)
    a = ap.parse_args()
    if a.fill_scheme:
        return fill_scheme(a.fill_scheme, a.parent_p, a.out)
    if a.out.exists():
        raise SystemExit(f"{a.out} exists")
    a.out.mkdir(parents=True)
    cal_all, build = {}, {"editions": {}, "min_cell": MIN_CELL, "bands": [band(x) for x, _ in BANDS]}
    for ed in a.editions.split(","):
        cal = cal_all[ed] = tanakh(MODELS[ed])
        c = cal["counts"]
        print(f"[nt_parent_p] {ed} Tanakh test: {c.get('of them right', 0)} of {c.get('segments with a parent', 0)} parents right", flush=True)
        probs = edition_probs(ed, MODELS[ed])
        n = collections.Counter()
        rows = []
        for r in pq.read_table(CLAUSES[ed]).to_pylist():
            k = (r["book"], r["chapter"], r["verse"], r["seg"])
            x = probs.get(k)
            par = r["parent"] if r["parent"] not in (None, "none", "-") else None
            same = x is not None and (x[0], x[1], x[2], x[3]) == (r["first_i"], r["last_i"], r["parent"], r["rule"])
            n["segments"] += 1
            n["segments as published"] += same
            p, cellk = (calibrate(cal, r["rule"], x[4]) if same and par and x[4] is not None else (None, ""))
            n["segments with a parent"] += bool(par)
            n["segments with a parent and parent_p"] += p is not None
            rows.append({"clause": f"cl:{ed}:{r['book']}.{r['chapter']}.{r['verse']}.{r['seg']}", "book": r["book"],
                         "chapter": r["chapter"], "verse": r["verse"], "seg": r["seg"], "parent": r["parent"], "rule": r["rule"],
                         "parent_head_p": x[4] if same else None, "parent_p": p, "parent_p_cell": cellk or None})
        pq.write_table(pa.Table.from_pylist(rows), a.out / f"{ed}.parquet", compression="zstd")
        build["editions"][ed] = {"clauses": str(CLAUSES[ed]), "clauses_sha256": hashlib.sha256(CLAUSES[ed].read_bytes()).hexdigest(),
                                 "counts": dict(n)}
        print(f"[nt_parent_p] {ed}: {dict(n)}", flush=True)
    (a.out / "calibration.json").write_text(json.dumps(cal_all, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (a.out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
