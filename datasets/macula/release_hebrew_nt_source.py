"""hebrew-nt-source: the Hebrew New Testaments as the source side of an alignment, for lexeme-aligner's `--nt-source heb_scg`
(their request of 2026-11-29) and, from v0.4, `heb_mod` (make-tanakh-research's request of 2026-12-02).

    cd datasets && ../shoresh/.venv/bin/python -m macula.release_hebrew_nt_source --tag v0.4 --out DIR [--editions heb_scg,heb_mod] [--allow-dirty]

Each edition is built on its mended word table (data/clause-tagger/export-next-2026-11-28, the tagger's table with the rule
mends of 2026-11-28: lexemes, classes and the cut), not on hebrew-nt-analysis' published table, whose part ids this release
maps (id_map.tsv): Salkinson from v0.14 (bf6aebcc), Delitzsch from v0.17 (cb3744d1). Delitzsch's table gets the level-1
fixes of text_faults/level1_fixes.tsv (its unpointed אתם) first, then text_faults/heb_mod_part_fixes.tsv (the
lexeme, class and cut fixes of 2026-12-03: lexeme-aligner's re-check and nt_lexeme_check). From v0.4 a part with no Strong's number gets a Tanakh
lexeme where hebrew_nt_lexemes' rules reach one (`lexeme_basis`), else a minted key.

Writes DIR/<edition>/ (heb_scg ids scg:..., heb_mod ids del:...):
  words.parquet    one row per word (the verse-number token left out): id scg:BBCCCVVVWWW (WWW = the tokenizer's 0-based
                   position + 1), book / chapter / verse as the edition numbers them, greek_verses (the Greek NT verse(s) the
                   verse renders, MACULA Greek's numbering), position, surface (pointed, as written), token (as the tokenizer
                   gives it), lexeme / strong / lemma / class / form / person of the carrying part, carrier (its part id),
                   is_content, basis
  split.parquet    the same table in the bcv-split shape (book, chapter, verse, i, part, token, text, class, lemma,
                   source, p_split), the
                   verse-number rows kept (i 0, class verse-number): i = words' position, part = the level-1 rank
  parts.parquet    one row per part, level 1 (prefixed particles, stem, suffix: the tagger's cut) and level 2 (the Tanakh's
                   inflection cut inside a level-1 part, as in word-parts v1.1): part_id, level, parent_id, word_id, n,
                   start, end, text, kind, features, class, lemma, lexeme, strong, carrier, basis, cut_basis
  verse_map.tsv    the verses whose number is not the Greek's (or that the Greek lacks)
  new_lexemes.tsv  the keys minted for parts with no Strong number (hbo:new-<n>, strong 900000 + n), with their counts
  fingerprints.tsv one row per book and chapter: the text fingerprint of the verse text the ids are built on
  faults.tsv       the known text faults of the edition (none to drop in heb_scg)
  id_map.tsv, changed_words.tsv, churn.md   level-1 part ids of hebrew-nt-analysis (bf6aebcc) -> this release's
  id_map_v0.4.tsv  part ids of hebrew-nt-source v0.4, level 1 and level 2 -> this release's (nt_source_id_map)
DIR/README.md, DIR/validate.py, DIR/SHA256SUMS.

The minted keys live in resources/hebrew_nt_source/new_lexemes.tsv: a key, once minted, is never renumbered or reused; a
build adds keys after the highest n for groups it has not seen.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata as ud
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import build_hebrew_nt_parts as bnp
from macula import build_hebrew_parts as hp
from macula import nt_source_id_map, part_id_map
from macula import release_guard  # refuses TBTA and private inputs
from macula.build_text_ids import NUMBER, HERE as MACULA

ROOT = MACULA.parents[1]
MENDED_DIR = MACULA / "data" / "clause-tagger" / "export-next-2026-11-28"
GREEK_WORDS = MACULA / "data" / "bridge-corpus" / "inputs" / "word-parts@v1.1" / "greek" / "words.tsv"
NEW_KEYS = ROOT / "resources" / "hebrew_nt_source" / "new_lexemes.tsv"
FAULTS = MACULA / "text_faults" / "text_faults.tsv"
PREVIOUS = ("v0.4", MACULA / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4")   # the release the aligner is pinned to: id_map_v0.4.tsv
CARD = MACULA / "hebrew_nt_source_card.md"
VALIDATOR = MACULA / "hebrew_nt_source_validate.py"
CONTENT = {"noun", "verb", "adj"}
LEADING = {"cj", "art"}          # a word with no content part: its first part that is not a conjunction or article carries it
NEW_BASE = 900000

# Salkinson's verses whose number is not MACULA Greek's. Read from the two texts (2026-11-29); every other verse of the edition
# is the Greek verse of the same number. `greek` empty: the Greek NT (Nestle 1904) has no such verse (a Textus Receptus verse).
VERSE_MAP_SCG = [
    ("GAL", 4, 27, "GAL 4:27", "split", "Salkinson cuts 4:27 in two: its 27 is the inquit (כי כתוב), its 28 the words"),
    ("GAL", 4, 28, "GAL 4:27", "shifted", ""),
    ("GAL", 4, 29, "GAL 4:28", "shifted", ""),
    ("GAL", 4, 30, "GAL 4:29", "shifted", ""),
    ("GAL", 4, 31, "GAL 4:30", "shifted", ""),
    ("GAL", 4, 32, "GAL 4:31", "shifted", ""),
    ("JHN", 8, 1, "JHN 7:53 JHN 8:1", "joined", "Salkinson's 8:1 holds the Greek 7:53 and 8:1"),
    ("2CO", 13, 12, "2CO 13:12", "split", "the Greek 13:12 is Salkinson's 12 and 13"),
    ("2CO", 13, 13, "2CO 13:12", "shifted", ""),
    ("2CO", 13, 14, "2CO 13:13", "shifted", ""),
    ("ACT", 19, 40, "ACT 19:40", "split", "the Greek 19:40 is Salkinson's 40 and 41"),
    ("ACT", 19, 41, "ACT 19:40", "shifted", ""),
    ("3JN", 1, 14, "3JN 1:14 3JN 1:15", "joined", "Salkinson's 14 holds the Greek 14 and 15"),
    ("REV", 13, 1, "REV 12:18 REV 13:1", "joined", "Salkinson's 13:1 opens with the Greek 12:18"),
] + [(b, c, v, "", "no_greek", "a Textus Receptus verse the Greek NT does not have")
     for b, c, v in [("MAT", 17, 21), ("MAT", 18, 11), ("MAT", 23, 14), ("MRK", 7, 16), ("MRK", 9, 44), ("MRK", 9, 46),
                     ("MRK", 11, 26), ("MRK", 15, 28), ("LUK", 17, 36), ("LUK", 23, 17), ("ACT", 8, 37), ("ACT", 15, 34),
                     ("ACT", 24, 7), ("ACT", 28, 29), ("ROM", 16, 24)]]

# Delitzsch's verses whose number is not MACULA Greek's (2026-12-03), read from the verse sizes of the two texts. The
# Textus Receptus numbering as in Salkinson (not Galatians 4; John 7:53 is a verse of its own here), and nine verses whose
# boundary the source text lost: the verse before holds both (bcv-commons/bibles' text as given).
LOST = "the source text lost the boundary: this verse holds the next one's words too"
VERSE_MAP_MOD = [
    ("2CO", 13, 14, "2CO 13:13", "shifted", "the Greek 13:12 is Delitzsch's 12 (the Textus Receptus' 12 and 13); his 14 is the Greek 13"),
    ("ACT", 19, 40, "ACT 19:40", "split", "the Greek 19:40 is Delitzsch's 40 and 41"),
    ("ACT", 19, 41, "ACT 19:40", "shifted", ""),
    ("3JN", 1, 14, "3JN 1:14 3JN 1:15", "joined", "Delitzsch's 14 holds the Greek 14 and 15"),
    ("REV", 13, 1, "REV 12:18 REV 13:1", "joined", "Delitzsch's 13:1 opens with the Greek 12:18"),
    ("1TI", 3, 2, "1TI 3:2 1TI 3:3", "joined", "Delitzsch's 3:2 ends with the Greek 3:3's first three phrases; his 3:3 holds the rest "
     "(lexeme-aligner, 2026-12-03)"),
] + [(b, c, v, f"{b} {c}:{v} {b} {c}:{v + 1}", "joined", LOST)
     for b, c, v in [("MAT", 5, 36), ("MRK", 7, 21), ("LUK", 1, 48), ("LUK", 5, 30), ("LUK", 12, 47), ("LUK", 22, 46),
                     ("ROM", 6, 13), ("1CO", 3, 10), ("REV", 3, 19)]] \
  + [(b, c, v, "", "no_greek", "a Textus Receptus verse the Greek NT does not have")
     for b, c, v in [("MAT", 17, 21), ("MAT", 18, 11), ("MAT", 23, 14), ("MRK", 7, 16), ("MRK", 9, 44), ("MRK", 9, 46),
                     ("MRK", 11, 26), ("MRK", 15, 28), ("LUK", 17, 36), ("LUK", 23, 17), ("ACT", 8, 37), ("ACT", 15, 34),
                     ("ACT", 24, 7), ("ACT", 28, 29), ("ROM", 16, 24)]]

EDS = {
    "heb_scg": {"text": "scg", "name": "Salkinson-Ginsburg",
                "mended_sha": "8a4b39ec1abbc15ceeaad8530f30fff25025893800a9a1e51505defb845e6a20",
                "published": MACULA / "data" / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14" / "heb_scg" / "words.parquet",
                "published_sha": "bf6aebcc96dcb330984b9ffc2d44a12b77f24aa91c8d7b654ef4f040a62224b5",
                "published_release": ("v0.14", "5f413a3fc90a83bb2174f2e2235f2dc45b3cdf02"),
                "verse_map": VERSE_MAP_SCG,
                "fault_draft": ROOT / "internal-docs" / "text-fault-rows-heb_scg-2026-11-28.json"},
    "heb_mod": {"text": "del", "name": "Delitzsch",
                "mended_sha": "3390c60b103d4251305dff0dc82699cdccc3819f73ad1496dc292ea7142e4a58",
                "published": MACULA / "data" / "releases-2026-12-02" / "hebrew-nt-analysis-v0.17" / "heb_mod" / "words.parquet",
                "published_sha": "cb3744d18efb73cf4b06142120506cff8a51ba33eda9e80c70f066548a429e5f",
                "published_release": ("v0.17", "59ef21bdeb3239f95f8c2f24fda4f86807132325"),
                "verse_map": VERSE_MAP_MOD,
                "fault_draft": None},
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def code_rev(allow_dirty: bool) -> str:
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "datasets/macula", "resources"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty and not allow_dirty:
        raise SystemExit("the tree has uncommitted changes under datasets/macula or resources; commit first or --allow-dirty")
    return rev + ("+uncommitted" if dirty else "")


def ref(b, c, v):
    return f"{b} {c}:{v}"


def wid(b, c, v, i, text="scg"):
    return f"{text}:{NUMBER[b]:02d}{c:03d}{v:03d}{i + 1:03d}"


def skel(s):
    return hp.skel(bnp.CANT.sub("", ud.normalize("NFC", s or "")).replace("־", ""))


def order(r):
    return (NUMBER[r["book"]], r["chapter"], r["verse"], r["i"], r["part"])


# ---------------------------------------------------------------- minted keys

def mint(rows, today, text):
    """{(class, consonants): (n, lexeme, strong)}; adds new groups to the tracked table after the highest n"""
    have, top = {}, 0
    if NEW_KEYS.exists():
        with open(NEW_KEYS, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                n = int(r["n"])
                have[(r["class"], r["consonants"])] = (n, r["lexeme"], r["strong"])
                top = max(top, n)
    groups = collections.OrderedDict()
    for r in rows:
        if r["strong"] or r["class"] == "verse-number":
            continue
        k = (r["class"] or "", skel(r["lemma"] or r["text"]))
        groups.setdefault(k, []).append(r)
    added = []
    for k, rs in groups.items():
        if k not in have:
            top += 1
            have[k] = (top, f"hbo:new-{top}", str(NEW_BASE + top))
            lem = collections.Counter(r["lemma"] or r["text"] for r in rs).most_common(1)[0][0]
            added.append((top, have[k][1], have[k][2], k[0], k[1], lem, wid(rs[0]["book"], rs[0]["chapter"], rs[0]["verse"], rs[0]["i"], text), today))
    if added:
        NEW_KEYS.parent.mkdir(parents=True, exist_ok=True)
        new_file = not NEW_KEYS.exists()
        with open(NEW_KEYS, "a", encoding="utf-8") as f:
            if new_file:
                f.write("n\tlexeme\tstrong\tclass\tconsonants\tlemma\tfirst_id\tminted\n")
            f.writelines("\t".join(map(str, a)) + "\n" for a in added)
    return have, groups, len(added)


# ---------------------------------------------------------------- level 2

def level2(rows, tmp: Path, ED: str, TEXT: str):
    """level-2 pieces per level-1 part, by build_hebrew_nt_parts' rules on the mended table: a Jev answer of 2026-11-23 is used
    only where the part it was asked for has the same letters in the mended table (else the part is `jev_unasked`, uncut)"""
    items = {}
    for l in (bnp.OUT / ED / "jev_items.jsonl").read_text(encoding="utf-8").splitlines():
        it = json.loads(l)
        items[it["id"]] = it["parts"]
    cur = {(f"{ED}:{r['book']} {r['chapter']}:{r['verse']}", f"p{r['i']}_{r['part']}"): r["text"] for r in rows}
    out_dir = tmp / "answers"
    out_dir.mkdir()
    kept = dropped = 0
    with open(out_dir / "jev_answers.jsonl", "w", encoding="utf-8") as f:
        for l in (bnp.OUT / ED / "jev_answers.jsonl").read_text(encoding="utf-8").splitlines():
            j = json.loads(l)
            ok = {k for k, p in items.get(j["id"], {}).items() if cur.get((j["id"], k)) == p["part"]}
            ans = {q: a for q, a in j["answers"].items() if q.split(".")[0] in ok}
            kept += len({q.split(".")[0] for q in ans})
            dropped += len({q.split(".")[0] for q in j["answers"]}) - len({q.split(".")[0] for q in ans})
            j["answers"] = ans
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    bnp.rows = lambda ed: sorted(rows, key=lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"]))
    ids = tmp / "ids"
    (ids / TEXT).mkdir(parents=True)
    bnp.cmd_finish(ED, out_dir, ids)
    pieces = collections.defaultdict(list)
    with open(ids / TEXT / "parts2.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            pieces[r["part_id"]].append(r)
    return pieces, (ids / TEXT / "checks2.md").read_text(encoding="utf-8"), kept, dropped


# ---------------------------------------------------------------- text, fingerprints, faults

def text_check(rows, ED: str):
    """per book and chapter fingerprints of bibles' verse text; verses whose tokens are not the tokenizer's"""
    sys.path.insert(0, str(MACULA / "vendor_bibles"))
    import bcv_tokenize, helloao_to_usj, verse_text
    by = collections.defaultdict(list)
    for f in (MACULA / "data" / "helloao" / ED).glob("*_*.json"):
        by[f.stem.rsplit("_", 1)[0]].append(json.loads(f.read_text()))
    toks = collections.defaultdict(dict)
    for r in rows:
        if r["part"] == 0:
            toks[(r["book"], r["chapter"], r["verse"])][r["i"]] = r["token"]
    fps, bad = [], []
    for b, chs in sorted(by.items(), key=lambda kv: NUMBER[kv[0]]):
        chs.sort(key=lambda d: d["chapter"]["number"])
        vt = verse_text.extract_usj(helloao_to_usj.merge_book_usj(b, chs))
        vs = {(int(c), int(x["verse"])): x["text"] for c, xs in vt.items() for x in xs}
        book_fp, ch_fp = bcv_tokenize.fingerprints(vs)
        fps.append((b, "", book_fp, len(vs)))
        for c in sorted(ch_fp):
            fps.append((b, str(c), ch_fp[c], sum(1 for k in vs if k[0] == c)))
        for (c, v), t in vs.items():
            mine = [x for _, x in sorted(toks.get((b, c, v), {}).items())]
            if mine != bcv_tokenize.tokenize(t):
                bad.append(ref(b, c, v))
    vtv = (MACULA / "vendor_bibles" / "VERSION").read_text().strip()
    return fps, bad, bcv_tokenize.TOKENIZER_VERSION, bcv_tokenize.TEXT_FP_VERSION, vtv


def faults(ED: str, FAULT_DRAFT):
    head = ["fault_id", "word_id", "book", "chapter", "verse", "position", "found", "fault", "fix", "fixed", "note", "found_on", "status", "drop"]
    out = []
    with open(FAULTS, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["edition"] == ED:
                out.append([r[h] for h in head[:-1]] + ["1" if r["fix"] == "drop" else "0"])
    if FAULT_DRAFT and FAULT_DRAFT.exists():
        for x in json.loads(FAULT_DRAFT.read_text(encoding="utf-8")):
            out.append([x[0], x[3], x[4], x[5], x[6], x[7], x[8], x[9], x[10], x[11], x[12], x[13], "draft", "1" if x[10] == "drop" else "0"])
    return head, out


# ---------------------------------------------------------------- build

def build_edition(out: Path, tag: str, ED: str, code: str, today: str, tanakh: dict) -> dict:
    cfg = EDS[ED]
    TEXT, VERSE_MAP = cfg["text"], cfg["verse_map"]
    MENDED, PUBLISHED = MENDED_DIR / ED / "words.parquet", cfg["published"]
    if sha(MENDED) != cfg["mended_sha"]:
        raise SystemExit(f"{MENDED}: not the mended table {cfg['mended_sha'][:8]}")
    if sha(PUBLISHED) != cfg["published_sha"]:
        raise SystemExit(f"{PUBLISHED}: not hebrew-nt-analysis' published table {cfg['published_sha'][:8]}")
    from macula import hebrew_nt_level1_fixes, hebrew_nt_lexemes
    rows = sorted(hebrew_nt_level1_fixes.apply_parts(ED, hebrew_nt_level1_fixes.apply(ED, pq.read_table(MENDED).to_pylist())), key=order)
    old_rows = sorted(pq.read_table(PUBLISHED).to_pylist(), key=order)
    d = out / ED
    d.mkdir(parents=True)
    # v0.4: a Tanakh lexeme for a part with no Strong's number where a rule reaches one (hebrew_nt_lexemes); the rest are minted
    resolved = hebrew_nt_lexemes.resolve(rows, tanakh)
    # the level-2 cut reads the Strong's number's lemma; it is made on the table as the tagger left it, so that no level-2
    # piece moves with the lexeme fix (14 heb_scg parts would get another cut)
    rows_l2 = [dict(r) for r in rows]
    lex_basis = {}
    for r in rows:
        k = (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
        if k in resolved:
            r["strong"], lex_basis[k] = resolved[k]
    keys, groups, n_added = mint(rows, today, TEXT)

    # verse map
    gverses = set()
    inv = {v: k for k, v in NUMBER.items()}
    with open(GREEK_WORDS, encoding="utf-8") as f:
        for line in f:
            w = line.split("\t", 1)[0]
            if w.isdigit():
                gverses.add((inv[int(w[:2])], int(w[2:5]), int(w[5:8])))
    vmap = {(b, c, v): (g, k, note) for b, c, v, g, k, note in VERSE_MAP}

    # words
    words = collections.OrderedDict()
    for r in rows:
        if r["class"] == "verse-number":
            continue
        words.setdefault((r["book"], r["chapter"], r["verse"], r["i"]), []).append(r)

    def lex(r):
        if r["strong"]:
            # v0.4: the rule that gave a Strong's number the tagger did not (hebrew_nt_lexemes), else `tagger`
            # the Strong's number decides: the tagger's table gives 1,363 unwritten articles (inside בַּ, לַ, כַּ) the
            # preposition's lexeme with the article's Strong's number 1886a; here they are hbo:1886a
            return f"hbo:{r['strong']}", r["strong"]
        if r["class"] == "verse-number":
            return None, None
        _, lx, st = keys[(r["class"] or "", skel(r["lemma"] or r["text"]))]
        return lx, st

    def lbasis(r):
        if r["class"] == "verse-number":
            return None
        k = (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
        return lex_basis.get(k) or ("tagger" if r["strong"] else "new")

    W, P, letters_differ = [], [], []
    with tempfile.TemporaryDirectory(dir=str(MACULA / "data")) as tmp:
        pieces, checks2, jev_kept, jev_dropped = level2(rows_l2, Path(tmp), ED, TEXT)
        for (b, c, v, i), ps in words.items():
            w = wid(b, c, v, i, TEXT)
            car = next((p for p in ps if p["class"] in CONTENT), None) or next((p for p in ps if p["class"] not in LEADING), ps[0])
            lx, st = lex(car)
            g = vmap.get((b, c, v), (ref(b, c, v) if (b, c, v) in gverses else "", "", ""))[0]
            W.append({"id": w, "book": b, "chapter": c, "verse": v, "greek_verses": g, "position": i, "surface": ps[0]["word"],
                      "token": ps[0]["token"], "lexeme": lx, "strong": st, "lemma": car["lemma"], "class": car["class"],
                      "form": car["form"], "person": car["person"], "carrier": f"{w}{car['part'] + 1}",
                      "is_content": int(car["class"] in CONTENT), "basis": car["source"], "lexeme_basis": lbasis(car)})
            if "".join(p["text"] for p in ps) != ps[0]["word"]:
                letters_differ.append(w)
            at = 0
            for p in ps:
                pid = f"{w}{p['part'] + 1}"
                ln = len(hp.letters(p["text"]))
                plx, pst = lex(p)
                is_car = p is car
                P.append({"part_id": pid, "level": 1, "parent_id": w, "word_id": w, "n": p["part"] + 1, "start": at, "end": at + ln,
                          "text": p["text"], "kind": "", "features": "", "class": p["class"], "lemma": p["lemma"], "lexeme": plx,
                          "strong": pst, "carrier": int(is_car), "basis": p["source"], "cut_basis": "", "lexeme_basis": lbasis(p)})
                at += ln
                l2 = pieces.get(pid, [])
                stem_done = False
                for q in l2:
                    k = q["kind"]
                    mark = is_car and not stem_done and (k in ("stem", "fused", "whole") or len(l2) == 1)
                    stem_done = stem_done or mark
                    P.append({"part_id": q["part2_id"], "level": 2, "parent_id": pid, "word_id": w, "n": int(q["n"]),
                              "start": int(q["start"]), "end": int(q["end"]), "text": q["text"], "kind": k, "features": q["features"],
                              "class": p["class"], "lemma": p["lemma"], "lexeme": plx, "strong": pst, "carrier": int(mark),
                              "basis": p["source"], "cut_basis": q["basis"], "lexeme_basis": lbasis(p)})

    pq.write_table(pa.Table.from_pylist(W), d / "words.parquet", compression="zstd")
    pq.write_table(pa.Table.from_pylist(P), d / "parts.parquet", compression="zstd")
    # split.parquet (v0.2, lexeme-aligner's ask of 2026-12-02): the word table in the bcv-split shape, the verse-number
    # rows kept, so an aligner can pin this release instead of exporting its own from parts + words
    # v0.3: token, lemma and source added (lexeme-aligner's loader reads them: token guards against a moved text, source
    # decides how the p_split threshold applies)
    SPLIT = ("book", "chapter", "verse", "i", "part", "token", "text", "class", "lemma", "source", "p_split")
    pq.write_table(pa.Table.from_pylist([{k: r[k] for k in SPLIT} for r in rows]), d / "split.parquet", compression="zstd")

    with open(d / "verse_map.tsv", "w", encoding="utf-8") as f:
        f.write("book\tchapter\tverse\tgreek_verses\tkind\tnote\n")
        f.writelines(f"{b}\t{c}\t{v}\t{g}\t{k}\t{n}\n" for b, c, v, g, k, n in VERSE_MAP)
    hverses = {(b, c, v) for b, c, v, _ in words}
    unmapped = sorted(x for x in hverses if x not in gverses and x not in vmap)

    cnt_by_key = collections.Counter()
    for p in P:
        if p["level"] == 1 and (p["lexeme"] or "").startswith("hbo:new-"):
            cnt_by_key[p["lexeme"]] += 1
    with open(NEW_KEYS, encoding="utf-8", newline="") as f, open(d / "new_lexemes.tsv", "w", encoding="utf-8") as g:
        rd = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
        g.write("lexeme\tstrong\tclass\tconsonants\tlemma\tfirst_id\tminted\tparts\n")
        g.writelines(f"{r['lexeme']}\t{r['strong']}\t{r['class']}\t{r['consonants']}\t{r['lemma']}\t{r['first_id']}\t{r['minted']}\t{cnt_by_key[r['lexeme']]}\n" for r in rd)

    fps, bad_tok, tv, fpv, vtv = text_check(rows, ED)
    with open(d / "fingerprints.tsv", "w", encoding="utf-8") as f:
        f.write("book\tchapter\ttext_fingerprint\tverses\n")
        f.writelines(f"{b}\t{c}\t{h}\t{n}\n" for b, c, h, n in fps)
    fh, fr = faults(ED, cfg["fault_draft"])
    with open(d / "faults.tsv", "w", encoding="utf-8") as f:
        f.write("\t".join(fh) + "\n")
        f.writelines("\t".join(map(str, r)) + "\n" for r in fr)

    # part-id map, level 1, from the published table (macula.part_id_map's comparison). The old cut sometimes put a vowel point
    # at the head of the next part (גְלוֹת|ָם, mended to גְלוֹתָ|ם): for the comparison a part's leading points go with the
    # letter before them, and a part whose letters are the same but whose points moved is `same_letters`
    def spans(rs):
        by = collections.defaultdict(list)
        for r in rs:
            if r["class"] != "verse-number":
                w = wid(r["book"], r["chapter"], r["verse"], r["i"], TEXT)
                by[w].append([f"{w}{r['part'] + 1}", ud.normalize("NFD", r["text"] or "")])
        out, texts = {}, {}
        for w, ps in by.items():
            for k in range(1, len(ps)):
                lead = len(ps[k][1]) - len(ps[k][1].lstrip("".join(c for c in ps[k][1] if ud.combining(c))))
                j = k - 1
                while j > 0 and not ps[j][1]:
                    j -= 1
                if lead and ps[j][1]:
                    ps[j][1] += ps[k][1][:lead]
                    ps[k][1] = ps[k][1][lead:]
            at, row = 0, []
            for pid, t in ps:
                ln = len(part_id_map.letters(t))
                row.append((pid, at, at + ln, t))
                texts[pid] = ud.normalize("NFC", t)
                at += ln
            out[w] = row
        return out
    old_sp, new_sp = spans(old_rows), spans(rows)
    old_text = {f"{wid(r['book'], r['chapter'], r['verse'], r['i'], TEXT)}{r['part'] + 1}": ud.normalize("NFC", r["text"] or "") for r in old_rows}
    new_text = {f"{wid(r['book'], r['chapter'], r['verse'], r['i'], TEXT)}{r['part'] + 1}": ud.normalize("NFC", r["text"] or "") for r in rows}
    id_map, changed, cnt = part_id_map.compare(old_sp, new_sp, False)
    moved = collections.Counter()
    with open(d / "id_map.tsv", "w", encoding="utf-8") as f:
        f.write("old_id\tnew_ids\tchange\told_text\tnew_text\n")
        for o, n, ch in id_map:
            if ch == "same" and old_text[o] != new_text.get(o):
                ch = "same_letters"
            if not n and o in new_text and o[:-1] in new_sp:
                # a part with no letters to compare: an unwritten article (both empty), a part of a word whose letters changed
                # (Hebrews 9:5, a lost letter put back), or an old part that held only
                # the point of a letter the old cut left in the part before (יְנֻחָמו|ּ, mended to יְנֻחָמ|וּ): the part
                # of the same number
                n, ch = o, ("same" if old_text[o] == new_text[o] else "moved")
            moved[ch] += 1
            f.write(f"{o}\t{n}\t{ch}\t{old_text[o]}\t{' '.join(new_text.get(x, '') for x in n.split())}\n")
    with open(d / "changed_words.tsv", "w", encoding="utf-8") as f:
        f.write("word_id\told_cut\tnew_cut\tchange\n")
        f.writelines("\t".join(r) + "\n" for r in changed)
    churn = "\n".join(["| count | change of an old part id |", "|---|---|"] + [f"| {v:,} | {k} |" for k, v in sorted(moved.items())]
                      + ["", f"Words whose cut changed: {cnt['words: changed']:,} of {sum(v for k, v in cnt.items() if k.startswith('words: ')):,}; "
                             f"words whose letters differ: {cnt['words: text_differs']:,}."])
    pv = cfg["published_release"][0]
    (d / "churn.md").write_text(f"# Part id churn: hebrew-nt-analysis {pv} ({ED}, words {cfg['published_sha'][:8]}) -> hebrew-nt-source {tag}\n\n{churn}\n", encoding="utf-8")

    prev = PREVIOUS[1] / ED / "parts.parquet"
    prev_map = nt_source_id_map.write(pq.read_table(prev).to_pylist(), P, d / f"id_map_{PREVIOUS[0]}.tsv")

    l1 = [p for p in P if p["level"] == 1]
    l2 = [p for p in P if p["level"] == 2]
    stats = {"words": len(W), "verses": len(hverses), "books": len({w["book"] for w in W}), "level1_parts": len(l1), "level2_pieces": len(l2),
             "level1_parts_cut_at_level2": sum(1 for p in l1 if len(pieces.get(p["part_id"], [])) > 1),
             "content_words": sum(w["is_content"] for w in W), "words_basis": dict(collections.Counter(w["basis"] for w in W)), "words_macula": sum(1 for w in W if w["basis"] == "macula"),
             "parts_basis": dict(collections.Counter(p["basis"] for p in l1)),
             "new_keys_in_table": len(rd), "new_keys_added_this_build": n_added, "new_key_groups_used": len(groups),
             "parts_with_new_keys": sum(cnt_by_key.values()), "groups_on_more_than_one_part": sum(1 for v in cnt_by_key.values() if v > 1),
             "words_with_new_key": sum(1 for w in W if (w["lexeme"] or "").startswith("hbo:new-")),
             "words_whose_parts_differ_from_surface": len(letters_differ), "verses_with_other_tokens": len(bad_tok),
             "verses_not_mapped": unmapped, "verse_map_rows": len(VERSE_MAP), "id_map": dict(moved), f"id_map_{PREVIOUS[0]}": prev_map, f"id_map_{PREVIOUS[0]}_from_sha256": sha(prev),
             "jev_answers_kept": jev_kept, "jev_answers_dropped_cut_changed": jev_dropped, "faults": len(fr),
             "faults_to_drop": sum(1 for r in fr if r[-1] == "1")}
    stats["lexeme_basis"] = dict(collections.Counter(p["lexeme_basis"] for p in l1))
    stats["parts_tanakh_lemma"] = stats["lexeme_basis"].get("tanakh_lemma", 0)
    stats["parts_nt_plural"] = stats["lexeme_basis"].get("nt_plural", 0)
    if unmapped or bad_tok:
        raise SystemExit(f"{ED}: verses not mapped {unmapped[:10]}, verses with other tokens {bad_tok[:10]}")
    (d / "level2_checks.md").write_text(checks2, encoding="utf-8")
    pv, prev = cfg["published_release"]
    inputs = {"mended_words": {"path": f"datasets/macula/data/clause-tagger/export-next-2026-11-28/{ED}/words.parquet", "sha256": cfg["mended_sha"]},
              "published_words": {"dataset": "bcv-commons/hebrew-nt-analysis", "version": pv, "revision": prev,
                                  "file": f"{ED}/words.parquet", "sha256": cfg["published_sha"]},
              "tanakh_level2": "bcv-commons/word-parts v1.1 (18098988) hebrew/parts.tsv",
              "greek_verses": "bcv-commons/word-parts v1.1 (18098988) greek/words.tsv",
              "jev_answers": f"data/hebrew-nt-parts/{ED}/jev_answers.jsonl (2026-11-23)"}
    print(ED, json.dumps(stats, ensure_ascii=False, indent=1))
    return {"stats": stats, "inputs": inputs, "churn": churn, "tokenizer_version": tv, "text_fp_version": fpv, "bibles_verse_text": vtv}


def build(out: Path, tag: str, editions: list[str], allow_dirty: bool):
    from macula import hebrew_nt_lexemes
    code = code_rev(allow_dirty)
    today = datetime.date.today().isoformat()
    tanakh = hebrew_nt_lexemes.tanakh_lemmas()
    res = {ed: build_edition(out, tag, ed, code, today, tanakh) for ed in editions}
    first = res[editions[0]]
    build_json = {"dataset": "bcv-commons/hebrew-nt-source", "version": tag, "code": code, "built": today, "editions": editions,
                  "lexemes": {"tanakh": "bcv-commons/tanakh-analysis v0.3 hbo/words.parquet", "sha256": sha(hebrew_nt_lexemes.TANAKH)},
                  "tokenizer_version": first["tokenizer_version"], "text_fp_version": first["text_fp_version"],
                  "bibles_verse_text": first["bibles_verse_text"],
                  "by_edition": {ed: {"inputs": r["inputs"], "stats": r["stats"]} for ed, r in res.items()}}
    (out / "build.json").write_text(json.dumps(build_json, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    card = CARD.read_text(encoding="utf-8").replace("{VERSION}", tag).replace("{CODE}", code).replace("{DATE}", today)
    for ed, r in res.items():
        for k, v in r["stats"].items():
            card = card.replace("{" + ed + ":" + k + "}", f"{v:,}" if isinstance(v, int) else str(v))
        card = card.replace("{" + ed + ":CHURN}", r["churn"])
    with open(NEW_KEYS, encoding="utf-8") as f:
        card = card.replace("{NEW_KEYS_TOTAL}", f"{sum(1 for _ in f) - 1:,}")
    card = card.replace("{TOKENIZER}", str(first["tokenizer_version"])).replace("{FPV}", str(first["text_fp_version"]))
    left = sorted(set(re.findall(r"\{(?:[a-z_]+:)?[A-Za-z_0-9]+\}", card)))
    if left:
        raise SystemExit(f"the card has fields that were not filled in: {left[:8]}")
    (out / "README.md").write_text(card, encoding="utf-8")
    shutil.copy(VALIDATOR, out / "validate.py")
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(out).as_posix()}\n" for p in files), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(out / "validate.py"), str(out)], capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-2000:])
    if r.returncode:
        raise SystemExit("validator failed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--editions", default="heb_scg,heb_mod")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    if a.out.exists():
        raise SystemExit(f"{a.out} exists; give a folder that does not exist yet")
    build(a.out, a.tag, a.editions.split(","), a.allow_dirty)


if __name__ == "__main__":
    main()
