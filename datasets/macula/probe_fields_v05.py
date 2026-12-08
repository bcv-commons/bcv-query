"""One-field pairs v0.5 (make-tanakh-research's ask 55, 2026-12-04): the v0.4 families of probe_fields.py read again on
hebrew-nt-analysis v0.18 (hebrew-nt-source v0.4 ids), and new families on the layers built since: an l- / ʾel complement
added or dropped on a speech or giving verb, the primary object's person / number, its animacy, את added or dropped,
negation and the negated imperative. Attested clauses only, as in v0.4.

  cd datasets && ../shoresh/.venv/bin/python -I macula/probe_fields_v05.py build [--editions heb_scg heb_mod] [--families ...]
  cd datasets && ../shoresh/.venv/bin/python -I macula/probe_fields_v05.py read FAMILY [--k 10] [--edition heb_scg]

v0.4's code, pins and outputs are not touched: this module sets probe_diff's pin, probe_sets' label folder and the
output folder for its own process only.

Output macula/data/probe-sets-v05-2026-12-04/<edition>/: fields.parquet (probe_fields.FIELDS), clauses.parquet,
CHECKS.json (`fields`: per family pairs / one_field / default / found_uncapped, the counts, the speech-or-giving verbs).
Labels: macula/data/probe-labels-v05-2026-12-04/<edition>/: v0.4's probe labels carried to v0.18's numbering (heb_mod:
the same numbering; heb_scg: through hebrew-nt-source's id_map, the mended word table), frames by clause id as they are.

Read: hebrew-nt-analysis v0.18 (local, unpublished), nt-objects-2026-12-03, nt-prep-complements-2026-12-03 (their
tanakh.parquet for the verb list), hebrew-nt-source v0.4 id_map. Not read: any translation, BHSA, TBTA, Greek.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / d) for d in ("datasets", "shoresh")]

import pyarrow as pa
import pyarrow.parquet as pq

from macula import probe_diff as PD

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
V18 = DATA / "releases-2026-12-03" / "hebrew-nt-analysis-v0.18"
V14 = DATA / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14"
SOURCE = DATA / "releases-2026-12-03" / "hebrew-nt-source-v0.4"
OBJECTS = DATA / "nt-objects-2026-12-03"
COMPL = DATA / "nt-prep-complements-2026-12-03"
OUT = DATA / "probe-sets-v05-2026-12-04"
LABELS = DATA / "probe-labels-v05-2026-12-04"
OLD_LABELS = DATA / "probe-labels"
T1 = HERE.parents[1] / "internal-docs" / "tbta-line" / "t1" / "out" / "export"
O1 = HERE.parents[1] / "internal-docs" / "tbta-line" / "overlays" / "out"
ACCURACY = DATA / "nt-value-accuracy-2026-12-03" / "values.parquet"

# the re-pin: this process only
PD.PIN = {"dataset": "bcv-commons/hebrew-nt-analysis", "version": "v0.18", "revision": "unpublished"}
PD.PINNED = V18

from macula import probe_sets as PS  # noqa: E402
from macula import probe_fields as PF  # noqa: E402
from macula.clause_scheme import NEGATORS, strong  # noqa: E402

PS.OUT = PF.OUT = OUT
PS.LABELS = LABELS

LAMED, EL = "3807", "0413"
ADDRESSEE_ROLES = ("נִמְעָן", "מְקַבֵּל")
VERB_SHARE, VERB_N = 0.3, 20
FORM_BASES = ("form", "affix", "macula")
# the clause's setting (said by the narrator or in a quote, its line, a switch of subject, its place in a chain): not
# held for the new families, whose varied field is in the clause's own words; listed in marks_differ where they differ
CONTEXT = ("frame", "line_kind", "subject_switch", "wayyiqtol_pos")
NOT_HELD = PF.NOT_HELD + CONTEXT
KEY = ("book", "chapter", "verse", "i", "part")

NEW = {
    "addressee_added": {"field": "addressee_pp", "verb": None, "values": ("yes", "none"),
                        "with": NOT_HELD + ("pattern", "rule", "fronted"), "expect": "addressee_marking", "moves": [2, 11],
                        "open": ("pp_dropped",), "basis": "rule"},
    "object_person_number": {"field": "object_png", "verb": None, "with": NOT_HELD + ("pattern",),
                             "expect": "object_marking", "moves": [1, 3], "open": ("obj_png",), "basis": "form"},
    "object_animacy": {"field": "object_animacy", "verb": None, "values": ("animate", "inanimate"),
                       "with": NOT_HELD + ("pattern",), "expect": "object_marking", "moves": [2, 3],
                       "open": ("obj_noun",), "basis": "objects"},
    "object_et": {"field": "object_et", "verb": None, "values": ("yes", "no"), "with": NOT_HELD + ("pattern",),
                  "expect": "object_marking", "moves": [3, 10], "open": ("et_dropped",), "basis": "words"},
    "negation": {"field": "polarity", "verb": None, "values": ("affirmative", "negative"),
                 "with": NOT_HELD + ("negator", "neg_scope", "pattern"), "expect": "negation", "moves": [7],
                 "open": ("neg_dropped",)},
    "negated_imperative": {"field": "force", "verb": None, "values": ("imperative", "prohibitive"),
                           "with": NOT_HELD + ("negator", "neg_scope", "polarity", "mood", "time", "time_abs", "aspect", "pattern"),
                           "expect": "negation", "moves": [7, 9], "open": ("neg_imp",)},
}
# step 2 (the coordinator, 2026-12-04): fields the tagger reads; each pair carries the tagger's precision per value
# (nt_value_accuracy on the Tanakh's test chapters) and is in the default spread only where both reach 0.85
STEP2 = {
    "role_swap": {"field": "pp_role", "verb": None, "values": ("מְקַבֵּל", "מְקַבֵּל טוֹבָה", "מַטָּרָה", "מָקוֹר"),
                  "with": NOT_HELD + ("pattern",), "expect": "pp_marking", "moves": [2, 13], "open": ("pp_noun",),
                  "precision": "sem_role", "step": 2},
    "motion_place": {"field": "pp_place", "verb": None, "values": ("מַטָּרָה", "מָקוֹם", "מָקוֹר"),
                     "with": NOT_HELD + ("pattern",), "expect": "pp_marking", "moves": [13], "open": ("pp_any",),
                     "precision": "sem_role", "step": 2},
    "noun_relation_kind": {"field": "noun_relation", "verb": None, "with": NOT_HELD + ("pattern",),
                           "expect": "possession", "moves": [11], "open": ("dep_noun",), "basis": "rule", "step": 2},
    "join_kind": {"field": "relation", "verb": None, "values": ("אֲשֶׁר", "כִּי", "וְ", "בְּלִי חִבּוּר"),
                  "with": NOT_HELD + ("relation", "pattern", "connective"), "expect": "conjunction", "moves": [16],
                  "open": ("cj",), "precision": "relation", "basis": "words", "step": 2},
    "speech_addressee_number": {"field": "addressee_number", "verb": None, "values": ("singular", "plural"),
                                "with": NOT_HELD, "expect": "person_agreement", "moves": [4, 15], "open": ("exact",),
                                "step": 2},
}
# step 3: TBTA-derived (fields_tbta.parquet; origin per row)
STEP3 = {
    "sense_swap": {"field": "verb_concept", "verb": None, "with": NOT_HELD + ("pattern",), "expect": "stem_choice",
                   "moves": [12], "open": ("frame",), "basis": "labels", "tbta": True, "step": 3},
    "noun_class_swap": {"field": "object_class", "verb": None, "values": ("animate", "inanimate"),
                        "with": NOT_HELD + ("pattern",), "expect": "noun_class", "moves": [2, 3, 10],
                        "open": ("obj_noun",), "basis": "objects", "tbta": True, "step": 3},
}
NEW.update(STEP2)
NEW.update(STEP3)
SWAPS = {"swap_noun", "swap_adj", "swap_name", "object_gender", "object_number", "pp_gender", "pp_number", "definiteness",
         "possession"}
# what the difference function may name in the words for each new way (found by reading the candidates' dimensions)
# the key already makes the words outside the changed place the same, so several dimensions may be named inside it
OPEN_NEW = {
    "pp_dropped": {"added_pp", "preposition", "definiteness", "possession"},
    "obj_png": {"object_person", "object_number", "object_gender", "swap_pron"},
    "obj_noun": {"swap_noun", "object_gender"},
    "et_dropped": {"object_form"},
    "neg_dropped": {"polarity"},
    "neg_imp": {"polarity", "force", "time", "finiteness", "subject_person"},
    "pp_noun": {"swap_noun", "swap_name", "definiteness", "possession", "pp_gender", "pp_number"},
    "pp_any": {"swap_noun", "swap_name", "definiteness", "possession", "pp_gender", "pp_number", "preposition"},
    "dep_noun": {"swap_noun", "swap_name", "swap_pron", "definiteness", "possession", "possessor_person", "possessor_number",
                 "possessor_gender"},
    "frame": SWAPS,
}
TAGGER_MARKS = ("time", "time_abs", "aspect", "mood", "connective")
LOOSE = {"on": False}            # step 4(a): clauses up to 15 words, nothing held but the words; every differing mark listed


# ---------------------------------------------------------------- labels carried to v0.18's numbering
def carry_labels(ed):
    """v0.4's probe labels (keyed by v0.14's numbering) to v0.18's; frames are by clause id and stay as they are"""
    dst = LABELS / ed
    if dst.exists():
        return json.loads((dst / "CARRY.json").read_text())
    dst.mkdir(parents=True)
    if ed == "heb_mod":                                              # the same numbering in v0.14 and v0.18 (checked)
        m = None
    else:
        new = {}
        with open(SOURCE / ed / "id_map.tsv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                new[r["old_id"]] = r["new_ids"].split()[0] if r["new_ids"] else None
        at18 = {r["part_id"]: tuple(r[k] for k in KEY) for r in pq.read_table(V18 / ed / "words.parquet").to_pylist() if r["part_id"]}
        from macula import nt_objects as O
        m = {}
        for r in pq.read_table(V14 / ed / "words.parquet").to_pylist():
            if r["class"] == "verse-number":
                continue
            o = f"scg:{O.books()[r['book']]:02d}{r['chapter']:03d}{r['verse']:03d}{r['i'] + 1:03d}{r['part'] + 1}"
            pid = new.get(o)
            if pid and pid in at18:
                m[tuple(r[k] for k in KEY)] = at18[pid]
    info = {}
    for f in sorted((OLD_LABELS / ed).glob("*.parquet")):
        t = pq.read_table(f)
        if "i" not in t.schema.names or m is None:
            shutil.copyfile(f, dst / f.name)
            info[f.name] = {"rows": t.num_rows, "carried": "as is"}
            continue
        rows, lost = [], 0
        for r in t.to_pylist():
            k = m.get(tuple(r[c] for c in KEY))
            if k is None:
                lost += 1
                continue
            rows.append({**r, **dict(zip(KEY, k))})
        pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), dst / f.name)
        info[f.name] = {"rows": t.num_rows, "carried": len(rows), "lost": lost}
    (dst / "CARRY.json").write_text(json.dumps(info, indent=1) + "\n")
    return info


# ---------------------------------------------------------------- the new layers per clause
def speech_giving_verbs():
    by = collections.defaultdict(collections.Counter)
    for r in pq.read_table(COMPL / "tanakh.parquet", columns=["pred_kind", "pred_lexeme", "sem_role"]).to_pylist():
        if r["pred_kind"] == "v" and r["pred_lexeme"]:
            by[r["pred_lexeme"]]["n"] += 1
            by[r["pred_lexeme"]]["hit"] += r["sem_role"] in ADDRESSEE_ROLES
    return {lx: round(c["hit"] / c["n"], 3) for lx, c in by.items() if c["n"] >= VERB_N and c["hit"] / c["n"] >= VERB_SHARE}


def prep_strong(p):
    return (p or "").rsplit(":", 1)[-1]


class Fields05(PF.Fields):
    def __init__(self, E, verbs):
        super().__init__(E)
        ed = E.ed
        self.verbs = verbs
        self.lp = collections.defaultdict(list)                      # clause -> its l- / ʾel complements
        for r in pq.read_table(COMPL / f"{ed}.parquet").to_pylist():
            if prep_strong(r["prep"]).startswith((LAMED, EL)):
                self.lp[r["clause"]].append(r)
        self.obj = collections.defaultdict(list)                     # clause -> its primary objects
        for r in pq.read_table(OBJECTS / f"{ed}.parquet").to_pylist():
            if r["role"] == "o":
                self.obj[r["clause"]].append(r)
        self._new = False
        self._fam = None
        self.comp = collections.defaultdict(list)                    # clause -> every pp complement with its sem_role
        for r in pq.read_table(COMPL / f"{ed}.parquet").to_pylist():
            self.comp[r["clause"]].append(r)
        S = self.S
        words = pq.read_table(V18 / ed / "words.parquet").to_pylist()
        from macula import nt_objects as O
        pid = O.part_ids(ed, words)
        self.pid_of = {(S.at[k[:4]], k[4]): v for k, v in pid.items() if k[:4] in S.at}
        self.nrel = {}                                               # (t, part) of a construct's dependent -> relation
        for r in pq.read_table(V18 / ed / "noun_relations.parquet").to_pylist():
            t = S.at.get((r["book"], r["chapter"], r["verse"], r["i"]))
            if t and r["form"] == "construct":
                self.nrel[(t, r["part"])] = r["relation"]
        self.seg_of = {}
        for r in pq.read_table(V18 / ed / "scheme" / "segments.parquet").to_pylist():
            self.seg_of.setdefault(r["clause"], set()).add((r["book"], r["chapter"], r["verse"], r["seg"]))
        self.speech = {(r["book"], r["chapter"], r["verse"], r["seg"]): r for r in pq.read_table(V18 / ed / "speech.parquet").to_pylist()}
        self.concept = {r["part_id"]: r["concept"] for r in pq.read_table(DATA / "nt-hebrew-concepts" / ed / "labels.parquet").to_pylist()}
        self.cid = {}
        for r in pq.read_table(T1 / ed / "t1_concepts.parquet").to_pylist():
            ok = r["basis"] in ("carry_h3", "greek_place_strong") or (r["basis"] == "nt_map" and (r["confidence"] or 0) >= .9)
            if ok and (r["part_id"] not in self.cid or r["basis"] == "carry_h3"):
                self.cid[r["part_id"]] = (r["cid"], r["basis"])
        self.o1 = {}
        with open(O1 / f"{ed}.nt_objects.tbta.tsv", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if r["field"] == "animacy" and r["applied_value"]:
                    self.o1[r["key"]] = r["applied_value"]
        model = "pointed (heb_scg)" if ed == "heb_scg" else "unpointed (heb_mod)"
        self.prec = {(r["label"], r["value"]): r["precision"] for r in pq.read_table(ACCURACY).to_pylist()
                     if r["model"] == model and r["band"] == "all"}
        self.ord = {(c, k["ord"]): k for c, ks in self.S.cons.items() for k in ks}

    # the slots of a constituent; on the predicate's word only what the constituent bears (a suffix object)
    def span(self, r, cons_id):
        if not cons_id:
            return None
        cid, o = cons_id.split("#")
        k = self.ord.get((cid, int(o)))
        S = self.S
        if k is None or k["first"] not in S.t_of or k["last"] not in S.t_of:
            return None
        lo, hi = S.t_of[k["first"]], S.t_of[k["last"]]
        tv = S.t_of.get(S.clauses[r["clause"]]["pred"])
        out = {i for i, s in enumerate(r["slots"]) if lo <= s["key"][0] <= hi
               and (s["key"][0] != tv or s["bearer"] in ("object", "object_marker", "pp"))}
        return out or None

    def pred_lexeme(self, r):
        tv = self.S.t_of.get(self.S.clauses[r["clause"]]["pred"])
        return next((s["lexeme"] for s in r["slots"] if s["key"][0] == tv and s["cls"] == "verb" and s["kind"] == "stem"), None)

    def one_obj(self, r):
        os_ = self.obj.get(r["clause"], [])
        return os_[0] if len(os_) == 1 else None

    def value(self, r, fam, spec):
        f = spec["field"]
        if f == "addressee_pp":
            if r["marks"].get("pred_kind") != "v" or self.pred_lexeme(r) not in self.verbs:
                return None
            lp = self.lp.get(r["clause"], [])
            if not lp:
                return "none"
            return "yes" if len(lp) == 1 and lp[0]["role"] == "pp" else None
        if f in ("object_png", "object_animacy", "object_et"):
            o = self.one_obj(r)
            if o is None or r["marks"].get("pred_kind") != "v" or o["kind"] == "clause" or not o["constituent"]:
                return None
            if f == "object_png":
                if o["number_basis"] not in FORM_BASES or (o["person"] and o["person_basis"] not in FORM_BASES) \
                        or o["person"] not in (None, "first", "second", "third") or o["number"] not in ("singular", "plural"):
                    return None
                return f"{o['person'] or 'third'}|{o['number']}"
            if f == "object_animacy":
                return o["animacy"] if o["animacy"] in ("animate", "inanimate") else None
            return o["et"]
        cid_ = r["clause"]
        if f in ("pp_role", "pp_place"):
            if r["marks"].get("pred_kind") != "v":
                return None
            hits = [c for c in self.comp.get(cid_, []) if c["sem_role"] in spec["values"]]
            if len(hits) != 1 or not hits[0]["constituent"]:
                return None
            return hits[0]["sem_role"]
        if f == "noun_relation":
            hits = [(i, self.nrel[s_["key"]]) for i, s_ in enumerate(r["slots"]) if s_["key"] in self.nrel]
            return hits[0][1] if len(hits) == 1 else None
        if f == "addressee_number":
            if not any(s_["person"] == "2" for s_ in r["slots"]):
                return None                                          # the addressee is in the clause's words: a second person
            segs = self.seg_of.get(cid_, set())
            vals = {(self.speech.get(k) or {}).get("addressee_number") for k in segs
                    if (self.speech.get(k) or {}).get("quote_level") and (self.speech.get(k) or {}).get("addressee_number_basis")}
            return vals.pop() if len(vals) == 1 else None
        if fam == "join_kind":                                       # read from the words, and the relation mark agrees
            lead = []
            for x in r["slots"]:
                if x["cls"] not in ("cj", "rel"):
                    break
                lead.append(strong(x["lexeme"]))
            names = {"2050": "וְ", "3588": "כִּי", "0834": "אֲשֶׁר"}
            w = "בְּלִי חִבּוּר" if not lead else names.get(lead[0][:4]) if len(lead) == 1 else None
            return w if w and r["marks"].get("relation") == w else None
        if f == "verb_concept":
            if r["marks"].get("pred_kind") != "v":
                return None
            tv = self.S.t_of.get(self.S.clauses[cid_]["pred"])
            v = next((s_ for s_ in r["slots"] if s_["key"][0] == tv and s_["cls"] == "verb" and s_["kind"] == "stem"), None)
            return self.concept.get(self.pid_of.get(v["key"])) if v else None
        if f == "object_class":
            o = self.one_obj(r)
            if o is None or o["kind"] != "noun_phrase" or not o["constituent"] or r["marks"].get("pred_kind") != "v":
                return None
            v = self.o1.get(o["constituent"]) or o["animacy"]
            return v if v in ("animate", "inanimate") else None
        if fam == "negation" and (not PF.finite(r) or sum(strong(x["lexeme"]) in NEGATORS for x in r["slots"]) > 1):
            return None                                              # a clause with a finite verb and one negator at most
        if f == "force" and fam == "negated_imperative":
            v = r["marks"].get("force")
            return v if v in ("imperative", "prohibitive") else None
        return super().value(r, fam, spec)

    def key(self, r, how):
        sl = r["slots"]
        if how == "pp_dropped":
            lp = self.lp.get(r["clause"], [])
            if not lp:
                return ("pp",) + PS.signature(sl)
            sp = self.span(r, lp[0]["constituent"])
            return None if not sp else ("pp",) + PS.signature([s for i, s in enumerate(sl) if i not in sp])
        if how in ("obj_png", "obj_noun", "et_dropped"):
            o = self.one_obj(r)
            sp = self.span(r, o["constituent"]) if o else None
            if not sp:
                return None
            if how == "et_dropped":
                return ("et", self.pred_lexeme(r)) + PS.signature([s for i, s in enumerate(sl) if not (i in sp and strong(s["lexeme"]).startswith("0853"))])
            first = min(sp)
            rest = [s for i, s in enumerate(sl) if i not in sp]
            # the object stands as one place; for animacy its number is kept (a noun swapped, not its number)
            obj = ("OBJ", o["kind"]) + ((o["number"] or "",) if how == "obj_noun" else ())
            return (how, self.pred_lexeme(r), first) + PS.signature(rest) + (obj,)
        if how in ("pp_noun", "pp_any"):
            hits = [c for c in self.comp.get(r["clause"], []) if c["sem_role"] in NEW[self._fam]["values"]]
            sp = self.span(r, hits[0]["constituent"]) if len(hits) == 1 else None
            if not sp:
                return None
            prep = prep_strong(hits[0]["prep"]) if how == "pp_noun" else ""
            first = min(sp)
            return (how, self.pred_lexeme(r), prep, first) + PS.signature([s_ for i, s_ in enumerate(sl) if i not in sp])
        if how == "dep_noun":
            i = next((i for i, s_ in enumerate(sl) if s_["key"] in self.nrel), None)
            if i is None:
                return None
            return (how, i) + PS.signature([{**s_, "lexeme": None, "gender": "", "number": "", "definite": "", "type": ""}
                                            if j == i else s_ for j, s_ in enumerate(sl)])
        if how == "frame":
            tv = self.S.t_of.get(self.S.clauses[r["clause"]]["pred"])
            return (how,) + PS.signature([s_ if (s_["key"][0] == tv or s_["cls"] not in PS.CONTENT) else
                                          {**s_, "lexeme": None, "gender": ""} for s_ in sl])
        if how in ("neg_dropped", "neg_imp"):
            keep = [s for s in sl if strong(s["lexeme"]) not in NEGATORS]
            if how == "neg_imp":
                keep = [{**s, "type": ""} if s["bearer"] == "verb" else s for s in keep]
            return (how,) + PS.signature(keep)
        return super().key(r, how)

    def words_one(self, x, allowed):
        if not any(allowed is v for v in OPEN_NEW.values()):
            return super().words_one(x, allowed)
        if any(r["what"] != "mark" for r in x["rest"]):
            return False
        dims = [d["dimension"] for d in x["dimensions"] if d["slots"]]
        if allowed is OPEN_NEW["obj_png"] and not {"object_person", "object_number"} & set(dims):
            return False                                             # the object's person or number itself must differ
        return bool(dims) and all(d in allowed for d in dims)

    def grouped(self, fam, spec, n):
        self._fam = fam
        return super().grouped(fam, spec, n)

    def held(self, a, b, field, also=()):
        keys, same = super().held(a, b, field, also)
        if LOOSE["on"] and self._fam in NEW:
            return keys, True                                        # nothing held but the words; marks_differ lists the rest
        return keys, same

    def free_differ(self, a, b):
        if LOOSE["on"] and self._new:
            ma, mb = self.marks(a), self.marks(b)
            return [f"{k}:{ma.get(k) or ''}>{mb.get(k) or ''}" for k in sorted(set(ma) | set(mb))
                    if k not in PF.NOT_HELD and ma.get(k, "") != mb.get(k, "")]
        out = super().free_differ(a, b)
        if self._new:
            ma, mb = self.marks(a), self.marks(b)
            out += [f"{k}:{ma.get(k) or ''}>{mb.get(k) or ''}" for k in CONTEXT if ma.get(k, "") != mb.get(k, "")]
        return out

    def row(self, fam, spec, a, b, frm, to, x, held, one, how):
        self._new = fam in NEW
        r = super().row(fam, spec, a, b, frm, to, x, held, one, how)
        if spec.get("basis"):
            r["field_basis"] = spec["basis"]
        lab = spec.get("precision")
        r["value_precision_a"] = self.prec.get((lab, frm)) if lab else None
        r["value_precision_b"] = self.prec.get((lab, to)) if lab else None
        r["origin"] = ""
        if fam == "sense_swap":
            got = []
            for c in (a, b):
                tv = self.S.t_of.get(self.S.clauses[c["clause"]]["pred"])
                v = next((s_ for s_ in c["slots"] if s_["key"][0] == tv and s_["cls"] == "verb" and s_["kind"] == "stem"), None)
                got.append(self.cid.get(self.pid_of.get(v["key"])) if v else None)
            r["tbta_a"], r["tbta_b"] = [str(g[0]) if g else "" for g in got]
            r["origin"] = "tbta:" + "|".join(g[1] if g else "none" for g in got)
        if fam == "noun_class_swap":
            used = [self.o1.get((self.one_obj(c) or {}).get("constituent") or "") for c in (a, b)]
            r["tbta_a"], r["tbta_b"] = [u or "" for u in used]
            r["origin"] = "tbta:" + "|".join("o1" if u else "ours" for u in used)
        return r


FIELDS05 = PF.FIELDS + [("value_precision_a", PS.F64), ("value_precision_b", PS.F64), ("origin", PS.STR)]
FIELDS_TBTA = FIELDS05 + [("tbta_a", PS.STR), ("tbta_b", PS.STR)]
MIN_PRECISION = 0.85


def build(editions, families, out):
    PF.OPEN_DIMS.update(OPEN_NEW)                                    # new keys only; v0.4's are unchanged
    PF.FAMILIES.update(NEW)                                          # spread() and the checks read the family specs
    if LOOSE["on"]:
        PF.WORDS = (1, 15)
    verbs = speech_giving_verbs()
    v04 = {}
    for ed in editions:
        carried = carry_labels(ed)
        E = PS.Edition(ed)
        F = Fields05(E, verbs)
        n = collections.Counter()
        rows, uncapped = [], {}
        for fam, spec in PF.FAMILIES.items():
            if families and fam not in families:
                continue
            how = spec.get("how", "grouped")
            F._fam = fam
            got = F.grouped(fam, spec, n) if how == "grouped" else F.lamed(fam, spec, n) if how == "lamed" else F.host(fam, spec, n)
            got.sort(key=lambda r: (not r["one_field"], -r["sure"], r["a"], r["b"]))
            uncapped[fam] = {"pairs": len(got), "one_field": sum(r["one_field"] for r in got)}
            n[f"{fam}: found"] = len(got)
            n[f"{fam}: left out by the cap of {PF.PER_FAMILY}"] = max(0, len(got) - PF.PER_FAMILY)
            rows += got[:PF.PER_FAMILY]
        for r in rows:
            r["default"] = False
            r.setdefault("value_precision_a", None)
            r.setdefault("value_precision_b", None)
            r.setdefault("origin", "")
        PF.spread(rows)
        for r in rows:                                               # a tagger's value under 0.85 keeps a pair out of the default
            spec = PF.FAMILIES[r["family"]]
            if r["default"] and spec.get("precision") and min(r["value_precision_a"] or 0, r["value_precision_b"] or 0) < MIN_PRECISION:
                r["default"] = False
        rows.sort(key=lambda r: (r["family"], r["a"], r["b"]))
        for i, r in enumerate(rows, 1):
            r["pair"] = f"pf5:{ed}:{i:06d}"
        main_rows = [r for r in rows if not PF.FAMILIES[r["family"]].get("tbta")]
        tbta_rows = [r for r in rows if PF.FAMILIES[r["family"]].get("tbta")]
        PS.write(out / ed / "fields.parquet", main_rows, FIELDS05)
        PS.write(out / ed / "fields_tbta.parquet", tbta_rows, FIELDS_TBTA)
        cl = [E.clause_row(c) for c in sorted({c for r in rows for c in (r["a"], r["b"])})]
        PS.write(out / ed / "clauses.parquet", cl, PS.CLAUSES)
        fams = {}
        for fam in uncapped:
            rs = [r for r in rows if r["family"] == fam]
            fams[fam] = {"pairs": len(rs), "one_field": sum(r["one_field"] for r in rs), "default": sum(r["default"] for r in rs),
                         "found_uncapped": uncapped[fam]["pairs"], "one_field_uncapped": uncapped[fam]["one_field"],
                         "contrast": dict(collections.Counter(r["contrast_in"] for r in rs)),
                         "values": dict(collections.Counter(f"{r['from']}>{r['to']}" for r in rs).most_common(8)),
                         "origin": dict(collections.Counter(r["origin"] for r in rs)) if PF.FAMILIES[fam].get("tbta") else None}
        old = OUT.parent / "probe-sets" / ed / "CHECKS.json"
        if old.exists():
            v04[ed] = {f: {k: v.get(k) for k in ("pairs", "one_field", "default")}
                       for f, v in json.loads(old.read_text())["fields"]["families"].items()}
        checks = {"pin": PD.PIN, "setting": "loose: up to 15 words, only the words held" if LOOSE["on"] else
                  "strict: 1-8 words, every mark held but the setting", "labels_carried": carried,
                  "speech_giving_verbs": dict(sorted(verbs.items())), "min_precision_default": MIN_PRECISION,
                  "fields": {"families": fams, "counts": dict(n)}, "v0.4_on_v0.14": v04.get(ed)}
        (out / ed / "CHECKS.json").write_text(json.dumps(checks, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(ed, json.dumps({f: (v["pairs"], v["one_field"], v["default"], v["found_uncapped"]) for f, v in fams.items()},
                             ensure_ascii=False), flush=True)


def read(fam, k, ed, out):
    PF.FAMILIES.update(NEW)
    E = PS.Edition(ed)
    name = "fields_tbta.parquet" if NEW.get(fam, {}).get("tbta") else "fields.parquet"
    rows = [r for r in pq.read_table(out / ed / name).to_pylist() if r["family"] == fam]
    step = max(1, len(rows) // k)
    for r in rows[::step][:k]:
        print(f"== {r['pair']} {r['from']} > {r['to']}  one_field={r['one_field']} {r['contrast_in']} {r['dimensions']} "
              f"p={r['value_precision_a']}/{r['value_precision_b']} {r['origin']} {r['marks_differ']}")
        for c in (r["a"], r["b"]):
            print(f"   {c.split(':')[-1]:14} {PS.resolve(E, c)}")


MADE = DATA / "probe-sets-v05-made-2026-12-04"
ANIMATE = ("אָדָם", "עַם", "אֱלֹוהַּ", "חַיָּה", "מִשְׁפָּחָה")


def made(editions):
    """step 4(b): made probes for object_animacy through probe_sets' change machinery, its own catalogue and folder"""
    PS.OUT, PS.CHANGES, PS.PREVIOUS = MADE, HERE / "probe_changes_v05.toml", MADE / "none"
    for ed in editions:
        carry_labels(ed)
    PS.build_changes(editions, read=False)
    for ed in editions:                                              # keep the probes that cross animacy
        rows = pq.read_table(MADE / ed / "probes.parquet").to_pylist()
        keep = []
        for r in rows:
            frm, to = r.get("from") or "", r.get("to") or ""
            if (frm in ANIMATE) != (to in ANIMATE) and frm:
                r["family"] = "object_animacy"
                keep.append(r)
        pq.write_table(pa.Table.from_pylist(keep, schema=pq.read_schema(MADE / ed / "probes.parquet")), MADE / ed / "probes_animacy.parquet")
        print(ed, "probes", len(rows), "crossing animacy", len(keep), "default", sum(r["default"] for r in keep),
              collections.Counter((r["from"] in ANIMATE and "animate>inanimate") or "inanimate>animate" for r in keep))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--editions", nargs="+", default=list(PS.EDITIONS))
    p.add_argument("--families", nargs="*", default=None)
    p.add_argument("--loose", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    p = sub.add_parser("made")
    p.add_argument("--editions", nargs="+", default=list(PS.EDITIONS))
    p = sub.add_parser("read")
    p.add_argument("family")
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--edition", default="heb_scg")
    p.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.cmd == "made":
        made(a.editions)
        return
    if a.cmd == "build":
        LOOSE["on"] = a.loose
        build(a.editions, a.families, a.out)
    else:
        read(a.family, a.k, a.edition, a.out)


if __name__ == "__main__":
    main()
