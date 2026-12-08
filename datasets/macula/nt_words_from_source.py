"""The word tables the builders of hebrew-nt-analysis read (a clause_tagger export), from a hebrew-nt-source release (2026-12-07).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_words_from_source --source DIR --out DIR

hebrew-nt-source's level-1 parts with the columns the analysis has and the source does not (word, role, form, person, seg): the same mended table and fix files
hebrew-nt-source is built from (release_hebrew_nt_source, hebrew_nt_level1_fixes), so a part has the same id, text, class, lemma and lexeme in both; checked part
for part against the release. A part with a minted lexeme has its key in `lexeme` and an empty `strong` (it has no Strong's number).
A word cut again keeps the form and person of its verb where it had one verb part and has one now with the same first letters.
Any other verb without a form that a fix file gave (source `rule`: a noun that is a verb) takes the Tanakh's form and person of the same Strong's number with the
same consonants, if at least 9 of 10 Tanakh places have them (tanakh-analysis); else it stays empty.
clauses.parquet and manifest.json are the tagger's: words and segments do not change, only parts.
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import hebrew_nt_level1_fixes as fixes
from macula.build_text_ids import TEXTS, wid

HERE = Path(__file__).resolve().parent
MENDED = HERE / "data" / "clause-tagger" / "export-next-2026-11-28"           # as release_hebrew_nt_source
TAGGER = HERE / "data" / "clause-tagger" / "export"                           # clauses, manifest, the column types


def tanakh_forms() -> dict:
    """(Strong's number, consonants) -> (form, person) where the Tanakh is clear"""
    c = collections.defaultdict(collections.Counter)
    for r in pq.read_table(fixes.TANAKH_WORDS, columns=["strong", "text", "class", "form", "person"]).to_pylist():
        if r["class"] == "verb" and r["form"]:
            c[r["strong"], consonants(r["text"])][r["form"], r["person"]] += 1
    return {k: v.most_common(1)[0][0] for k, v in c.items() if v.most_common(1)[0][1] >= 0.9 * sum(v.values())}


def consonants(t):
    return "".join(x for x in t or "" if "א" <= x <= "ת")


def build(ed: str, source: Path, out: Path) -> dict:
    n, tk = collections.Counter(), tanakh_forms()
    before = pq.read_table(MENDED / ed / "words.parquet").to_pylist()
    wkey = lambda r: (r["book"], r["chapter"], r["verse"], r["i"])
    verb = collections.defaultdict(list)
    for r in before:
        if r["class"] == "verb":
            verb[wkey(r)].append((r["form"], r["person"], r["text"]))
    rows = fixes.apply_parts(ed, fixes.apply(ed, [dict(r) for r in before]))
    src = {p["part_id"]: p for p in pq.read_table(source / ed / "parts.parquet", columns=["part_id", "level", "text", "class", "lemma", "lexeme", "strong"]).to_pylist() if p["level"] == 1}
    now = collections.Counter(wkey(r) for r in rows if r["class"] == "verb")
    seen = set()
    for r in rows:
        if r["class"] == "verse-number":
            continue
        pid = wid(TEXTS[ed], *wkey(r)) + str(r["part"] + 1)
        p = src.get(pid)
        if p is None or pid in seen or (p["text"] or "") != (r["text"] or "") or p["class"] != r["class"] or (p["lemma"] or "") != (r["lemma"] or ""):
            raise SystemExit(f"{ed} {pid}: not the part of {source.name} ({r['text']!r} / {p and p['text']!r})")
        seen.add(pid)
        minted = (p["lexeme"] or "").startswith("hbo:new-")
        n["lexeme from the source, not in the mended table"] += p["lexeme"] != r["lexeme"]
        r["lexeme"], r["strong"] = p["lexeme"], None if minted else p["strong"]
        n["minted lexeme"] += minted
        old = verb.get(wkey(r), [])
        if r["class"] == "verb" and not r["form"]:
            if len(old) == 1 and now[wkey(r)] == 1 and old[0][0] and old[0][2][:2] == (r["text"] or "")[:2]:
                r["form"], r["person"] = old[0][:2]
                n["form of a verb kept"] += 1
            elif r["source"] == "rule" and (r["strong"], consonants(r["text"])) in tk:
                r["form"], r["person"] = tk[r["strong"], consonants(r["text"])]
                n["form of a verb from the Tanakh"] += 1
            else:
                n[f"verb without a form, {r['source']}"] += 1
    if len(seen) != len(src):
        raise SystemExit(f"{ed}: {len(seen):,} parts, {source.name} has {len(src):,}")
    like = pq.read_table(TAGGER / ed / "words.parquet")
    rows.sort(key=lambda r: (*wkey(r), r["part"]))
    first = [wkey(r) for r in like.slice(0, 3000).to_pylist()]
    if first != sorted(first):
        raise SystemExit(f"{ed}: the tagger's table is in another order")
    (out / ed).mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{c: r[c] for c in like.column_names} for r in rows], schema=like.schema), out / ed / "words.parquet")
    for f in ("clauses.parquet", "manifest.json"):
        shutil.copy(TAGGER / ed / f, out / ed / f)
    return {"rows": len(rows), "rows of the tagger's table": like.num_rows, **n}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    fig = {ed: build(ed, a.source, a.out) for ed in ("heb_scg", "heb_mod")}
    (a.out / "build.json").write_text(json.dumps({"source": a.source.name, "editions": fig}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1))


if __name__ == "__main__":
    main()
