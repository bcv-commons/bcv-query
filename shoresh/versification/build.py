#!/usr/bin/env python3
"""Versification scheme registry (roadmap V1) — map any tradition's verse refs to the KJV standard.

**KJV is the chosen standard.** Every Bible version carries a `versification` scheme; anything not
KJV-numbered normalizes to KJV via its scheme's diffs. This builds those diff tables from STEPBible's
**TVTMS** (CC-BY) "Expanded Version", whose columns are `SourceType | SourceRef | StandardRef(=KJV) |
Action | …`. We extract, per scheme, the rows where `SourceRef != StandardRef` (identity elsewhere):

  • **hebrew** (Masoretic / WLC — our BHSA spine)  — TVTMS SourceType has the part "Hebrew"
  • **lxx**    (Septuagint / Rahlfs — our lxx.db)  — TVTMS SourceType has the part "Greek"

Output: `resources/versification/schemes/<scheme>.tsv` (`source_ref  standard_ref  action`) +
`schemes.tsv` registry. Refs are `BOOK ch:v` (USFM codes); a Psalm superscription maps to the KJV
verse token `title`. Ranges / LXX sub-verses (`;` `-` `!`) are out of scope for v1 (flagged, skipped).

  python -m versification.build              # downloads pinned TVTMS, writes resources/versification/
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT_DIR = ROOT / "resources" / "versification"
CACHE = HERE / "data" / "tvtms.txt"

# Pinned STEPBible TVTMS (CC-BY). raw githubusercontent needs the URL-encoded filename.
TVTMS_URL = ("https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Versification/"
             "TVTMS%20-%20Translators%20Versification%20Traditions%20with%20Methodology%20for%20"
             "Standardisation%20for%20Eng%2BHeb%2BLat%2BGrk%2BOthers%20-%20STEPBible.org%20CC%20BY.txt")

# TVTMS SourceType keyword -> our scheme name. A SourceType names one or more traditions joined by "+"
# ("Latin+Greek", "Eng-KJV+Hebrew"); a scheme takes the rows whose SourceType has the keyword as one of
# those parts. Matched as a whole part, not a substring: "Greek2", "GreekUndivided", "GreekIntegrated",
# "Greek3", "Greek2-NETS" are other Greek traditions, and substring matching let their rows overwrite the
# standard ones (lxx Ps 9:21 mapped to both 9:20 and 10:1; 116 LXX verses had two targets).
SCHEMES = {"hebrew": "Hebrew", "lxx": "Greek"}
# Exact-part matching is used for "hebrew" only. The lxx scheme takes every Greek tradition ("Greek", Greek2,
# GreekUndivided...), because for Rahlfs none is right throughout; _reconcile_lxx then mends the result (2026-12-08).
EXACT = {"hebrew"}

# Chapters where the Septuagint (Rahlfs, data/vrs/lxx.vrs) is numbered as the Hebrew, whatever the collected Greek rows say or
# leave out: their rows are the Hebrew scheme's. Tested on the words of every verse (Hebrew lexemes and their Greek
# equivalents), on a text with the standard numbering.
AS_HEBREW = {("GEN", 32), ("EXO", 7), ("EXO", 8), ("EXO", 21), ("EXO", 22), ("EXO", 25), ("EXO", 28), ("EXO", 35), ("EXO", 40), ("LEV", 5), ("LEV", 6), ("LEV", 7), ("NUM", 6), ("NUM", 13), ("NUM", 17), ("DEU", 13), ("DEU", 14), ("DEU", 23), ("DEU", 24),
             ("DEU", 28), ("DEU", 29), ("JOB", 40), ("JOB", 41), ("HOS", 6), ("HAG", 2), ("ZEC", 3)}
# Where two Greek traditions give one verse two targets, the one the words support.
TRADITION = {("PSA", 9): "Greek", ("JER", 38): "Greek", ("EXO", 36): "Greek", ("EXO", 39): "Greek", ("JER", 32): "Greek2", ("JER", 34): "Greek2"}
# 1 Kings 5 and Psalm 12:6: rows TVTMS lacks or has with a KJV verse that does not exist. Malachi: Rahlfs 3:22-24 = Elijah, the fathers' hearts, the law of Moses
# = KJV 4:5, 4:6, 4:4 (TVTMS has the order the other way round); the same for editions that number these verses 4:4-6.
MENDED = {"PSA 12:6": "PSA 13:6", "1KI 5:1": "1KI 4:27", "1KI 5:14": "1KI 4:34", "1KI 5:30": "1KI 5:16", "1KI 5:31": "1KI 5:17", "1KI 5:32": "1KI 5:18",
          "MAL 3:22": "MAL 4:5", "MAL 3:23": "MAL 4:6", "MAL 3:24": "MAL 4:4", "MAL 4:4": "MAL 4:5", "MAL 4:5": "MAL 4:6", "MAL 4:6": "MAL 4:4"}
# Jeremiah 29 (Philistines, 7 verses) and 30 (Edom, Ammon, Kedar, Damascus; 30:22 is empty) as Rahlfs divides them: TVTMS has other divisions only.
DIVIDED = {("JER", 29), ("JER", 30)}
MENDED.update({f"JER 29:{v}": f"JER 47:{v}" for v in range(1, 8)})
for _first, _last, _verse in ((1, 16, 7), (17, 21, 1), (23, 28, 28), (29, 33, 23)):
    MENDED.update({f"JER 30:{v}": f"JER 49:{_verse + v - _first}" for v in range(_first, _last + 1)})

# Jeremiah 32:13 and 25:20 (the headings "what Jeremiah prophesied against all the nations" and "in the beginning of the reign of Zedekiah").
# The row of 25:13 onto itself is there for the way back: KJV 25:13 stands in both verses.
MENDED.update({"JER 32:13": "JER 25:13", "JER 25:13": "JER 25:13", "JER 25:20": "JER 49:34"})
# Verses the standard edition does not have (rows of other traditions). They would give a KJV verse two Greek ones, and the way back from KJV the wrong one.
ABSENT = {"1KI 3:1", "GEN 36:44"} | {f"JOB 39:{v}" for v in range(31, 36)} | {f"JER 25:{v}" for v in range(34, 40)} | {f"JER 32:{v}" for v in (*range(1, 13), 14)}

# Genesis 37:1 is KJV 37:1 (TVTMS: 37:2, for editions with a 36:44). Exodus 21:16 = cursing father and mother, 21:17 = stealing a man: the other way round than KJV.
MENDED.update({"EXO 21:16": "EXO 21:17", "EXO 21:17": "EXO 21:16"})
ABSENT.add("GEN 37:1")
# Deuteronomy 23:25 = the neighbour's standing corn, 23:26 = the vineyard: the other way round than the Hebrew and KJV. 1 Samuel 21:1 ("and David arose and went") is the end
# of KJV 20:42 (its own row is there for the way back). Zephaniah 3:1 is KJV 3:1 (TVTMS: 2:15).
MENDED.update({"DEU 23:25": "DEU 23:25", "DEU 23:26": "DEU 23:24", "1SA 21:1": "1SA 20:42", "1SA 20:42": "1SA 20:42"})
ABSENT.add("ZEP 3:1")


def _chapter(ref: str):
    book, cv = ref.split(" ", 1)
    return book, int(cv.split(":")[0])


def _reconcile_lxx(lxx: list, hebrew: list, traditions: dict) -> list:
    """One target per source verse. lxx, hebrew: (source, standard, action) rows; traditions: (source, standard) -> its TVTMS traditions."""
    out = [r for r in lxx if _chapter(r[0]) not in AS_HEBREW | DIVIDED and r[0] not in MENDED and r[0] not in ABSENT]
    targets: dict = {}
    for s, d, _ in out:
        targets.setdefault(s, set()).add(d)
    out = [r for r in out if len(targets[r[0]]) == 1 or TRADITION[_chapter(r[0])] in traditions[(r[0], r[1])]]
    out += [(s, d, "Renumber verse (as the Hebrew)") for s, d, _ in hebrew if _chapter(s) in AS_HEBREW and s not in MENDED]
    out += [(s, d, "Renumber verse (manual)") for s, d in MENDED.items()]
    if len({r[0] for r in out}) != len(out):
        raise SystemExit("lxx: a source verse has two rows after _reconcile_lxx")
    return out


def _has_tradition(stype: str, kw: str) -> bool:
    return kw in (part.strip() for part in stype.split("+"))
_REF = re.compile(r"^([1-4A-Za-z]{2,4})\.(\d+):(\d+|Title)$")   # Gen.6:1 / Psa.3:Title

# The generic single-verse extraction is reliable only for the protestant OT books whose versification
# has ONE consistent layout. Excluded here (need dedicated per-book reconciliation against the canonical
# `.vrs` — see internal-docs/vrs-reconciliation/):
#   • the deuterocanon — Greek Esther (`Esg`/`ESG`), Daniel-Greek (`DAG`), 2 Esdras (`2ES`), Odes (`ODA`)
#   • the two protestant books with EMBEDDED Greek additions — **Esther** (Addition A–F) and **Daniel**
#     (Song of the Three `S3Y`, Susanna `SUS`, Bel `BEL`). TVTMS carries multiple incompatible layouts
#     for these (Greek / GreekUndivided / GreekIntegrated / Greek2) + additions as sub-verses; the
#     `SourceType contains "Greek"` filter would conflate them into garbage (this produced the broken
#     `ESG`/`DAN→S3Y` rows). NT rows that leak via compound Greek SourceTypes are also out of scope.
_OT_BOOKS = {"GEN", "EXO", "LEV", "NUM", "DEU", "JOS", "JDG", "RUT", "1SA", "2SA", "1KI", "2KI",
             "1CH", "2CH", "EZR", "NEH", "JOB", "PSA", "PRO", "ECC", "SNG", "ISA", "JER",
             "LAM", "EZK", "HOS", "JOL", "AMO", "OBA", "JON", "MIC", "NAM", "HAB", "ZEP",
             "HAG", "ZEC", "MAL"}   # EST + DAN excluded (embedded Greek additions — dedicated handling)
# ... but only from the Greek scheme: the Hebrew text of Esther and Daniel has no additions, and Daniel's
# Hebrew/Aramaic renumbering (Dan 3:31 -> KJV 4:1, 6:1 -> 5:31) is ordinary. Excluding them from the
# Hebrew scheme too (2026-07-14) dropped 66 valid Daniel rows.
_BOOKS = {"hebrew": _OT_BOOKS | {"EST", "DAN"}, "lxx": _OT_BOOKS}


def _manual_lxx():
    """Rows written by hand for the lxx scheme (2026-11-22), checked verse by verse against Brenton (helloAO grc_bre) and
    GLAUx (Old Greek Daniel), whose numbering agrees here with Rahlfs. Action `Renumber verse (manual)`.

    Daniel, Old Greek and Theodotion alike: 3:24-90 is the Prayer of Azariah and the Song of the Three (no Hebrew, no KJV
    verse; no row), so Greek 3:91-97 = Hebrew and KJV 3:24-30. Chapter 4 is numbered as KJV (4:1-3 = Hebrew 3:31-33, 4:4 =
    Hebrew 4:1). Chapter 5 ends at 5:30 and 6:1 = KJV 5:31: chapter 6 is numbered as the Hebrew (6:n = KJV 6:n-1).
    Esther stays out: the Greek additions are numbered inside Hebrew verses, so no verse-level row can be right.

    Nehemiah (the Septuagint's 2 Esdras 11-23, read as NEH 1-13 through a book map): chapters 3-4 come from TVTMS already;
    chapter 7 is numbered as KJV (7:68 absent); 10:1 = KJV 9:38 and 10:n = KJV 10:n-1, as in the Hebrew.
    """
    rows = [(f"DAN 3:{v}", f"DAN 3:{v - 67}") for v in range(91, 98)]
    rows += [("DAN 6:1", "DAN 5:31")] + [(f"DAN 6:{v}", f"DAN 6:{v - 1}") for v in range(2, 30)]
    rows += [("NEH 10:1", "NEH 9:38")] + [(f"NEH 10:{v}", f"NEH 10:{v - 1}") for v in range(2, 41)]
    return [(s, d, "Renumber verse (manual)") for s, d in rows]


def fetch(src: Path | None) -> Path:
    if src:
        return src
    if not CACHE.exists():
        import httpx
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        print("downloading TVTMS …", file=sys.stderr)
        r = httpx.get(TVTMS_URL, timeout=120, follow_redirects=True)
        r.raise_for_status()
        CACHE.write_bytes(r.content)
    return CACHE


def _norm(ref: str):
    """'Gen.6:1' / 'Psa.3:Title' -> ('GEN 6:1', verse-token) or None if not a clean single verse."""
    m = _REF.match(ref.strip())
    if not m:
        return None
    book, ch, v = m.group(1).upper(), m.group(2), m.group(3)
    v = "title" if v.lower() == "title" else v
    return f"{book} {ch}:{v}"


def _kjv_shape() -> dict:
    """book -> {chapter: verses} of the KJV standard (data/vrs/eng.vrs)."""
    out: dict = {}
    for ln in (Path(__file__).resolve().parent / "data" / "vrs" / "eng.vrs").read_text(encoding="utf-8").splitlines():
        p = ln.split()
        if p and not ln.startswith("#") and len(p) > 1 and ":" in p[1]:
            out[p[0]] = {int(t.split(":")[0]): int(t.split(":")[1]) for t in p[1:]}
    return out


def _in_kjv(shape: dict, ref: str) -> bool:
    b, cv = ref.split(" ", 1)
    c, v = cv.split(":")
    return v == "title" or (b in shape and int(c) in shape[b] and 1 <= int(v) <= shape[b][int(c)])


def build(src: Path | None = None):
    source = fetch(src)
    lines = source.read_text(encoding="utf-8-sig").splitlines()
    kjv = _kjv_shape()

    rows = {name: [] for name in SCHEMES}
    seen = {name: set() for name in SCHEMES}
    traditions: dict = {}
    for ln in lines:
        c = ln.split("\t")
        if len(c) < 4 or not c[0].strip():
            continue
        stype, sref, stdref, action = c[0].strip(), c[1].strip(), c[2].strip(), c[3].strip()
        if "." not in sref or ":" not in sref:
            continue
        # protestant OT only — deuterocanon (ESG/DAG/2ES/ODA) needs dedicated per-book handling
        book = sref.split(".", 1)[0].upper()
        if book not in _OT_BOOKS | {"EST", "DAN"}:
            continue
        # v1: clean single-verse remaps only — skip ranges/subverses (';' '-' '!')
        if any(ch in sref or ch in stdref for ch in (";", "-", "!")):
            continue
        s, d = _norm(sref), _norm(stdref)
        if not s or not d or s == d:
            continue
        if not _in_kjv(kjv, d):           # the standard side must be a KJV verse (TVTMS 1Ki.5:18 -> 1Ki.5:32)
            continue
        traditions.setdefault((s, d), set()).update(part.strip() for part in stype.split("+"))
        for name, kw in SCHEMES.items():
            if book not in _BOOKS[name]:
                continue
            match = _has_tradition(stype, kw) if name in EXACT else kw in stype
            if match and (s, d) not in seen[name]:
                seen[name].add((s, d))
                rows[name].append((s, d, action))

    have = {r[0] for r in rows["lxx"]}
    clash = [r for r in _manual_lxx() if r[0] in have]
    if clash:
        raise SystemExit(f"manual lxx rows clash with TVTMS rows: {clash[:5]}")
    rows["lxx"] = _reconcile_lxx(rows["lxx"], rows["hebrew"], traditions) + _manual_lxx()

    (OUT_DIR / "schemes").mkdir(parents=True, exist_ok=True)
    reg = []
    for name, rr in rows.items():
        rr.sort(key=lambda r: r[0])
        with (OUT_DIR / "schemes" / f"{name}.tsv").open("w", encoding="utf-8") as fh:
            fh.write(f"# {name} versification -> KJV standard; single-verse diffs only "
                     f"(identity elsewhere). Source: STEPBible TVTMS (CC-BY). shoresh versification.build\n")
            fh.write("source_ref\tstandard_ref\taction\n")
            for s, d, a in rr:
                fh.write(f"{s}\t{d}\t{a}\n")
        reg.append((name, SCHEMES[name], len(rr)))
        print(f"[versification] {name}: {len(rr)} diff rows", file=sys.stderr)

    with (OUT_DIR / "schemes.tsv").open("w", encoding="utf-8") as fh:
        fh.write("# versification scheme registry; standard = KJV. shoresh versification.build\n")
        fh.write("scheme\ttvtms_sourcetype\tn_diffs\tstandard\n")
        fh.write("kjv\t(standard)\t0\tkjv\n")
        for name, kw, n in reg:
            fh.write(f"{name}\t{kw}\t{n}\tkjv\n")
    print(f"[versification] -> {OUT_DIR}", file=sys.stderr)
    return rows


if __name__ == "__main__":
    build()
