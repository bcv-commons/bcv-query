"""Information carried from the Greek New Testament onto the parts of the two Hebrew New Testaments (2026-11-30, the user: "extend
our data with potentially helpful information from Greek"; no Greek word, lemma or form is carried, only analysis values).

    cd datasets && ../shoresh/.venv/bin/python -m macula.hebrew_nt_greek_carried --out macula/data/hebrew-nt-greek-carried/DATE
        [--analysis macula/data/releases-2026-11-29/hebrew-nt-analysis-v0.14] [--links macula/data/hebrew-nt-part-links/2026-11-22-wp1]

One row per Hebrew word part that the Hebrew-Greek part links (hebrew-nt-part-links, 5 aligner runs) tie to a Greek word that gives
one of the values below, keyed as hebrew-nt-analysis (book, chapter, verse, i, part). Of the Greek words linked to a part, a value
is taken from the one with the most runs among those of a fitting class (ties: the first in Greek order); its `_p` is that link's
share of runs (0.2 .. 1.0).
  grc_tense, grc_mood, grc_voice, verb_p   on a Hebrew verb part: the linked Greek verb's tense (present, imperfect, future,
                                           aorist, perfect, pluperfect), mood (indicative, subjunctive, optative, imperative,
                                           infinitive, participle) and voice (active, middle, passive, middlepassive), MACULA Greek
  grc_case, grc_article, nominal_p         on a Hebrew noun, pronoun or adjective part: the linked Greek noun's, pronoun's or
                                           adjective's case, and whether an article stands with it (a determiner word beside it
                                           in its MACULA Greek tree node, before it)
  grc_ln, grc_domain, sense_p              on a Hebrew noun, verb, adjective or adverb part: the Louw-Nida number and the first UBS
                                           domain code of the linked Greek content word's sense (bcv-commons/word-senses-ubs)
  grc_we, we_p                             on a Hebrew part of the first person plural (features.parquet): the linked Greek
                                           first-plural word's inclusive (i) or exclusive (e) reading, from the Greek rows of
                                           bcv-commons/inclusive-we (split and unknown left out)
Nothing is read from BHSA, TBTA or any English text; no model is called.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import json
import sqlite3
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
KEYS = ("book", "chapter", "verse", "i", "part")
EDITIONS = ("heb_scg", "heb_mod")
VERB, NOMINAL, CONTENT = {"verb"}, {"noun", "pron", "adj"}, {"noun", "verb", "adj", "adv"}


def greek():
    """Greek word key -> dict of the values above"""
    s = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    G = {}
    for k, cls, tense, mood, voice, case in s.execute(
            "select key, class, tense, mood, voice, case_ from macula_words where lang = 'grc'"):
        G[k] = {"cls": cls or "", "tense": tense or None, "mood": mood or None, "voice": voice or None, "case": case or None}
    t = sqlite3.connect(f"file:{HERE / 'trees-macula.db'}?mode=ro", uri=True)
    sib = collections.defaultdict(list)
    for seq, key, parent, cls in t.execute("select seq, key, parent, class from words where corpus = 'grc' order by seq"):
        sib[parent].append((key, cls))
    for ws in sib.values():
        for j, (k, cls) in enumerate(ws):
            if k in G and G[k]["cls"] in NOMINAL:
                G[k]["article"] = any(c == "det" for _, c in ws[:j])
    for r in csv.DictReader(open(DATA / "word-senses-ubs/words.tsv", encoding="utf-8"), delimiter="\t"):
        if r["lang"] == "grc" and r["key"] in G and r["domains"]:
            G[r["key"]]["ln"] = r["ln"] or None
            G[r["key"]]["domain"] = r["domains"].split(";")[0]
    for r in csv.DictReader(open(DATA / "we-layer/words.tsv", encoding="utf-8"), delimiter="\t"):
        if r["lang"] == "grc" and r["key"] in G and r["value"] in ("i", "e"):
            G[r["key"]]["we"] = r["value"]
    return G


def build(ed, analysis, links, G):
    cls = {tuple(r[k] for k in KEYS): r["class"] for r in pq.read_table(analysis / ed / "words.parquet").to_pylist()}
    first_pl = {tuple(r[k] for k in KEYS) for r in pq.read_table(analysis / ed / "features.parquet").to_pylist()
                if r["person"] == "first" and r["number"] == "plural"}
    link = collections.defaultdict(list)
    for r in pq.read_table(links / ed / "part_links.parquet").to_pylist():
        k = tuple(r[c] for c in KEYS)
        if k in cls:
            link[k].append((-r["runs"], r["greek_id"].lstrip("n"), r["runs"]))
    rows = []
    for k in sorted(link):
        c, ls = cls[k], sorted(link[k])

        def best(want, field):
            for _, g, runs in ls:
                v = G.get(g, {})
                if v.get("cls") in want and v.get(field) is not None:
                    return v, runs / 5
            return None, None
        row = dict(zip(KEYS, k))
        v, p = best(VERB, "tense") if c in VERB else (None, None)
        row.update(grc_tense=v and v["tense"], grc_mood=v and v["mood"], grc_voice=v and v["voice"], verb_p=p)
        v, p = best(NOMINAL, "case") if c in NOMINAL else (None, None)
        row.update(grc_case=v and v["case"], grc_article=None if v is None else v.get("article", False), nominal_p=p)
        v, p = best(CONTENT, "domain") if c in CONTENT else (None, None)
        row.update(grc_ln=v and v.get("ln"), grc_domain=v and v["domain"], sense_p=p)
        v, p = best(VERB | NOMINAL, "we") if k in first_pl else (None, None)
        row.update(grc_we=v and v["we"], we_p=p)
        if any(row[f] is not None for f in ("grc_tense", "grc_case", "grc_domain", "grc_we")):
            rows.append(row)
    return rows


SCHEMA = pa.schema([("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
                    ("grc_tense", pa.string()), ("grc_mood", pa.string()), ("grc_voice", pa.string()), ("verb_p", pa.float32()),
                    ("grc_case", pa.string()), ("grc_article", pa.bool_()), ("nominal_p", pa.float32()),
                    ("grc_ln", pa.string()), ("grc_domain", pa.string()), ("sense_p", pa.float32()),
                    ("grc_we", pa.string()), ("we_p", pa.float32())])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--analysis", default=str(DATA / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14"))
    ap.add_argument("--links", default=str(DATA / "hebrew-nt-part-links" / "2026-11-22-wp1"))
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; give a folder that does not exist yet")
    G = greek()
    stats = {}
    for ed in EDITIONS:
        rows = build(ed, Path(a.analysis), Path(a.links), G)
        (out / ed).mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), out / ed / "greek_carried.parquet")
        stats[ed] = {"rows": len(rows), **{f: sum(r[f] is not None for r in rows) for f in ("grc_tense", "grc_case", "grc_domain", "grc_we")},
                     "tense": dict(collections.Counter(r["grc_tense"] for r in rows if r["grc_tense"]).most_common()),
                     "we": dict(collections.Counter(r["grc_we"] for r in rows if r["grc_we"]))}
    code = subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    (out / "build.json").write_text(json.dumps({"schema": 1, "built": datetime.date.today().isoformat(), "code": code, "stats": stats,
                                                "not_read": ["BHSA", "TBTA", "English text"]}, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
