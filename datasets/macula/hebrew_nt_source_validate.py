"""Validate a hebrew-nt-source package: python -I validate.py PACKAGE_DIR  (needs pyarrow). Prints each check and ALL PASS."""
import collections
import csv
import hashlib
import re
import sys
import unicodedata as ud
from pathlib import Path

import pyarrow.parquet as pq

csv.field_size_limit(sys.maxsize)
D = Path(sys.argv[1])
ED = None
fails = []


def check(name, ok, detail=""):
    name = f"{ED}: {name}" if ED else name
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def letters(s):
    out = []
    for ch in ud.normalize("NFD", s):
        if out and ud.combining(ch):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def tsv(p):
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


lines = (D / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
bad = [n for h, n in (l.split("  ", 1) for l in lines) if hashlib.sha256((D / n).read_bytes()).hexdigest() != h]
listed = {l.split("  ", 1)[1] for l in lines}
present = {p.relative_to(D).as_posix() for p in D.rglob("*") if p.is_file() and p.name != "SHA256SUMS"}
check("SHA256SUMS: every file listed and matching", not bad and listed == present, f"bad {bad[:5]}, unlisted {sorted(present - listed)[:5]}")

PREFIX = {"heb_scg": "scg", "heb_mod": "del"}
EDS = [e for e in PREFIX if (D / e / "words.parquet").exists()]
check("at least one edition", bool(EDS))
for ED in EDS:
    E, PX = D / ED, PREFIX[ED]
    W = pq.read_table(E / "words.parquet").to_pylist()
    P = pq.read_table(E / "parts.parquet").to_pylist()
    ids = [w["id"] for w in W]
    check("words: ids unique", len(ids) == len(set(ids)))
    check(f"words: id shape {PX}:BBCCCVVVWWW", all(re.fullmatch(PX + r":\d{11}", i) for i in ids))
    check("words: id = chapter, verse, position + 1", all(w["id"][6:9] == f"{w['chapter']:03d}" and w["id"][9:12] == f"{w['verse']:03d}"
                                                         and int(w["id"][12:]) == w["position"] + 1 for w in W))
    if "lexeme_basis" in W[0]:   # v0.4
        LB = {"tagger", "tanakh_lemma", "nt_plural", "new"}
        check("lexeme_basis: one of tagger, tanakh_lemma, nt_plural, new, on every word and part",
              all(w["lexeme_basis"] in LB for w in W) and all(p["lexeme_basis"] in LB for p in P))
        check("lexeme_basis: new exactly on minted keys", all((p["lexeme_basis"] == "new") == p["lexeme"].startswith("hbo:new-") for p in P))
    check("words: reading order", ids == sorted(ids))
    check("words: no verse-number token", all(w["class"] != "verse-number" for w in W))
    check("words: 27 books", len({w["book"] for w in W}) == 27)
    LEX = re.compile(r"hbo:(\d{4}[a-z]?|new-\d+)")
    check("words: lexeme shape", all(w["lexeme"] and LEX.fullmatch(w["lexeme"]) for w in W),
          str([w["id"] for w in W if not (w["lexeme"] and LEX.fullmatch(w["lexeme"]))][:5]))
    check("words: is_content = the carrier is a noun, verb or adjective", all(w["is_content"] == int(w["class"] in ("noun", "verb", "adj")) for w in W))

    l1 = [p for p in P if p["level"] == 1]
    if (E / "split.parquet").exists():
        S = pq.read_table(E / "split.parquet").to_pylist()
        by_w = collections.defaultdict(list)
        for p in l1:
            by_w[p["word_id"]].append(p["text"])
        sp = collections.defaultdict(list)
        for r in sorted(S, key=lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"])):
            if r["class"] != "verse-number":
                sp[(r["book"], r["chapter"], r["verse"], r["i"])].append(r["text"])
        wpos = {(w["book"], w["chapter"], w["verse"], w["position"]): w["id"] for w in W}
        check("split: every word of the split is a word of words.parquet, and back", set(sp) == set(wpos))
        check("split: the parts of each word are its level-1 parts, in order", all(sp[k] == by_w[wpos[k]] for k in sp))
        check("split: token on every row, source macula | model | rule | empty on verse-number rows",
              all(r["token"] for r in S) and all((r["source"] is None) == (r["class"] == "verse-number") for r in S)
              and {r["source"] for r in S} <= {"macula", "model", "rule", None})
        n_vn = sum(r["class"] == "verse-number" for r in S)
        if ED == "heb_mod":   # Delitzsch's text writes no verse numbers: the first word has position 0
            check("split: no verse-number rows (the edition writes none)", n_vn == 0)
        else:
            check("split: one verse-number row per verse", n_vn == len({(w["book"], w["chapter"], w["verse"]) for w in W}))
    l2 = [p for p in P if p["level"] == 2]
    pid = [p["part_id"] for p in P]
    check("parts: ids unique", len(pid) == len(set(pid)))
    by_word = collections.defaultdict(list)
    for p in l1:
        by_word[p["word_id"]].append(p)
    check("parts: every word has level-1 parts, every part a word", set(by_word) == set(ids))
    wd = {w["id"]: w for w in W}
    ok_id = ok_n = ok_span = ok_text = True
    for w, ps in by_word.items():
        ps.sort(key=lambda p: p["n"])
        ok_n &= [p["n"] for p in ps] == list(range(1, len(ps) + 1))
        ok_id &= all(p["part_id"] == f"{w}{p['n']}" and p["parent_id"] == w for p in ps)
        at = 0
        for p in ps:
            ok_span &= p["start"] == at and p["end"] == at + len(letters(p["text"]))
            at = p["end"]
    check("parts level 1: id = word id + n", ok_id)
    check("parts level 1: n from 1 without gaps", ok_n)
    check("parts level 1: start / end are the letters, in order, from 0", ok_span)
    car = collections.Counter(p["word_id"] for p in l1 if p["carrier"])
    check("parts level 1: one carrier per word, the word's carrier", all(car[w] == 1 for w in ids)
          and all(next(p for p in by_word[w] if p["carrier"])["part_id"] == wd[w]["carrier"] for w in ids))
    check("words: lexeme / strong / lemma are the carrier's", all((wd[w]["lexeme"], wd[w]["strong"], wd[w]["lemma"]) ==
          next((p["lexeme"], p["strong"], p["lemma"]) for p in by_word[w] if p["carrier"]) for w in ids))
    check("parts: lexeme shape on every part", all(p["lexeme"] and LEX.fullmatch(p["lexeme"]) for p in P))
    check("parts: a new key's strong is 900000 + n, a real strong under 900000",
          all((p["strong"] == str(900000 + int(p["lexeme"][8:]))) if p["lexeme"].startswith("hbo:new-") else
              (p["strong"] and int(re.match(r"\d+", p["strong"]).group()) < 900000 and p["lexeme"] == f"hbo:{p['strong']}") for p in P))

    by_parent = collections.defaultdict(list)
    for p in l2:
        by_parent[p["parent_id"]].append(p)
    l1d = {p["part_id"]: p for p in l1}
    check("parts level 2: every level-1 part has its pieces, every piece a level-1 part", set(by_parent) == set(l1d))
    ok_id = ok_span = ok_text = True
    for q, ps in by_parent.items():
        ps.sort(key=lambda p: p["n"])
        ok_id &= all(p["part_id"] == f"{q}{p['n']}" for p in ps) and [p["n"] for p in ps] == list(range(1, len(ps) + 1))
        ok_text &= ud.normalize("NFC", "".join(p["text"] for p in ps)) == ud.normalize("NFC", l1d[q]["text"])
        at = 0
        for p in ps:
            ok_span &= p["start"] == at and p["end"] == at + len(letters(p["text"]))
            at = p["end"]
    check("parts level 2: id = level-1 id + n, n from 1", ok_id)
    check("parts level 2: the pieces spell the level-1 part", ok_text)
    check("parts level 2: start / end within the level-1 part", ok_span)
    car2 = collections.Counter(p["word_id"] for p in l2 if p["carrier"])
    check("parts level 2: one carrying piece per word, inside the carrying part",
          all(car2[w] == 1 for w in ids) and all(l1d[p["parent_id"]]["carrier"] for p in l2 if p["carrier"]))

    NK = tsv(E / "new_lexemes.tsv")
    nk = {r["lexeme"]: r for r in NK}
    check("new_lexemes: keys unique, strong = 900000 + n", len(nk) == len(NK) and all(r["strong"] == str(900000 + int(r["lexeme"][8:])) for r in NK))
    used = {p["lexeme"] for p in P if p["lexeme"].startswith("hbo:new-")}
    check("new_lexemes: every key used is listed", used <= set(nk), str(sorted(used - set(nk))[:5]))
    check("new_lexemes: parts counted", sum(int(r["parts"]) for r in NK) == sum(1 for p in l1 if p["lexeme"].startswith("hbo:new-")))

    VM = tsv(E / "verse_map.tsv")
    verses = {(w["book"], w["chapter"], w["verse"]) for w in W}
    check("verse_map: every row a verse of the edition", all((r["book"], int(r["chapter"]), int(r["verse"])) in verses for r in VM))
    vm = {(r["book"], int(r["chapter"]), int(r["verse"])): r["greek_verses"] for r in VM}
    check("words: greek_verses = the map's, else the same number",
          all(w["greek_verses"] == vm.get((w["book"], w["chapter"], w["verse"]), f"{w['book']} {w['chapter']}:{w['verse']}") for w in W))

    FP = tsv(E / "fingerprints.tsv")
    check("fingerprints: one book row per book, 64 hex", {r["book"] for r in FP if not r["chapter"]} == {w["book"] for w in W}
          and all(re.fullmatch(r"[0-9a-f]{64}", r["text_fingerprint"]) for r in FP))
    chap = {(w["book"], w["chapter"]) for w in W}
    check("fingerprints: one row per chapter", {(r["book"], int(r["chapter"])) for r in FP if r["chapter"]} == chap)

    FA = tsv(E / "faults.tsv")
    check("faults: every row a word of the release", all(r["word_id"] in wd for r in FA), str([r["word_id"] for r in FA if r["word_id"] not in wd][:5]))

    IM = tsv(E / "id_map.tsv")
    newids = set(l1d)
    check("id_map: old ids unique", len({r["old_id"] for r in IM}) == len(IM))
    check("id_map: every new id named is a part of this release", all(x in newids for r in IM for x in r["new_ids"].split()))
    check("id_map: every unchanged id is the same part", all(r["old_id"] in newids for r in IM if r["change"] == "same"))

    for lv in (1, 2):
        ids = {p["part_id"]: p["text"] for p in P if p["level"] == lv}
        PM = [r for r in tsv(E / "id_map_v0.4.tsv") if r["level"] == str(lv)]
        check(f"id_map_v0.4 level {lv}: old ids unique", len({r["old_id"] for r in PM}) == len(PM))
        check(f"id_map_v0.4 level {lv}: every new id named is a part of this level", all(x in ids for r in PM for x in r["new_ids"].split()))
        check(f"id_map_v0.4 level {lv}: `same` = the same id and text", all(r["new_ids"] == r["old_id"] and ids[r["old_id"]] == r["old_text"] for r in PM if r["change"] == "same"))
        check(f"id_map_v0.4 level {lv}: old_id_now none = no such id", all((r["old_id_now"] == "none") == (r["old_id"] not in ids) for r in PM))
        check(f"id_map_v0.4 level {lv}: an id that names another part is never `same`", all(r["change"] not in ("same", "same_letters") for r in PM if r["old_id_now"] != "same"))

print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
