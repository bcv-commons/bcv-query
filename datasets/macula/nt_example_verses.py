"""Pilot: for every verse of a Tanakh book, the Hebrew New Testament verses that best show how to translate it (make-tanakh-research, 2026-12-07). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_example_verses --out DIR [--book GEN | DEU] [--edition heb_scg]

Only the Hebrew side is read; no target language, no glosses, no Greek words. (The tense tables use the grammar of the linked Greek verb: grammar, not words.)
features.parquet    one row per feature of a clause, for the book (side tanakh) and the whole NT (side nt): side, book, chapter, verse, clause, kind, key,
                    part_id (the word the feature stands on), part_ids (it and the parts it was read from), name (a lemma that is a proper noun),
                    nt_verses (how many NT verses have the key; 0 = none)
candidates.parquet  about 30 NT verses per Tanakh verse: score_<kind> = sum of ln(N / nt_verses) over the keys of that kind both verses have (plain, no weight and no
                    length), nt_parts (length), covers (kind|key), rank_four (rank by the first four kinds alone, weight 0.5 on patterns), chosen_by, quotation, parallel_with
Kinds. The first four are make-tanakh-research's own (lab/rk/llm_pages.py, Picker), the others are new. L = lexeme without its letter (0871a -> 0871):
  lemma   L of a noun, verb, adjective            frame   verb L, has a subject, object, prepositional phrase
  form    verb L, form                            clause  form, polarity, force, pattern of the clause
  args    verb L, its argument roles, each pp with its preposition        prep     verb L, one preposition (one row per preposition)
  stem    verb L, stem                            relation  form, relation of the clause to the one it hangs on
  speech  verb L, in direct speech or not         subject   verb L, person, number of the verb form
  tense   verb L, tense (f past, p present, F future)      inflection  tense, person, number, polarity (no lexeme)
A key is written only where all its values are known.
Choice of the 30: the features of the verse from rare to common, for each the best verse that has it and is not yet chosen, round after round (at most ROUNDS), then
the highest sums. The best verse = the highest weighted sum (WEIGHT) / sqrt(8 + length). The four kinds' own first FOUR verses are always in.
"""
from __future__ import annotations

import argparse
import collections
import csv
import functools
import json
import math
import re
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
D = HERE / "data"
LOCAL = HERE.parents[1] / "internal-docs" / "tbta-line"                  # own tables without TBTA data
RES = HERE.parents[1] / "resources"
NT = D / "releases-2026-12-07" / "hebrew-nt-analysis-v0.20"
TAN = D / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo"
SCHEME = D / "releases-2026-12-02" / "tanakh-clause-scheme-v0.5" / "data"
OWN4 = ("lemma", "frame", "form", "clause")
KINDS = (*OWN4, "args", "prep", "stem", "relation", "speech", "subject", "tense", "inflection")
WEIGHT = {"lemma": 1.0, "frame": 0.5, "form": 0.5, "clause": 0.5, **{k: 0.2 for k in KINDS[4:]}}
TOP, ROUNDS, FOUR = 30, 2, 10
K = ("book", "chapter", "verse", "i", "part")
pk = lambda r: tuple(r[x] for x in K)
base = lambda x: x if "new" in x else re.sub("[a-z]$", "", x)


def read(path, columns=None, book=None):
    return pq.read_table(path, columns=columns, filters=[("book", "=", book)] if book else None).to_pylist()


def features(side, d, scheme, ident, tense, names, speech, book=None):
    """rows of one text; ident = the id column of words.parquet, tense = {part id: value}, speech = function(word row) -> bool or None"""
    words = {pk(r): r for r in read(d / "words.parquet", book=book) if r["class"] != "verse-number"}
    if side == "tanakh":
        clause_of = {q: w["clause"] for q, w in words.items()}
    else:
        seg = {(r["book"], r["chapter"], r["verse"], r["seg"]): r["clause"] for r in read(scheme / "segments.parquet")}
        clause_of = {q: seg.get((*q[:3], w["seg"])) for q, w in words.items()}
    cl = {r["clause"]: r for r in read(scheme / "clauses.parquet", ["clause", "book", "polarity", "force", "pattern", "relation"], book)}
    gram = {pk(r): r for r in read(d / "features.parquet", [*K, "person", "number", "stem"], book)}
    kids = collections.defaultdict(list)
    for p in read(d / "pieces.parquet", [*K, "head_i", "head_part", "rel"], book):
        if p["head_i"] is not None and p["rel"]:
            kids[(*pk(p)[:3], p["head_i"], p["head_part"])].append((p["rel"], pk(p)))
    known = lambda x: x if x and not x.startswith("unknown") else None
    rows, length = [], collections.Counter()
    for q, w in words.items():
        length[q[:3]] += 1
        if w["class"] not in ("noun", "verb", "adj") or not w["lexeme"]:
            continue
        lex, me, c = base(w["lexeme"]), w[ident], cl.get(clause_of[q]) or {}
        out = [("lemma", (lex,), [me])]
        if w["class"] == "verb":
            g = gram.get(q) or {}
            arg, preps, used = set(), {}, [me]
            for rel, k in kids[q]:
                if rel not in ("s", "o", "o2", "pp") or k not in words:
                    continue
                used.append(words[k][ident])
                if rel == "pp":
                    pr = k if words[k]["class"] == "prep" else next((x for r, x in sorted(kids[k], key=lambda y: y[1]) if x in words and words[x]["class"] == "prep"), None)
                    if pr:
                        preps[base(words[pr]["lexeme"] or words[pr]["lemma"] or "?")] = [me, words[pr][ident], words[k][ident]]
                        used.append(words[pr][ident])
                        arg.add("pp:" + base(words[pr]["lexeme"] or words[pr]["lemma"] or "?"))
                    else:
                        arg.add("pp")
                else:
                    arg.add(rel)
            has = {r.split(":")[0] for r, _ in kids[q]}
            form, t, sp = w["form"], tense.get(me), speech(w)
            person, number = known(g.get("person")), known(g.get("number"))
            out += [("frame", (lex, *(r if r in has else "-" for r in ("s", "o", "pp"))), used), ("form", (lex, form), [me]),
                    ("clause", (form, c.get("polarity"), c.get("force"), c.get("pattern")), [me]),
                    ("args", (lex, "+".join(sorted(arg)) or "-"), used), ("stem", (lex, known(g.get("stem"))), [me]),
                    ("relation", (form, c.get("relation")), [me]), ("speech", (lex, None if sp is None else "speech" if sp else "other"), [me]),
                    ("subject", (lex, person, number), [me]), ("tense", (lex, t), [me]), ("inflection", (t, person, number, c.get("polarity")), [me])]
            out += [("prep", (lex, p), ids) for p, ids in preps.items()]
        for kind, key, ids in out:
            if all(key):
                rows.append({"side": side, "book": q[0], "chapter": q[1], "verse": q[2], "clause": clause_of[q], "kind": kind, "key": " ".join(key),
                             "part_id": me, "part_ids": list(dict.fromkeys(ids)), "name": kind == "lemma" and w["lexeme"] in names})
    return rows, length


@functools.lru_cache(maxsize=1)
def _hebrew():
    return {r["standard_ref"]: r["source_ref"] for r in table(RES / "versification/schemes/hebrew.tsv")}


def masoretic(ref):
    """the Masoretic verse of an English (KJV) reference, as the quotation list has them since 2026-12-08; NT references stay"""
    b, c, v = re.match(r"(\w+) (\d+):(\d+)", _hebrew().get(ref, ref)).groups()
    return b, int(c), int(v)


def table(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t", quoting=csv.QUOTE_NONE))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--book", default="GEN", help="a book of the Tanakh")
    ap.add_argument("--edition", default="heb_scg", choices=["heb_scg", "heb_mod"])
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    names = {r["lexeme"] for r in table(LOCAL / "animacy/noun-type-v3/noun_type.tsv") if r["type"] == "proper"}
    tt = pq.read_table(LOCAL / "tense/own-tanakh-v3/tanakh.parquet", columns=["part_id", "tense", "speech"]).to_pylist()
    nt = pq.read_table(LOCAL / f"tense/own-v3/{a.edition}.parquet", columns=["part_id", "tense", "speech"]).to_pylist()
    st, sn = {r["part_id"]: r["speech"] for r in tt}, {r["part_id"]: r["speech"] for r in nt}
    T, tl = features("tanakh", TAN, SCHEME, "macula_id", {r["part_id"]: r["tense"] for r in tt}, names, lambda w: st.get(w["macula_id"]), a.book)
    N, nl = features("nt", NT / a.edition, NT / a.edition / "scheme", "part_id", {r["part_id"]: r["tense"] for r in nt}, names, lambda w: sn.get(w["part_id"]))
    vs = lambda r: (r["book"], r["chapter"], r["verse"])
    have = collections.defaultdict(set)
    for r in N:
        have[(r["kind"], r["key"])].add(vs(r))
    for r in T + N:
        r["nt_verses"] = len(have.get((r["kind"], r["key"]), ()))
    pq.write_table(pa.Table.from_pylist(T + N), a.out / "features.parquet", compression="zstd")
    idf = {x: math.log(len(nl) / len(v)) for x, v in have.items()}
    quo, par = {}, collections.defaultdict(set)
    for r in table(RES / "ot_nt_quotations/quotations.tsv"):
        if r["ot_ref"].startswith(a.book + " ") and not r["ot_ref"].endswith("title"):
            quo[(masoretic(r["ot_ref"]), masoretic(r["nt_ref"]))] = r["confidence"]
    for r in table(RES / "synoptic_parallels/parallels.tsv"):
        if r["confidence"] == "high":
            x, y = masoretic(r["ref_a"]), masoretic(r["ref_b"])
            par[x].add(y)
            par[y].add(x)
    F = collections.defaultdict(set)
    for r in T:
        F[vs(r)].add((r["kind"], r["key"]))
    out, c = [], collections.Counter()
    for v in sorted(tl):
        fs = sorted((x for x in F[v] if x in idf), key=lambda x: (-idf[x], x))
        c["verses"] += 1
        c["features"] += len(F[v])
        c["features no NT verse has"] += len(F[v]) - len(fs)
        cov = collections.defaultdict(list)
        for x in fs:
            for n in have[x]:
                cov[n].append(x)
        size = {n: math.sqrt(8 + nl[n]) for n in cov}
        total = {n: sum(WEIGHT[x[0]] * idf[x] for x in xs) / size[n] for n, xs in cov.items()}
        four = {n: sum(WEIGHT[x[0]] * idf[x] for x in xs if x[0] in OWN4) / size[n] for n, xs in cov.items()}
        by4 = sorted((n for n in four if four[n] > 0), key=lambda n: (-four[n], n))
        rank4 = {n: i for i, n in enumerate(by4, 1)}
        order = sorted(cov, key=lambda n: (-total[n], n))
        place = {n: i for i, n in enumerate(order)}
        chosen = {n: "four" for n in by4[:FOUR]}
        for _ in range(ROUNDS):
            for x in fs:
                if len(chosen) >= TOP:
                    break
                n = min((m for m in have[x] if m not in chosen), key=place.get, default=None)
                if n:
                    chosen[n] = f"{x[0]}|{x[1]}"
        for n in order:
            if len(chosen) >= TOP:
                break
            chosen.setdefault(n, "sum")
        c["covered by the candidates"] += len({x for n in chosen for x in cov[n]})
        c["features some NT verse has"] += len(fs)
        for i, n in enumerate(sorted(chosen, key=place.get), 1):
            s = collections.Counter()
            for x in cov[n]:
                s[x[0]] += idf[x]
            out.append({"book": v[0], "chapter": v[1], "verse": v[2], "edition": a.edition, "rank": i, "nt_book": n[0], "nt_chapter": n[1], "nt_verse": n[2], "score": round(total[n], 4),
                        "rank_four": rank4.get(n), "chosen_by": chosen[n], "nt_parts": nl[n], **{f"score_{k}": round(s[k], 4) for k in KINDS}, "covers": [f"{x[0]}|{x[1]}" for x in cov[n]],
                        "quotation": quo.get((v, n)), "parallel_with": [f"{m[0]} {m[1]}:{m[2]}" for m in sorted(par[n] & chosen.keys())]})
    pq.write_table(pa.Table.from_pylist(out), a.out / "candidates.parquet", compression="zstd")
    per = {k: {"rows tanakh": sum(r["kind"] == k for r in T), "rows nt": sum(r["kind"] == k for r in N),
               "keys of the book": len({r["key"] for r in T if r["kind"] == k}),
               "share of the book's rows with an NT verse": round(sum(r["kind"] == k and r["nt_verses"] > 0 for r in T) / max(1, sum(r["kind"] == k for r in T)), 3)} for k in KINDS}
    c.update({"candidates": len(out), "marked as quotation, high": sum(r["quotation"] == "high" for r in out), "marked as quotation, med": sum(r["quotation"] == "med" for r in out)})
    fig = {"inputs": {"nt": str(NT.relative_to(HERE)), "source ids": "hebrew-nt-source v0.6", "tanakh": str(TAN.relative_to(HERE)), "scheme": str(SCHEME.relative_to(HERE)), "tense": "own-tanakh-v3, own-v3", "names": "noun-type-v3"},
           "weight": WEIGHT, "counts": c, "kinds": per}
    (a.out / "build.json").write_text(json.dumps(fig, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
