"""Simple statements of the Tanakh: one per verb, with who acts (2026-12-07). Local, first version; the Tanakh side of nt_statements.

    cd datasets && ../shoresh/.venv/bin/python -m macula.tanakh_statements --analysis macula/data/releases-2026-12-02/tanakh-analysis-v0.3/hbo \\
        --scheme macula/data/releases-2026-12-02/tanakh-clause-scheme-v0.5/data --out DIR

From tanakh-analysis, tanakh-clause-scheme and MACULA Hebrew's subject references and frames only.
OUT/statements.parquet, the columns of nt_statements where they are the same; part ids are MACULA ids (12 digits):
  statement, clause, kind (clause | inside), within, within_basis (parent | inside), book, chapter, verse, pred_lexeme, form, stem, voice, force, polarity, relation
  subj_part, subj_ref, subj_basis:
      written     the clause writes the subject (MACULA's clause constituents)
      antecedent  an unwritten subject with the part it refers to or its entity (the scheme's `added`, from MACULA's subject references)
      macula      a verb inside a clause: MACULA's subject reference, else its A0 where the stem is not passive
      shared      an infinitive or participle with none of these takes the subject of the statement it depends on (weak: see nt_statements)
      hearer      an imperative without any: second person, not named
  verb_person, verb_number, verb_gender     what the verb form says
  subj_class, subj_lexeme, subj_person, subj_number, subj_gender   what subj_part says (a noun the clause writes: third person. A noun an unwritten subject
      refers to may be the speaker or the hearer, named elsewhere: its person is that of the statement above when both have the same subject, else empty.
      Number: of the form; אלהים and אדני singular, as in referent-number of the New Testaments, so other gods are wrong there)
  person, number with person_basis, number_basis (verb | subject | above)
The tense is not in this table; own tense tables join by statement = part id.
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import release_guard

HERE = Path(__file__).resolve().parent
NOMINAL = ("noun", "pron", "adj", "num")
MAJESTIC = {"hbo:0430", "hbo:0136"}
PASSIVE = {"niphal", "pual", "hophal", "polal", "hothpaal", "pulal", "hophil"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("analysis", "scheme", "out"):
        ap.add_argument(f"--{x}", required=True)
    a = ap.parse_args()
    release_guard.check(a)
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists")
    C = collections.Counter
    rd = lambda p, cols=None: pq.read_table(p, columns=cols).to_pylist()
    val = lambda x: "" if not x or x.startswith("unknown") else x
    W = {w["macula_id"]: w for w in rd(Path(a.analysis) / "words.parquet", ["macula_id", "book", "chapter", "verse", "class", "lexeme", "form", "clause"])}
    F = {f["macula_id"]: f for f in rd(Path(a.analysis) / "features.parquet", ["macula_id", "person", "number", "gender", "stem"])}
    by_word = collections.defaultdict(list)
    for i in sorted(W):
        by_word[i[:11]].append(i)

    def part(x, classes):
        """scheme id (wlc:<word>[.<part digit>]) -> MACULA part id"""
        if not x:
            return None
        w, _, n = x[4:].partition(".")
        if n and w + n in W:
            return w + n
        ps = by_word.get(w, [])
        return next((i for c in classes for i in ps if W[i]["class"] in c), ps[0] if ps else None)

    clauses = {c["clause"]: c for c in rd(Path(a.scheme) / "clauses.parquet", ["clause", "book", "chapter", "verse", "parent", "pred", "pred_kind", "voice", "force", "polarity", "relation"])}
    written, added = {}, {}
    for r in rd(Path(a.scheme) / "constituents.parquet", ["clause", "role", "head"]):
        if r["role"] == "s":
            written.setdefault(r["clause"], part(r["head"], (("noun", "adj", "num"), ("pron",), ("verb",))))
    for r in rd(Path(a.scheme) / "added.parquet", ["clause", "role", "antecedent", "who"]):
        if r["role"] == "s" and (r["antecedent"] or r["who"]):
            added.setdefault(r["clause"], (part(r["antecedent"], (NOMINAL, ("verb",))), r["who"]))
    m = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    mac = {}
    for v, t in m.execute("select verb_key, arg_key from frames where role = 'A0'"):
        if v in W and t in W and (F[v]["stem"] or "") not in PASSIVE:
            mac.setdefault(v, t)
    ref = {}
    for v, t in m.execute("select src_key, tgt_key from refs where kind = 'subjref'"):
        if v in W and t in W:
            ref.setdefault(v, t)
    mac.update(ref)

    pred = {c: part(r["pred"], (("verb",), ("noun", "adj", "num"), ("pron",))) if r["pred_kind"] == "v" else part(r["pred"], (NOMINAL, ("verb",))) for c, r in clauses.items()}
    sid = {c: p or c for c, p in pred.items()}
    S, rows = {}, []
    for c, r in clauses.items():
        p = pred[c]
        v = W[p] if p and W[p]["class"] == "verb" else {}
        s = (written[c], None, "written") if c in written else (*added[c], "antecedent") if c in added else (mac[p], None, "macula") if v and p in mac else None
        S[c] = {"statement": sid[c], "clause": c, "kind": "clause", "within": sid.get(r["parent"]), "within_basis": "parent" if r["parent"] in sid else None, "book": r["book"], "chapter": r["chapter"], "verse": r["verse"],
                "pred_lexeme": W[p]["lexeme"] if p else None, "form": v.get("form"), "voice": r["voice"] or "", **{k: r[k] for k in ("force", "polarity", "relation")}, "_s": s, "_up": r["parent"], "_v": bool(v)}
        rows.append(S[c])
    taken = set(sid.values())
    for i, w in W.items():
        if w["class"] == "verb" and i not in taken and w["clause"] in S:
            rows.append({"statement": i, "clause": w["clause"], "kind": "inside", "within": sid[w["clause"]], "within_basis": "inside", "book": w["book"], "chapter": w["chapter"], "verse": w["verse"], "pred_lexeme": w["lexeme"],
                         "form": w["form"], "voice": "", "force": None, "polarity": None, "relation": None, "_s": (mac[i], None, "macula") if i in mac else None, "_up": w["clause"], "_v": True})
    chk = collections.defaultdict(C)
    final = []
    for r in rows:
        s = r.pop("_s")
        k, steps, v = r.pop("_up"), 0, r.pop("_v")
        if not s and v and (r["form"] or "").startswith(("infinitive", "participle")):
            while k in S and steps < 6 and not s:
                q = S[k].get("_s") or S[k].get("_kept")
                s = (q[0], q[1], "shared") if q and q[2] != "shared" else None
                k, steps = clauses[k]["parent"], steps + 1
        if not s and r["form"] == "imperative":
            s = (None, None, "hearer")
        if s and r["kind"] == "clause":
            r["_kept"] = s
        f, q = F.get(r["statement"]) or {} if v else {}, s[0] if s else None
        g, pc = F.get(q) or {}, W[q]["class"] if q else ""
        x = {"stem": val(f.get("stem")), "subj_part": q, "subj_ref": s[1] if s else None, "subj_basis": s[2] if s else None, **{"verb_" + n: val(f.get(n)) for n in ("person", "number", "gender")}, "subj_class": pc,
             "subj_lexeme": W[q]["lexeme"] if q else None, "subj_person": "third" if pc in ("noun", "adj", "num") else val(g.get("person")), "subj_number": "singular" if q and W[q]["lexeme"] in MAJESTIC else val(g.get("number")), "subj_gender": val(g.get("gender"))}
        if x["subj_person"] and pc != "pron" and s[2] != "written":
            x["subj_person"] = ""
        for n in ("person", "number"):
            x[n] = x["verb_" + n] or x["subj_" + n]
            x[n + "_basis"] = "verb" if x["verb_" + n] else "subject" if x["subj_" + n] else ""
            if v and q and q != r["statement"] and x["verb_" + n] and x["subj_" + n]:
                b = chk[f"{n} {s[2]} {'finite' if x['verb_person'] else 'participle'} {pc}"]
                b["n"] += 1
                b["same"] += x["verb_" + n] == x["subj_" + n]
        final.append((r, x, v))
    said = {r["statement"]: x for r, x, _ in final}
    for _ in range(4):
        for r, x, v in final:
            up = said.get(r["within"])
            if v and not x["person"] and up and up["person"] and x["subj_part"] and (x["subj_part"] == up["subj_part"] or x["subj_part"] == r["within"]):
                x["subj_person"] = x["person"] = up["person"]
                x["person_basis"] = "above"
    table = [{**{k: y for k, y in r.items() if k != "_kept"}, **x} for r, x, _ in final]
    V = [t for t, (_, _, v) in zip(table, final) if v]
    ids = C(t["statement"] for t in table)
    fig = {"statements": len(table), "kind": dict(C(t["kind"] for t in table)), "with a verb": len(V), "subject of verbs": dict(C(str(t["subj_basis"]) for t in V)), "person and number known": sum(bool(t["person"] and t["number"]) for t in V),
           "ids that repeat": sum(n - 1 for n in ids.values()), "no subject, by form": dict(C(str(t["form"]) for t in V if not t["subj_basis"]).most_common(6)),
           "named subject against the verb's own form": {k: f"{c['same'] / c['n']:.3f} of {c['n']}" for k, c in sorted(chk.items()) if c["n"] >= 50}}
    out.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(table), out / "statements.parquet", compression="zstd")
    (out / "build.json").write_text(json.dumps({"inputs": vars(a), "figures": fig}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
