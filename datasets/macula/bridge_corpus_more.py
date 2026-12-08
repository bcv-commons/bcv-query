"""Three more layers in the bridge corpus: word-parts, hebrew-phrase-types-model and passage-facts.

word-parts (CC BY 4.0)   v1.1: on Greek NT words and on the Tanakh's word parts (which the release cuts further, below the base
                         unit): wp_cut (cut into its parts, `ἐ|γέννησ|εν`, `רֵאשִׁי|ת`), wp_kinds (the parts' kinds in order,
                         `augment|stem|ending`) and wp_part_features (each part's features in order, `|`-joined); on Greek words
                         also wp_basis (which source gave the stem) and wp_flags. Until v0.3 of the corpus (word-parts v0.1) a
                         Hebrew word part had one kind (wp_kind, wp_features) and a Greek word an inflection group (wp_group):
                         the release has neither any more.
hebrew-phrase-types-model (CC BY 4.0, model-made)
                         the type of a Hebrew prepositional phrase, on the argument-roles phrase with the same first and last word:
                         m_pt_label, m_pt_group, m_pt_basis (jev / opus / jev+opus), m_pt_confidence (Jev's, 0 to 100). A phrase of
                         the layer with no such phrase gets a phrase unit of its own (counted), with no ar_ features.
passage-facts (CC BY-SA 4.0)
                         a `fact` unit per fact, over its words from `first` to `last`: pf_id, pf_kind, pf_value, pf_basis, pf_precision,
                         pf_src (the sources, `+`-joined), pf_lic, and the plain values of a fact (level, quote, found, speaker,
                         speaker_by, speaker_id, speaker_name, divine, tn_id; from v0.3.5 of the release also the speaker's number
                         and gender, head, accent, layout, unit, scope, share, read, from_part, fit, and `to`, the passage a link
                         fact points to) under pf_; edges pf_of, pf_verb and pf_parent between facts.
                         Word lists (at, lines, halves, letters, marked_by, the references), the page addresses and the notes
                         (English) are left to the release.
"""
from __future__ import annotations

import collections
import json

from macula.build_bridge_corpus import folder, pins, table, value

FACT_VALUES = ("level", "quote", "found", "speaker", "speaker_by", "speaker_id", "speaker_name", "divine", "tn_id",
               "speaker_number", "speaker_gender", "speaker_name_number", "speaker_name_gender", "head", "accent", "layout", "unit", "scope",
               "share", "read", "from_part", "fit", "to")


def tsv(name: str, path: str):
    with (folder(name, pins()["layers"][name]) / path).open(encoding="utf-8") as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            yield dict(zip(head, line.rstrip("\n").split("\t")))


def add_word_parts(c) -> None:
    """word-parts v1.1: its parts lie below the base unit in both languages (a Greek word, a MACULA Hebrew part), so they are features"""
    st = collections.Counter()
    for lang, path, key in (("Greek", "greek/parts.tsv", "word_id"), ("Hebrew", "hebrew/parts.tsv", "macula_id")):
        parts = collections.defaultdict(list)
        for r in tsv("word-parts", path):
            parts[r[key]].append((int(r["n"]), r["text"], r["kind"], r["features"]))
        for k, ps in parts.items():
            s = c.slot.get(k)
            st[f"{lang} units"] += 1
            st[f"{lang} parts"] += len(ps)
            if s is None:
                continue
            st[f"{lang} units placed"] += 1
            ps.sort()
            c.set("wp_cut", s, "|".join(t for _, t, _, _ in ps), "word-parts")
            c.set("wp_kinds", s, "|".join(k_ for _, _, k_, _ in ps), "word-parts")
            if any(f for *_, f in ps):
                c.set("wp_part_features", s, "|".join(f for *_, f in ps), "word-parts")
    for r in tsv("word-parts", "greek/words.tsv"):
        s = c.slot.get(r["word_id"])
        st["Greek words"] += 1
        if s is None:
            continue
        st["Greek words placed"] += 1
        st["Greek words whose cut is not their parts"] += c.F["wp_cut"].get(s) != r["cut"]
        for col in ("basis", "flags"):
            c.set(f"wp_{col}", s, r[col], "word-parts")
    c.report["layers"]["word-parts"] = dict(st)


def add_phrase_types(c) -> None:
    st = collections.Counter()
    key_of = {s: k for k, s in c.slot.items() if len(k) == 12 and k[:2] < "40"}
    span = {}
    for i, sl in enumerate(c.nodes["phrase"]):
        if min(sl) in key_of:
            span.setdefault((key_of[min(sl)], key_of[max(sl)]), ("phrase", i))
    for r in table("hebrew-phrase-types-model", "data/hebrew_phrase_types.parquet"):
        st["rows"] += 1
        first, last = r["phrase_key"].split(":")[0].split("-")
        h = span.get((first, last))
        if h is None and first in c.slot and last in c.slot:
            h = c.node("phrase", range(c.slot[first], c.slot[last] + 1))
            st["phrases of their own"] += 1
        if h is None:
            st["not placed"] += 1
            continue
        st["on an argument-roles phrase"] += (first, last) in span
        for col, name in (("label", "m_pt_label"), ("group", "m_pt_group"), ("basis", "m_pt_basis")):
            c.set(name, h, r[col], "hebrew-phrase-types-model")
        if r["jev_confidence"] is not None:
            c.set("m_pt_confidence", h, value(r["jev_confidence"]), "hebrew-phrase-types-model")
    c.report["layers"]["hebrew-phrase-types-model"] = dict(st)


def add_passage_facts(c) -> None:
    st = collections.Counter()
    root = folder("passage-facts", pins()["layers"]["passage-facts"])
    rows = [json.loads(line) for f in sorted((root / "data").glob("*.jsonl")) for line in f.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        st["facts"] += 1
        a, b = c.slot.get(r["first"]), c.slot.get(r["last"])
        if a is None or b is None or b < a:
            st["not placed"] += 1
            continue
        h = c.node("fact", range(a, b + 1), r["id"])
        for col in ("id", "kind", "value", "basis", "precision", "lic") + FACT_VALUES:
            if col in r:
                c.set(f"pf_{col}", h, value(r[col]), "passage-facts")
        c.set("pf_src", h, "+".join(r["src"]), "passage-facts")
        st[f"kind {r['kind']}"] += 1
    for r in rows:
        for col in ("of", "verb", "parent"):
            if r.get(col):
                st[f"pf_{col} edges"] += c.edge(f"pf_{col}", c.at["fact"].get(r["id"]), c.at["fact"].get(r[col]), None, "passage-facts")
    c.report["layers"]["passage-facts"] = dict(st)


def add_more(c) -> None:
    add_word_parts(c)
    add_phrase_types(c)
    add_passage_facts(c)
