"""UBS domain tree, with sense -> domain and concept -> domain, as one small table of codes (for anaf's grammar-facts plan, 2026-12-09). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.domain_tree --out DIR

OUT/edges.parquet, one row per edge, codes only (no names, no glosses):
  child, child_kind     domain | sense | concept
  parent, parent_kind   domain
  relation              broader   (domain -> its parent domain: the longest shorter code, in steps of 3 digits, that the dictionary lists)
                        in_domain (sense -> domain, as the UBS dictionaries give it through word-senses-ubs; a sense can have several)
                        in_domain (concept -> domain: the concept's one UBS sense, hebrew-word-concepts-model v0.6 concepts.parquet, then that sense's domains)
  lang                  hbo | grc (UBS keeps a Hebrew and a Greek domain set; their codes are not the same scheme)
  words                 how many words of word-senses-ubs stand behind a sense -> domain or concept -> domain edge (empty for broader)
  top                   for domains: the top-level code (3 digits)
UBS Hebrew dictionary and UBS Greek NT dictionary: CC BY-SA 4.0 (github.com/ubsicap/ubs-open-license). Concept codes: hebrew-word-concepts-model v0.6
(CC BY-SA 4.0, model-made). Not evidence for the 28 languages whose translations formed the concepts (the concept edges only).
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
UBS = DATA / "word-senses-ubs"
CONCEPTS = DATA / "bridge-corpus" / "inputs" / "hebrew-word-concepts-model@v0.6" / "data" / "concepts.parquet"


def tsv(path):
    with open(path, encoding="utf-8") as f:
        yield from csv.DictReader(f, delimiter="\t")


def parent(code, known):
    c = code
    while len(c) > 3:
        c = c[:-3]
        if c in known:
            return c
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    known = collections.defaultdict(set)
    for r in tsv(UBS / "domains.tsv"):
        known[r["lang"]].add(r["code"])
    sense_dom = collections.defaultdict(collections.Counter)       # (lang, sense) -> domain -> words
    for r in tsv(UBS / "words.tsv"):
        if not r["sense"]:
            continue
        for d in filter(None, (r["domains"] or "").split(";") + (r["subdomains"] or "").split(";")):
            sense_dom[r["lang"], r["sense"]][d] += 1
    rows, count = [], collections.Counter()
    unlisted = collections.Counter()
    for (lang, sense), doms in sense_dom.items():
        for d in doms:
            if d not in known[lang]:
                unlisted[lang] += 1
                known[lang].add(d)                                   # keep the code; it still nests by prefix
    for lang, codes in sorted(known.items()):
        for c in sorted(codes):
            p = parent(c, codes)
            if p:
                rows.append({"child": c, "child_kind": "domain", "parent": p, "parent_kind": "domain", "relation": "broader", "lang": lang, "words": None, "top": c[:3]})
                count[lang, "broader"] += 1
            else:
                count[lang, "top-level or no listed parent"] += 1
    for (lang, sense), doms in sorted(sense_dom.items()):
        for d, n in sorted(doms.items()):
            rows.append({"child": sense, "child_kind": "sense", "parent": d, "parent_kind": "domain", "relation": "in_domain", "lang": lang, "words": n, "top": d[:3]})
            count[lang, "sense in_domain"] += 1
    for r in pq.read_table(CONCEPTS).to_pylist():
        doms = sense_dom.get(("hbo", r["ubs_sense"]))
        if not doms:
            count["hbo", "concepts whose sense has no domain"] += 1
            continue
        count["hbo", "concepts with a domain"] += 1
        for d, n in sorted(doms.items()):
            rows.append({"child": r["code"], "child_kind": "concept", "parent": d, "parent_kind": "domain", "relation": "in_domain", "lang": "hbo", "words": n, "top": d[:3]})
            count["hbo", "concept in_domain"] += 1
    pq.write_table(pa.Table.from_pylist(rows), a.out / "edges.parquet", compression="zstd")
    info = {"version": "domain-tree 0.1, 2026-12-09", "counts": {f"{l}: {k}": v for (l, k), v in sorted(count.items())},
            "domain codes used by senses but not in domains.tsv (kept)": dict(unlisted),
            "inputs": {"domains.tsv": hashlib.sha256((UBS / "domains.tsv").read_bytes()).hexdigest()[:12],
                       "words.tsv": hashlib.sha256((UBS / "words.tsv").read_bytes()).hexdigest()[:12],
                       "concepts.parquet": hashlib.sha256(CONCEPTS.read_bytes()).hexdigest()[:12]},
            "licence": "CC BY-SA 4.0 (UBS dictionaries; concepts model-made); local, not published",
            "not evidence": "concept edges: not for the 28 languages whose translations formed the concepts; everything else: source dictionaries only"}
    (a.out / "build.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
