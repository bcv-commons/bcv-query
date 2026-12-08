"""One row per object of a Hebrew New Testament clause, with what decides an object concord (make-tanakh-research's ask 8, 2026-12-03).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_objects build --out DIR [--editions heb_scg,heb_mod,tanakh]
                    (the Hebrew NTs from hebrew-nt-analysis v0.18; the Tanakh from tanakh-analysis v0.3 + tanakh-clause-scheme
                    v0.5, ask 8b: MACULA part ids, values marked gold / predicted in *_source)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_objects build --pp --editions heb_scg,heb_mod,tanakh --out DIR
                    (ask 9: one row per prepositional complement, role pp, of a clause: the same columns without et / doubled,
                    plus prep, sem_role (Hebrew: נִמְעָן, מְקַבֵּל, מְקַבֵּל טוֹבָה, מַטָּרָה, מָקוֹם ...) with basis, _p and
                    sem_role_source, frame_role, pred_kind, pred_part_id, pred_lexeme, clause_objects (ask 8's rows of the clause,
                    `role:kind`), has_object (a role-o object in the clause). kind `suffix` = a suffix on the preposition)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_objects score --out DIR        (Tanakh test chapters: accuracy per value)

An object is
  - a constituent of the clause scheme with role `o` or `o2` (scheme/constituents.parquet), or
  - a pronoun suffix on a verb that the layer tagger gives the relation `o` / `o2` (pieces.parquet) where the scheme has
    no constituent for it (most verb suffixes are constituents of class `pron` headed on the verb word: kind `suffix`).
Columns (ids are hebrew-nt-source v0.4 level-1 part ids; heb_mod's through hebrew-nt-source's id_map.tsv):
  clause, constituent (`<clause>#<ord>`, null for a verb suffix), head_part_id, role (o / o2) with role_basis, role_p;
  kind        noun_phrase | suffix (on the verb) | pronoun (an independent pronoun, or one written on את: אֹתוֹ) | clause
  definite    article | name | construct (a construct chain whose end is definite) | pronoun (suffix and pronoun kinds) |
              indefinite; definite_basis `rule` (read from the written parts: the article, a pronoun suffix, a proper name,
              the construct state), `rule_on_model_state` where the construct state is the tagger's (affix_model); no _p:
              nothing here is predicted beyond the parts and states themselves
  animacy     animate (person, deity, group, fauna) | inanimate (realia, place, flora) | unknown; animacy_from: who_kind
              (the layer tagger on the head piece, with who_kind_p) or referent (the referent of a suffix or pronoun,
              its kind as the entity id names it, with referent_p_calibrated where the model chose it) or none. Where
              neither gives a kind the value is `unknown`: never guessed (research, 2026-12-03)
  who_kind    the raw kind behind animacy
  et          את before the object inside the constituent (yes / no; a verb suffix: no)
  person, number, gender (+ _basis): the head part's features (a suffix: the suffix's own)
  referent    the referent id of a suffix or pronoun (referents.parquet), else null
  doubled     verb suffixes only: yes where the same clause also has an object constituent (role o) written as a noun
              phrase or pronoun, no otherwise. Counted by co-occurrence in the clause: nouns carry no referent id to
              compare with, so a `yes` can also be a second object.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
# each input can be given another folder in the environment (hebrew-nt-analysis v0.20 on hebrew-nt-source v0.6, 2026-12-07)
ANALYSIS = Path(os.environ.get("NT_ANALYSIS", HERE / "data" / "releases-2026-12-03" / "hebrew-nt-analysis-v0.18"))
SOURCE = Path(os.environ.get("NT_SOURCE", HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4"))
PREFIX = {"heb_scg": "scg", "heb_mod": "del"}
ANIMATE = {"person", "deity", "group", "fauna"}
INANIMATE = {"realia", "place", "flora"}
FUNCTION = {"cj", "prep", "art", "om", "rel", "ptcl", "verse-number", "-", "x"}
_BOOK = {}


def books():
    if not _BOOK:
        from macula.build_text_ids import NUMBER
        _BOOK.update(NUMBER)
    return _BOOK


_INV = {}


def word_key(wid):
    """scg:BBCCCVVVWWW -> (book, chapter, verse, i); the Hebrew NT counts i from 0 (WWW = i + 1), the Tanakh (wlc:) from 1"""
    if not _INV:
        _INV.update({v: k for k, v in books().items()})
    px, s = wid.split(":")
    return _INV[int(s[:2])], int(s[2:5]), int(s[5:8]), int(s[8:11]) - (0 if px == "wlc" else 1)


def animacy(kind):
    return "animate" if kind in ANIMATE else "inanimate" if kind in INANIMATE else "unknown"


def part_ids(ed, words):
    """(book, chapter, verse, i, part) -> hebrew-nt-source v0.4 part id"""
    if "part_id" in words[0]:
        return {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r["part_id"] for r in words}
    new = {}
    with open(SOURCE / ed / "id_map.tsv", encoding="utf-8", newline="") as f:
        for m in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if m["new_ids"]:
                new[m["old_id"]] = m["new_ids"].split()[0]
    out = {}
    for r in words:
        o = f"{PREFIX[ed]}:{books()[r['book']]:02d}{r['chapter']:03d}{r['verse']:03d}{r['i'] + 1:03d}{r['part'] + 1}"
        if o in new:
            out[(r["book"], r["chapter"], r["verse"], r["i"], r["part"])] = new[o]
    return out


TANAKH_ANALYSIS = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo"
TANAKH_SCHEME = HERE / "data" / "releases-2026-12-02" / "tanakh-clause-scheme-v0.5" / "data"


def build_edition(ed, pp=False):
    """pp: prepositional complements (role pp) instead of objects (ask 9); ed: heb_scg | heb_mod (hebrew-nt-analysis v0.18) or tanakh (tanakh-analysis v0.3 hbo + tanakh-clause-scheme v0.5,
    Hebrew only; MACULA part ids; no referents table, so animacy from who_kind alone)"""
    tanakh = ed == "tanakh"
    d = TANAKH_ANALYSIS if tanakh else ANALYSIS / ed
    sch = TANAKH_SCHEME if tanakh else d / "scheme"
    words = pq.read_table(d / "words.parquet").to_pylist()
    pid = ({(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r["macula_id"] for r in words} if tanakh
           else part_ids(ed, words))
    parts_of = collections.defaultdict(list)
    for r in words:
        parts_of[(r["book"], r["chapter"], r["verse"], r["i"])].append(r)
    wkey = word_key
    if tanakh:                               # wlc: ids are MACULA word ids (MACULA's own book numbers)
        by_mid = {r["macula_id"][:11]: (r["book"], r["chapter"], r["verse"], r["i"]) for r in words}
        wkey = lambda wid: by_mid[wid.split(":")[1]]
    verse_words = collections.defaultdict(list)
    for k in sorted(parts_of):
        verse_words[k[:3]].append(k)
    feat = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r for r in pq.read_table(d / "features.parquet").to_pylist()}
    piece = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r for r in pq.read_table(d / "pieces.parquet").to_pylist()}
    refs = ({} if tanakh else
            {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r for r in pq.read_table(d / "referents.parquet").to_pylist()})
    seg_clause = {(r["book"], r["chapter"], r["verse"], r["seg"]): r["clause"] for r in
                  pq.read_table(sch / "segments.parquet", columns=["clause", "book", "chapter", "verse", "seg"]).to_pylist()}
    cons = [c for c in pq.read_table(sch / "constituents.parquet").to_pylist() if not c["clause"].startswith("cl:arc:")]
    n = collections.Counter()

    def head_part(wk, want_pron=False):
        ps = sorted(parts_of[wk], key=lambda r: r["part"])
        if want_pron:
            pr = [p for p in ps if p["class"] == "pron"]
            if pr:
                return pr[-1]
        outside = [p for p in ps if p["class"] not in FUNCTION and (piece.get(wk + (p["part"],)) or {}).get("head_i") != wk[3]]
        content = [p for p in ps if p["class"] not in FUNCTION]
        return (outside or content or ps)[0]

    def definite_of(wk, span):
        """the head word's definiteness by rule; a construct head follows its chain inside the constituent's span"""
        basis = "rule"
        for _ in range(8):
            fs = [feat.get(wk + (p["part"],)) or {} for p in parts_of[wk]]
            got = next((f["definite"] for f in fs if f.get("definite")), "")
            if got:
                return got, basis
            st = next((f for f in fs if f.get("state")), None)
            if not st or st["state"] != "construct":
                return "indefinite", basis
            if st["state_basis"] != "form":
                basis = "rule_on_model_state"
            nxt = next((w for w in span if w[3] > wk[3] and any(p["class"] in ("noun", "adj", "num", "pron") for p in parts_of[w])), None)
            if nxt is None:
                return "indefinite", basis
            got2 = definite_of_word(nxt)
            if got2 and got2 != "indefinite":
                return "construct", basis
            wk = nxt
        return "indefinite", basis

    def definite_of_word(wk):
        fs = [feat.get(wk + (p["part"],)) or {} for p in parts_of[wk]]
        return next((f["definite"] for f in fs if f.get("definite")), "indefinite")

    def anim(pk):
        pc = piece.get(pk) or {}
        wk = pc.get("who_kind")
        if wk and wk != "-":
            return animacy(wk), wk, "who_kind", pc.get("who_kind_p")
        if tanakh and pc.get("who_basis"):   # MACULA marks a referent here but gives it no kind we can read
            return "unknown", None, "none", None
        rf = refs.get(pk)
        if rf and rf["referent"]:
            k = rf["referent"].split()[0].split(":")[0]
            if k in ANIMATE | INANIMATE:
                return animacy(k), k, "referent", rf.get("referent_p_calibrated") if rf["referent_basis"] == "model" else None
        return "unknown", None, "none", None

    def pgn(pk):
        f = feat.get(pk) or {}
        return {k: f.get(k) or None for k in ("person", "number", "gender")} | {k + "_basis": f.get(k + "_basis") or None for k in ("person", "number", "gender")}

    rows = []
    obj_np = collections.defaultdict(int)
    if pp:                                   # the clause's predicate and its objects (ask 8's own table)
        cls = {r["clause"]: r for r in pq.read_table(sch / "clauses.parquet", columns=["clause", "pred", "pred_kind"]).to_pylist()}
        objs = collections.defaultdict(list)
        for r in pq.read_table(HERE / "data" / "nt-objects-2026-12-03" / f"{ed}.parquet", columns=["clause", "role", "kind"]).to_pylist():
            objs[r["clause"]].append(f"{r['role']}:{r['kind']}")
    for c in cons:
        if c["role"] not in (("pp",) if pp else ("o", "o2")):
            continue
        wk = wkey(c["head"])
        a, z = wkey(c["first"]), wkey(c["last"])
        span = [k for k in verse_words[a[:3]] if a[3] <= k[3] <= z[3]]
        is_pron = c["class"] == "pron" or c["ref_form"] in ("suffix", "pronoun")
        hp = head_part(wk, want_pron=is_pron)
        pk = wk + (hp["part"],)
        on_verb = any(p["class"] == ("prep" if pp else "verb") for p in parts_of[wk])
        kind = ("clause" if c["class"] == "cl" else "suffix" if is_pron and on_verb and hp["class"] == "pron"
                else "pronoun" if is_pron else "noun_phrase")
        if kind in ("pronoun", "suffix"):
            de, db = "pronoun", "rule"
        elif kind == "clause":
            de, db = None, None
        else:
            de, db = definite_of(wk, span)
        an, wkind, af, ap = anim(pk)
        et = any(p["class"] == "om" for k in span for p in parts_of[k])
        rows.append({"edition": ed, "clause": c["clause"], "constituent": f"{c['clause']}#{c['ord']}", "head_part_id": pid.get(pk),
                     "role": c["role"], "role_basis": c["role_basis"], "role_p": c["role_p"], "kind": kind,
                     "definite": de, "definite_basis": db, "animacy": an, "animacy_from": af, "animacy_p": ap, "who_kind": wkind,
                     "et": "yes" if et else "no", **pgn(pk), "referent": (refs.get(pk) or {}).get("referent"), "doubled": None})
        if pp:
            r = rows.pop()
            for k in ("et", "doubled"):
                del r[k]
            cl = cls.get(c["clause"]) or {}
            vp = None
            if cl.get("pred"):
                pw = wkey(cl["pred"])
                vp = next((q for q in sorted(parts_of.get(pw, []), key=lambda q: q["part"]) if q["class"] == "verb"), None)
            r.update({"prep": c["prep"], "sem_role": c["sem_role"], "sem_role_basis": c["sem_role_basis"], "sem_role_p": c["sem_role_p"],
                      "frame_role": c["frame_role"], "pred_kind": cl.get("pred_kind"),
                      "pred_part_id": pid.get(pw + (vp["part"],)) if vp else None, "pred_lexeme": vp["lexeme"] if vp else None,
                      "clause_objects": " ".join(objs.get(c["clause"], [])) or None,
                      "has_object": "yes" if any(x.startswith("o:") for x in objs.get(c["clause"], [])) else "no"})
            rows.append(r)
    if pp:
        for r in rows:
            r["role_source"] = "gold" if r["role_basis"] == "given" else "predicted"
            r["sem_role_source"] = (None if r["sem_role"] is None else "gold" if tanakh else "predicted")
            r["animacy_source"] = (None if r["animacy_from"] == "none" else "gold" if tanakh else
                                   "predicted" if r["animacy_from"] == "who_kind" or r["animacy_p"] is not None else "carried")
            r["definite_source"] = (None if r["definite"] is None else "rule on gold parts" if tanakh else "rule on predicted parts")
            n[f"kind {r['kind']}"] += 1
            n[f"sem_role {r['sem_role']}"] += 1
            n[f"has_object {r['has_object']}"] += 1
            n["no head_part_id"] += r["head_part_id"] is None
        return rows, n
    seen = {r["head_part_id"] for r in rows}
    for pk, pc in piece.items():
        if pc["rel"] not in ("o", "o2") or pid.get(pk) in seen:
            continue
        wk = pk[:4]
        ps = parts_of.get(wk, [])
        me = next((p for p in ps if p["part"] == pk[4]), None)
        if not me or me["class"] != "pron" or not any(p["class"] == "verb" for p in ps):
            continue
        seg = next((p["seg"] for p in ps if p["seg"] is not None), None)
        cl = seg_clause.get(wk[:3] + (seg,)) if seg is not None else None
        if cl is None:
            n["verb suffix objects outside a scheme clause"] += 1
            continue
        an, wkind, af, ap = anim(pk)
        rows.append({"edition": ed, "clause": cl, "constituent": None, "head_part_id": pid.get(pk), "role": pc["rel"],
                     "role_basis": "model", "role_p": pc["rel_p"], "kind": "suffix", "definite": "pronoun", "definite_basis": "rule",
                     "animacy": an, "animacy_from": af, "animacy_p": ap, "who_kind": wkind, "et": "no", **pgn(pk),
                     "referent": (refs.get(pk) or {}).get("referent"), "doubled": None})
        n["verb suffix objects the scheme has no constituent for"] += 1
    for r in rows:                           # gold (MACULA's own, the Tanakh) or predicted (the taggers), per value
        r["role_source"] = "gold" if r["role_basis"] == "given" else "predicted"
        r["animacy_source"] = (None if r["animacy_from"] == "none" else "gold" if tanakh else
                               "predicted" if r["animacy_from"] == "who_kind" or r["animacy_p"] is not None else "carried")
        r["definite_source"] = (None if r["definite"] is None else "rule on gold parts" if tanakh else "rule on predicted parts")
    for r in rows:                           # the same clause has another object written as a noun phrase or pronoun
        if r["role"] == "o" and r["kind"] in ("noun_phrase", "pronoun"):
            obj_np[r["clause"]] += 1
    for r in rows:
        if r["kind"] == "suffix":
            r["doubled"] = "yes" if obj_np.get(r["clause"]) else "no"
    for r in rows:
        n[f"kind {r['kind']}"] += 1
        n[f"animacy {r['animacy']} ({r['animacy_from']})"] += 1
        n[f"definite {r['definite']}"] += 1
        n["no head_part_id"] += r["head_part_id"] is None
        if r["kind"] == "suffix":
            n[f"suffix doubled {r['doubled']}"] += 1
    return rows, n


# ---------------------------------------------------------------- Tanakh test chapters
def kind_of(piece_cls, word_classes):
    if piece_cls == "pron":
        return "suffix" if "verb" in word_classes else "pronoun"
    if piece_cls == "verb":
        return "clause_or_participle"
    return "noun_phrase"


def score(out):
    """the layer tagger (both models) on the test split against k1: an object = a piece whose relation is o / o2.
    Per kind: detection precision / recall (by the model's own rel_p band too); on the objects found in both, animacy per
    value. Definiteness, את and the suffix's person / number / gender are read by rule from the written parts, the same rule
    on gold parts and predicted ones: nothing to score here; their accuracy is the part tagging's (see the card)."""
    from macula import hebrew_nt_layers as L
    from macula.nt_value_accuracy import band
    rows, summary = [], {}
    for plain, name in ((False, "pointed (heb_scg)"), (True, "unpointed (heb_mod)")):
        model, bat, device, ck = L.load_model(plain)
        gold = L.load("test", plain)
        pred = L.predict(model, bat, gold, device)
        c = collections.defaultdict(collections.Counter)
        for v, p in zip(gold, pred):
            k = 0
            for w in v["words"]:
                wc = {q["class"] for q in w["pieces"]}
                for g in w["pieces"]:
                    r = p["pieces"][k]
                    k += 1
                    go, po = g["rel"] in ("o", "o2"), r["rel"] in ("o", "o2")
                    kd = kind_of(g["class"], wc)
                    if go:
                        c[("object", kd, "all")]["gold"] += 1
                    if po:
                        for b in ("all", band(r["rel_p"])):
                            c[("object", kd, b)]["predicted"] += 1
                            c[("object", kd, b)]["right"] += go
                    if go and po:
                        ga, pa_ = animacy(g["who_kind"]), animacy(r["who_kind"])
                        c[("animacy", ga, "all")]["gold"] += 1
                        for b in ("all", band(r["who_kind_p"])):
                            c[("animacy", pa_, b)]["predicted"] += 1
                            c[("animacy", pa_, b)]["right"] += ga == pa_
        for (lab, val, b), x in sorted(c.items()):
            g = c[(lab, val, "all")]["gold"] if b == "all" else None
            rows.append({"model": name, "label": lab, "value": val, "band": b, "gold": g, "predicted": x["predicted"], "right": x["right"],
                         "precision": round(x["right"] / x["predicted"], 3) if x["predicted"] else None,
                         "recall": round(x["right"] / g, 3) if g else None})
        summary[name] = {f"{lab} {val}": {"gold": c[(lab, val, "all")]["gold"], "predicted": c[(lab, val, "all")]["predicted"],
                                          "precision": round(c[(lab, val, "all")]["right"] / c[(lab, val, "all")]["predicted"], 3) if c[(lab, val, "all")]["predicted"] else None,
                                          "recall": round(c[(lab, val, "all")]["right"] / c[(lab, val, "all")]["gold"], 3) if c[(lab, val, "all")]["gold"] else None}
                         for (lab, val, b) in sorted(c) if b == "all"}
        print(name, json.dumps(summary[name], ensure_ascii=False), flush=True)
    summary["note"] = ("Tanakh test chapters, gold pieces (the tagger reads the same word parts). `clause_or_participle`: an object "
                       "whose head piece is a verb (a clause object, or a participle used as a noun). Unknown animacy = the "
                       "piece has no kind (`-`). Figures are the Tanakh's, not measured on the NT.")
    pq.write_table(pa.Table.from_pylist(rows), out / "accuracy.parquet", compression="zstd")
    (out / "accuracy.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "score"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--editions", default="heb_scg,heb_mod", help="heb_scg, heb_mod and/or tanakh")
    ap.add_argument("--pp", action="store_true", help="prepositional complements (ask 9) instead of objects")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "score":
        return score(a.out)
    counts = {}
    for ed in a.editions.split(","):
        if (a.out / f"{ed}.parquet").exists():
            raise SystemExit(f"{a.out / ed}.parquet exists")
        rows, n = build_edition(ed, pp=a.pp)
        pq.write_table(pa.Table.from_pylist(rows), a.out / f"{ed}.parquet", compression="zstd")
        counts[ed] = dict(sorted(n.items()))
        print(ed, len(rows), json.dumps(counts[ed], ensure_ascii=False), flush=True)
    (a.out / f"build-{'-'.join(a.editions.split(','))}.json").write_text(json.dumps({"analysis": str(ANALYSIS), "source": str(SOURCE),
                                                  "tanakh_analysis": str(TANAKH_ANALYSIS), "tanakh_scheme": str(TANAKH_SCHEME), "counts": counts,
                                                  "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(a.out.glob("*.parquet"))}},
                                                 ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
