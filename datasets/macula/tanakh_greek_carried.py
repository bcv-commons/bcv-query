"""Grammar carried from the Septuagint onto the parts of the Tanakh (research's packet 50, 2026-11-30): the columns of
hebrew-nt-analysis' greek_carried and the carried flag of its noun_relations, for the Tanakh, keyed as tanakh-analysis is.
No Greek word, lemma, form or meaning is carried, only grammar values.

    cd datasets && ../shoresh/.venv/bin/python -m macula.tanakh_greek_carried --out macula/data/tanakh-greek-carried/DATE
        [--analysis macula/data/releases-2026-11-29/tanakh-analysis-v0.1]

The link: bcv-commons/tanakh-lxx-part-links v0.1 (Hebrew word part -> Brenton's word -> GLAUx's Septuagint word; lexeme-aligner's
checked layer), read where the Brenton word is GLAUx's word (`join_link` same or variant). A link of that layer has one score,
0.9; `_p` holds it, so that the columns read as the New Testament's (there: the share of five aligner runs). Esther and Daniel
have no link in that layer.

hbo/greek_carried.parquet   one row per MACULA part with a value. Of the Septuagint words linked to a part the first in Greek
                            order of a fitting class gives the value.
  grc_tense, grc_mood, grc_voice, verb_p   on a Hebrew verb part: the linked Greek verb's tense (present, imperfect, future,
                                           aorist, perfect, pluperfect), mood (indicative, subjunctive, optative, imperative,
                                           infinitive, participle) and voice (active, middle, passive: GLAUx tells middle from
                                           passive in every form; MACULA Greek's `middlepassive` of the New Testament table
                                           does not occur)
  grc_case, grc_article, nominal_p         on a Hebrew noun, pronoun or adjective part: the linked Greek noun's, pronoun's or
                                           adjective's case, and whether an article depends on it in GLAUx's tree
hbo/noun_relations.parquet  the Tanakh's pairs of bcv-commons/noun-relations (construct, suffix) in the New Testament table's
                            columns, keyed by the DEPENDENT part: head_i, head_part, form, relation, relation_basis (rule),
                            animacy, and
  carried_by  `pair`: a Septuagint genitive pair's head and dependent are linked to this pair's head and dependent;
              `dependent`: only the dependent is linked to a genitive pair's dependent; empty: neither
  carried_p   the smaller score of the links used
  relation_carried, carried_agree  empty (no relation is worked out for the Septuagint's pairs)
  A Septuagint genitive pair: a noun or pronoun in the genitive that GLAUx's tree hangs as an attribute (ATR) under a noun or
  pronoun, a coordination passed through.
lxx_share.tsv               per book: parts, parts linked, verb parts with a Greek verb, nominal parts with a Greek nominal,
                            noun pairs carried by pair and by dependent

Morphology: GLAUx's (the pinned store lxx-glaux). Trees: GLAUx's dependency trees (shoresh/lxx/data/glaux, 97% of the sentences
analysed automatically by GLAUx, the rest by hand). Nothing is read from BHSA, TBTA or any English text; GLAUx's English sense
and animacy attributes are not read; no model is called.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import hashlib
import json
import re
import sqlite3
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
PINS = HERE / "bridge_corpus_pins.json"
GLAUX = HERE.parents[1] / "shoresh" / "lxx" / "data" / "glaux"
LINKS = ROOT / "internal-docs" / "brenton-part-links" / "jev-v4" / "part_links.parquet"
SCORES = ROOT / "internal-docs" / "brenton-links" / "jev-v4" / "links.parquet"
LINKS_PIN = {"dataset": "bcv-commons/tanakh-lxx-part-links", "version": "v0.1", "file": "data/part_links.parquet"}
KEYS = ("book", "chapter", "verse", "i", "part")
CLS = {"N": "noun", "V": "verb", "A": "adj", "RP": "pron", "RD": "pron", "RR": "pron", "RI": "pron", "RX": "pron", "RA": "det"}
TENSE = {"P": "present", "I": "imperfect", "F": "future", "A": "aorist", "X": "perfect", "Y": "pluperfect"}
VOICE = {"A": "active", "M": "middle", "P": "passive"}
MOOD = {"I": "indicative", "S": "subjunctive", "O": "optative", "D": "imperative", "N": "infinitive", "P": "participle"}
CASE = {"N": "nominative", "G": "genitive", "D": "dative", "A": "accusative", "V": "vocative"}
VERB, NOMINAL = {"verb"}, {"noun", "pron", "adj"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def septuagint():
    """GLAUx word id -> {cls, tense, mood, voice, case, order} from the pinned store"""
    pin = json.loads(PINS.read_text(encoding="utf-8"))["stores"]["septuagint"]
    f = HERE.parent / pin["path"]
    if sha(f) != pin["sha256"]:
        raise SystemExit(f"{f} is not the pinned store {pin['tag']}")
    G = {}
    con = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
    for n, (g, pos, morph) in enumerate(con.execute(
            "select glaux_id, pos, morph from lxx_words where canonical = 1 order by book, chapter, verse, idx")):
        v = {"cls": CLS.get(pos, ""), "order": n, "tense": None, "mood": None, "voice": None, "case": None, "article": False}
        code = (morph or "").partition(".")[2]
        if pos == "V" and len(code) >= 3:
            v.update(tense=TENSE.get(code[0]), voice=VOICE.get(code[1]), mood=MOOD.get(code[2]))
        elif v["cls"] in NOMINAL | {"det"} and code:
            v["case"] = CASE.get(code[0])
        G[g] = v
    return G, pin


WORD = re.compile(r'<word id="(\d+)"')
HEAD = re.compile(r' head="(\d+)"')
REL = re.compile(r' relation="([^"]*)"')


def trees(G, stat):
    """the article flag set in G; genitive dependent -> its head (GLAUx's trees)"""
    head, rel, files = {}, {}, {}
    for f in sorted(GLAUX.glob("0527-*.xml")):
        files[f.name] = sha(f)
        for line in f.read_text(encoding="utf-8").splitlines():
            m = WORD.search(line)
            if not m:
                stat["sentences_auto" if 'analysis="auto"' in line else "sentences_manual"] += "<sentence" in line
                continue
            h, r = HEAD.search(line), REL.search(line)
            head[int(m[1])], rel[int(m[1])] = (int(h[1]) if h else None), (r[1] if r else "")
    gen = {}
    for g, v in G.items():
        h = head.get(g)
        if v["cls"] == "det" and h in G and G[h]["cls"] in NOMINAL:
            G[h]["article"] = True
            stat["articles"] += 1
            stat["articles_of_the_head's_case"] += v["case"] == G[h]["case"]
        if v["cls"] in ("noun", "pron") and v["case"] == "genitive" and rel.get(g) in ("ATR", "ATR_CO"):
            for _ in range(4):                                    # a coordinated genitive hangs under its coordinator
                if h is None or not rel.get(h, "").startswith("COORD") or rel.get(g) != "ATR_CO":
                    break
                h = head.get(h)
            if h in G and G[h]["cls"] in ("noun", "pron") and h != g:
                gen[g] = h
    stat["septuagint_genitive_pairs"] = len(gen)
    return gen, files


def links(parts, stat, links_file, scores_file):
    """MACULA part id -> [(-score, Greek order key, GLAUx word id)] for the kept links"""
    score = {(r["hebrew_part_id"], r["bre_word_id"]): r["score"] for r in pq.read_table(scores_file).to_pylist()}
    out = collections.defaultdict(dict)
    for r in pq.read_table(links_file).to_pylist():
        if not r["lxx_word_id"] or r["join_link"] not in ("same", "variant"):
            stat["link_rows_without_a_septuagint_word"] += 1
            continue
        k, g = r["hebrew_part_id"][4:16], int(r["lxx_word_id"][4:])
        if k not in parts:
            stat["link_rows_off_the_parts"] += 1
            continue
        s = score[(r["hebrew_part_id"], r["bre_word_id"])]
        out[k][g] = max(s, out[k].get(g, 0.0))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--analysis", default=str(DATA / "releases-2026-11-29" / "tanakh-analysis-v0.1"))
    ap.add_argument("--links", default=str(LINKS), help="part_links.parquet of tanakh-lxx-part-links")
    ap.add_argument("--scores", default=str(SCORES), help="links.parquet of aligner_brenton_links (the scores)")
    ap.add_argument("--links-version", default=LINKS_PIN["version"])
    a = ap.parse_args()
    links_file, scores_file = Path(a.links), Path(a.scores)
    links_pin = LINKS_PIN | {"version": a.links_version}
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; give a folder that does not exist yet")
    stat = collections.Counter()
    W = pq.read_table(Path(a.analysis) / "hbo" / "words.parquet", columns=[*KEYS, "macula_id", "class", "form"]).to_pylist()
    parts = {r["macula_id"]: r for r in W}
    G, pin = septuagint()
    gen, tree_files = trees(G, stat)
    L = links(parts, stat, links_file, scores_file)

    def best(k, want, field):
        for g in sorted(L.get(k, ()), key=lambda g: (-L[k][g], G[g]["order"])):
            if G[g]["cls"] in want and G[g][field] is not None:
                return G[g], L[k][g]
        return None, None

    book = collections.defaultdict(collections.Counter)
    rows, forms = [], collections.defaultdict(collections.Counter)
    for r in W:
        k, c, b = r["macula_id"], r["class"], book[r["book"]]
        b["parts"] += 1
        b["linked"] += k in L
        b["verb_parts"] += c in VERB
        b["nominal_parts"] += c in NOMINAL
        if k not in L:
            continue
        row = {x: r[x] for x in KEYS} | {"macula_id": k}
        v, p = best(k, VERB, "tense") if c in VERB else (None, None)
        row.update(grc_tense=v and v["tense"], grc_mood=v and v["mood"], grc_voice=v and v["voice"], verb_p=p)
        if v:
            b["verb_carried"] += 1
            forms[r["form"] or "-"][f"{v['tense']} {v['mood']}"] += 1
        v, p = best(k, NOMINAL, "case") if c in NOMINAL else (None, None)
        row.update(grc_case=v and v["case"], grc_article=None if v is None else v["article"], nominal_p=p)
        b["nominal_carried"] += v is not None
        if row["grc_tense"] is not None or row["grc_case"] is not None:
            rows.append(row)

    pairs = []
    for r in csv.DictReader(open(DATA / "noun-relations" / "pairs.tsv", encoding="utf-8"), delimiter="\t"):
        if r["corpus"] != "hbo":
            continue
        d, h = parts[r["dependent"]], parts[r["head"]]
        if tuple(d[x] for x in KEYS[:3]) != tuple(h[x] for x in KEYS[:3]):
            raise SystemExit(f"pair {r['head']} {r['dependent']}: head in another verse")
        by, p = None, None
        ld, lh = L.get(r["dependent"], {}), L.get(r["head"], {})
        both = [min(ld[g], lh[gen[g]]) for g in ld if g in gen and gen[g] in lh]
        alone = [ld[g] for g in ld if g in gen]
        if both:
            by, p = "pair", max(both)
        elif alone:
            by, p = "dependent", max(alone)
        b = book[d["book"]]
        b["pairs"] += 1
        b["pairs_by_" + (by or "none")] += 1
        pairs.append({x: d[x] for x in KEYS} | {
            "macula_id": r["dependent"], "head_i": h["i"], "head_part": h["part"], "head_macula_id": r["head"], "form": r["form"],
            "relation": r["relation"], "relation_basis": "rule", "animacy": r["animacy"], "relation_carried": None,
            "carried_p": p, "carried_by": by, "carried_agree": None})
    order = {k: j for j, k in enumerate(parts)}
    pairs.sort(key=lambda r: order[r["macula_id"]])
    if len({r["macula_id"] for r in pairs}) != len(pairs):
        raise SystemExit("a dependent with two heads")

    (out / "hbo").mkdir(parents=True)
    key = [("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
           ("macula_id", pa.string())]
    pq.write_table(pa.Table.from_pylist(rows, schema=pa.schema(key + [
        ("grc_tense", pa.string()), ("grc_mood", pa.string()), ("grc_voice", pa.string()), ("verb_p", pa.float32()),
        ("grc_case", pa.string()), ("grc_article", pa.bool_()), ("nominal_p", pa.float32())])), out / "hbo" / "greek_carried.parquet")
    pq.write_table(pa.Table.from_pylist(pairs, schema=pa.schema(key + [
        ("head_i", pa.int16()), ("head_part", pa.int8()), ("head_macula_id", pa.string()), ("form", pa.string()),
        ("relation", pa.string()), ("relation_basis", pa.string()), ("animacy", pa.string()), ("relation_carried", pa.string()),
        ("carried_p", pa.float32()), ("carried_by", pa.string()), ("carried_agree", pa.bool_())])),
        out / "hbo" / "noun_relations.parquet")
    cols = ("parts", "linked", "verb_parts", "verb_carried", "nominal_parts", "nominal_carried", "pairs", "pairs_by_pair",
            "pairs_by_dependent")
    with (out / "lxx_share.tsv").open("w", encoding="utf-8") as f:
        f.write("book\t" + "\t".join(cols) + "\tlinked_share\tverb_share\tnominal_share\tpair_share\n")
        for bk in dict.fromkeys(r["book"] for r in W):
            b = book[bk]
            sh = [b["linked"] / b["parts"], b["verb_carried"] / max(1, b["verb_parts"]),
                  b["nominal_carried"] / max(1, b["nominal_parts"]), b["pairs_by_pair"] / max(1, b["pairs"])]
            f.write(bk + "\t" + "\t".join(str(b[c]) for c in cols) + "\t" + "\t".join(f"{x:.3f}" for x in sh) + "\n")
    tot = collections.Counter()
    for b in book.values():
        tot.update(b)
    code = subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    build = {"schema": 1, "built": datetime.date.today().isoformat(), "code": code,
             "inputs": {"analysis": str(Path(a.analysis).resolve().relative_to(ROOT)),
                        "analysis_words_sha256": sha(Path(a.analysis) / "hbo" / "words.parquet"),
                        "links": links_pin | {"sha256": sha(links_file)}, "link_scores_sha256": sha(scores_file),
                        "septuagint": {"tag": pin["tag"], "sha256": pin["sha256"]},
                        "glaux_trees": {"files": len(tree_files),
                                        "sha256_of_sums": hashlib.sha256(json.dumps(tree_files, sort_keys=True).encode()).hexdigest()},
                        "noun_relations_pairs_sha256": sha(DATA / "noun-relations" / "pairs.tsv")},
             "counts": {"greek_carried_rows": len(rows), "grc_tense": sum(r["grc_tense"] is not None for r in rows),
                        "grc_case": sum(r["grc_case"] is not None for r in rows),
                        "grc_article_true": sum(bool(r["grc_article"]) for r in rows),
                        "noun_pairs": len(pairs), **{k: v for k, v in tot.items()}, **dict(stat)},
             "values": {f: dict(collections.Counter(r[f] for r in rows if r[f] is not None).most_common())
                        for f in ("grc_tense", "grc_mood", "grc_voice", "grc_case")},
             "hebrew_form_to_greek": {f: {"verbs": sum(c.values()), "top": [[k, round(n / sum(c.values()), 3)] for k, n in c.most_common(3)]}
                                      for f, c in sorted(forms.items())},
             "not_read": ["BHSA", "TBTA", "English text", "GLAUx sense and animacy"]}
    (out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: build[k] for k in ("counts", "values", "hebrew_form_to_greek")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
