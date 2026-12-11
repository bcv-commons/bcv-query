"""Per word part of the Tanakh and a Hebrew New Testament: verb pattern, concept, sense and noun class, each with its trust and where it comes from (for lexeme-aligner's word-in-context table, 2026-12-09). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.part_context --out DIR [--edition heb_scg]

OUT/parts.parquet, one row per level-1 part with a lexeme (the Tanakh: 12-digit MACULA id; the NT: part_id of hebrew-nt-source v0.6):
  side, part_id, lexeme, class
  pattern, pattern_basis          the verb's stem pattern (qal, hiphil ...). Tanakh: MACULA. NT: hebrew-nt-analysis features; basis `form`, `affix`, `part` = by rule
                                  from the written form; `*_model` = a model chose (hebrew-nt-verb-stems-model); no calibrated share exists
  concept, concept_conf, concept_basis, concept_labeller
                                  a concept code of hebrew-word-concepts-model (H<strong>.<n>), only for words whose renderings split.
                                  Tanakh: v0.6 tokens (conf = Jev's own confidence, empty for Opus). NT: our local labels of 2026-12-07 (model: Claude
                                  Opus 5.5 with the Tanakh's concepts; conf = the share right in its pilot, basis says which pilot figure)
  ubs_sense                       the Tanakh only: UBS Hebrew dictionary sense of the MACULA word (word-senses-ubs)
  grc_domain, grc_ln, grc_sense_p the NT only: Louw-Nida domain and entry of the Greek word linked to this part, as MACULA Greek has them (hebrew-nt-analysis greek_carried);
                                  grc_sense_p = that table's share
  noun_class, noun_class_conf, noun_class_basis
                                  person | thing | place | animal | varies, PER LEXEME, not per place (noun-type-v4, local): basis `ubs` (UBS domains), `referent`
                                  (our referent layer), `reviewed` (model-reviewed); conf high | mid | low
Grammar and clause columns (0.3, for anaf's grammar-facts step, 2026-12-09):
  number, gender, state (+ _basis) 0.4: per part as features.parquet gives them, on the STEM part (a noun's number is there even without an
                                  ending part). FORM number, not meaning number. Tanakh basis `macula`; NT `form` / `affix` / `part` (rule) or `*_model`
  form                            the verb form (qatal, wayyiqtol, yiqtol, weqatal, participle ..., imperative, jussive, cohortative, infinitive ...)
  definite, definite_basis, state_both   features (article | suffix | name; state_both = a form that can be read as construct or absolute)
  hidden_article                  the Tanakh only (MACULA: the article hidden under a preposition's vowel)
  tense, tense_rule               the NT only, PER PART (hebrew-nt-analysis tense.parquet: our own tense, Hebrew values; rule grc_* = taken from the
                                  linked Greek verb's tense code). The Tanakh has no per-part tense: use clause_time
  rel, rel_p, head                dependency relation and the head's id (same id kind as part_id); Tanakh: MACULA's trees, no _p
  sem_role, sem_role_p, sem_role_basis   semantic role (Hebrew values); NT: model share; Tanakh: from MACULA (basis)
  ref_status, ref_status_p        reference status (Hebrew values)
  referent, referent_basis, referent_p, antecedent   the NT only (referents.parquet; referent_p = the CALIBRATED share; antecedent = part_id)
  clause                          clause id (cl:hbo:... / cl:heb_scg:...), the same ids as clause-flat and the clause schemes
  clause_force, clause_polarity, clause_mood, clause_time, clause_aspect  each with _p (NT: model share; Tanakh: empty) and _basis (Tanakh: the scheme's
                                  basis; NT: `model`). Tanakh: tanakh-clause-scheme v0.5 clauses; NT: clause_marks
  quote, quote_level, speaker, addressee_number   quote = the clause is inside direct speech. Tanakh: clause-columns v1.6 (speech level, speaker as the
                                  Hebrew name); addressee_number empty for the Tanakh. NT: speech.parquet (speaker = person id)
OUT/columns.json: per column what it derives from, its licence, and which columns are not evidence for which languages. No Greek words, no glosses,
no target language, nothing from TBTA.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
NT = DATA / "releases-2026-12-10" / "hebrew-nt-analysis-v0.22"      # v0.22: the speech tables on greek-nt-clause-layout v0.11 (part-context 0.6 read v0.20)
TAN = DATA / "releases-2026-12-08" / "tanakh-analysis-v0.4-final" / "hbo"      # 0.2 read v0.3; the columns read here are the same in v0.4
SCHEME_T = DATA / "releases-2026-12-02" / "tanakh-clause-scheme-v0.5" / "data" / "clauses.parquet"
CLAUSE_COLS_T = DATA / "bridge-corpus" / "inputs" / "clause-columns@v1.6" / "data" / "hebrew.parquet"
MARKS = ("force", "polarity", "mood", "time", "aspect")
CONCEPTS_T = DATA / "bridge-corpus" / "inputs" / "hebrew-word-concepts-model@v0.6" / "data" / "tokens.parquet"   # v0.6: the version the NT labels chose from
CONCEPTS_NT = DATA / "nt-hebrew-concepts-relabel-2026-12-07"
UBS = DATA / "word-senses-ubs" / "words.tsv"
NOUNS = HERE.parents[1] / "internal-docs" / "tbta-line" / "animacy" / "noun-type-v4" / "noun_type.tsv"

COLUMNS = {
    "pattern (tanakh)": "MACULA Hebrew (CC BY 4.0), via tanakh-analysis",
    "pattern (nt)": "hebrew-nt-analysis features (our rules on the edition's written form; model where the basis ends in _model: hebrew-nt-verb-stems-model, Claude)",
    "concept (tanakh)": "hebrew-word-concepts-model v0.6 (CC BY-SA 4.0; model-made from UBS senses, the Septuagint lemma and openly licensed translations' groupings)",
    "concept (nt)": "local labels 2026-12-07, model-made (Claude Opus 5.5) with the codes of hebrew-word-concepts-model (CC BY-SA 4.0); unpublished",
    "ubs_sense": "UBS Hebrew dictionary (CC BY-SA 4.0), via word-senses-ubs",
    "grc_domain, grc_ln": "MACULA Greek NT (CC BY 4.0; Louw-Nida codes as MACULA gives them), carried along our Greek links (hebrew-nt-analysis greek_carried)",
    "noun_class": "noun-type-v4 (local): UBS domains (CC BY-SA 4.0), our referent layer, model review; per lexeme",
    "form, definite, state_both, hidden_article, rel, head, sem_role, ref_status (tanakh)": "MACULA Hebrew (CC BY 4.0) and our rules on it, via tanakh-analysis v0.4",
    "number, gender, state (tanakh)": "MACULA Hebrew (CC BY 4.0) via tanakh-analysis v0.4 features",
    "number, gender, state (nt)": "hebrew-nt-analysis v0.22 features: our rules on the written form; basis *_model = a model chose",
    "form, definite, state_both (nt)": "hebrew-nt-analysis v0.22 (our rules on the edition's written form; editions public domain)",
    "rel, head, sem_role, ref_status (nt)": "hebrew-nt-analysis v0.22 pieces: tagger trained on MACULA Hebrew (model; _p = its share, not calibrated)",
    "tense (nt)": "hebrew-nt-analysis v0.22 tense.parquet, our own tense by rule; rule grc_* = from the linked Greek verb's tense code (MACULA Greek, CC BY 4.0), no Greek words",
    "referent, antecedent (nt)": "hebrew-nt-analysis v0.22 referents (model + rules; referent_p calibrated)",
    "clause marks (tanakh)": "tanakh-clause-scheme v0.5 (from MACULA's trees by rule)",
    "clause marks (nt)": "hebrew-nt-analysis v0.22 clause_marks (model)",
    "quote, speaker (tanakh)": "clause-columns v1.6 (our speech layer on MACULA; speaker names from the Hebrew text)",
    "quote, speaker, addressee_number (nt)": "hebrew-nt-analysis v0.22 speech",
    "everything else": "MACULA Hebrew (Tanakh) / hebrew-nt-source (NT ids, lexemes)",
}
NOT_EVIDENCE = {
    "concept (both sides)": "not evidence for the languages of the openly licensed translations whose renderings formed the concepts (the 28 of "
                            "hebrew-word-concepts-model; swh, lug, zin, nde and kvg are NOT among them)",
    "all other columns": "built from the Hebrew/Greek sources only (no target language inside): evidence for any language. Research's closed "
                         "list restricts only data built from target-language text, which none of these columns is",
}


def clauses_tanakh():
    """cl:hbo id -> clause marks + speech (clause-columns keys a clause by a word id: that word's clause)"""
    out = {}
    for r in pq.read_table(SCHEME_T, columns=["clause"] + [c + s for c in MARKS for s in ("", "_basis", "_p")]).to_pylist():
        out[r["clause"]] = {f"clause_{c}{s}": r[c + s] for c in MARKS for s in ("", "_basis", "_p")}
    word_clause = {r["macula_id"]: r["clause"] for r in pq.read_table(TAN / "words.parquet", columns=["macula_id", "clause"]).to_pylist() if r["macula_id"]}
    for r in pq.read_table(CLAUSE_COLS_T, columns=["clause_key", "speech", "speaker"]).to_pylist():
        cl = word_clause.get(r["clause_key"])
        if cl in out:
            out[cl].update(quote=bool(r["speech"]), quote_level=r["speech"], speaker=r["speaker"] or None, addressee_number=None)
    return out


def tsv(path):
    with open(path, encoding="utf-8") as f:
        yield from csv.DictReader(f, delimiter="\t")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--edition", default="heb_scg")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    nouns = {r["lexeme"]: r for r in tsv(NOUNS)}
    ubs = {r["key"]: r["sense"] for r in tsv(UBS) if r["lang"] == "hbo" and r["sense"]}
    ct = {r["key"]: r for r in pq.read_table(CONCEPTS_T, columns=["key", "concept", "labeller", "jev_confidence"]).to_pylist() if r["concept"]}
    cn = {r["part_id"]: r for r in pq.read_table(CONCEPTS_NT / a.edition / "labels.parquet").to_pylist()}
    rows, count = [], collections.Counter()
    key = lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
    for side in ("tanakh", "nt"):
        nt = side == "nt"
        d = NT / a.edition if nt else TAN
        idc = "part_id" if nt else "macula_id"
        feat = {key(r): r for r in pq.read_table(d / "features.parquet", columns=["book", "chapter", "verse", "i", "part", "stem", "stem_basis",
                                                                                  "definite", "definite_basis", "state_both",
                                                                                  "number", "number_basis", "gender", "gender_basis", "state", "state_basis"]).to_pylist()}
        pieces = {key(r): r for r in pq.read_table(d / "pieces.parquet").to_pylist()}
        wcols = ["book", "chapter", "verse", "i", "part", "class", "lexeme", "form", "seg", idc] + ([] if nt else ["clause", "hidden_article"])
        words = pq.read_table(d / "words.parquet", columns=wcols).to_pylist()
        ids = {key(w): w[idc] for w in words if w[idc]}
        grc, tense, refs, marks, speech, seg_clause = {}, {}, {}, {}, {}, {}
        if nt:
            grc = {key(r): r for r in pq.read_table(d / "greek_carried.parquet", columns=["book", "chapter", "verse", "i", "part", "grc_ln", "grc_domain", "sense_p"]).to_pylist()}
            tense = {key(r): r for r in pq.read_table(d / "tense.parquet").to_pylist()}
            refs = {key(r): r for r in pq.read_table(d / "referents.parquet").to_pylist()}
            vkey = lambda r: (r["book"], r["chapter"], r["verse"], r["seg"])
            seg_clause = {vkey(r): r["clause"] for r in pq.read_table(d / "scheme" / "segments.parquet", columns=["clause", "seg", "book", "chapter", "verse"]).to_pylist()}
            marks = {vkey(r): r for r in pq.read_table(d / "clause_marks.parquet").to_pylist()}
            speech = {vkey(r): r for r in pq.read_table(d / "speech.parquet", columns=["book", "chapter", "verse", "seg", "quote", "quote_level", "speaker", "addressee_number"]).to_pylist()}
        else:
            tclauses = clauses_tanakh()
        seen = set()
        for w in words:
            pid = w[idc]
            if not pid or not w["lexeme"] or pid in seen:
                continue
            seen.add(pid)
            f, g, n = feat.get(key(w), {}), grc.get(key(w), {}), nouns.get(w["lexeme"], {})
            pc, t, rf = pieces.get(key(w), {}), tense.get(key(w), {}), refs.get(key(w), {})
            c = (cn if side == "nt" else ct).get(pid)
            r = {"side": side, "part_id": pid, "lexeme": w["lexeme"], "class": w["class"],
                 "pattern": f.get("stem") or None, "pattern_basis": f.get("stem_basis") or None,
                 "concept": c["concept"] if c else None, "concept_conf": None, "concept_basis": None, "concept_labeller": c["labeller"] if c else None,
                 "ubs_sense": ubs.get(pid) if side == "tanakh" else None,
                 "grc_domain": g.get("grc_domain") or None, "grc_ln": g.get("grc_ln") or None, "grc_sense_p": g.get("sense_p"),
                 "noun_class": (n.get("category") or None) if w["class"] in ("noun", "adj") else None,
                 "noun_class_conf": (n.get("category_confidence") or None) if w["class"] in ("noun", "adj") else None,
                 "noun_class_basis": (n.get("category_basis") or None) if w["class"] in ("noun", "adj") else None}
            if c and side == "nt":
                r["concept_conf"], r["concept_basis"] = c["confidence"], c["confidence_basis"]
            elif c:
                r["concept_conf"], r["concept_basis"] = c["jev_confidence"] if "jev" in (c["labeller"] or "") else None, "jev_confidence" if "jev" in (c["labeller"] or "") else None
            # grammar
            dash = lambda v: None if v in (None, "", "-") else v
            if nt:
                head = ids.get((w["book"], w["chapter"], w["verse"], pc.get("head_i"), pc.get("head_part"))) if pc.get("head_i") is not None else None
            else:
                head = pc.get("head_macula_id") or None
            ante = None
            if rf.get("antecedent_i") is not None and rf.get("antecedent_verse"):
                ac, av = (int(x) for x in rf["antecedent_verse"].split(":"))
                ante = ids.get((w["book"], ac, av, rf["antecedent_i"], rf["antecedent_part"]))
            r.update(number=f.get("number") or None, number_basis=f.get("number_basis") or None, gender=f.get("gender") or None,
                     gender_basis=f.get("gender_basis") or None, state=f.get("state") or None, state_basis=f.get("state_basis") or None)
            r.update(form=w["form"] or None, definite=f.get("definite") or None, definite_basis=f.get("definite_basis") or None,
                     state_both=f.get("state_both"), hidden_article=None if nt else w["hidden_article"],
                     tense=t.get("tense") if nt else None, tense_rule=t.get("rule") if nt else None,
                     rel=dash(pc.get("rel")), rel_p=pc.get("rel_p"), head=head,
                     sem_role=dash(pc.get("sem_role")), sem_role_p=pc.get("sem_role_p"), sem_role_basis=pc.get("sem_role_basis") or ("model" if nt and dash(pc.get("sem_role")) else None),
                     ref_status=dash(pc.get("ref_status")), ref_status_p=pc.get("ref_status_p"),
                     referent=rf.get("referent") or None, referent_basis=rf.get("referent_basis") or None, referent_p=rf.get("referent_p_calibrated"), antecedent=ante)
            # clause
            if nt:
                vk = (w["book"], w["chapter"], w["verse"], w["seg"])
                m, s = marks.get(vk, {}), speech.get(vk, {})
                cl = {"clause": seg_clause.get(vk)}
                for c_ in MARKS:
                    cl[f"clause_{c_}"] = dash(m.get(c_))
                    cl[f"clause_{c_}_p"] = m.get(c_ + "_p") if cl[f"clause_{c_}"] else None
                    cl[f"clause_{c_}_basis"] = "model" if cl[f"clause_{c_}"] else None
                q = bool(s.get("quote"))
                cl.update(quote=q if cl["clause"] else None, quote_level=s.get("quote_level") if q else (0 if cl["clause"] else None),
                          speaker=(s.get("speaker") or None) if q else None, addressee_number=(s.get("addressee_number") or None) if q else None)
            else:
                cl = {"clause": w["clause"], **tclauses.get(w["clause"], {})}
            for c_ in ["clause"] + [f"clause_{m_}{s_}" for m_ in MARKS for s_ in ("", "_p", "_basis")] + ["quote", "quote_level", "speaker", "addressee_number"]:
                r[c_] = cl.get(c_)
            rows.append(r)
            for col in ("number", "gender", "state", "form", "tense", "rel", "sem_role", "ref_status", "referent", "clause", "clause_force", "clause_time", "quote"):
                if r[col] is not None and r[col] is not False:
                    count[side, "with " + col] += 1
            if r["quote"]:
                count[side, "inside speech"] += 1
            content = w["class"] in ("noun", "verb", "adj")
            count[side, "parts"] += 1
            count[side, "content parts"] += content
            for col in ("pattern", "concept", "ubs_sense", "grc_domain", "noun_class"):
                if r[col]:
                    count[side, col] += 1
            if w["class"] == "verb":
                count[side, "verbs"] += 1
                count[side, "verbs with a pattern"] += bool(r["pattern"])
        if side == "nt":
            count["nt", "concept labels whose part is not in the edition"] = len(set(cn) - seen)
    pq.write_table(pa.Table.from_pylist(rows), a.out / "parts.parquet", compression="zstd")
    info = {"version": "part-context 0.5, 2026-12-10 (NT speech: hebrew-nt-analysis v0.22 on greek-nt-clause-layout v0.11)", "edition": a.edition, "counts": {f"{s}: {k}": v for (s, k), v in count.items()},
            "inputs": {"hebrew-nt-analysis": str(NT), "tanakh-analysis": str(TAN), "tanakh-clause-scheme": str(SCHEME_T), "clause-columns": str(CLAUSE_COLS_T),
                       "concepts tanakh": sha(CONCEPTS_T)[:12],
                       "concepts nt": sha(CONCEPTS_NT / a.edition / "labels.parquet")[:12], "ubs": sha(UBS)[:12], "noun-type-v4": sha(NOUNS)[:12]},
            "columns": COLUMNS, "not evidence": NOT_EVIDENCE,
            "licence": "local, not published. Inputs: MACULA Hebrew/Greek CC BY 4.0; UBS and the concepts CC BY-SA 4.0 (so the table as a whole is CC BY-SA 4.0 if ever shared)"}
    (a.out / "columns.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(info["counts"], indent=1))


if __name__ == "__main__":
    main()
