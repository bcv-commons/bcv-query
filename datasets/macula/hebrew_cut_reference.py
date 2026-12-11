"""Where a Hebrew word divides: a reference table for scoring tokenizers and word-part models (asked for by anaf, 2026-12-11). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.hebrew_cut_reference --out DIR

OUT/words.parquet, one row per written word (the Tanakh; and the two Hebrew New Testaments, heb_scg = Salkinson-Ginsburg, heb_mod =
Delitzsch):
  side, edition, id            tanakh / nt; wlc / heb_scg / heb_mod; the word id (Tanakh: MACULA's 11-digit word; NT: hebrew-nt-source's)
  ref                          BOOK c:v
  consonantal                  the written letters only (no points, no accents, no maqqef)
  pointed                      the word with its vowel points, dagesh and shin / sin dots; accents (U+0591-U+05AF), meteg and
                               paseq left out
  cuts                         where a part ends inside the word: offsets in `consonantal`, between letters ("1" = after the first
                               letter: ב|ראשית), `,` joined; empty for a word of one part
  kinds                        each part's kind, `+` joined, in order: conj, article, prep, relative, interrogative, stem (any
                               content or function word standing alone), pron_suffix (a pronoun written after the word it belongs to),
                               other_suffix (MACULA's own part after the word: directional ה, paragogic נ / ה);
                               `article~` = an article that is not written (swallowed under a preposition's vowel: לַמֶּלֶךְ), placed
                               at the preposition's end and not counted in `cuts` (the NT: any part with no letters, kind + `~`)
  inflection_cuts              the Tanakh only: our further cuts inside a part (noun and verb endings, verb person prefixes),
                               offsets as `cuts`; made by rule from MACULA's morphology codes (bcv-commons/word-parts v1.1, level 2)
  basis                        how `cuts` was made. Tanakh `macula`: MACULA Hebrew's word division, which follows the Open
                               Scriptures Hebrew Bible morphology, made and corrected by people (not checked again by us). NT
                               `macula` (every part of the word is a form MACULA's Tanakh analyses so, at least 90 % of its
                               occurrences alike), `rule` (a fix of hebrew-nt-source: a rule or a language model's reading), `model`
                               (the tagger's cut; a model, not checked by a person); the weakest part decides
  letters_check                1 where the parts' letters, joined, are the word's letters; 0 where they are not (then `cuts` is
                               left empty: ketiv / qere and other spellings the parts do not follow)
OUT/build.json: sources, licences, counts. OUT/README.md: the same in prose.
Licences: the Tanakh's text WLC (public domain); MACULA Hebrew's division and classes CC BY 4.0 (Clear Bible / Biblica); the level-2
cuts CC BY 4.0 (bcv-commons/word-parts); the New Testaments' texts public domain; their parts CC BY 4.0 (bcv-commons/hebrew-nt-source).
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import unicodedata
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
TAN = DATA / "releases-2026-12-08" / "tanakh-analysis-v0.4-final" / "hbo" / "words.parquet"
NTS = DATA / "releases-2026-12-07" / "hebrew-nt-source-v0.6"
WP = Path.home() / ".cache/huggingface/hub/datasets--bcv-commons--word-parts/snapshots/1809898895f684ca15f6981bf3e78c353d986d20/hebrew/parts.tsv"
LETTER = re.compile(r"[א-ת]")
ACCENT = re.compile(r"[֑-ֽ֯׀׃׆׳״]")
FINAL = str.maketrans("ךםןףץ", "כמנפצ")
PREFIX = {"cj": "conj", "art": "article", "prep": "prep", "rel": "relative"}
RANK = {"macula": 0, "rule": 1, "model": 2}


def cons(s: str) -> str:
    return "".join(LETTER.findall(unicodedata.normalize("NFD", s or "")))


def pointed(s: str) -> str:
    return unicodedata.normalize("NFC", ACCENT.sub("", unicodedata.normalize("NFD", s or "")).replace("־", ""))


def kinds_of(parts: list[dict]) -> list[str]:
    """parts: dicts with class; a prefix class before the first other part, a pronoun after it"""
    out, seen_stem = [], False
    for p in parts:
        c = p["class"] or ""
        if not seen_stem and len(parts) > 1 and c in PREFIX:
            out.append(PREFIX[c])
        elif not seen_stem and len(parts) > 1 and c == "ptcl" and cons(p["text"]) == "ה":
            out.append("interrogative")
        elif seen_stem and c == "pron":
            out.append("pron_suffix")
        elif seen_stem:
            out.append("other_suffix")                  # MACULA's own part after the word: directional ה (סְדֹמָה), paragogic נ / ה
        else:
            out.append("stem")
            seen_stem = True
    if len(out) > 1 and out[-1] == "stem" and (parts[-1]["class"] or "") == "pron" and all(k in PREFIX.values() for k in out[:-1]):
        out[-2:] = ["stem", "pron_suffix"]              # a preposition (or particle) carrying a pronoun: לוֹ, אִתּוֹ
    if "stem" not in out:                               # the last of the particles is the word itself: וְעַל
        out[-1 if out[-1] != "pron_suffix" else -2] = "stem"
    return out


def cut_row(word_letters: str, parts: list[dict]) -> tuple[str, bool]:
    offs, at = [], 0
    for p in parts[:-1]:
        n = len(cons(p["text"]))
        at += n
        if n and at not in offs:                        # a part without letters (an article swallowed under a preposition) is no cut
            offs.append(at)
    ok = "".join(cons(p["text"]) for p in parts).translate(FINAL) == word_letters.translate(FINAL)
    return (",".join(map(str, offs)) if ok else ""), ok


def level2() -> dict[str, list[int]]:
    """MACULA part id -> offsets of our rule cuts inside it (consonantal, from the part's start)"""
    by = collections.defaultdict(list)
    with open(WP, encoding="utf-8") as f:
        next(f)
        for line in f:
            pid, mid, _w, n, _s, _e, text, _k, _feat = line.rstrip("\n").split("\t")
            by[mid].append((int(n), cons(text)))
    out = {}
    for mid, ps in by.items():
        ps.sort()
        at, offs = 0, []
        for _n, t in ps[:-1]:
            at += len(t)
            offs.append(at)
        if offs:
            out[mid] = offs
    return out


def tanakh(rows: list, count: collections.Counter) -> None:
    l2 = level2()
    words = collections.defaultdict(list)
    for r in pq.read_table(TAN, columns=["book", "chapter", "verse", "i", "part", "word", "text", "class", "macula_id", "hidden_article", "lang"]).to_pylist():
        if r["macula_id"]:
            words[r["macula_id"][:11]].append(r)
    for wid, ps in words.items():
        ps.sort(key=lambda r: r["part"])
        w = ps[0]
        letters = cons(w["word"])
        cuts, ok = cut_row(letters, ps)
        ks = kinds_of(ps)
        ks = [k + ("+article~" if p["hidden_article"] else "") for k, p in zip(ks, ps)]
        inner, at = [], 0
        for p in ps:
            inner += [at + o for o in l2.get(p["macula_id"], [])]
            at += len(cons(p["text"]))
        rows.append({"side": "tanakh", "edition": "wlc", "id": wid, "ref": f"{w['book']} {w['chapter']}:{w['verse']}",
                     "consonantal": letters, "pointed": pointed(w["word"]), "cuts": cuts, "kinds": "+".join(ks),
                     "inflection_cuts": ",".join(map(str, inner)) if ok else "", "basis": "macula", "letters_check": int(ok)})
        count[("tanakh", "words")] += 1
        count[("tanakh", "letters_check 0")] += not ok
        count[("tanakh", "words with a cut")] += bool(cuts)
        count[("tanakh", "hidden articles")] += sum(bool(p["hidden_article"]) for p in ps)


def nt(ed: str, rows: list, count: collections.Counter) -> None:
    parts = collections.defaultdict(list)
    for p in pq.read_table(NTS / ed / "parts.parquet", columns=["level", "word_id", "n", "text", "class", "basis"]).to_pylist():
        if p["level"] == 1:
            parts[p["word_id"]].append(p)
    for w in pq.read_table(NTS / ed / "words.parquet", columns=["id", "book", "chapter", "verse", "surface", "class"]).to_pylist():
        ps = sorted(parts.get(w["id"], []), key=lambda p: p["n"])
        if not ps or w["class"] == "verse-number":
            continue
        letters = cons(w["surface"])
        cuts, ok = cut_row(letters, ps)
        basis = max((p["basis"] or "model" for p in ps), key=lambda b: RANK.get(b, 2))
        rows.append({"side": "nt", "edition": ed, "id": w["id"], "ref": f"{w['book']} {w['chapter']}:{w['verse']}",
                     "consonantal": letters, "pointed": pointed(w["surface"]), "cuts": cuts,
                     "kinds": "+".join(k + ("~" if not cons(p["text"]) else "") for k, p in zip(kinds_of(ps), ps)),
                     "inflection_cuts": "", "basis": basis, "letters_check": int(ok)})
        count[(ed, "words")] += 1
        count[(ed, "letters_check 0")] += not ok
        count[(ed, "words with a cut")] += bool(cuts)
        count[(ed, f"basis {basis}")] += 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    rows, count = [], collections.Counter()
    tanakh(rows, count)
    for ed in ("heb_scg", "heb_mod"):
        nt(ed, rows, count)
    cols = list(rows[0])
    pq.write_table(pa.table({c: [r[c] for r in rows] for c in cols}), a.out / "words.parquet")
    kinds = collections.Counter((r["side"], k) for r in rows for k in r["kinds"].split("+"))
    build = {"table": "hebrew cut reference 0.1 (2026-12-11), local",
             "sources": {"tanakh": "tanakh-analysis v0.4 words (MACULA Hebrew WLC lowfat 47db250b: division, classes, hidden article)",
                         "tanakh inflection_cuts": "bcv-commons/word-parts v1.1 (18098988) hebrew/parts.tsv, level 2",
                         "nt": "bcv-commons/hebrew-nt-source v0.6 (58c4a5a8) level-1 parts"},
             "licences": {"text (Tanakh)": "WLC, public domain", "cuts, kinds (Tanakh)": "MACULA Hebrew, CC BY 4.0 (Clear Bible / Biblica); "
                          "follows the Open Scriptures Hebrew Bible morphology (CC BY 4.0)", "inflection_cuts": "bcv-commons/word-parts, CC BY 4.0",
                          "text (NT)": "Salkinson-Ginsburg and Delitzsch, public domain", "cuts, kinds (NT)": "bcv-commons/hebrew-nt-source, CC BY 4.0"},
             "counts": {f"{s}: {k}": v for (s, k), v in sorted(count.items())},
             "kinds": {f"{s}: {k}": v for (s, k), v in sorted(kinds.items())}}
    (a.out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (a.out / "README.md").write_text(__doc__, encoding="utf-8")
    print(json.dumps(build["counts"], ensure_ascii=False, indent=1))
    print(json.dumps(build["kinds"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
