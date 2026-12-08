"""Propositions of the Hebrew New Testaments: one per clause of the clause scheme, both editions (make-tanakh-research's ask 7,
2026-12-03). Local; a new design of build_ontology_propositions' phase 3 under today's rules.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_propositions build --out DIR
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_propositions score --out DIR      (argument roles per value on Tanakh test chapters)

From hebrew-nt-analysis v0.18 (scheme/, speech), hebrew-nt-source v0.4 (part ids, lexemes: the mended lexemes of v0.4),
the concept labels (data/nt-hebrew-concepts/<edition>/labels.parquet: Hebrew-only labelling) and the object table of ask 8
(data/nt-objects-2026-12-03). Ids are hebrew-nt-source v0.4 level-1 part ids and the scheme's clause ids.

OUT/<edition>/propositions.parquet   one row per clause: prop (= clause id), book, chapter, verse;
    predicate: pred_part_id, pred_lexeme, pred_strong, pred_concept (+ pred_concept_confidence), pred_kind (+ basis);
    the scheme's clause marks with their basis and _p (kind, force, polarity, mood, time, time_abs, aspect, relation,
    voice, negator, connective, line_kind, fronted, subject_form, transitivity, neg_scope, subject_switch, wayyiqtol_*);
    speech: quote, quote_level, speaker, addressee (entity ids, speech_basis) of the clause's first segment
OUT/<edition>/arguments.parquet      one row per argument: prop, arg (`<clause>#<ord>`, or `<clause>+<role>` for one the
    clause does not write), written (yes / unsaid), role (s, o, o2, pp, adv, p) with role_basis and role_p, sem_role,
    frame_role, ref_status (each with basis and _p), head_part_id, lexeme, strong, concept (+ confidence), prep (the
    preposition's lexeme on a pp), referent (an unsaid subject's `who`, a pronoun's referent); for objects the ask 8
    facts: object_kind, definite (+ basis), animacy (+ from, _p), et, doubled
OUT/<edition>/links.parquet          one row per clause with a parent: prop, parent (clause id), rule (+ basis),
    parent_p (calibrated, v0.18), depth
OUT/accuracy.json                    where each value's accuracy is measured (all on Tanakh test chapters, never on the NT)

Values are Hebrew (sem_role, marks) or codes of Hebrew structure (roles s/o/pp, frame labels A0/A1, MACULA rules);
nothing English is a value, and nothing is read from a Greek word. Left out of the old design: the English role codes of
argument-roles (actor, undergoer, ...: the Hebrew sem_role stands for them), the Greek NT side, genre (the passage facts
are the Tanakh's only).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula.nt_objects import ANALYSIS, SOURCE, FUNCTION, word_key, part_ids

HERE = Path(__file__).resolve().parent
CONCEPTS = Path(os.environ.get("NT_CONCEPTS", HERE / "data" / "nt-hebrew-concepts"))          # NT_*: other inputs, as nt_objects
OBJECTS = Path(os.environ.get("NT_OBJECTS", HERE / "data" / "nt-objects-2026-12-03"))
MARKS = ("kind", "force", "polarity", "mood", "time", "time_abs", "aspect", "relation", "voice", "negator", "connective",
         "line_kind", "fronted", "subject_form", "transitivity", "neg_scope", "subject_switch", "wayyiqtol_pos")
ROLES = ("s", "o", "o2", "pp", "adv", "p", "io", "vc")


def build_edition(ed):
    d = ANALYSIS / ed
    words = pq.read_table(d / "words.parquet").to_pylist()
    pid = part_ids(ed, words)
    parts_of = collections.defaultdict(list)
    for r in words:
        parts_of[(r["book"], r["chapter"], r["verse"], r["i"])].append(r)
    piece = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r for r in
             pq.read_table(d / "pieces.parquet", columns=["book", "chapter", "verse", "i", "part", "head_i"]).to_pylist()}
    refs = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r["referent"] for r in
            pq.read_table(d / "referents.parquet", columns=["book", "chapter", "verse", "i", "part", "referent"]).to_pylist()}
    src = {r["part_id"]: r for r in pq.read_table(SOURCE / ed / "parts.parquet", columns=["part_id", "level", "lexeme", "strong"]).to_pylist()
           if r["level"] == 1}
    lab = {r["part_id"]: r for r in pq.read_table(CONCEPTS / ed / "labels.parquet").to_pylist()}
    obj = {}
    for r in pq.read_table(OBJECTS / f"{ed}.parquet").to_pylist():
        obj[r["constituent"] or r["head_part_id"]] = r
    n = collections.Counter()

    def head(wk, want=None):
        ps = sorted(parts_of[wk], key=lambda r: r["part"])
        if want:
            w = [p for p in ps if p["class"] == want]
            if w:
                return w[-1] if want == "pron" else w[0]
        out = [p for p in ps if p["class"] not in FUNCTION and (piece.get(wk + (p["part"],)) or {}).get("head_i") != wk[3]]
        content = [p for p in ps if p["class"] not in FUNCTION]
        return (out or content or ps)[0] if ps else None

    def lex(p_id):
        s, c = src.get(p_id) or {}, lab.get(p_id) or {}
        return {"lexeme": s.get("lexeme"), "strong": s.get("strong"), "concept": c.get("concept"), "concept_confidence": c.get("confidence")}

    # speech per first segment
    speech = {(r["book"], r["chapter"], r["verse"], r["seg"]): r for r in pq.read_table(d / "speech.parquet").to_pylist()}
    first_seg = {}
    for r in pq.read_table(d / "scheme" / "segments.parquet", columns=["clause", "book", "chapter", "verse", "seg"]).to_pylist():
        k = (r["book"], r["chapter"], r["verse"], r["seg"])
        if r["clause"] not in first_seg or k[3] < first_seg[r["clause"]][3]:
            first_seg[r["clause"]] = k

    props, links = [], []
    for c in pq.read_table(d / "scheme" / "clauses.parquet").to_pylist():
        row = {"prop": c["clause"], "book": c["book"], "chapter": c["chapter"], "verse": c["verse"]}
        pp_id = None
        if c["pred"]:
            wk = word_key(c["pred"])
            hp = head(wk, want="verb")
            pp_id = pid.get(wk + (hp["part"],)) if hp else None
        row["pred_part_id"] = pp_id
        lx = lex(pp_id) if pp_id else {}
        row.update({"pred_lexeme": lx.get("lexeme"), "pred_strong": lx.get("strong"), "pred_concept": lx.get("concept"),
                    "pred_concept_confidence": lx.get("concept_confidence"), "pred_kind": c["pred_kind"],
                    "pred_kind_basis": c["pred_kind_basis"]})
        for m in MARKS:
            row[m], row[m + "_basis"], row[m + "_p"] = c.get(m), c.get(m + "_basis"), c.get(m + "_p")
        row["wayyiqtol_chain"], row["wayyiqtol_ord"] = c.get("wayyiqtol_chain"), c.get("wayyiqtol_ord")
        sp = speech.get(first_seg.get(c["clause"])) or {}
        row.update({"quote": sp.get("quote"), "quote_level": sp.get("quote_level"), "speaker": sp.get("speaker") or None,
                    "addressee": sp.get("addressee") or None, "speech_basis": sp.get("speech_basis") or None})
        props.append(row)
        n["propositions"] += 1
        n["with a predicate part"] += pp_id is not None
        n["predicate with a concept"] += row["pred_concept"] is not None
        if c["parent"]:
            links.append({"prop": c["clause"], "parent": c["parent"], "rule": c["rule"], "rule_basis": c["rule_basis"],
                          "parent_p": c["parent_p"], "depth": c["depth"]})

    args = []
    for c in pq.read_table(d / "scheme" / "constituents.parquet").to_pylist():
        if c["role"] not in ROLES:
            continue
        wk = word_key(c["head"])
        is_pron = c["class"] == "pron" or c["ref_form"] in ("suffix", "pronoun")
        hp = head(wk, want="pron" if is_pron else None)
        pk = wk + (hp["part"],) if hp else None
        p_id = pid.get(pk) if pk else None
        lx = lex(p_id) if p_id else {}
        o = obj.get(f"{c['clause']}#{c['ord']}") or {}
        args.append({"prop": c["clause"], "arg": f"{c['clause']}#{c['ord']}", "written": "yes", "role": c["role"],
                     "role_basis": c["role_basis"], "role_p": c["role_p"],
                     "sem_role": c["sem_role"], "sem_role_basis": c["sem_role_basis"], "sem_role_p": c["sem_role_p"],
                     "frame_role": c["frame_role"], "frame_role_basis": c["frame_role_basis"], "frame_role_p": c["frame_role_p"],
                     "ref_status": c["ref_status"], "ref_status_basis": c["ref_status_basis"], "ref_status_p": c["ref_status_p"],
                     "head_part_id": p_id, "lexeme": lx.get("lexeme"), "strong": lx.get("strong"), "concept": lx.get("concept"),
                     "concept_confidence": lx.get("concept_confidence"), "prep": c["prep"], "referent": refs.get(pk) if pk else None,
                     "object_kind": o.get("kind"), "definite": o.get("definite"), "definite_basis": o.get("definite_basis"),
                     "animacy": o.get("animacy"), "animacy_from": o.get("animacy_from"), "animacy_p": o.get("animacy_p"),
                     "et": o.get("et"), "doubled": o.get("doubled")})
        n["arguments written"] += 1
        n["written arguments with a concept"] += lx.get("concept") is not None
    for r in obj.values():                   # verb suffix objects the scheme has no constituent for (ask 8)
        if r["constituent"] is None:
            lx = lex(r["head_part_id"])
            args.append({"prop": r["clause"], "arg": f"{r['clause']}+{r['head_part_id']}", "written": "yes", "role": r["role"],
                         "role_basis": r["role_basis"], "role_p": r["role_p"], "sem_role": None, "sem_role_basis": None,
                         "sem_role_p": None, "frame_role": None, "frame_role_basis": None, "frame_role_p": None,
                         "ref_status": None, "ref_status_basis": None, "ref_status_p": None, "head_part_id": r["head_part_id"],
                         "lexeme": lx.get("lexeme"), "strong": lx.get("strong"), "concept": None, "concept_confidence": None,
                         "prep": None, "referent": r["referent"], "object_kind": r["kind"], "definite": r["definite"],
                         "definite_basis": r["definite_basis"], "animacy": r["animacy"], "animacy_from": r["animacy_from"],
                         "animacy_p": r["animacy_p"], "et": r["et"], "doubled": r["doubled"]})
            n["arguments written (verb suffix, no constituent)"] += 1
    for a in pq.read_table(d / "scheme" / "added.parquet").to_pylist():
        args.append({"prop": a["clause"], "arg": f"{a['clause']}+{a['role']}", "written": "unsaid", "role": a["role"],
                     "role_basis": a["role_basis"], "role_p": a["role_p"], "sem_role": None, "sem_role_basis": None, "sem_role_p": None,
                     "frame_role": a["frame_role"], "frame_role_basis": a["frame_role_basis"], "frame_role_p": a["frame_role_p"],
                     "ref_status": None, "ref_status_basis": None, "ref_status_p": None, "head_part_id": None, "lexeme": None,
                     "strong": None, "concept": None, "concept_confidence": None, "prep": None, "referent": a["who"],
                     "object_kind": None, "definite": None, "definite_basis": None, "animacy": None, "animacy_from": None,
                     "animacy_p": None, "et": None, "doubled": None})
        n["arguments unsaid"] += 1
    return props, args, links, n


def score(out):
    """the clause role of a constituent head (the layer tagger's `rel` on its piece) per value, Tanakh test chapters"""
    from macula import hebrew_nt_layers as L
    from macula.nt_value_accuracy import band
    rows, summary = [], {}
    for plain, name in ((False, "pointed (heb_scg)"), (True, "unpointed (heb_mod)")):
        model, bat, device, ck = L.load_model(plain)
        gold = L.load("test", plain)
        pred = L.predict(model, bat, gold, device)
        c = collections.defaultdict(collections.Counter)
        for v, p in zip(gold, pred):
            gp = [q for w in v["words"] for q in w["pieces"]]
            for g, r in zip(gp, p["pieces"]):
                gv, pv = g["rel"], r["rel"]
                if gv in ROLES:
                    c[(gv, "all")]["gold"] += 1
                if pv in ROLES:
                    for b in ("all", band(r["rel_p"])):
                        c[(pv, b)]["predicted"] += 1
                        c[(pv, b)]["right"] += gv == pv
        for (val, b), x in sorted(c.items()):
            g = c[(val, "all")]["gold"] if b == "all" else None
            rows.append({"model": name, "label": "role", "value": val, "band": b, "gold": g, "predicted": x["predicted"], "right": x["right"],
                         "precision": round(x["right"] / x["predicted"], 3) if x["predicted"] else None,
                         "recall": round(x["right"] / g, 3) if g else None})
        summary[name] = {v: {"gold": c[(v, "all")]["gold"], "predicted": c[(v, "all")]["predicted"],
                             "precision": round(c[(v, "all")]["right"] / c[(v, "all")]["predicted"], 3) if c[(v, "all")]["predicted"] else None,
                             "recall": round(c[(v, "all")]["right"] / c[(v, "all")]["gold"], 3) if c[(v, "all")]["gold"] else None}
                         for (v, b) in sorted(c) if b == "all"}
        print(name, json.dumps(summary[name]), flush=True)
    pq.write_table(pa.Table.from_pylist(rows), out / "role_accuracy.parquet", compression="zstd")
    acc = {"role": {"file": "role_accuracy.parquet", "figures": summary},
           "sem_role, ref_status, clause marks (per value, bands)": "data/nt-value-accuracy-2026-12-03/values.parquet",
           "parent_p": "calibrated per rule and band: data/clause-scheme/nt-parent-p-2026-12-03/calibration.json",
           "object facts (kind, animacy)": "data/nt-objects-2026-12-03/accuracy.parquet",
           "concept": "confidence column per row: Opus alone 0.867 / 0.949 (Jev-sure items) / 0.765 (Jev-unsure), copies 0.82, "
                      "dominant = the Tanakh share (grouped and random Tanakh pilots, data/nt-hebrew-concepts/pilot*)",
           "frame_role": "frame_role_p per row: the share of the Tanakh's places under the key that carry the label (not a test score)",
           "referent": "referent_p_calibrated in referents.parquet; by kind: data/nt-value-accuracy-2026-12-03/referents_by_kind.json",
           "predicate (pred)": "derived from the clause's words and the tagger's classes: no separate Tanakh figure",
           "note": "All figures are measured on Tanakh test chapters (never on the New Testament)."}
    (out / "accuracy.json").write_text(json.dumps(acc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "score"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--editions", default="heb_scg,heb_mod")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "score":
        return score(a.out)
    counts = {}
    for ed in a.editions.split(","):
        o = a.out / ed
        if o.exists():
            raise SystemExit(f"{o} exists")
        o.mkdir()
        props, args, links, n = build_edition(ed)
        for name, rows in (("propositions", props), ("arguments", args), ("links", links)):
            pq.write_table(pa.Table.from_pylist(rows), o / f"{name}.parquet", compression="zstd")
        counts[ed] = dict(sorted(n.items())) | {"links": len(links)}
        print(ed, json.dumps(counts[ed]), flush=True)
    (a.out / f"build-{'-'.join(a.editions.split(','))}.json").write_text(json.dumps({"analysis": str(ANALYSIS), "source": str(SOURCE), "concepts": str(CONCEPTS),
                                                  "objects": str(OBJECTS), "counts": counts,
                                                  "sha256": {str(p.relative_to(a.out)): hashlib.sha256(p.read_bytes()).hexdigest()
                                                             for p in sorted(a.out.rglob("*.parquet"))}},
                                                 ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
