"""The Greek bridge on the ids of hebrew-nt-source v0.6, and from it the part pairs of the two Hebrew New Testaments (query services, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_part_pairs --out DIR

From hebrew-nt-bridge v0.4 (keyed by verse, word and part of source v0.4) by the published map id_map_v0.4.tsv. Greek word ids only: no Greek word, lemma or gloss.
OUT/bridge/<edition>.parquet   one row per Greek word and Hebrew part:
  greek_id     MACULA Greek word id;  greek_class;  content: the Greek word is a noun, verb, adjective, adverb or number. Only content rows are meant for the path `through Greek`
  part_id      level 1 part of hebrew-nt-source v0.6;  lexeme, class: of that part in v0.6
  table        links | function_words | articles: the table of the bridge. Articles, prepositions, pronouns and conjunctions come from the last two, everything else from links
  link         the class of the link (links: kept, inside, part, edited, edited-wide; else: rule, aligner ... as in `by`)
  tanakh       the Tanakh verse whose wording the Hebrew word follows (links only)
  moved        empty: the part is the same as in v0.4; else moved, merged, split or joined (the bridge had cut a word that is one part in v0.4). A split part: the new parts of the old part's class, or all of them where none has it
OUT/pairs.parquet   one row per pair of parts (nouns, verbs, adjectives, adverbs on both sides) that render the same Greek content word: scg, mod (part ids), scg_lexeme, mod_lexeme,
  same_lexeme, greek_ids, scg_link, mod_link (the best class of the links behind the pair)
OUT/same_lexeme.parquet   one row per such part of either edition that has a pair: part_id, lexeme, others (its partners), same_lexeme (true: one of the partners has the same lexeme).
  A part without a row has no partner: nothing is known, not `false`
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
OLD = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-bridge-v0.4"
SRC = HERE / "data" / "releases-2026-12-07" / "hebrew-nt-source-v0.6"
BOOKS = "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split()
PREFIX = {"heb_scg": "scg:", "heb_mod": "del:"}
CONTENT = {"noun", "verb", "adj", "adv", "num"}                       # Greek classes
PARTS = {"noun", "verb", "adj", "adv"}                                # Hebrew classes
BEST = ("kept", "inside", "part", "edited", "edited-wide")


def part_id(r, edition):
    return f"{PREFIX[edition]}{40 + BOOKS.index(r['book'])}{r['chapter']:03}{r['verse']:03}{r['i'] + 1:03}{r['part'] + 1}"


def move(old, cls, idmap, new):
    """a part id of v0.4 -> ([ids in v0.6], how)"""
    m, was = idmap.get(old), old
    if not m:                                                         # the bridge has a few parts that were one with the part before them already in v0.4
        was = old[:-1] + "1"
        m = idmap.get(was)
        ids = [i for i in m["new_ids"].split() if new[i]["class"] == cls] if m and old[:-1] + "2" not in idmap else []
        return ids, "joined" if ids else "no such part"
    ids = m["new_ids"].split()
    if m["change"] == "same":
        return ids, ""
    if m["change"] == "split":
        ids = [i for i in ids if new[i]["class"] == cls] or ids
    return ids, m["change"]


def bridge(edition, count):
    with open(SRC / edition / "id_map_v0.4.tsv", encoding="utf-8") as f:
        idmap = {r["old_id"]: r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["level"] == "1"}
    new = {r["part_id"]: r for r in pq.read_table(SRC / edition / "parts.parquet", columns=["part_id", "level", "class", "lexeme"]).to_pylist() if r["level"] == 1}
    T = {t: pq.read_table(OLD / t / f"{edition}.parquet").to_pylist() for t in ("links", "function_words", "articles")}
    own = {r["greek_class"] for r in T["function_words"]} | {"art", "det"}          # these Greek classes have a table of their own
    count["Greek classes read from function_words and articles"] = sorted(own)
    out = {}
    for t, rs in T.items():
        for r in rs:
            g = r.get("greek_class") or "art"
            if t == "links" and g in own:
                count["links rows left to the other tables"] += 1
                continue
            if r["i"] is None or r["part"] is None:
                count["rows without a Hebrew part"] += 1
                continue
            ids, how = move(part_id(r, edition), r["hebrew_class"], idmap, new)
            count[f"{t}: {how or 'same'}"] += 1
            for i in ids:
                out.setdefault((r["greek_id"], i, t), {"greek_id": r["greek_id"], "greek_class": g, "content": g in CONTENT, "part_id": i, "lexeme": new[i]["lexeme"], "class": new[i]["class"],
                                                       "table": t, "link": r.get("link") or r.get("by") or "", "tanakh": r.get("tanakh") or "", "moved": how})
    return sorted(out.values(), key=lambda r: (r["greek_id"], r["part_id"], r["table"]))


def pairs(a, b):
    by = collections.defaultdict(list)
    for r in b:
        if r["content"] and r["class"] in PARTS:
            by[r["greek_id"]].append(r)
    best, out = lambda x, y: min(x, y, key=BEST.index), {}
    for r in a:
        if not (r["content"] and r["class"] in PARTS):
            continue
        for o in by.get(r["greek_id"], ()):
            p = out.setdefault((r["part_id"], o["part_id"]), {"scg": r["part_id"], "mod": o["part_id"], "scg_lexeme": r["lexeme"], "mod_lexeme": o["lexeme"],
                                                              "same_lexeme": bool(r["lexeme"]) and r["lexeme"] == o["lexeme"], "greek_ids": [], "scg_link": r["link"], "mod_link": o["link"]})
            p["greek_ids"].append(r["greek_id"])
            p["scg_link"], p["mod_link"] = best(p["scg_link"], r["link"]), best(p["mod_link"], o["link"])
    return [out[k] for k in sorted(out)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    (a.out / "bridge").mkdir(parents=True, exist_ok=False)
    info, B = {}, {}
    for ed in PREFIX:
        c = collections.Counter()
        B[ed] = bridge(ed, c)
        pq.write_table(pa.Table.from_pylist(B[ed]), a.out / "bridge" / f"{ed}.parquet", compression="zstd")
        info[ed] = {"rows": len(B[ed]), "content rows": sum(r["content"] for r in B[ed]), **c}
    P = pairs(B["heb_scg"], B["heb_mod"])
    pq.write_table(pa.Table.from_pylist(P), a.out / "pairs.parquet", compression="zstd")
    per = {}
    for p in P:
        for x, y in (("scg", "mod"), ("mod", "scg")):
            r = per.setdefault(p[x], {"part_id": p[x], "lexeme": p[f"{x}_lexeme"], "others": [], "same_lexeme": False})
            r["others"].append(p[y])
            r["same_lexeme"] |= p["same_lexeme"]
    pq.write_table(pa.Table.from_pylist([per[k] for k in sorted(per)]), a.out / "same_lexeme.parquet", compression="zstd")
    greek = collections.defaultdict(bool)
    for p in P:
        for g in p["greek_ids"]:
            greek[g] |= p["same_lexeme"]
    share = lambda xs: round(sum(xs) / max(1, len(xs)), 3)
    info["pairs"] = {"rows": len(P), "same lexeme": share([p["same_lexeme"] for p in P]), "Greek words behind them": len(greek), "of them with a pair of the same lexeme": share(list(greek.values())),
                     **{f"{e}: parts with a pair, same lexeme": [len(v), share(v)] for e, pre in PREFIX.items() for v in [[r["same_lexeme"] for k, r in per.items() if k.startswith(pre)]]}}
    (a.out / "build.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(info, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
