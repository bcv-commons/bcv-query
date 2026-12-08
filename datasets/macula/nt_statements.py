"""Simple statements of the Hebrew New Testaments: one per verb, with who acts and the tense (2026-12-07). Local, first version.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_statements --propositions macula/data/nt-propositions-2026-12-03 \\
        --release macula/data/releases-2026-12-07/hebrew-nt-analysis-v0.19 --out DIR

From our own tables only: nt_propositions (one proposition per scheme clause, with its arguments) and hebrew-nt-analysis (v0.19).
OUT/<edition>/statements.parquet
  statement    the verb's (or nominal predicate's) part id; a clause without a predicate part: its clause id
  clause       the scheme clause it stands in
  kind         clause = the clause's own predicate; inside = another verb in the clause (two verbs in one clause, an infinitive, a participle)
  within       the statement it depends on: for `inside` the clause's own one, for a clause its parent clause's
  within_basis inside | parent;  within_p  the parent's calibrated share right (parent_p)
  pred_lexeme, form, force, polarity, relation   (the marks are the clause's and empty on `inside`)
  tense, tense_rule   tense.parquet of the release
  subj_part    the part that names the subject, if a part does;  subj_ref  the entity, if known
  subj_basis   written    the clause writes it
               antecedent an unsaid subject or a verb ending, with the antecedent or entity of the referents table
               hearer     the subject of an imperative: the addressee of the quotation
               greek      an infinitive or participle without a subject: the linked Greek verb's subject in MACULA Greek (its subject reference, else
                          its A0 when the verb is not passive), where that Greek word is linked to a Hebrew part; only the part id is carried
               shared     none of these: an infinitive or participle takes the subject of the statement it depends on
               empty      not known
Objects and other arguments stay in nt_propositions' arguments.parquet (prop = clause). A shared subject is a rule of thumb: the object of "he
commanded him to go" is the one who goes, and the rule gives the one who commanded.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import release_guard  # refuses TBTA and private inputs
from macula.build_text_ids import TEXTS, wid

HERE = Path(__file__).resolve().parent
BRIDGE = Path(os.environ.get("NT_BRIDGE", HERE / "data" / "hebrew-nt-bridge"))          # NT_BRIDGE: the links on later part ids (carry_part_tables)

KEYS = ("book", "chapter", "verse", "i", "part")
COLS = ("statement", "clause", "kind", "within", "within_basis", "within_p", "book", "chapter", "verse", "pred_lexeme", "form", "force", "polarity", "relation",
        "tense", "tense_rule", "subj_part", "subj_ref", "subj_basis")


def greek_subjects(ed: str) -> dict[str, str]:
    """Hebrew verb part -> the Hebrew part linked to the subject of its Greek verb (see `greek` above)"""
    m = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    voice = dict(m.execute("select key, voice from macula_words where lang = 'grc' and class = 'verb'"))
    subj = collections.defaultdict(list)
    for kind, q in (("ref", "select src_key, tgt_key from refs where kind = 'subjref'"), ("A0", "select verb_key, arg_key from frames where role = 'A0'")):
        for v, a in m.execute(q):
            if v in voice and (kind == "ref" or voice[v] != "passive"):
                subj[v].append(a)
    g2h, h2g = collections.defaultdict(list), collections.defaultdict(list)
    for r in pq.read_table(BRIDGE / ed / "links.parquet", columns=["greek_id", "greek_class", "book", "chapter", "verse", "i", "part", "hebrew_class"]).to_pylist():
        h, g = wid(TEXTS[ed], r["book"], r["chapter"], r["verse"], r["i"]) + str(r["part"] + 1), (r["greek_id"] or "").lstrip("n")
        if r["hebrew_class"] in ("noun", "pron", "adj", "num"):
            g2h[g].append(h)
        if r["greek_class"] == "verb":
            h2g[h].append(g)
    out = {}
    for h, gs in h2g.items():
        hit = next((g2h[a][0] for g in gs for a in subj.get(g, ()) if g2h.get(a) and g2h[a][0][:-1] != h[:-1]), None)
        if hit:
            out[h] = hit
    return out


def build(props: Path, rel: Path, ed: str) -> tuple[list[dict], dict]:
    rd = lambda p, cols=None: pq.read_table(p, columns=cols).to_pylist()
    pid = lambda b, c, v, i, part: wid(TEXTS[ed], b, c, v, i) + str(part + 1)
    key = lambda r: pid(*(r[k] for k in KEYS))
    verbs = {key(w): w for w in rd(rel / ed / "words.parquet", [*KEYS, "class", "form", "seg", "lexeme"]) if w["class"] == "verb"}
    clause_of = {(r["book"], r["chapter"], r["verse"], r["seg"]): r["clause"] for r in rd(rel / ed / "scheme" / "segments.parquet", ["book", "chapter", "verse", "seg", "clause"])}
    tense = {key(r): r for r in rd(rel / ed / "tense.parquet")}
    refs = {}
    for r in rd(rel / ed / "referents.parquet", [*KEYS, "target", "referent", "antecedent_i", "antecedent_part", "antecedent_verse"]):
        a = None if r["antecedent_i"] is None or not r["antecedent_verse"] else pid(r["book"], *map(int, r["antecedent_verse"].split(":")), r["antecedent_i"], r["antecedent_part"] or 0)
        if key(r) in verbs and (r["referent"] or a):
            refs[key(r)] = (a, r["referent"])
    P = {r["prop"]: r for r in rd(props / ed / "propositions.parquet")}
    parent = {r["prop"]: r for r in rd(props / ed / "links.parquet")}
    subj = {}
    for r in rd(props / ed / "arguments.parquet", ["prop", "role", "written", "head_part_id", "referent"]):
        if r["role"] == "s" and (r["head_part_id"] or r["referent"]):
            b = "written" if r["written"] == "yes" else "antecedent"
            if r["prop"] not in subj or b == "written" != subj[r["prop"]][2]:
                subj[r["prop"]] = (r["head_part_id"], r["referent"], b)
    sid = {c: r["pred_part_id"] or c for c, r in P.items()}
    S = {}
    for c, r in P.items():
        v = verbs.get(r["pred_part_id"]) or {}
        up = parent.get(c)
        s = subj.get(c)
        if not s and r["pred_part_id"] in refs:
            s = (*refs[r["pred_part_id"]], "antecedent")
        if not s and v.get("form") == "imperative" and r["addressee"]:
            s = (None, r["addressee"], "hearer")
        t = tense.get(r["pred_part_id"]) or {}
        S[c] = {"statement": sid[c], "clause": c, "kind": "clause", "within": sid.get(up["parent"]) if up else None, "within_basis": "parent" if up else None, "within_p": up["parent_p"] if up else None,
                "pred_lexeme": r["pred_lexeme"], "form": v.get("form"), "tense": t.get("tense"), "tense_rule": t.get("rule"), **{k: r[k] for k in ("book", "chapter", "verse", "force", "polarity", "relation")},
                "subj_part": s[0] if s else None, "subj_ref": s[1] if s else None, "subj_basis": s[2] if s else None, "_up": up["parent"] if up else None, "_verb": r["pred_kind"] == "v"}
    taken, rows = {x[:-1] for x in sid.values() if x in verbs}, list(S.values())
    for p, w in verbs.items():
        c = clause_of.get((w["book"], w["chapter"], w["verse"], w["seg"]))
        if p in sid.values() or p[:-1] in taken or c not in S:
            continue
        s = (*refs[p], "antecedent") if p in refs else None
        t = tense.get(p) or {}
        rows.append({"statement": p, "clause": c, "kind": "inside", "within": sid[c], "within_basis": "inside", "within_p": None, "book": w["book"], "chapter": w["chapter"], "verse": w["verse"], "pred_lexeme": w["lexeme"], "form": w["form"],
                     "force": None, "polarity": None, "relation": None, "tense": t.get("tense"), "tense_rule": t.get("rule"), "subj_part": s[0] if s else None, "subj_ref": s[1] if s else None, "subj_basis": s[2] if s else None, "_up": c, "_verb": True})
    n, greek = collections.Counter(), greek_subjects(ed)
    for r in rows:
        if r["subj_basis"] or not r["_verb"] or not ((r["form"] or "").startswith(("infinitive", "participle"))):
            continue
        if r["statement"] in greek:
            r["subj_part"], r["subj_basis"] = greek[r["statement"]], "greek"
            continue
        k, steps = r["_up"], 0
        while k in S and steps < 6:
            if S[k]["subj_basis"] and S[k]["subj_basis"] != "shared":
                r["subj_part"], r["subj_ref"], r["subj_basis"] = S[k]["subj_part"], S[k]["subj_ref"], "shared"
                break
            k, steps = S[k]["_up"], steps + 1
    if len({r["statement"] for r in rows}) != len(rows):
        n["statement ids that repeat (two clauses on one predicate)"] = len(rows) - len({r["statement"] for r in rows})
    V = [r for r in rows if r["_verb"]]
    fig = {"statements": len(rows), "kind": dict(collections.Counter(r["kind"] for r in rows)), "with a verb": len(V), "subject of verbs": dict(collections.Counter(str(r["subj_basis"]) for r in V)),
           "no subject, by form": dict(collections.Counter(str(r["form"]) for r in V if not r["subj_basis"]).most_common(6)), "with a tense": sum(bool(r["tense"]) for r in V), **n}
    return [{k: r[k] for k in COLS} for r in rows], fig


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("propositions", "release", "out"):
        ap.add_argument(f"--{x}", required=True)
    a = ap.parse_args()
    release_guard.check(a)
    out, fig = Path(a.out), {}
    if out.exists():
        raise SystemExit(f"{out} exists")
    for ed in ("heb_scg", "heb_mod"):
        rows, fig[ed] = build(Path(a.propositions), Path(a.release), ed)
        (out / ed).mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(rows), out / ed / "statements.parquet", compression="zstd")
    (out / "build.json").write_text(json.dumps({"inputs": vars(a), "figures": fig}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
