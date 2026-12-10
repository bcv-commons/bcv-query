"""Speaker and addressee per clause segment of the Hebrew New Testaments (request 40, row 3).

The values are carried, not made: the source-examples build k1 (format 1.9) gives each Hebrew NT word the Greek clause's
quotation, speaker and addressee through lexeme-aligner's word links (basis `linked`), and separately the values of the
reviewed speaker layers that a language model made (`*_model`, basis `model`). This step puts them on the clause segments of
hebrew-nt-analysis: a segment takes the value most of its linked words have (`speech_share` = their share among the
segment's words with a k1 clause). Speakers and addressees are entity ids (`person:…`, `deity:…`, `group:…`, as k1's
`who`); `entities.parquet` gives each id its kind, its Hebrew type word and name where k1 has one.

The addressee, from v0.6, comes from the addressees layer itself (data/addressees/quotations.tsv, its Greek quotation, by the
quotation id), not from k1's copy of it: the layer was mended on 2026-11-26 (a plural hearer is no longer one of its members;
the second-person rule counts the words of the speech's own number). `addressee` is its entity (empty where the layer names
the hearer only by a word, or by a key term or place), `addressee_basis` how it was found (`inquit`, `second_person`, `turn`, empty), `addressee_member`
the person an entity lookup gave a plural hearer (kept apart). The layer's ACAI ids are coded as k1 codes them
(`examples_people.ent_key`: kind + a SHA-1 prefix of the ACAI id), so no English name reaches the data; an entity that k1's
edition tables lack gets a row in `entities.parquet` with its kind's Hebrew type word and no name (`ent_basis` `layer`).

Speech inside speech (from v0.10; `--layout DIR`, the Greek clause layout): k1 was built when the Greek layer had one level
only, so a parable's people, a cited psalm, an angel whose words Paul reports all carried the outer quotation and its speaker.
Where the layout now has a Greek clause in a quotation inside another (`quotation_level` 2 and deeper; most of the clause's
words), the Hebrew clause linked to it (k1 `from_clause`) takes that quotation: `quote` its id, `speaker` the entity of its
own speaker's character where it has one (else empty: the speaker is not the outer one), and the addressee and its number
from that quotation's own row of the addressees layer. `quote_level` says how deep (1: a quotation of the speaker data),
`quote_around` the quotation around it.

From v0.12 two things more are taken from the layout. (1) A quotation the layout has joined to the one before it (a review
row of field `continues`: the speaker data had cut one speech in two, Acts 22:3-21, Revelation 1:17-3:22) is known to k1 under
its old id and with the old speaker; its clauses take the joined quotation and its speaker, and so do the clauses of the
words between the two parts, which k1 has in no quotation. (2) A segment whose words divide between a quotation and one
inside it had no row where neither had more words than the narration beside them (John 19:21, the inquit of the chief
priests' own words inside what they say to Pilate). Such a segment belongs to the quotation whose words, with those of the
quotations inside it, are more than the narration's: the innermost such one (`speech_share` then counts them together).

From v0.13 a segment with as many words in one quotation as in another (לֹא תִּרְצָח: the particle's clause derived from the
words before it, the verb linked to Μὴ φονεύσῃς) no longer goes to the one that happens to come first: the quotation more of
whose words have a Greek link of their own takes it, then the one that stands deeper (60 segments in the two editions, all
but one to the quotation inside; Acts 22:19 segment 2 the same in both now). A tie between a quotation and the narration is as
before. And the other way round from v0.12's join: a quotation k1 has as one and the layout now as two (two turns the speaker
data gives one label, with ὁ δέ between them: Acts 9:5, 9:10-11, 19:2, 25:22, Luke 7:40; two citations with πρὸς δὲ τὸν Υἱόν
between, Hebrews 1:7-8) gives its clauses to the later quotation where most of the Greek clause's words stand in it.

The addressee's number:
  - `addressee_number_form`: the Hebrew segment's own second-person verbs and pronouns (hebrew-nt-analysis
    `features.parquet`), `singular` or `plural` where they all agree, `mixed` where not, empty where there are none;
  - `addressee_number_layer` (+ `_basis`): the layer's number for the whole quotation: `second_person` (most of the Greek
    quotation's second-person words), `inquit_word` (the word that names the hearer), `entity` (the entity's kind);
  - `addressee_number`: the form where it is singular or plural (basis `form`), else the layer's (its basis);
    `addressee_number_agree`: layer against form, where both are given.

  cd datasets && ../shoresh/.venv/bin/python -I macula/hebrew_nt_speech.py --analysis DIR --features DIR --k1 DIR --addressees TSV
      --entities TSV --out OUT [--layout DIR]

Writes OUT/<edition>/speech.parquet (one row per clause segment that has a quotation, strict or model; keys book,
chapter, verse, seg), OUT/<edition>/entities.parquet and OUT/build.json.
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

FIELDS = ("quote", "speaker", "addressee")
HEARERS = ("person", "deity", "group", "fauna", "flora", "realia")         # the kinds k1's addressees have


def majority(vals, linked=None, level=None):
    """(value, share) of the commonest non-empty value among vals (None = no clause); empty values count against. Where two
    quotations have as many words each (`linked` and `level` given): the one more of whose words have a link of their own to
    a Greek word (and not a clause derived from their neighbours), then the one that stands deeper, then the first; as many
    words in a quotation as in none stays with the first of the two, as before"""
    known = [v for v in vals if v is not None]
    if not known:
        return None, None
    c = collections.Counter(known)
    v, n = c.most_common(1)[0]
    if linked is not None and sum(1 for k in c.values() if k == n) > 1 and all(x for x in c if c[x] == n):
        own = collections.Counter(x for x, l in zip(vals, linked) if x is not None and l)
        v = max((x for x in c if c[x] == n), key=lambda x: (own[x], level(x) if level else 0, -known.index(x)))
    return (v or None), round(n / len(known), 3)


def ent_key(acai: str, kind: str) -> str:
    """as examples_people.ent_key (k1's coding of an ACAI id)"""
    return f"{kind}:e{hashlib.sha1(acai.encode('utf-8')).hexdigest()[:10]}"


def inner_quotations(layout: Path, k1: Path) -> tuple[dict[str, str], dict[str, dict], dict[str, str], dict[str, dict], dict[str, str], set]:
    """Greek k1 clause -> the quotation inside another that most of its words stand in (the Greek layout); and per such
    quotation its level, the quotation around it and its speaker's character id. Then, for the quotations the layout has
    joined: Greek k1 clause -> the quotation of the speaker data (level 1) most of its words stand in or under, each such
    quotation's speaker's character id, and Greek word -> the level-1 quotation it stands in or under; and the Greek k1
    clauses most of whose words stand in no quotation (narration in the layout)."""
    word_q, info, word_top, tops, around = {}, {}, {}, {}, {}
    rows = []
    for f in sorted((layout / "clauses").glob("*/*.jsonl")):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if not r["quotation"]:
                    continue
                rows.append(r)
                around[r["quotation"]] = r.get("quotation_parent")
                if (r.get("quotation_level") or 0) > 1:
                    for w in r["words"]:
                        word_q[w] = r["quotation"]
                    info[r["quotation"]] = {"level": r["quotation_level"], "around": r["quotation_parent"], "speaker_id": r["speaker_id"] or ""}
                else:
                    tops[r["quotation"]] = {"speaker_id": r["speaker_id"] or ""}
    top = lambda q: top(around[q]) if around.get(q) else q   # noqa: E731
    for r in rows:
        for w in r["words"]:
            word_top[w] = top(r["quotation"])
    per, per_top = collections.defaultdict(list), collections.defaultdict(list)
    for w in pq.read_table(k1 / "grc" / "words.parquet", columns=["id", "clause"]).to_pylist():
        if w["clause"]:
            per[w["clause"]].append(word_q.get(w["id"].lstrip("n")))
            per_top[w["clause"]].append(word_top.get(w["id"].lstrip("n")))
    out, out_top, narr = {}, {}, set()
    for c, qs in per.items():
        v, n = collections.Counter(qs).most_common(1)[0]
        if v is not None and n * 2 > len(qs):
            out[c] = v
        v, n = collections.Counter(per_top[c]).most_common(1)[0]
        if v is not None and n * 2 > len(qs):
            out_top[c] = v
        elif v is None and n * 2 > len(qs):
            narr.add(c)
    return out, info, out_top, tops, word_top, narr


def with_inner(vals: list, around) -> tuple[str | None, float | None]:
    """for a segment where no quotation has the most words: the innermost quotation whose words, with those of the quotations
    inside it, are more than the narration's, and that share; (None, None) where there is none"""
    known = [v for v in vals if v is not None]
    own = collections.Counter(known)
    fold: collections.Counter = collections.Counter()
    for v, n in own.items():
        seen: set = set()
        while v and v not in seen:
            fold[v] += n
            seen.add(v)
            v = around(v)

    def chain(q: str) -> list[str]:                                 # q and the quotations around it, innermost first
        out = [q]
        while around(out[-1]) and around(out[-1]) not in out:
            out.append(around(out[-1]))
        return out
    tops = [q for q in fold if len(chain(q)) == 1]
    if not tops:
        return None, None
    top = max(tops, key=lambda q: (fold[q], q))
    if fold[top] <= own[""]:
        return None, None
    best = max((q for q in fold if chain(q)[-1] == top and fold[q] > own[""]), key=lambda q: (len(chain(q)), fold[q], q))
    return best, round(fold[best] / len(known), 3)


def run(analysis: Path, features: Path, k1: Path, addressees: Path, acai_entities: Path, out: Path, layout: Path | None = None) -> None:
    build = {"k1": str(k1.name), "addressees": str(addressees.name), "layout": str(layout.name) if layout else None, "editions": {}}
    inner, inner_info, top_clause, tops, word_top, narration = inner_quotations(layout, k1) if layout else ({}, {}, {}, {}, {}, set())
    top = lambda q: top(inner_info[q]["around"]) if q in inner_info else q   # noqa: E731
    around = lambda v: ("q:" + inner_info[v[2:]]["around"]) if v and v[2:] in inner_info else None   # noqa: E731
    char_ent = {}
    if layout:
        with open(acai_entities.parent / "characters.tsv", encoding="utf-8") as fh:
            char_ent = {r["character"]: r["entity"] for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t")}
    with open(addressees, encoding="utf-8") as fh:
        layer = {"q:" + r["quote"]: r for r in csv.DictReader(fh, delimiter="\t") if r["corpus"] == "grc"}
    with open(acai_entities, encoding="utf-8") as fh:
        kind_of = {r["entity"]: r["type"] for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t")}
    code = lambda a: ent_key(a, kind_of[a]) if a in kind_of else None   # noqa: E731
    for ed in ("heb_scg", "heb_mod"):
        words = pq.read_table(k1 / ed / "words.parquet", columns=["book", "chapter", "verse", "w", "clause", "clause_basis"]).to_pylist()
        clauses = {c["clause"]: c for c in pq.read_table(k1 / ed / "clauses.parquet",
                   columns=["clause", *FIELDS, "speech_basis", "from_clause", *(f + "_model" for f in FIELDS)]).to_pylist()}
        n = collections.Counter()
        joined = {}                                                 # a k1 quotation the layout has joined to the one before it
        for c in clauses.values():
            q = (c["quote"] or "")[2:]
            if layout and q and q not in tops and q not in inner_info and q in word_top:
                joined[q] = word_top[q]
        grown = set(joined.values())
        k1_quotes = {(c["quote"] or "")[2:] for c in clauses.values()}
        split: collections.Counter = collections.Counter()
        for c in clauses.values():
            q, t = (c["quote"] or "")[2:], top_clause.get(c["from_clause"] or "")
            if q in joined or (not q and t in grown):
                n["clauses_of_a_joined_quotation" if q else "clauses_between_the_parts_of_a_joined_quotation"] += 1
                t = joined.get(q, t)
                e = char_ent.get(tops[t]["speaker_id"], "")
                c["quote"], c["speaker"], c["speech_basis"] = "q:" + t, (code(e) if e else None), "linked"
            elif layout and q in tops and t in tops and t != q and t > q and t not in k1_quotes:
                # the other way: a quotation k1 has as one and the layout as two (two turns the speaker data gives one label,
                # ὁ δέ between them: Acts 9:5, Hebrews 1:7-8); the clause takes the later one and its speaker
                n["clauses_of_a_quotation_the_layout_divides"] += 1
                split[t] += 1
                e = char_ent.get(tops[t]["speaker_id"], "")
                c["quote"], c["speaker"], c["speech_basis"] = "q:" + t, (code(e) if e else None), "linked"
        if layout:                                                  # from v0.21: the layout decides every linked clause's quotation
            for c in clauses.values():                              # (k1 was built on the speaker data of 2026-11-24: the 25 speeches
                if not c["from_clause"]:                            # it lost at one end and the spans mended on 2026-12-10 are not in it)
                    continue
                q, t = (c["quote"] or "")[2:], top_clause.get(c["from_clause"])
                if t and t != q:
                    e = char_ent.get(tops[t]["speaker_id"], "")
                    c["quote"], c["speaker"], c["speech_basis"] = "q:" + t, (code(e) if e else None), "linked"
                    n["clauses_given_the_layout_quotation" if q else "clauses_from_narration_into_a_layout_quotation"] += 1
                elif not t and q and c["from_clause"] in narration:
                    c["quote"], c["speaker"], c["speech_basis"] = None, None, None
                    n["clauses_the_layout_has_in_narration"] += 1
        for c in clauses.values():                                  # speech inside speech: the layout's quotation, not k1's
            q = inner.get(c["from_clause"] or "")
            if q is None or not c["quote"]:
                continue
            if c["quote"] != "q:" + top(q):
                n["inner_quotation_not_in_k1_quotation"] += 1
                continue
            e = char_ent.get(inner_info[q]["speaker_id"], "")
            c["quote"], c["speaker"] = "q:" + q, (code(e) if e else None)
            n["clauses_in_inner_quotation"] += 1
        per_word, own_link = {}, set()
        for w in words:
            c = clauses.get(w["clause"]) if w["clause"] else None
            if c is not None:
                per_word[(w["book"], w["chapter"], w["verse"], w["w"] - 1)] = c
                if w["clause_basis"] == "linked":
                    own_link.add((w["book"], w["chapter"], w["verse"], w["w"] - 1))
        level = lambda q: (inner_info[q[2:]]["level"] if q[2:] in inner_info else 1) if q else 0   # noqa: E731
        second = collections.defaultdict(list)                 # word -> numbers of its second-person parts
        for r in pq.read_table(features / ed / "features.parquet", columns=["book", "chapter", "verse", "i", "person", "number"]).to_pylist():
            if r["person"] == "second" and r["number"] in ("singular", "plural"):
                second[(r["book"], r["chapter"], r["verse"], r["i"])].append(r["number"])
        rows = []
        for s in pq.read_table(analysis / ed / "clauses.parquet", columns=["book", "chapter", "verse", "seg", "first_i", "last_i"]).to_pylist():
            ws = [(s["book"], s["chapter"], s["verse"], i) for i in range(s["first_i"], s["last_i"] + 1)]
            cs = [per_word.get(w) for w in ws]
            row = {k: s[k] for k in ("book", "chapter", "verse", "seg")}
            together = False
            for f in FIELDS:
                row[f], sh = majority([None if c is None else (c[f] or "") for c in cs])
                if f == "quote":
                    if layout:                                      # as many words in one quotation as in another
                        was = row[f]
                        row[f], sh = majority([None if c is None else (c[f] or "") for c in cs], [w in own_link for w in ws], level)
                        if row[f] != was:
                            together = bool(row[f])
                            n["segments_evenly_divided_decided_by_the_linked_words"] += 1
                    row["speech_share"] = sh
                    if not row[f] and layout:                       # divided between a quotation and one inside it
                        row[f], both = with_inner([None if c is None else (c[f] or "") for c in cs], around)
                        if row[f]:
                            row["speech_share"], together = both, True
                            n["segments_by_a_quotation_and_those_inside_it_together"] += 1
                elif together and f == "speaker":                   # the speaker of that quotation's own words in the segment
                    row[f], _ = majority([(c[f] or "") for c in cs if c is not None and c["quote"] == row["quote"]])
                row[f + "_model"], _ = majority([None if c is None or c[f + "_model"] is None else c[f + "_model"] for c in cs])
            if not row["quote"] and not row["quote_model"]:
                continue
            row["speech_basis"] = "linked" if row["quote"] else ""
            qi = inner_info.get((row["quote"] or "")[2:])
            row["quote_level"] = (qi["level"] if qi else 1) if row["quote"] else None
            row["quote_around"] = ("q:" + qi["around"]) if qi else None
            n["segments_in_inner_quotation"] += bool(qi)
            L = layer.get(row["quote"] or "", {})
            old = row["addressee"]
            a = L.get("addressee", "")
            if a.split(":")[0] not in HEARERS:                       # a key term or a place is not a hearer (k1 kept none)
                a = ""
            row["addressee"] = code(a) if a else None
            row["addressee_basis"] = L.get("basis", "") if a else ""
            row["addressee_member"] = code(L["member_of_plural"]) if L.get("member_of_plural") else ""
            if row["quote"] and old != row["addressee"]:
                n["addressee_changed_by_layer"] += 1
            row["addressee_number_layer"], row["addressee_number_layer_basis"] = L.get("number", ""), L.get("number_basis", "")
            nums = {x for w in ws for x in second.get(w, [])}
            row["addressee_number_form"] = "" if not nums else (nums.pop() if len(nums) == 1 else "mixed")
            if row["addressee_number_form"] in ("singular", "plural"):
                row["addressee_number"], row["addressee_number_basis"] = row["addressee_number_form"], "form"
            else:
                row["addressee_number"], row["addressee_number_basis"] = row["addressee_number_layer"], row["addressee_number_layer_basis"]
            both = row["addressee_number_layer"] and row["addressee_number_form"] in ("singular", "plural")
            row["addressee_number_agree"] = (row["addressee_number_layer"] == row["addressee_number_form"]) if both else None
            if both:
                n["number_both"] += 1
                n["number_agree"] += row["addressee_number_agree"]
            for f in FIELDS:
                n[f] += bool(row[f]); n[f + "_model"] += bool(row[f + "_model"])
            n["addressee_number"] += bool(row["addressee_number"]); n["addressee_number_form"] += row["addressee_number_form"] in ("singular", "plural")
            rows.append(row)
        n["segments"] = len(rows)
        cols = [("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("seg", pa.int16()),
                ("quote", pa.string()), ("quote_level", pa.int8()), ("quote_around", pa.string()),
                ("speaker", pa.string()), ("addressee", pa.string()), ("speech_basis", pa.string()),
                ("speech_share", pa.float32()), ("addressee_number", pa.string()), ("addressee_number_basis", pa.string()),
                ("addressee_number_form", pa.string()), ("addressee_number_layer", pa.string()), ("addressee_number_layer_basis", pa.string()),
                ("addressee_number_agree", pa.bool_()), ("addressee_basis", pa.string()), ("addressee_member", pa.string()),
                ("quote_model", pa.string()), ("speaker_model", pa.string()),
                ("addressee_model", pa.string())]
        (out / ed).mkdir(parents=True, exist_ok=True)
        fp = out / ed / "speech.parquet"
        pq.write_table(pa.Table.from_pylist(rows, schema=pa.schema(cols)), fp, compression="zstd")
        used = {r[f] for r in rows for f in ("speaker", "addressee", "addressee_member", "speaker_model", "addressee_model") if r[f]}
        ents = []
        with open(k1 / ed / "participants.tsv", encoding="utf-8") as fh:
            for e in csv.DictReader(fh, delimiter="\t"):
                ents.append({"ent": e["ent"], "kind": e["ent"].split(":")[0], "type": e["type"], "name": e["name"] or "",
                             "name_basis": e["name_basis"] or "", "ent_basis": e["ent_basis"] or ""})
        word = {}
        for e in ents:
            word.setdefault(e["kind"], e["type"])
        for x in sorted(used - {e["ent"] for e in ents}):
            ents.append({"ent": x, "kind": x.split(":")[0], "type": word.get(x.split(":")[0], ""), "name": "", "name_basis": "",
                         "ent_basis": "layer"})
        missing = used - {e["ent"] for e in ents}
        ef = out / ed / "entities.parquet"
        pq.write_table(pa.Table.from_pylist(ents, schema=pa.schema([(c, pa.string()) for c in
                       ("ent", "kind", "type", "name", "name_basis", "ent_basis")])), ef, compression="zstd")
        print(f"[hebrew_nt_speech] {ed}: quotations the layout divides, clauses of the later part: {dict(sorted(split.items()))}")
        build["editions"][ed] = {"counts": dict(sorted(n.items())), "entities": len(ents), "ids_not_in_entities": sorted(missing)[:20],
                                 "number_agree_share": round(n["number_agree"] / max(1, n["number_both"]), 4),
                                 "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (fp, ef)}}
        print(f"[hebrew_nt_speech] {ed}: {dict(sorted(n.items()))}; entities {len(ents)}, ids missing {len(missing)}")
    (out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--analysis", type=Path, required=True)
    ap.add_argument("--features", type=Path, required=True)
    ap.add_argument("--k1", type=Path, required=True)
    ap.add_argument("--addressees", type=Path, required=True)
    ap.add_argument("--entities", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--layout", type=Path, help="the Greek clause layout: its quotations inside quotations are taken (v0.10)")
    a = ap.parse_args()
    run(a.analysis, a.features, a.k1, a.addressees, a.entities, a.out, a.layout)


if __name__ == "__main__":
    main()
