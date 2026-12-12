"""One row per Hebrew / Aramaic and Greek lexeme: its word class and, for function words, what it does (asked for by lashon,
2026-12-12, the owner's yes). Local; no model.

    cd datasets && ../shoresh/.venv/bin/python -m macula.source_lexeme_classes --tsv DIR --out OUT

DIR holds MACULA's TSVs (macula-hebrew.tsv, WLC, and macula-greek-Nestle1904.tsv) with `macula-hebrew.commit` / `macula-greek.commit`.

OUT/classes.tsv, one row per lexeme:
  lexeme          `hbo:` + MACULA Hebrew's strongnumberx, 4 digits zero-padded, homonym letter kept (hbo:0871a; Aramaic lexemes
                  are `hbo:` too, as in our id standard); `grc:` + MACULA Greek's strong, unpadded (grc:3588)
  occurrences     MACULA words (Hebrew: word parts) with this lexeme
  class           MACULA's class at most occurrences (Hebrew: noun verb prep cj pron art adv om adj num rel ij ptcl x;
                  Greek: noun verb det conj pron prep adj adv ptcl num intj)
  class_share     its share of the occurrences
  function        negation, article, personal_pronoun, reflexive_pronoun, indefinite_pronoun, demonstrative, interrogative, relative,
                  preposition, conjunction_coord, conjunction_subord, conjunction_other, object_marker, existential, quantifier; empty
                  for content words and for function words outside the set (correlative pronouns, presentative particles ...)
  function_share  share of the occurrences that carry this function (by morphology); 1.0 for a hand-named row
  basis           `morph`: from MACULA's morphology at most occurrences (Hebrew: the OSHB code and `type`; Greek: the
                  Robinson-style code); `list`: named by hand in this file (HAND, with the reason); empty where function is
  function_2      the most frequent other function by morphology (a negative conjunction counts as negation and
  function_2_share  conjunction_coord), with its share; only where it has 3 occurrences or more and 5 % or more, else empty.
                  Use `function` as the rule; `function_2` widens some sets a great deal and is meant for named cases
  person          personal and reflexive pronouns (Hebrew: also the suffix lexemes): first / second / third at most occurrences,
  person_share    from MACULA (Hebrew: the `person` attribute; Greek: the digit of the code, P-GSM of αὐτός = third)
  distance        demonstratives: near / far, named by hand (MACULA's codes do not give distance); empty for the others
                  (τοιοῦτος and the like, הַלָּז). Hebrew's far demonstrative is the third-person pronoun (הוּא) used so,
                  which is a use, not a lexeme: it is not marked here
OUT/hand_named.tsv: the hand-named rows with their lemma and reason (the only file here that writes Hebrew or Greek).
OUT/build.json: inputs with their commits and sums, counts.
Licence of the output: CC BY 4.0 (from MACULA Hebrew and Greek, CC BY 4.0, Clear Bible / Biblica).
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

csv.field_size_limit(10**9)

# Hebrew: (class, type or OSHB code start) -> function, read per occurrence
def heb_function(r: dict) -> str:
    m, t, c = r["morph"], r["type"], r["class"]
    code = m                                            # MACULA's TSV writes the OSHB code without its language letter
    if code.startswith("Tn") or t == "negative":
        return "negation"
    if code.startswith("Td") or c == "art":
        return "article"
    if code.startswith(("Pp", "Sp")) or t in ("personal", "pronominal"):
        return "personal_pronoun"
    if code.startswith("Pd"):
        return "demonstrative"
    if code.startswith(("Ti", "Pi")) or t == "interrogative":
        return "interrogative"
    if code.startswith(("Tr", "Pr")) or c == "rel":
        return "relative"
    if code.startswith("To") or c == "om":
        return "object_marker"
    if c == "prep":
        return "preposition"
    if c == "cj":
        return "conjunction_other"
    return ""


def grc_function(r: dict) -> str:
    m, c = r["morph"], r["class"]
    head = m.split("-")[0]
    if m in ("PRT-N", "CONJ-N", "ADV-N"):
        return "negation"
    if head == "T" or c == "det":
        return "article"
    if head == "P":
        return "personal_pronoun"
    if head == "F":
        return "reflexive_pronoun"
    if head == "X":
        return "indefinite_pronoun"
    if head == "D":
        return "demonstrative"
    if head in ("I", "Q") or m in ("ADV-I", "PRT-I"):
        return "interrogative"
    if head == "R":
        return "relative"
    if c == "prep":
        return "preposition"
    if c == "conj" or head in ("CONJ", "COND"):
        return "conjunction_other"
    return ""


GRC_PERSON = {"1": "first", "2": "second", "3": "third"}


def grc_person(r: dict) -> str:
    """person of a Greek personal / reflexive pronoun from its code: P-1NS, F-3GSM; P-GSM (αὐτός) has no digit and is third"""
    m = r["morph"]
    if m.split("-")[0] not in ("P", "F"):
        return ""
    rest = m.split("-", 1)[1] if "-" in m else ""
    return GRC_PERSON.get(rest[:1], "third")


# Distance of a demonstrative: MACULA's codes do not give it, so named by hand
DISTANCE = {**{"hbo:" + k: "near" for k in ("2088", "2063", "2090", "2097", "0428", "0429", "0411", "1668", "1836", "0459")},
            **{"hbo:" + k: "far" for k in ("1791", "1797", "0479")},
            "grc:3778": "near", "grc:3592": "near", "grc:1565": "far", "grc:2548": "far"}

# Hand-named rows: lexeme -> (function, reason). MACULA does not tell coordinating from subordinating conjunctions, and has no
# class for existence or quantity words.
HAND = {}
for k in ("2050b", "2050d", "0176", "0199", "1297"):
    HAND["hbo:" + k] = ("conjunction_coord", "joins clauses or phrases of the same rank (and, or, but)")
for k in ("3588", "0518", "4616", "6435", "3884", "6118", "0432"):
    HAND["hbo:" + k] = ("conjunction_subord", "introduces a dependent clause (that/because, if, so that, lest, unless, because, if only)")
HAND["hbo:3426"] = ("existential", "states that something exists or is present")
HAND["hbo:3605"] = ("quantifier", "all, every, the whole")
for k in ("2532", "1161", "235", "2228", "5037", "3303", "1535", "4133", "3305", "2273", "1063", "3767", "1352", "686", "5106", "5105",
          "1355", "3676", "2543"):
    HAND["grc:" + k] = ("conjunction_coord", "joins clauses or phrases of the same rank, including the inferential and explanatory ones")
for k in ("3754", "2443", "1487", "5613", "1437", "2531", "3752", "3753", "5620", "3704", "3699", "2193", "5618", "1893", "1360", "2509",
          "2579", "1894", "5616", "4250", "2530", "1512", "2539", "2526", "1875", "2259", "1895", "3698", "5619", "3606", "3740", "2505"):
    HAND["grc:" + k] = ("conjunction_subord", "introduces a dependent clause")
HAND["grc:3956"] = ("quantifier", "all, every, the whole")
HAND["hbo:1115"] = ("negation", "mostly with a preposition before an infinitive: 'so as not to'; MACULA files it as a preposition")
for k in ("3762", "3367"):
    HAND["grc:" + k] = ("negation", "'no one, nothing': a clause with it is negated; MACULA files it as an adjective")
HAND["grc:3780"] = ("negation", "a negative particle; in a question it asks for a yes, which MACULA codes as interrogative at most places")


def hbo_id(s: str) -> str:
    s = (s or "").split("|")[-1].strip()
    num = "".join(ch for ch in s if ch.isdigit())
    return f"hbo:{int(num):04d}{s[len(num):]}" if num and s.startswith(num) else ""


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tsv", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    cls, fun, lemma, pers = (collections.defaultdict(collections.Counter) for _ in range(4))
    with open(a.tsv / "macula-hebrew.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            lx = hbo_id(r["strongnumberx"])
            if not lx:
                continue
            cls[lx][r["class"]] += 1
            fun[lx][heb_function(r)] += 1
            if r["class"] == "pron" and r["person"] in ("first", "second", "third"):
                pers[lx][r["person"]] += 1
            lemma[lx][r["lemma"]] += 1
    with open(a.tsv / "macula-greek-Nestle1904.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if not r["strong"]:
                continue
            lx = "grc:" + "+".join(str(int(x)) if x.isdigit() else x for x in r["strong"].split("+"))   # a few are compounds: 1537+4053
            cls[lx][r["class"]] += 1
            fun[lx][grc_function(r)] += 1
            if grc_person(r):
                pers[lx][grc_person(r)] += 1
            if r["morph"] == "CONJ-N":                      # a negative conjunction (neither, nor) is both
                fun[lx]["conjunction_coord"] += 1
            lemma[lx][r["lemma"]] += 1
    missing = [k for k in HAND if k not in cls]
    assert not missing, missing
    rows, count = [], collections.Counter()
    def order(k):
        d = "".join(ch for ch in k[4:].split("+")[0] if ch.isdigit())
        return (k[:3], int(d or 0), k)
    for lx in sorted(cls, key=order):
        n = sum(cls[lx].values())
        c, cn = cls[lx].most_common(1)[0]
        if lx in HAND:
            fn, fs, basis = HAND[lx][0], 1.0, "list"
        else:
            fn, fc = fun[lx].most_common(1)[0]
            fs, basis = (round(fc / n, 3), "morph") if fn else (0.0, "")
        second = [(f, k) for f, k in fun[lx].most_common() if f and f != fn and k >= 3 and k / n >= 0.05]
        f2, s2 = (second[0][0], round(second[0][1] / n, 3)) if second else ("", "")
        pn, ps = "", ""
        if fn in ("personal_pronoun", "reflexive_pronoun") and pers[lx]:
            p1, pc = pers[lx].most_common(1)[0]
            pn, ps = p1, round(pc / sum(pers[lx].values()), 3)
        rows.append((lx, n, c, round(cn / n, 3), fn, fs if fn else "", basis, f2, s2, pn, ps, DISTANCE.get(lx, "")))
        count[(lx[:3], fn or "-", basis or "-")] += 1
    with open(a.out / "classes.tsv", "w", encoding="utf-8") as f:
        f.write("lexeme\toccurrences\tclass\tclass_share\tfunction\tfunction_share\tbasis\tfunction_2\tfunction_2_share\tperson\tperson_share\tdistance\n")
        for r in rows:
            f.write("\t".join(map(str, r)) + "\n")
    with open(a.out / "hand_named.tsv", "w", encoding="utf-8") as f:
        f.write("lexeme\tlemma\tfunction\treason\tmorph_function_would_be\n")
        for lx, (fn, why) in HAND.items():
            f.write(f"{lx}\t{lemma[lx].most_common(1)[0][0]}\t{fn}\t{why}\t{fun[lx].most_common(1)[0][0]}\n")
    build = {"table": "source-lexeme-classes 0.3 (2026-12-12), local",
             "inputs": {n: {"commit": (a.tsv / c).read_text().strip(), "sha256": sha(a.tsv / n)}
                        for n, c in (("macula-hebrew.tsv", "macula-hebrew.commit"), ("macula-greek-Nestle1904.tsv", "macula-greek.commit"))},
             "licence": "CC BY 4.0 (MACULA Hebrew and Greek, Clear Bible / Biblica)",
             "lexemes": {s: sum(v for (k, _f, _b), v in count.items() if k == s) for s in ("hbo", "grc")},
             "by function": {f"{s} {fn} ({b})": v for (s, fn, b), v in sorted(count.items()) if fn != "-"},
             "hand_named": len(HAND)}
    (a.out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (a.out / "README.md").write_text(__doc__, encoding="utf-8")
    print(json.dumps(build, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
