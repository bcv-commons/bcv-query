"""One-field pairs for the Hebrew New Testaments (hebrew-nt-probe-sets v0.4): two real clauses of one edition that
differ in one named field and are the same in every other, for the fields research asked to see one at a time
(the wayyiqtol chain, the tense forms' time and aspect, the connective before a yiqtol, the participle's line kind,
mood and purpose, the object's definiteness, kind and place, a לְ phrase with and without a verb, the host of a
possessor). Built from attested clauses only: nothing is made, every clause is one the edition writes.

  cd datasets && ../shoresh/.venv/bin/python -I macula/probe_fields.py build [--editions heb_scg heb_mod]
  cd datasets && ../shoresh/.venv/bin/python -I macula/probe_fields.py read FAMILY [--k 15] [--edition heb_scg]

Output macula/data/probe-sets/<edition>/fields.parquet (git-ignored), one row per pair:
  pair (pf:<edition>:<n>), family, field (the field varied), a, b (clause ids), from, to (its values in a and b),
  held (the fields checked to be the same in both; the marks of FREE are not held and stand in marks_differ where
  they differ), carrier (clause: the words differ | verse: the same words in
  another setting, the contrast is in the verse around them), contrast_in (consonants | points | context: where the
  two differ, the letters, the vowel points only, or neither), expected_kind (what a target should change, a code),
  moves (research's feature numbers), one_field (the difference function, macula/probe_diff.py, finds no other
  difference in the words than the family allows and every held field is the same), dimensions (what the difference
  function names), words_differ (exact: the same words | verb: the predicate's lexeme | cj: the connective before
  the verb | art: the object's article | objnoun: the object's noun | order: the same words in another order |
  verb_dropped: the verb of a clause of הָיָה | host: how the possessor is joined to its noun), field_basis (the
  basis of the varied field in the two clauses: model, the tagger's reading of the clause; derived, by rule; words,
  read here from the words),
  no_finite_verb (the clause the change is in has no finite verb: research's pilot notes), default (in the default
  spread: consonant-differing pairs first), sure, known_words, a_check, b_check (the clauses' text hashes)
and the families' counts in CHECKS.json (`fields`). The clauses it names are added to clauses.parquet.

Read: the pinned release (probe_diff.PIN) through probe_sets.Edition (its short clauses, labels and frames), and the
clauses.parquet the pair build wrote. Not read: any translation, BHSA, TBTA.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / d) for d in ("datasets", "shoresh")]

import pyarrow as pa
import pyarrow.parquet as pq

from macula import probe_diff as PD
from macula import probe_sets as PS
from macula.clause_scheme import FINITE, strong

OUT = PS.OUT
PER_FAMILY, PER_GROUP, DEFAULT = 600, 3, 60      # pairs kept per family; per group of the same words; the default spread
NOT_HELD = ("wayyiqtol_chain", "wayyiqtol_ord")  # differ between any two clauses (the chain's id and the place in it)
# marks that rest on the clause's neighbours or follow from its words (probe_dimensions' quiet marks, the pattern and
# rule of its roles, the scope of a negator): not held, and listed in `marks_differ` where they differ
FREE = ("relation", "transitivity", "pattern", "rule", "neg_scope")
WORDS = (1, 8)                                   # the clauses compared: one segment of one to eight words
BEINGS = ("אָדָם", "עַם", "אֱלֹוהַּ")              # probe_labels' kinds of a person or a people (who_kind person)
LAMED, SHEL, LEMAAN, PEN, HAYA, AND = "3807", "7945", "4616", "6435", "1961", "2050"
CONNECTIVES = {"0518": "אִם", "3588": "כִּי", "0834": "אֲשֶׁר"}

# family: the field varied and its values (None: any two), the verb form both clauses have (None: any), what may go
# with it, the expected kind, research's features. `open`: how the words of the two clauses may differ (exact: not at
# all; verb: the predicate's lexeme; cj: the connective before the verb; art: an article; objnoun: the object's noun;
# order: the order of the same words); `voice` narrator: both clauses the narrator's. lamed and host: a search of its own
FAMILIES = {
    "chain_position": {"field": "wayyiqtol_pos", "verb": "wayyiqtol", "with": NOT_HELD, "expect": "sequence_marker",
                       "moves": [6, 16], "open": ("exact", "verb"), "voice": "narrator"},
    "chain_switch": {"field": "subject_switch", "verb": "wayyiqtol", "values": ("same", "switch"), "with": NOT_HELD,
                     "expect": "subject_reference", "moves": [1, 12], "open": ("exact", "verb"), "voice": "narrator",
                     "hold_value": {"wayyiqtol_pos": "הֶמְשֵׁךְ הַשַּׁלְשֶׁלֶת"}},
    "qatal_time": {"field": "time", "verb": "qatal", "with": NOT_HELD + ("time_abs",), "expect": "tense", "moves": [6],
                   "open": ("exact", "verb")},
    "qatal_aspect": {"field": "aspect", "verb": "qatal", "values": ("שָׁלֵם", "תּוֹצָאָה"), "with": NOT_HELD,
                     "expect": "aspect", "moves": [6], "open": ("exact", "verb")},
    "yiqtol_connective": {"field": "connective", "verb": "yiqtol", "values": ("אִם", "כִּי", "אֲשֶׁר", "none"),
                          "with": NOT_HELD + ("relation", "pattern", "connective"), "expect": "conjunction", "moves": [16], "open": ("cj",)},
    "yiqtol_time": {"field": "time", "verb": "yiqtol", "values": ("עָתִיד", "הֹוֶה"), "with": NOT_HELD + ("time_abs",),
                    "expect": "tense", "moves": [6], "open": ("exact", "verb")},
    "participle_line_kind": {"field": "line_kind", "verb": "participle_active", "with": NOT_HELD, "expect": "aspect",
                             "moves": [6], "open": ("exact", "verb")},
    "participle_time": {"field": "time", "verb": "participle_active", "with": NOT_HELD + ("time_abs",), "expect": "tense",
                        "moves": [6], "open": ("exact", "verb")},
    # mood is said by the verb's form or a question word: what two alike clauses differ in is the tagger's reading
    # (read: Mark 8:19-20, 2 Corinthians 11:11 and 12:3); counted, not in the default spread
    "mood": {"field": "mood", "verb": None, "with": NOT_HELD + ("force",), "expect": "mood", "moves": [7, 9],
             "open": ("exact", "verb"), "no_default": True},
    "purpose_word": {"field": "connective", "verb": None, "values": ("לְמַעַן", "פֶּן", "none"), "with": NOT_HELD + ("relation", "pattern", "connective"),
                     "expect": "purpose_link", "moves": [16], "open": ("cj",), "pairs_with": ("לְמַעַן", "פֶּן")},
    "object_definiteness": {"field": "object_article", "verb": None, "with": NOT_HELD, "expect": "object_marking",
                            "moves": [3, 10], "open": ("art",)},
    "object_who_kind": {"field": "object_kind", "verb": None, "values": ("person", "thing"), "with": NOT_HELD,
                        "expect": "object_marking", "moves": [2, 3], "open": ("objnoun",)},
    "object_fronted": {"field": "fronted", "verb": None, "values": ("o", "none"), "with": NOT_HELD + ("pattern",),
                       "expect": "word_order", "moves": [9], "open": ("order",)},
    "lamed_predicate": {"field": "pred_kind", "verb": None, "expect": "copula", "moves": [11, 13], "how": "lamed"},
    "possessor_host": {"field": "possessor_host", "verb": None, "expect": "possession", "moves": [11], "how": "host"},
}
# what the difference function may name in the words for each way the words may differ
OPEN_DIMS = {"exact": set(), "verb": {"swap_verb"}, "cj": {"connective", "swap_cj"}, "art": {"definiteness"},
             "objnoun": {"swap_noun"}, "order": None}

STR, LST, F64, BOOL, I32 = pa.string(), pa.list_(pa.string()), pa.float64(), pa.bool_(), pa.int32()
FIELDS = [("pair", STR), ("edition", STR), ("family", STR), ("field", STR), ("a", STR), ("b", STR), ("from", STR), ("to", STR),
          ("held", LST), ("carrier", STR), ("contrast_in", STR), ("expected_kind", STR), ("moves", pa.list_(I32)),
          ("one_field", BOOL), ("dimensions", LST), ("words_differ", STR), ("marks_differ", LST), ("field_basis", STR), ("no_finite_verb", BOOL), ("default", BOOL), ("sure", F64),
          ("known_words", BOOL), ("a_check", STR), ("b_check", STR)]


def verb_type(r):
    """the verb form of the clause's predicate (the part that bears `verb`), or None"""
    return next((s["type"] for s in r["slots"] if s["bearer"] == "verb" and s["cls"] == "verb"), None)


def finite(r):
    return verb_type(r) in FINITE


def contrast(a, b):
    return "consonants" if PS.plain(a["text"]) != PS.plain(b["text"]) else "points" if a["text"] != b["text"] else "context"


class Fields:
    def __init__(self, E):
        self.E, self.S = E, E.S
        self.D = PD.dimensions()
        self.recs = [r for r in PD.short_clauses(E.S, *WORDS)
                     if all(s["lexeme"] for s in r["slots"] if s["cls"] in PS.CONTENT and s["kind"] == "stem")]
        E.by_clause.update({r["clause"]: r for r in self.recs if r["clause"] not in E.by_clause})

    def voice(self, cid):
        return (self.E.frame.get(cid) or {}).get("frame") or "none"

    def marks(self, r):
        """every clause mark of the record, the context marks with them, and the frame the clause is said in"""
        m = dict(r["marks"])
        m["frame"] = self.voice(r["clause"])
        return m

    def held(self, a, b, field, also=()):
        """(the fields held, whether each is the same in both): every mark but the varied one and what may go with it"""
        ma, mb = self.marks(a), self.marks(b)
        keys = sorted((set(ma) | set(mb)) - {field} - set(also) - set(FREE))
        return keys, all(ma.get(k, "") == mb.get(k, "") for k in keys)

    def free_differ(self, a, b):
        ma, mb = self.marks(a), self.marks(b)
        return [f"{k}:{ma.get(k) or ''}>{mb.get(k) or ''}" for k in FREE if ma.get(k, "") != mb.get(k, "")]

    def cons_of(self, r, role):
        """the slots (indices) of the record's constituents of a role"""
        S, out = self.S, set()
        for k in S.cons[r["clause"]]:
            if k["role"] == role and k["first"] in S.t_of and k["last"] in S.t_of:
                lo, hi = S.t_of[k["first"]], S.t_of[k["last"]]
                out |= {i for i, s in enumerate(r["slots"]) if lo <= s["key"][0] <= hi}
        return out

    def obj_head(self, r):
        """the slot of the object's head noun, if the clause has one object headed by a noun"""
        S = self.S
        ks = [k for k in S.cons[r["clause"]] if k["role"] == "o"]
        if len(ks) != 1 or ks[0]["head"] not in S.t_of:
            return None
        t = S.t_of[ks[0]["head"]]
        return next((i for i, s in enumerate(r["slots"]) if s["key"][0] == t and s["cls"] == "noun" and s["kind"] == "stem"), None)

    # what a record is under each way its words may differ, and the value of the field
    def key(self, r, how):
        sl = r["slots"]
        if how == "exact":
            return PS.signature(sl)
        if how == "verb":
            t = self.S.t_of.get(self.S.clauses[r["clause"]]["pred"])
            return PS.signature([{**s, "lexeme": None} if s["key"][0] == t and s["cls"] == "verb" and s["kind"] == "stem" else s for s in sl])
        if how == "cj":
            i = 0
            while i < len(sl) and sl[i]["cls"] in ("cj", "rel"):
                i += 1
            return PS.signature(sl[i:]) if i < len(sl) else None
        if how == "art":
            o = self.cons_of(r, "o")
            return PS.signature([s for i, s in enumerate(sl) if not (s["cls"] == "art" and i in o)]) if o else None
        if how == "objnoun":
            h = self.obj_head(r)
            return None if h is None else PS.signature([{**s, "lexeme": None, "gender": ""} if i == h else s for i, s in enumerate(sl)])
        if how == "order":
            return tuple(sorted(PS.signature(sl)))

    def value(self, r, fam, spec):
        f = spec["field"]
        if f == "connective" and fam in ("yiqtol_connective", "purpose_word"):
            # read from the words: the connectives that open the clause, וְ aside (the tagger's mark misses some)
            lead = []
            for x in r["slots"]:
                if x["cls"] not in ("cj", "rel"):
                    break
                if not strong(x["lexeme"]).startswith(AND):
                    lead.append(strong(x["lexeme"]))
            if not lead:
                return "none"
            names = {**CONNECTIVES, LEMAAN: "לְמַעַן", PEN: "פֶּן"}
            hit = [names[k] for x in lead for k in names if x.startswith(k)]
            return hit[0] if len(lead) == 1 and len(hit) == 1 else None
        if f == "mood" and (r["words"] < 2 or r["marks"].get("pred_kind") not in ("v", "p")):
            return None                                              # a fragment: a vocative, a lone word
        if f == "object_article":
            o = self.cons_of(r, "o")
            if not o:
                return None
            return "article" if any(r["slots"][i]["cls"] == "art" for i in o) else "bare"
        if f == "object_kind":
            h = self.obj_head(r)
            k = self.E.kind.get(r["slots"][h]["key"]) if h is not None else None
            return None if not k else "person" if k in BEINGS else "thing"
        return self.marks(r).get(f, "") or None

    def words_one(self, x, allowed):
        """the words differ in one allowed way at most: no rest that is not a mark, every dimension in the words allowed"""
        if any(r["what"] != "mark" for r in x["rest"]):
            return False
        word_dims = [d for d in x["dimensions"] if d["slots"]]
        if allowed is None:                                          # the same words in another order
            return all(d["dimension"] in ("object_form", "order") for d in word_dims)
        return len(word_dims) <= 1 and all(d["dimension"] in allowed for d in word_dims)

    def row(self, fam, spec, a, b, frm, to, x, held, one, how):
        E = self.E
        dims = [d["dimension"] for d in x["dimensions"]]
        return {"edition": E.ed, "family": fam, "field": spec["field"], "a": a["clause"], "b": b["clause"], "from": frm or "",
                "to": to or "", "held": held, "carrier": "verse" if how == "exact" else "clause", "contrast_in": contrast(a, b),
                "expected_kind": spec["expect"], "moves": spec["moves"], "one_field": one, "dimensions": dims,
                "words_differ": how, "marks_differ": self.free_differ(a, b),
                "field_basis": "/".join(sorted({self.S.clauses[c].get(spec["field"] + "_basis") or "words" for c in (a["clause"], b["clause"])})),
                "no_finite_verb": not finite(a) or not finite(b),
                "sure": round(min(a["sure"], b["sure"]), 3), "known_words": PS.known(a) and PS.known(b),
                "a_check": PS.check(a["text"]), "b_check": PS.check(b["text"])}

    def grouped(self, fam, spec, n):
        """pairs of clauses alike under one of the family's ways (`open`) whose field differs: for each group and pair of
        values the first two clauses (surest first) that hold every other field"""
        E, out, seen = self.E, [], set()
        f = spec["field"]
        recs = []
        for r in self.recs:
            if spec["verb"] and verb_type(r) != spec["verb"]:
                continue
            if spec.get("voice") == "narrator" and self.voice(r["clause"]) != "none":
                continue
            if any(self.marks(r).get(k, "") != want for k, want in spec.get("hold_value", {}).items()):
                continue
            v = self.value(r, fam, spec)
            if v is None or (spec.get("values") and v not in spec["values"]):
                continue
            recs.append((r, v))
        n[f"{fam}: clauses of the form with a value"] = len(recs)
        for how in spec["open"]:
            g = collections.defaultdict(lambda: collections.defaultdict(list))
            for r, v in recs:
                k = self.key(r, how)
                if k is not None:
                    g[k][v].append(r)
            for by in g.values():
                vs = sorted(by)
                if len(vs) < 2:
                    continue
                got = 0
                for i in range(len(vs)):
                    for j in range(i + 1, len(vs)):
                        if spec.get("pairs_with") and not ({vs[i], vs[j]} & set(spec["pairs_with"])):
                            continue
                        n[f"{fam}: {how}: groups with two values"] += 1
                        hit = None
                        for a in sorted(by[vs[i]], key=lambda r: (-r["sure"], r["ts"][0]))[:8]:
                            for b in sorted(by[vs[j]], key=lambda r: (-r["sure"], r["ts"][0]))[:8]:
                                if (min(a["clause"], b["clause"]), max(a["clause"], b["clause"])) in seen:
                                    continue
                                keys, same = self.held(a, b, f, spec.get("with", ()))
                                if not same:
                                    continue
                                x = PD.diff(a, b, self.D)
                                if how == "exact" and not x["same_parts"]:
                                    continue
                                if how != "exact" and (x["same_parts"] or not self.words_one(x, OPEN_DIMS[how])):
                                    continue
                                hit = (a, b, x, keys)
                                break
                            if hit:
                                break
                        if hit is None:
                            n[f"{fam}: {how}: no two clauses that hold every other field"] += 1
                            continue
                        if got >= PER_GROUP:
                            continue
                        a, b, x, keys = hit
                        seen.add((min(a["clause"], b["clause"]), max(a["clause"], b["clause"])))
                        va, vb = vs[i], vs[j]
                        if b["ts"][0] < a["ts"][0]:
                            a, b, va, vb = b, a, vb, va
                            x = PD.diff(a, b, self.D)
                        out.append(self.row(fam, spec, a, b, va, vb, x, keys, True, how))
                        got += 1
        return out

    # ------------------------------------------------------------ a לְ phrase with a verb and as the predicate
    def lamed(self, fam, spec, n):
        """a clause of הָיָה with a לְ phrase, against a verbless clause whose predicate is that phrase and whose other
        words are those of the verbal clause without its verb (another verb with a לְ phrase is counted, not taken: it
        says more than the copula)"""
        E, S, out = self.E, self.S, []
        verbless = collections.defaultdict(list)
        for r in self.recs:
            if r["marks"].get("pred_kind") != "p":
                continue
            p = next((k for k in S.cons[r["clause"]] if k["role"] == "p"), None)
            if p is not None and strong(p["prep"] or "").startswith(LAMED):
                verbless[PS.signature(r["slots"])].append(r)
        n[f"{fam}: verbless clauses with a לְ phrase as predicate"] = sum(len(v) for v in verbless.values())
        # what the verb brings with it: its time, aspect and mood, a polarity read off it, the subject in its ending
        also = NOT_HELD + tuple(self.D["dimensions"]["finiteness"]["also"]) + ("pattern", "rule", "pred_kind", "kind", "polarity")
        for r in self.recs:
            if r["marks"].get("pred_kind") != "v":
                continue
            if not any(k["role"] == "pp" and strong(k["prep"] or "").startswith(LAMED) for k in S.cons[r["clause"]]):
                continue
            n[f"{fam}: verbal clauses with a לְ phrase"] += 1
            t = S.t_of.get(S.clauses[r["clause"]]["pred"])
            rest = [s for s in r["slots"] if s["key"][0] != t]
            match = verbless.get(PS.signature(rest), [])
            if not match:
                continue
            lex = next((strong(s["lexeme"]) for s in r["slots"] if s["key"][0] == t and s["cls"] == "verb"), "")
            n[f"{fam}: verbal clauses with a verbless match, " + ("הָיָה" if lex.startswith(HAYA) else "another verb")] += 1
            if not lex.startswith(HAYA):
                continue
            for b in match[:PER_GROUP]:
                a_, b_ = (r, b) if r["ts"][0] < b["ts"][0] else (b, r)
                x = PD.diff(a_, b_, self.D)
                keys, same = self.held(a_, b_, spec["field"], also)
                word_dims = [d for d in x["dimensions"] if d["slots"]]
                verb_only = all(w["what"] == "mark" or (w["what"] == "slot" and w.get("cls") == "verb") for w in x["rest"]) and \
                    all(d["dimension"] in ("finiteness", "kind") for d in word_dims)
                out.append(self.row(fam, spec, a_, b_, "v" if a_ is r else "p", "p" if a_ is r else "v", x, keys,
                                    bool(same and verb_only), "verb_dropped"))
        return out

    # ------------------------------------------------------------ the host of a possessor
    def host(self, fam, spec, n):
        """the same noun with the same possessor: a suffix on the noun, a לְ with the suffix after it, or שֶׁל with the
        suffix (a free possessive word), the rest of the clause the same"""
        E, out = self.E, []
        g = collections.defaultdict(dict)
        both = collections.defaultdict(set)
        for r in self.recs:
            sl = r["slots"]
            for i, s in enumerate(sl):
                if s["cls"] != "noun" or s["kind"] != "stem":
                    continue
                kind, poss, drop = None, None, set()
                suf = next((j for j, q in enumerate(sl) if q["kind"] == "suffix" and q["cls"] == "pron" and q["bearer"] == "possessor"
                            and q["key"][0] == s["key"][0]), None)
                if suf is not None:
                    kind, poss, drop = "suffix", sl[suf], {suf}
                elif i + 2 < len(sl) and sl[i + 1]["cls"] == "prep" and strong(sl[i + 1]["lexeme"]).startswith(LAMED) \
                        and sl[i + 2]["kind"] == "suffix" and sl[i + 2]["cls"] == "pron":
                    kind, poss, drop = "lamed", sl[i + 2], {i + 1, i + 2}
                elif i + 1 < len(sl) and strong(sl[i + 1]["lexeme"]).startswith(SHEL):
                    nxt = next((j for j in (i + 1, i + 2) if j < len(sl) and sl[j]["kind"] == "suffix" and sl[j]["cls"] == "pron"), None)
                    if nxt is not None:
                        kind, poss, drop = "shel", sl[nxt], {i + 1, nxt}
                if kind is None:
                    continue
                n[f"{fam}: nouns with a possessor, {kind}"] += 1
                both[(strong(s["lexeme"]), poss["person"], poss["number"])].add(kind)
                rest = [q if j != i else {**q, "state": ""} for j, q in enumerate(sl) if j not in drop]
                key = (PS.signature([{k: v for k, v in q.items()} for q in rest]), i, poss["person"], poss["number"], poss["gender"])
                g[key].setdefault(kind, r)
        n[f"{fam}: a noun with the same possessor in two hosts anywhere (the rest of the clause free)"] = sum(1 for v in both.values() if len(v) > 1)
        for key, kinds in g.items():
            ks = sorted(kinds)
            for x in range(len(ks)):
                for y in range(x + 1, len(ks)):
                    a, b = kinds[ks[x]], kinds[ks[y]]
                    a_, b_ = (a, b) if a["ts"][0] < b["ts"][0] else (b, a)
                    xx = PD.diff(a_, b_, self.D)
                    keys, same = self.held(a_, b_, spec["field"], NOT_HELD + ("pattern",))
                    one = same and len([d for d in xx["dimensions"] if d["slots"]]) <= 2 and \
                        all(d["dimension"].startswith(("possession", "possessor", "added_pp", "preposition")) for d in xx["dimensions"] if d["slots"])
                    out.append(self.row(fam, spec, a_, b_, ks[x] if a_ is a else ks[y], ks[y] if a_ is a else ks[x], xx, keys, bool(one), "host"))
        return out


def spread(rows):
    """the default: per family the surest one-field pairs, consonant-differing first, then points, then context;
    one per clause a"""
    order = {"consonants": 0, "points": 1, "context": 2}
    for fam in sorted({r["family"] for r in rows}):
        got, used = 0, set()
        if FAMILIES[fam].get("no_default"):
            continue
        for r in sorted((r for r in rows if r["family"] == fam and r["one_field"]),
                        key=lambda r: (order[r["contrast_in"]], -r["sure"], not r["known_words"], r["a"], r["b"])):
            if got < DEFAULT and r["a"] not in used and r["sure"] >= PS.MIN_SURE:
                r["default"] = True
                used.add(r["a"])
                got += 1


def build(editions):
    for ed in editions:
        E = PS.Edition(ed)
        F = Fields(E)
        n = collections.Counter()
        rows = []
        for fam, spec in FAMILIES.items():
            how = spec.get("how", "grouped")
            got = F.grouped(fam, spec, n) if how == "grouped" else F.lamed(fam, spec, n) if how == "lamed" else F.host(fam, spec, n)
            got.sort(key=lambda r: (not r["one_field"], -r["sure"], r["a"], r["b"]))
            n[f"{fam}: found"] = len(got)
            n[f"{fam}: left out by the cap of {PER_FAMILY}"] = max(0, len(got) - PER_FAMILY)
            rows += got[:PER_FAMILY]
        for r in rows:
            r["default"] = False
        spread(rows)
        rows.sort(key=lambda r: (r["family"], r["a"], r["b"]))
        for i, r in enumerate(rows, 1):
            r["pair"] = f"pf:{ed}:{i:06d}"
        PS.write(OUT / ed / "fields.parquet", rows, FIELDS)
        # the clauses named here go into clauses.parquet with those of the pairs and probes
        cl = pq.read_table(OUT / ed / "clauses.parquet").to_pylist()
        have = {c["clause"] for c in cl}
        cl += [E.clause_row(c) for c in sorted({c for r in rows for c in (r["a"], r["b"])} - have)]
        cl.sort(key=lambda c: c["clause"])
        PS.write(OUT / ed / "clauses.parquet", cl, PS.CLAUSES)
        fams = {}
        for fam in FAMILIES:
            rs = [r for r in rows if r["family"] == fam]
            fams[fam] = {"pairs": len(rs), "one_field": sum(r["one_field"] for r in rs), "default": sum(r["default"] for r in rs),
                         "sites": len({c for r in rs for c in (r["a"], r["b"])}),
                         "contrast": dict(collections.Counter(r["contrast_in"] for r in rs)),
                         "contrast_one_field": dict(collections.Counter(r["contrast_in"] for r in rs if r["one_field"])),
                         "no_finite_verb": sum(r["no_finite_verb"] for r in rs), "values": dict(collections.Counter(
                             f"{r['from']}>{r['to']}" for r in rs).most_common(8))}
        path = OUT / ed / "CHECKS.json"
        both = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        both["fields"] = {"families": fams, "counts": dict(n)}
        path.write_text(json.dumps(both, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(ed, json.dumps(both["fields"], ensure_ascii=False, indent=1))


def read(fam, k, ed):
    """k pairs of a family with their texts, for reading against the Hebrew"""
    E = PS.Edition(ed)
    rows = [r for r in pq.read_table(OUT / ed / "fields.parquet").to_pylist() if r["family"] == fam]
    step = max(1, len(rows) // k)
    for r in rows[::step][:k]:
        print(f"== {r['pair']} {r['from']} > {r['to']}  one_field={r['one_field']} {r['contrast_in']} {r['dimensions']}")
        for c in (r["a"], r["b"]):
            print(f"   {c.split(':')[-1]:14} {PS.resolve(E, c)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--editions", nargs="+", default=list(PS.EDITIONS))
    p = sub.add_parser("read")
    p.add_argument("family")
    p.add_argument("--k", type=int, default=15)
    p.add_argument("--edition", default="heb_scg")
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.editions)
    else:
        read(a.family, a.k, a.edition)


if __name__ == "__main__":
    main()
