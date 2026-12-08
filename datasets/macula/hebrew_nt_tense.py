"""The tense of a verb of the Hebrew New Testaments: past, present or future, by grammar rules (hebrew-nt-analysis v0.19, `tense.parquet`).

    cd datasets && ../shoresh/.venv/bin/python -m macula.hebrew_nt_tense --release macula/data/releases-2026-12-03/hebrew-nt-analysis-v0.18 --out DIR

Reads only the tables of a hebrew-nt-analysis release: the Hebrew verb form (words), the linked Greek verb's tense and mood
(greek_carried), the clause's predicate, force and polarity (scheme/clauses, scheme/segments) and the quotations (speech).
Narration = outside a quotation in MAT, MRK, LUK, JHN, ACT. One row per verb part that a rule reaches; the first rule that applies:

  command     Hebrew imperative, jussive or cohortative, a Greek imperative, or the predicate of a directive clause   עָתִיד
  grc_future  Greek future indicative                                                                              עָתִיד
  grc_past    Greek aorist, imperfect or pluperfect indicative                                                     עָבָר
  narr_pres   Greek present or perfect indicative in narration under a wayyiqtol or qatal, not negated             עָבָר
              (the historical present: a story told in the present)
  grc_pres    any other Greek present or perfect indicative                                                        הֹוֶה
  heb_past    no Greek indicative: wayyiqtol; qatal, unless the Greek verb is a present or perfect                 עָבָר

A verb no rule reaches has no tense of its own (infinitives, participles, most dependent verbs) and gets no row.
Not a model and not checked by hand. Out: DIR/<edition>/tense.parquet, DIR/build.json.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import release_guard  # refuses TBTA and private inputs
from macula.build_text_ids import TEXTS, wid

EDITIONS = ("heb_scg", "heb_mod")
KEYS = ("book", "chapter", "verse", "i", "part")
SEG = ("book", "chapter", "verse", "seg")
NARRATIVE = {"MAT", "MRK", "LUK", "JHN", "ACT"}
PAST, PRESENT, FUTURE = "עָבָר", "הֹוֶה", "עָתִיד"
COMMAND_FORMS = {"imperative", "jussive", "cohortative"}
DIRECTIVE = COMMAND_FORMS | {"prohibitive"}
GREEK_PAST = {"aorist", "imperfect", "pluperfect"}
RULES = {"command": FUTURE, "grc_future": FUTURE, "grc_past": PAST, "narr_pres": PAST, "grc_pres": PRESENT, "heb_past": PAST}


def rule(form: str, tense: str | None, mood: str | None, narration: bool, force: str | None, negative: bool) -> str | None:
    """The first rule that applies. `force` and `negative` are the clause's, given only for the clause's predicate."""
    if form in COMMAND_FORMS or mood == "imperative" or force in DIRECTIVE:
        return "command"
    if mood == "indicative":
        if tense == "future":
            return "grc_future"
        if tense in GREEK_PAST:
            return "grc_past"
        return "narr_pres" if narration and form in ("wayyiqtol", "qatal") and not negative else "grc_pres"
    if form == "wayyiqtol" or (form == "qatal" and tense not in ("present", "perfect")):
        return "heb_past"
    return None


def build(folder: Path, ed: str) -> tuple[list[dict], collections.Counter]:
    read = lambda name, cols: pq.read_table(folder / ed / name, columns=list(cols)).to_pylist()
    greek = {tuple(r[k] for k in KEYS): (r["grc_tense"], r["grc_mood"]) for r in read("greek_carried.parquet", KEYS + ("grc_tense", "grc_mood")) if r["grc_tense"]}
    quoted = {tuple(r[k] for k in SEG) for r in read("speech.parquet", SEG + ("quote",)) if r["quote"]}
    clause_of = {tuple(r[k] for k in SEG): r["clause"] for r in read("scheme/segments.parquet", SEG + ("clause",))}
    clauses = {r["clause"]: r for r in read("scheme/clauses.parquet", ("clause", "pred", "force", "polarity"))}
    rows, n, first = [], collections.Counter(), {}
    for w in read("words.parquet", KEYS + ("class", "form", "seg")):
        if w["class"] != "verb":
            continue
        n["verb parts"] += 1
        key, seg = tuple(w[k] for k in KEYS), tuple(w[k] for k in SEG)
        word = wid(TEXTS[ed], w["book"], w["chapter"], w["verse"], w["i"])
        c = clauses.get(clause_of.get(seg)) or {}
        main = c.get("pred") == word and first.setdefault(word, key) == key
        tense, mood = greek.get(key, (None, None))
        r = rule(w["form"] or "", tense, mood, w["book"] in NARRATIVE and seg not in quoted, c.get("force") if main else None,
                 main and c.get("polarity") == "negative")
        n[r or "no tense of its own"] += 1
        if r:
            rows.append({**{k: w[k] for k in KEYS}, "tense": RULES[r], "rule": r})
    return rows, n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release", required=True, help="a hebrew-nt-analysis release folder")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    release_guard.check(a)
    out, figures = Path(a.out), {}
    if out.exists():
        raise SystemExit(f"{out} exists; give a folder that does not exist yet")
    for ed in EDITIONS:
        rows, n = build(Path(a.release), ed)
        (out / ed).mkdir(parents=True)
        schema = pa.schema([("book", pa.string()), *((k, pa.int64()) for k in KEYS[1:]), ("tense", pa.string()), ("rule", pa.string())])
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), out / ed / "tense.parquet", compression="zstd")
        figures[ed] = {"rows": len(rows), **dict(n), "tense": dict(collections.Counter(r["tense"] for r in rows))}
    (out / "build.json").write_text(json.dumps({"release": Path(a.release).name, "editions": figures}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(figures, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
