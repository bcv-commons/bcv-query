"""Arguments a clause does not say: what the Tanakh's rows are, what of them the Hebrew New Testaments can have from
the Hebrew alone, and the grammatical role of the Tanakh's rows that waited for one.

The Tanakh's `added` table (the clause scheme) has four kinds of row: the subject a finite verb carries in its ending,
an argument of the verb's frame that MACULA names in another clause, an argument MACULA leaves unnamed, and a possessor
not mentioned. The Hebrew New Testaments have the first only. This module answers three questions, each with a
measure, and builds nothing on the New Testament:

  account    what the Tanakh's rows are: by the verb's form, by where the named word stands, and which of them is an
             unsaid object (a finite verb outside a relative clause, its object named in another clause), which the
             object a relative clause leaves to its head, and which the subject of an infinitive or a participle
  objects    whether an unsaid object can be told from the Hebrew: the verb's lexeme with its stem nearly always has
             an object in the Tanakh, and the clause has none. Measured on the Tanakh's own clauses (each tenth of the
             chapters against a count of the other nine), with MACULA's lexeme and stem and the Tanakh's own cut
  as-read    the same rule on the Tanakh's test chapters read as the New Testament is read (the tagger's segments,
             tree and roles; clause_scheme.e2e_verses), the count made without those chapters
  roles      the grammatical role (`s` or `o`) of a Tanakh row that has a frame label and no role: from the verb's own
             frame where that settles it, else from a table counted on the Tanakh's arguments whose role is known

The role of a waiting row (`Roles`, read by clause_scheme.tanakh_export from scheme version 0.6 on), in this order:
  same argument   the label is also on a subject or an object of the verb's clause (an argument said in part there):
                  that role
  subject known   the verb has its subject (a constituent, or the ending) under another label: the row is an object
  verb            the table's row of the verb's lexeme, stem, the label and the labels of the verb's whole frame
                  (MIN_N places, MIN_SHARE of one role); a passive participle counted apart
  stem            the same without the lexeme
and no role where none of these settles one. The table is counted on Hebrew verbs; an Aramaic verb's row takes a role
by the first two only.

No model, no English: lexeme and stem are MACULA's, labels MACULA's, roles the clause scheme's. Reads
macula/data/clause-scheme/tanakh (the tables of bcv-commons/tanakh-clause-scheme), macula-spine.db and lowfat-hbo.db
(a verb's form). Writes macula/data/unsaid-arguments/{account,objects,as-read-<text>,roles}.json.

The figures there were taken on the tables of scheme 0.4 (2026-11-28: the waiting rows still waiting, the possessor
rows still in). From scheme 0.6 on the tables in place have the roles filled and no possessor row, so `account` and
`roles` then count what is left; `--src` with a folder of 0.4 tables gives the figures of before. The cross-check of
`roles` is the same either way: what counts as known is a constituent's role and the subject in the ending.

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.unsaid_arguments account|objects|roles
    cd datasets && ../shoresh/.venv/bin/python3 -m macula.unsaid_arguments as-read [--unpointed]
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import unicodedata
import zlib
from pathlib import Path

import pyarrow.parquet as pq

from macula.build_frame_labels import TANAKH, verbs

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "unsaid-arguments"
LOWFAT = HERE / "lowfat-hbo.db"
LABELS = ("A0", "A1", "AA", "A2")
FINITE = {"qatal", "wayyiqtol", "yiqtol", "weqatal", "imperative", "jussive", "cohortative"}
PASSIVE = {"niphal", "pual", "hophal", "hithpael"}                   # a stem whose object is not looked for
RELATIVE = unicodedata.normalize("NFC", "אֲשֶׁר")                      # the scheme's `relation` of a relative clause
SHARES = (0.5, 0.7, 0.8, 0.9, 0.95)                                  # how often the verb has an object, tried in turn
MIN_N = {"verb": 5, "stem": 100}
MIN_SHARE = {"verb": 0.90, "stem": 0.97}
FOLDS = 10


def fold(book, chapter):
    return zlib.crc32(f"{book}.{chapter}".encode()) % FOLDS


def forms():
    """the form of each Hebrew verb of the Tanakh (qatal, infinitive construct, …), by the build's word id"""
    con = sqlite3.connect(f"file:{LOWFAT}?mode=ro", uri=True)
    out = {"o" + k[:11]: t for k, t in con.execute("select key, type from lowfat_words where class='verb'")}
    con.close()
    return out


def tanakh(src: Path = TANAKH):
    """the Tanakh's clauses by id, its constituents by clause, its added rows by verb"""
    cl = {r["clause"]: r for r in pq.read_table(src / "clauses.parquet", columns=[
        "clause", "parent", "relation", "pred", "book", "chapter", "verse"]).to_pylist()}
    cons = collections.defaultdict(list)
    for r in pq.read_table(src / "constituents.parquet", columns=["clause", "role", "head", "first", "last", "frame_role"]).to_pylist():
        cons[r["clause"]].append(r)
    added = collections.defaultdict(list)
    for r in pq.read_table(src / "added.parquet").to_pylist():
        added[r["verb"]].append(r)
    return cl, cons, added


def unsaid_objects(v, cid, cons, added):
    """the added rows of verb `v` that are an object named elsewhere: A1, or A0 where the verb's subject is AA (the
    one made to act); a row that has no role yet"""
    aa = any(r["frame_role"] == "AA" for r in added[v]) or any(k["frame_role"] == "AA" for k in cons[cid])
    return [r for r in added[v] if r["form"] != "ending" and r["role"] != "poss"
            and (r["frame_role"] == "A1" or (r["frame_role"] == "A0" and aa))]


def finite_clauses(cl, cons, added, verb, form):
    """one row per clause whose predicate is a finite Hebrew verb: the verb's key, whether the clause has an object,
    its unsaid objects, whether it is a relative clause"""
    out = []
    for i, (cid, c) in enumerate(cl.items()):
        v = c["pred"]
        if v not in verb or form.get(v) not in FINITE:
            continue
        ks = cons[cid]
        out.append({"i": i, "clause": cid, "verb": v, "key": verb[v], "o": any(k["role"] in ("o", "o2") for k in ks),
                    "s": any(k["role"] == "s" for k in ks), "gold": unsaid_objects(v, cid, cons, added),
                    "rel": unicodedata.normalize("NFC", c["relation"] or "") == RELATIVE,
                    "fold": fold(c["book"], c["chapter"]), "chapter": (c["book"], c["chapter"])})
    return out


# ---------------------------------------------------------------- what the Tanakh's rows are
def account(src: Path = TANAKH) -> dict:
    cl, cons, added = tanakh(src)
    verb, _ = verbs()
    form = forms()
    word_clause = {}
    for s in pq.read_table(src / "segments.parquet").to_pylist():
        for w in range(s["first_w"], s["last_w"] + 1):
            word_clause[(s["book"], s["chapter"], s["verse"], w)] = s["clause"]
    place = {}
    for r in pq.read_table(HERE / "data" / "source-examples" / "k1" / "hbo" / "words.parquet",
                           columns=["id", "book", "chapter", "verse", "w"]).to_pylist():
        place[r["id"]] = (r["book"], r["chapter"], r["verse"], r["w"])
    n, what_n = collections.Counter(), collections.Counter()
    by_form, by_place, control = collections.Counter(), collections.Counter(), collections.Counter()
    for v, rows in added.items():
        for r in rows:
            kind = "subject in the ending" if r["form"] == "ending" else "possessor" if r["role"] == "poss" else \
                "named elsewhere" if r["antecedent"] else "not named"
            n[kind] += 1
            if kind in ("subject in the ending", "possessor"):
                continue
            f = form.get(v, "other")
            f = "finite" if f in FINITE else f
            by_form[f"{r['frame_role']} {f}"] += 1
            c = cl.get(r["clause"])
            ant = (r["antecedent"] or "").split()
            ac = word_clause.get(place.get(ant[0].split(".")[0])) if ant else None
            where = "not named" if not ant else "the clause above" if c and ac == c["parent"] else \
                "a clause beside it" if c and ac in cl and cl[ac]["parent"] == c["parent"] else "another clause"
            rel = bool(c) and unicodedata.normalize("NFC", c["relation"] or "") == RELATIVE
            objectlike = r in unsaid_objects(v, r["clause"], cons, added)
            what = ("the object a relative clause leaves to its head" if rel else "an unsaid object of a finite verb") \
                if f == "finite" and objectlike else \
                "the subject of an infinitive" if f.startswith("infinitive") and r["frame_role"] in ("A0", "AA") and not objectlike else \
                "the subject of a participle" if f.startswith("participle") and not (r["frame_role"] == "A1" and f == "participle active") \
                and not objectlike else "an object of an infinitive or a participle" if not f == "finite" else "another argument of a finite verb"
            what_n[what] += 1
            by_place[f"{what}: {where}"] += 1
            if what == "the subject of an infinitive" and ant and c and c["parent"] in cl:
                p = cl[c["parent"]]                                  # is it the subject of the clause above, said or in the ending?
                said = any(k["role"] == "s" and k["first"] <= ant[0].split(".")[0] <= k["last"] for k in cons[p["clause"]])
                ending = any(a["form"] == "ending" and a["antecedent"] == r["antecedent"] for a in added.get(p["pred"], ()))
                control["the subject of the clause above" if said or ending else
                        "an object of the clause above" if any(k["role"] in ("o", "o2") and k["first"] <= ant[0].split(".")[0] <= k["last"]
                                                                for k in cons[p["clause"]]) else "another word"] += 1
    poss = collections.Counter()
    lemma = {}
    con = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    for k, l in con.execute("select key, lemma from macula_words where lang='hbo' and class='noun'"):
        lemma.setdefault("o" + k[:11], l)
    con.close()
    for rows in added.values():
        for r in rows:
            if r["role"] == "poss":
                poss[lemma.get(r["verb"], "")] += 1
    res = {"rows": dict(n.most_common()), "what a row with a label and no role is": dict(what_n.most_common()),
           "by label and verb form": dict(by_form.most_common()),
           "by what the row is and where the named word stands": dict(sorted(by_place.items())),
           "the subject of an infinitive is": dict(control.most_common()),
           "possessors": {"rows": sum(poss.values()), "nouns": len(poss), "by noun": dict(poss.most_common()),
                          "who": "none; person, number and gender are the clause's subject's, a guess (who_reason `guess`)"}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "account.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


# ---------------------------------------------------------------- an unsaid object from the verb's habit
def habit(rows, skip_fold=None, skip_chapters=frozenset()):
    """per (lexeme, stem): its finite clauses, and those with an object said or named elsewhere"""
    tot, wo = collections.Counter(), collections.Counter()
    for r in rows:
        if r["fold"] == skip_fold or r["chapter"] in skip_chapters:
            continue
        tot[r["key"]] += 1
        wo[r["key"]] += r["o"] or bool(r["gold"])
    return tot, wo


def wants_object(key, tot, wo, share):
    return key[1] not in PASSIVE and tot[key] >= MIN_N["verb"] and wo[key] / tot[key] >= share


def objects(src: Path = TANAKH) -> dict:
    """the rule on the Tanakh's own clauses: a finite verb that nearly always has an object, in a clause without
    one, has an unsaid object. Each tenth of the chapters against the other nine's count."""
    cl, cons, added = tanakh(src)
    verb, _ = verbs()
    rows = finite_clauses(cl, cons, added, verb, forms())
    order = list(cl)
    res = {"finite verb clauses": len(rows), "relative": sum(r["rel"] for r in rows),
           "unsaid objects outside a relative clause": sum(bool(r["gold"]) and not r["rel"] for r in rows),
           "objects a relative clause leaves to its head": sum(bool(r["gold"]) and r["rel"] for r in rows), "rules": {}}
    for share in SHARES:
        n = collections.Counter()
        for f in range(FOLDS):
            tot, wo = habit(rows, skip_fold=f)
            for r in rows:
                if r["fold"] != f:
                    continue
                kind = "relative" if r["rel"] else "plain"
                n[f"{kind} in MACULA"] += bool(r["gold"])
                if r["o"] or not wants_object(r["key"], tot, wo, share):
                    continue
                n[f"{kind} made"] += 1
                n[f"{kind} right"] += bool(r["gold"])
                if kind == "plain":                                  # the narrower rule: joined by וְ to a clause with an object
                    before = order[r["i"] - 1] if r["i"] else None
                    if before and unicodedata.normalize("NFC", cl[r["clause"]]["relation"] or "") == unicodedata.normalize("NFC", "וְ") \
                            and any(k["role"] in ("o", "o2") for k in cons[before]):
                        n["plain after an object made"] += 1
                        n["plain after an object right"] += bool(r["gold"])
        res["rules"][str(share)] = {
            k: {"made": n[f"{k} made"], "right": round(n[f"{k} right"] / max(n[f"{k} made"], 1), 4),
                "found": round(n[f"{k} right"] / max(n[f"{k.split(' ')[0]} in MACULA"], 1), 4)}
            for k in ("plain", "plain after an object", "relative")}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "objects.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


def as_read(plain: bool, src: Path = TANAKH) -> dict:
    """the rule on the Tanakh's test chapters read as the New Testament is read, against MACULA's rows"""
    from macula import clause_scheme as CS
    verses, by_ref, _ = CS.e2e_verses(plain)
    chapters = {(v["ref"].split(" ")[0], int(v["ref"].split(" ")[1].split(":")[0])) for v in verses}
    cl, cons, added = tanakh(src)
    verb, _ = verbs()
    rows = finite_clauses(cl, cons, added, verb, forms())
    tot, wo = habit(rows, skip_chapters=chapters)
    gold = {r["verb"]: r["rel"] for r in rows if r["gold"] and r["chapter"] in chapters}
    res = {"text": "unpointed" if plain else "pointed", "chapters": len(chapters), "rules": {}}
    for share in SHARES:
        n = collections.Counter()
        for v in verses:
            ws = sorted(by_ref[v["ref"]], key=lambda w: w["w"])
            if len(ws) != len(v["words"]):
                n["verses skipped (word count)"] += 1
                continue
            ids = [w["id"] for w in ws]
            for i in ids:
                if i in gold:
                    n["relative in MACULA" if gold[i] else "plain in MACULA"] += 1
            parts = v["tree"].parts
            for c in v["out"]:
                vrow = next((r for r in c["rows"] if r["role"] == "v"), None)
                if vrow is None or ids[vrow["part"][0]] not in verb or parts[vrow["part"]]["vtype"] not in CS.FINITE:
                    continue
                vid = ids[vrow["part"][0]]
                if any(r["role"] in ("o", "o2") for r in c["rows"]) or not wants_object(verb[vid], tot, wo, share):
                    continue
                own = set(c["own"])                                  # a relative word in the clause before its verb
                kind = "relative" if any(p["cls"] == "rel" and k[0] in own and k[0] <= vrow["part"][0]
                                         for k, p in parts.items()) else "plain"
                n[f"{kind} made"] += 1
                n[f"{kind} right"] += vid in gold
                n[f"{kind} right, the same kind in MACULA"] += vid in gold and gold[vid] == (kind == "relative")
        res["rules"][str(share)] = {
            k: {"in MACULA": n[f"{k} in MACULA"], "made": n[f"{k} made"],
                "right": round(n[f"{k} right"] / max(n[f"{k} made"], 1), 4),
                "found": round(n[f"{k} right, the same kind in MACULA"] / max(n[f"{k} in MACULA"], 1), 4)}
            for k in ("plain", "relative")}
        res["verses skipped (word count)"] = n["verses skipped (word count)"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"as-read-{res['text']}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


# ---------------------------------------------------------------- the role of a row that has a label and no role
class Roles:
    """the grammatical role of an argument MACULA names outside the verb's clause, or leaves unnamed.

    `clauses`: rows with clause, pred; `constituents`: rows with clause, role, frame_role; `added`: rows with verb,
    role, frame_role, form (a row whose role is filled is read, an empty one waits); the word ids as in those rows.
    `verb`: word id -> (lexeme, stem) of the Hebrew verbs (build_frame_labels.verbs); `form`: word id -> the
    verb's form (forms()). A passive participle is counted apart from the stem's other forms: its one argument is
    its subject, where the stem's finite verb has the same label on its object."""

    def __init__(self, clauses, constituents, added, verb, form, skip=frozenset()):
        pred = {c["clause"]: c["pred"] for c in clauses}
        self.verb, self.form = verb, form
        self.known = collections.defaultdict(dict)                   # verb -> {label: s | o}
        self.all = collections.defaultdict(set)                      # verb -> every label of its frame
        for k in constituents:
            v = pred.get(k["clause"])
            if v and k["frame_role"] in LABELS and k["role"] in ("s", "o", "o2"):
                self.known[v].setdefault(k["frame_role"], "s" if k["role"] == "s" else "o")
                self.all[v].add(k["frame_role"])
        for r in added:
            if r["frame_role"] not in LABELS:
                continue
            self.all[r["verb"]].add(r["frame_role"])
            if r["form"] == "ending":                                # the subject in the verb's ending
                self.known[r["verb"]][r["frame_role"]] = "s"
        self.count = collections.defaultdict(collections.Counter)
        for v, d in self.known.items():
            if v in verb and v not in skip:
                for label, role in d.items():
                    self.tally(v, label, role)

    def frame(self, v):
        return "+".join(sorted(self.all[v])) + (" passive participle" if self.form.get(v) == "participle passive" else "")

    def tally(self, v, label, role, by=1):
        lex, stem = self.verb[v]
        self.count[("verb", lex, stem, label, self.frame(v))][role] += by
        self.count[("stem", "", stem, label, self.frame(v))][role] += by

    def table(self, v, label):
        """(role, step, share) from the counts: the verb's own row first; where the verb's row has the places and
        does not settle a role, none (the stem does not overrule the verb)"""
        if v not in self.verb:
            return None, "no Hebrew verb", None
        lex, stem = self.verb[v]
        for step, key in (("verb", (lex, stem)), ("stem", ("", stem))):
            c = self.count.get((step, *key, label, self.frame(v)))
            if not c:
                continue
            n = sum(c.values())
            role, k = max(c.items(), key=lambda kv: (kv[1], kv[0]))
            if n >= MIN_N[step] and k / n >= MIN_SHARE[step]:
                return role, step, round(k / n, 4)
            if step == "verb" and n >= MIN_N[step]:
                return None, "the verb has both", None
        return None, "no row", None

    def role(self, v, label):
        """(role, step, share) of a waiting row of verb `v` with `label`"""
        d = self.known.get(v, {})
        if label not in LABELS:
            return None, "no label", None
        if label in d:
            return d[label], "same argument", None
        if "s" in d.values():
            return "o", "subject known", None
        return self.table(v, label)


def roles(src: Path = TANAKH) -> dict:
    """the table's cross-check (each tenth of the chapters' known arguments against the other nine's count), the
    rule `subject known` against the table, and what the waiting rows get"""
    cl, cons, added = tanakh(src)
    verb, _ = verbs()
    form = forms()
    C = list(cl.values())
    K = [k for ks in cons.values() for k in ks]
    A = [r for rows in added.values() for r in rows]
    of_verb = {c["pred"]: fold(c["book"], c["chapter"]) for c in C if c["pred"]}
    for r in A:
        if r["clause"] in cl:
            of_verb.setdefault(r["verb"], fold(cl[r["clause"]]["book"], cl[r["clause"]]["chapter"]))
    full = Roles(C, K, A, verb, form)
    n = collections.Counter()
    for f in range(FOLDS):
        R = Roles(C, K, A, verb, form, skip={v for v, x in of_verb.items() if x == f})
        for v, d in full.known.items():
            if v not in verb or of_verb.get(v) != f:
                continue
            for label, role in d.items():
                got, step, _ = R.table(v, label)
                n["known arguments"] += 1
                if got is None:
                    n[f"open: {step}"] += 1
                    continue
                n["settled"] += 1
                n[f"settled by {step}"] += 1
                n["right"] += got == role
                n[f"right by {step}"] += got == role
    fill, check = collections.Counter(), collections.Counter()
    for r in A:
        if r["role"] is not None or r["frame_role"] not in LABELS:
            continue
        got, step, _ = full.role(r["verb"], r["frame_role"])
        f = form.get(r["verb"], "other")
        fill[f"{step}: {got or 'no role'}"] += 1
        fill[f"{'finite' if f in FINITE else f}: {got or 'no role'}"] += 1
        fill["rows"] += 1
        fill[f"role {got or 'none'}"] += 1
        if step == "subject known":                                  # the deduction against the table
            t, _, _ = full.table(r["verb"], r["frame_role"])
            check["the table agrees" if t == got else "the table has no row" if t is None else "the table differs"] += 1
    res = {"thresholds": {"min_places": MIN_N, "min_share": MIN_SHARE},
           "cross_check": {"known arguments": n["known arguments"], "settled": round(n["settled"] / n["known arguments"], 4),
                           "right": round(n["right"] / max(n["settled"], 1), 4), "counts": dict(sorted(n.items()))},
           "subject known against the table": dict(check), "waiting rows": dict(sorted(fill.items()))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "roles.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("account", "objects", "as-read", "roles"))
    ap.add_argument("--unpointed", action="store_true")
    ap.add_argument("--src", type=Path, default=TANAKH, help="the Tanakh's scheme tables read")
    a = ap.parse_args()
    res = {"account": account, "objects": objects, "roles": roles}[a.cmd](a.src) if a.cmd != "as-read" else as_read(a.unpointed, a.src)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
