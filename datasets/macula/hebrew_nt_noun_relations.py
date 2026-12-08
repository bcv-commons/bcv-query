"""The relation in "of" constructions on the two Hebrew New Testaments (research's packet 48, 2026-11-30): the noun-relations
table of the Tanakh (`build_noun_relations.py`) for heb_scg and heb_mod, keyed as hebrew-nt-analysis is.

    cd datasets && ../shoresh/.venv/bin/python -m macula.hebrew_nt_noun_relations --out macula/data/hebrew-nt-noun-relations/DATE
        [--analysis macula/data/releases-2026-11-29/hebrew-nt-analysis-v0.14] [--links macula/data/hebrew-nt-part-links/2026-11-22-wp1]

One row per pair, keyed by the DEPENDENT part (book, chapter, verse, i, part; a dependent has one head):
  head_i, head_part   the head noun part, in the same verse
  form       construct   a noun part in the construct state (features.state) and the next noun or adjective part of a later word,
                         articles skipped (the Tanakh rule, part for part)
             suffix      a pronoun part inside a word after a noun part of that word (the pronominal suffix and its host)
  relation   the Tanakh rule's types (quantity, kin, member, part, ruler, material, measure, time, agent, event_other, attribute,
             name, origin, possessor, other), by the same rule and lists. The rule reads a word's kinds from its UBS domains; the
             Hebrew NTs have no sense per word, so a lemma's kinds are those it has in at least half of its Tanakh occurrences
             with a domain (lemma as MACULA writes it, NFC; else its Strong's number). The dependent's kind further from the
             analysis' own who_kind (person, deity, group, place) and, for a suffix, its person (first or second: a person).
  relation_basis  `rule` (every row)
  animacy    the dependent's animacy, as the Tanakh table: deity, person, place, animal, thing, or empty
  relation_carried, carried_p, carried_agree
             the relation of a Greek genitive pair of noun-relations (the Greek NT rows) whose head and dependent are linked to
             this pair's head and dependent part by the Hebrew-Greek part links (hebrew-nt-part-links, 5 aligner runs);
             carried_p = the smaller of the two links' share of runs (0.2 .. 1.0); empty where no Greek pair is linked.
  carried_by `pair`: the Greek pair's head and dependent are linked to this pair's head and dependent; `dependent` (v0.16): only
             the dependent is linked to the Greek pair's dependent (the Hebrew head is linked to another Greek word, or to none),
             carried_p then the dependent link's share of runs; empty where nothing is carried.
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

from macula.build_noun_relations import BODY, NAME_HEADS, QUANT, N, dom_kind

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
KEYS = ("book", "chapter", "verse", "i", "part")
EDITIONS = ("heb_scg", "heb_mod")


def lemma_kinds():
    """Tanakh lemma (NFC) and Strong's number -> the kinds a word of it has in at least half of its occurrences with a domain;
    lemma -> proper (lowfat type proper/gentilic in at least half of its noun occurrences)"""
    m = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    lem, strong = {}, {}
    for k, lang, lm, st in m.execute("select key, lang, lemma, strong from macula_words where lang in ('hbo', 'arc')"):
        lem[k] = N(lm)
        strong[k] = (st or "").lstrip("H").lstrip("0")
    occ, kc = collections.Counter(), collections.defaultdict(collections.Counter)
    socc, skc = collections.Counter(), collections.defaultdict(collections.Counter)
    for r in csv.DictReader(open(DATA / "word-senses-ubs/words.tsv", encoding="utf-8"), delimiter="\t"):
        if not r["domains"] or r["key"] not in lem:
            continue
        ks = dom_kind("hbo", r["domains"].split(";"))
        occ[lem[r["key"]]] += 1
        socc[strong[r["key"]]] += 1
        for x in ks:
            kc[lem[r["key"]]][x] += 1
            skc[strong[r["key"]]][x] += 1
    by_lemma = {l: {x for x, n in kc[l].items() if n * 2 >= occ[l]} for l in occ}
    by_strong = {s: {x for x, n in skc[s].items() if n * 2 >= socc[s]} for s in socc if s}
    lf = sqlite3.connect(f"file:{HERE / 'lowfat-hbo.db'}?mode=ro", uri=True)
    nn, pr = collections.Counter(), collections.Counter()
    for k, c, t in lf.execute("select key, class, type from lowfat_words where class = 'noun'"):
        if k in lem:
            nn[lem[k]] += 1
            pr[lem[k]] += t in ("proper", "gentilic")
    proper = {l for l in nn if pr[l] * 2 >= nn[l]}
    return by_lemma, by_strong, proper


def greek_pairs():
    """(Greek head key, Greek dependent key) -> relation, from noun-relations pairs.tsv (a Greek dependent has one head)"""
    out = {}
    for r in csv.DictReader(open(DATA / "noun-relations/pairs.tsv", encoding="utf-8"), delimiter="\t"):
        if r["corpus"] == "grc":
            out[(r["head"], r["dependent"])] = r["relation"]
    return out


def by_dependent(gpairs):
    return {d: rel for (_, d), rel in gpairs.items()}


def relation(hk, dk, hlem, de_place):
    """the Tanakh rule of build_noun_relations.main, on kinds already gathered"""
    personal = bool(dk & {"person", "deity", "group"})
    if hlem in QUANT:
        return "quantity"
    if "kin" in hk and (dk & {"place", "name", "group"}) and not (dk & {"person", "deity"}):
        return "member"
    if "kin" in hk:
        return "kin"
    if hlem in BODY:
        return "part"
    if "leader" in hk and (dk & {"place", "group", "person", "name"}):
        return "ruler"
    if hlem in NAME_HEADS and (dk & {"place", "name"} or de_place):
        return "name"
    if ("person" in hk or "group" in hk) and (dk & {"place", "group", "name"}) and "deity" not in dk:
        return "member"
    if "substance" in dk:
        return "material"
    if "measure" in hk:
        return "measure"
    if "time" in dk:
        return "time"
    if "event" in hk and personal:
        return "agent"
    if "attribute" in dk and not personal:
        return "attribute"
    if "place" in dk and not personal:
        return "origin"
    if personal:
        return "possessor"
    if "event" in hk:
        return "event_other"
    return "other"


def build(ed, analysis, links, by_lemma, by_strong, proper, gpairs):
    gdep = by_dependent(gpairs)
    words = pq.read_table(analysis / ed / "words.parquet").to_pylist()
    feats = {tuple(r[k] for k in KEYS): r for r in pq.read_table(analysis / ed / "features.parquet").to_pylist()}
    pieces = {tuple(r[k] for k in KEYS): r for r in pq.read_table(analysis / ed / "pieces.parquet").to_pylist()}
    link = collections.defaultdict(list)                  # part -> [(greek word key, runs)]
    for r in pq.read_table(links / ed / "part_links.parquet").to_pylist():
        link[tuple(r[k] for k in KEYS)].append((r["greek_id"].lstrip("n"), r["runs"]))
    verses = collections.defaultdict(list)
    for r in words:
        if r["class"] != "verse-number" and (r["text"] or "").strip():
            verses[(r["book"], r["chapter"], r["verse"])].append(r)

    def kinds(r):
        lm = N(r["lemma"])
        if lm in by_lemma:
            return set(by_lemma[lm])
        st = (r["lexeme"] or "").removeprefix("hbo:").lstrip("0")
        return set(by_strong.get(st, set()))
    rows = []
    for vk, ps in verses.items():
        ps.sort(key=lambda r: (r["i"], r["part"]))
        pairs = []
        for j, r in enumerate(ps):
            k = vk + (r["i"], r["part"])
            if r["class"] == "noun" and (feats.get(k) or {}).get("state") == "construct":
                for r2 in ps[j + 1:j + 4]:
                    if r2["class"] == "art":
                        continue
                    if r2["class"] in ("noun", "adj") and r2["i"] != r["i"]:
                        pairs.append((r, r2, "construct"))
                    break
            if r["class"] == "pron" and r["part"] > 0:
                host = [x for x in ps[max(0, j - 3):j] if x["i"] == r["i"] and x["class"] == "noun"]
                if host:
                    pairs.append((host[-1], r, "suffix"))
        seen = set()
        for h, d, form in pairs:
            dkey = vk + (d["i"], d["part"])
            if dkey in seen:
                continue
            seen.add(dkey)
            hk, dk = kinds(h), kinds(d)
            who = ((pieces.get(dkey) or {}).get("who_kind") or "-")
            if who in ("person", "group"):
                dk.add("person")
            if who == "deity":
                dk.add("deity")
            if who == "place":
                dk.add("place")
            dperson = (feats.get(dkey) or {}).get("person") or ""
            if d["class"] == "pron" and dperson in ("first", "second"):
                dk.add("person")
            if d["class"] == "noun" and N(d["lemma"]) in proper and not (dk & {"person", "deity"}):
                dk.add("name")
            if hk & {"person", "group"}:
                hk.discard("event")
            rel = relation(hk, dk, N(h["lemma"]), who == "place")
            a = ("deity" if "deity" in dk else "person" if dk & {"person", "group"} else "place" if dk & {"place", "name"}
                 else "animal" if who == "fauna" else "thing" if (dk or who in ("realia", "flora")) else "")
            hkey = vk + (h["i"], h["part"])
            carried, cp, by = None, None, None
            for gh, rh in link.get(hkey, []):
                for gd, rd in link.get(dkey, []):
                    g = gpairs.get((gh, gd))
                    if g and (cp is None or min(rh, rd) / 5 > cp):
                        carried, cp, by = g, min(rh, rd) / 5, "pair"
            if carried is None:
                for gd, rd in link.get(dkey, []):
                    g = gdep.get(gd)
                    if g and (cp is None or rd / 5 > cp):
                        carried, cp, by = g, rd / 5, "dependent"
            rows.append({**dict(zip(KEYS, dkey)), "head_i": h["i"], "head_part": h["part"], "form": form, "relation": rel,
                         "relation_basis": "rule", "animacy": a, "relation_carried": carried, "carried_p": cp, "carried_by": by,
                         "carried_agree": None if carried is None else carried == rel})
    rows.sort(key=lambda r: tuple(r[k] for k in KEYS))
    return rows


SCHEMA = pa.schema([("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
                    ("head_i", pa.int16()), ("head_part", pa.int8()), ("form", pa.string()), ("relation", pa.string()),
                    ("relation_basis", pa.string()), ("animacy", pa.string()), ("relation_carried", pa.string()),
                    ("carried_p", pa.float32()), ("carried_by", pa.string()), ("carried_agree", pa.bool_())])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--analysis", default=str(DATA / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14"))
    ap.add_argument("--links", default=str(DATA / "hebrew-nt-part-links" / "2026-11-22-wp1"))
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; give a folder that does not exist yet")
    by_lemma, by_strong, proper = lemma_kinds()
    gp = greek_pairs()
    stats = {}
    for ed in EDITIONS:
        rows = build(ed, Path(a.analysis), Path(a.links), by_lemma, by_strong, proper, gp)
        (out / ed).mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), out / ed / "noun_relations.parquet")
        c = [r for r in rows if r["relation_carried"]]
        stats[ed] = {"rows": len(rows), "by_form": dict(collections.Counter(r["form"] for r in rows)),
                     "by_relation": dict(collections.Counter(r["relation"] for r in rows).most_common()),
                     "by_animacy": dict(collections.Counter(r["animacy"] or "-" for r in rows).most_common()),
                     "carried": len(c), "carried_by": dict(collections.Counter(r["carried_by"] for r in c)), "carried_agree": round(sum(r["carried_agree"] for r in c) / max(len(c), 1), 3),
                     "carried_agree_p1": round(sum(r["carried_agree"] for r in c if r["carried_p"] == 1) /
                                               max(sum(1 for r in c if r["carried_p"] == 1), 1), 3)}
    code = subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    (out / "build.json").write_text(json.dumps({"schema": 1, "built": datetime.date.today().isoformat(), "code": code,
                                                "analysis": a.analysis, "links": a.links, "stats": stats,
                                                "not_read": ["BHSA", "TBTA", "English text"]}, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
