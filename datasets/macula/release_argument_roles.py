"""Package bcv-commons/argument-roles: every constituent of every clause of the two clause layouts with its grammatical relation,
voice, frame macrorole and semantic role (macula/build_arg_roles.py; wave 1c, released after research's track D measurement).

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_argument_roles --out DIR [--allow-dirty]

Rebuilds macula/data/arg-roles first (it reads clause-columns and word-senses-ubs as built locally), checks the clause keys
against bcv-commons/clause-columns v1.0's layouts, and writes DIR/data/{hebrew,greek-nt}.parquet, checks.md, README.md,
build.json and SHA256SUMS. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime
import hashlib
import io
import json
import shutil
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import build_arg_roles as B
from macula import release_guard  # refuses TBTA and private inputs
from macula.release_clause_columns import LAYOUTS, check_pins, layout_keys

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = 1
VERSION = "v0.6"
REPO = "bcv-commons/argument-roles"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "datasets/macula"], cwd=ROOT, text=True).strip()
    if dirty and not a.allow_dirty:
        raise SystemExit(f"uncommitted changes in datasets/macula:\n{dirty}")
    check_pins(a.allow_dirty)
    code = subprocess.check_output(["git", "log", "-1", "--format=%h"], cwd=ROOT, text=True).strip() + ("+uncommitted" if dirty else "")
    with contextlib.redirect_stdout(io.StringIO()):
        B.main()
    rows = list(csv.DictReader(open(B.OUT / "roles.tsv", encoding="utf-8"), delimiter="\t"))
    assert rows and list(rows[0]) == B.COLS, list(rows[0])
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "data").mkdir()
    counts = {}
    cols = [c for c in B.COLS if c != "corpus"]
    for name, corpus in (("hebrew", "hbo"), ("greek-nt", "grc")):
        sel = [r for r in rows if r["corpus"] == corpus]
        keys = {r["clause_key"] for r in sel}
        extra = keys - layout_keys(LAYOUTS[name])
        assert not extra, f"{name}: {len(extra)} clause keys not in {LAYOUTS[name]['version']}"
        drop = {"case", "prep_ln"} if corpus == "hbo" else {"prep_lxx", "prep_lxx_lemma", "lxx_case"}
        c_ = [c for c in cols if c not in drop]
        pq.write_table(pa.table({c: pa.array([r[c] for r in sel], type=pa.string()) for c in c_}), a.out / "data" / f"{name}.parquet")
        counts[name] = {"rows": len(sel), "clauses": len(keys), "with_role": sum(1 for r in sel if r["role"]),
                        "prep": sum(1 for r in sel if r["prep"]), "prep_with_role": sum(1 for r in sel if r["prep"] and r["role"])}
    # S4: the per-word context compares across the two sides. Every Hebrew prep_lxx_lemma must be a Greek prep_lemma, and most
    # aligned Septuagint prepositions must get one.
    greek = {r["prep_lemma"] for r in rows if r["corpus"] == "grc" and r["prep_lemma"]}
    heb = [r for r in rows if r["corpus"] == "hbo" and r["prep_lxx"]]
    bad = {r["prep_lxx_lemma"] for r in heb if r["prep_lxx_lemma"] and r["prep_lxx_lemma"] not in greek}
    assert not bad, f"prep_lxx_lemma values that are no Greek prep_lemma: {sorted(bad)[:10]}"
    consistency = {"hebrew prep_lxx": len(heb), "with prep_lxx_lemma": sum(1 for r in heb if r["prep_lxx_lemma"])}
    print("S4 consistency:", consistency)
    shutil.copyfile(B.OUT / "checks.md", a.out / "checks.md")
    (a.out / "README.md").write_text(card(counts), encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    meta = {"schema": SCHEMA, "version": VERSION, "built": datetime.date.today().isoformat(), "code": code, "licence": "CC BY-SA 4.0",
            "layouts": {n: {k: v for k, v in l.items() if k not in ("local", "glob")} for n, l in LAYOUTS.items()},
            "inputs": {"clause-columns": "bcv-commons/clause-columns v1.4 (verb, voice)", "word-senses": "bcv-commons/word-senses v0.1",
                       "lxx": "GLAUx Septuagint parses (CC BY-SA 4.0), spine-releases lxx-glaux-2026-10-10",
                       "macula": "MACULA Hebrew and Greek trees, frames, Septuagint alignment column (CC BY 4.0)"},
            "not_read": ["BHSA", "TBTA", "English text as evidence"], "counts": counts,
            "files": {str(p.relative_to(a.out)): sha256(p) for p in files}}
    (a.out / "build.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    (a.out / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(a.out)}\n" for p in files), encoding="utf-8")
    print(f"{a.out}: " + ", ".join(f"{n} {c['rows']:,} rows" for n, c in counts.items()) + f"; code {code}")
    return 0


def card(c: dict) -> str:
    h, g = LAYOUTS["hebrew"], LAYOUTS["greek-nt"]
    hp, gp = c["hebrew"], c["greek-nt"]
    return f"""---
license: cc-by-sa-4.0
language: [hbo, arc, grc]
pretty_name: Argument roles for the Hebrew and Greek clause layouts
tags: [bible, hebrew, greek, semantic-roles, rrg, prepositions, louw-nida, septuagint]
configs:
- config_name: hebrew
  data_files: data/hebrew.parquet
- config_name: greek-nt
  data_files: data/greek-nt.parquet
---

# Argument roles ({VERSION})

Every constituent of every clause of the two bcv-commons clause layouts, with its grammatical relation, the clause's voice, the verb
frame's macrorole and a semantic role: actor, undergoer, recipient, addressee, goal, source, location, time, accompaniment,
instrument, means, beneficiary, agent and others. These are what a translation into another language needs to choose case markers,
prepositions and voice.

| config | layout (pinned) | constituents | with a role | preposition phrases with a role |
|---|---|---|---|---|
| `hebrew` | [{h['repo']}](https://huggingface.co/datasets/{h['repo']}) {h['version']} (`{h['revision'][:8]}`) | {hp['rows']:,} | {hp['with_role']:,} | {hp['prep_with_role']:,} of {hp['prep']:,} |
| `greek-nt` | [{g['repo']}](https://huggingface.co/datasets/{g['repo']}) {g['version']} (`{g['revision'][:8] or 'revision to fill in'}`) | {gp['rows']:,} | {gp['with_role']:,} | {gp['prep_with_role']:,} of {gp['prep']:,} |

Join a row to its clause by `clause_key`: the Hebrew layout's `clause_key`, the Greek layout's `first`, as in
[bcv-commons/clause-columns](https://huggingface.co/datasets/bcv-commons/clause-columns).

## Changes

- v0.6: keyed to greek-nt-clause-layout v0.11 (the speech mends of 2026-12-10, reported by bible-song-builder: speeches the speaker data had lost are filled in from the Greek, spans added, cut or ended where the Greek shows it): 29,706 Greek rows (29,698), 11 keys new and 3 gone where a quotation now starts or ends inside a line; built on bcv-commons/clause-columns v1.7. Greek: 9 constituents gone and 9 new on the recut lines,
  `verb` and `voice` on 4. Hebrew: `voice` follows clause-columns v1.6 (a niphal whose subject acts is active): 1,419
  constituents; the Septuagint verse map of 2026-12-08: `lxx_case` on 36, `prep_lxx_lemma` on 1; `role_basis` on 18, `role` on 2.
- v0.5: keyed to greek-nt-clause-layout v0.9 (v0.1 to v0.4: v0.7). Greek only; Hebrew is identical. The Greek layout has 16
  more lines: a short quotation inside a quotation that began in the middle of a line is a line of its own from v0.8 on (no key
  is gone). 16 constituents move to the new line's key with the same words; on 10 of them `verb` and `voice` change, since the
  new line has no verb or its own (7 lose the verb of the line they were cut from, 3 take the new line's). Three one-word
  objects, the first word of the inner quotation read as the object of the verb of saying, are no constituent any more; one
  object and one predicate are a word shorter; one row of a shortened line changes its `verb` and `voice` (48,186 -> 48,183
  rows; clauses with a row 26,463 -> 26,472). Nothing else changes.
- v0.4: MACULA Hebrew's Septuagint-form attribute swaps ξ and χ in every form (ἐχ for ἐξ, ἤρχατο for ἤρξατο; our text fault
  F0016). The form is now read with the two letters swapped back, so it is found in its GLAUx verse. Hebrew only: `prep_lxx`
  changes on 559 rows (rows with a `prep_lxx_lemma` go from 27,600 to 28,075) and `lxx_case` on 2,245. Through those,
  `role` changes on 402 rows (216 get a role they lacked, 41 lose one) and `role_basis` on 608. Greek is identical.
- v0.3: two rules corrected, Hebrew only. (1) The object of a causative verb that MACULA's frame calls A0 was `actor`; it is
  now `undergoer`, basis `frame_causative` (6,052 rows), and the causer, which had no role, is `actor` (1,483 rows). (2) לְ that
  the Septuagint gives as a bare dative was always `recipient` (5,265 rows); it is now split by the verb: `addressee` after a
  verb of speaking (1,011), `recipient` after a verb of giving (871), `beneficiary` after another verb (2,029), and no role in
  a verbless clause or with הָיָה (1,354; the basis `lxx_dative_verbless` is kept). A sample of 180 changed rows, drawn and
  sealed before judging and read by blind model judges from the Hebrew alone (2026-11-19; agreement with a model, not a human
  check): causative object 40 of 40, causer 20 of 20, giving 30 of 30, speaking 25 of 30, another verb 26 of 30 (16 as
  first choice; 8 judged recipient), verbless 17 of 30 as beneficiary (15 judged possessor), which is why that group has no
  role. The values of v0.2 would have agreed in 0, 0, 30, 2, 10 and 0 of those rows.
- v0.2: the Septuagint word is now looked up in its own verse through the verse map (`macula/lxx_verses.py`). GLAUx numbers the
  Septuagint's way (Psalms one off, Jeremiah 25-51 reordered, Daniel 3-4 with the Greek additions), so the lookup found its verse
  for 0.785 of Hebrew words before (Psalms 0.13, Jeremiah 0.45) and 0.867 now; the rest fall back to the form's commonest parse,
  as before. Daniel's words keep the Old Greek: MACULA aligns them to it. `lxx_case` changes on 348 Hebrew phrases (203 in the
  Psalms, 71 in Jeremiah), `role` on 88.

## Columns

| column | in | description |
|---|---|---|
| `clause_key` | both | the layout clause |
| `words` | both | the constituent's word ids inside the clause, in text order, space-joined |
| `head` | both | its first noun, pronoun, adjective or number word; empty when none |
| `relation` | both | the constituent's role in MACULA's tree: s, o, o2, io, p, adv, pp |
| `verb`, `voice` | both | the clause's main verb and voice (clause-columns) |
| `macrorole` | both | the verb frame's label for the constituent (MACULA frames: A0, A1, A2, AA); empty when the frame does not list it |
| `case` | greek-nt | the head's case |
| `prep`, `prep_lemma` | both | the preposition heading the constituent |
| `prep_ln` | greek-nt | the Louw-Nida subdomain of that preposition's sense here (bcv-commons/word-senses) |
| `prep_lxx` | hebrew | the Septuagint word MACULA aligns to the Hebrew preposition |
| `lxx_case` | hebrew | the case of the Septuagint word aligned to the phrase's first noun (GLAUx) |
| `role` | both | the semantic role; empty where the evidence does not decide |
| `role_basis` | both | which rule gave it (below) |

## How the roles are assigned

- **frame / frame_passive:** the verb frame's A0 is the actor, A1 the undergoer (frame_passive: the passive subject), A2 kept as A2.
- **frame_causative (Hebrew, from v0.3):** MACULA's frame gives the object of a causative verb (hiphil) the base verb's A0,
  for הֵבִיא as for הִכָּה and הִצִּיל. In the clause as it stands that object is acted upon, so it is the `undergoer` (v0.2 called
  it actor), and the subject the frame calls AA is the `actor` (v0.2 gave it no role). The basis tells the two apart from
  ordinary frame rows.
- **ln (Greek):** the Louw-Nida subdomain of the preposition's sense names the role. For example, 90.A agent, 90.B instrument,
  84.A source, 84.B goal, 83 location, 67 time, 89.H purpose, 34 accompaniment. With a verb of speaking (Louw-Nida 33), an
  experiencer or goal is the addressee (`ln_speech`, `+speech`).
- **Hebrew preposition phrases,** in this order:
  - `lxx_nt_domain`: the Septuagint's preposition, the case of its noun, and the Louw-Nida domain that noun's lemma has in the
    New Testament. These are read through the New Testament's own (preposition, case, domain) → role table, with at least 8
    examples and 60% agreement.
  - `lxx_nt`: the same without the domain (at least 20 examples, 60%).
  - לְ that the Septuagint gives as a bare dative, by the kind of verb. `lxx_dative_speech`: a verb of speaking (the `+speech`
    verbs, or the verb's SDBH sense here is one of uttering) → addressee. `lxx_dative_transfer`: a verb of giving (its Septuagint
    verb's commonest New Testament sense is Louw-Nida 57.H give or 57.L pay, for this word or for 60% of the Hebrew verb's
    words) → recipient. `lxx_dative_other`: another verb → beneficiary. `lxx_dative_verbless`: a verbless clause or הָיָה, where
    the phrase is a possessor about as often as a beneficiary: the basis is given and the role left empty. (v0.2 called all of
    these recipient.)
  - `hebrew_prep`: כְּ is a comparison (`standard`).
  - `hebrew_domain`: the Hebrew preposition with its noun's SDBH domain, learned from the rows above.
  - `+speech`: a goal with אֶל, לְ or עַל after a verb of speaking (אָמַר, דָּבַר, קָרָא, צָוָה, עָנָה ...) is the addressee.

Nothing comes from BHSA or TBTA, and no English text is used as evidence. No row was checked by hand; a human review of samples is
planned and will be reported here.

## Measured use

A rule-based drafting engine was tested on the Tanakh in six rotating test groups, each drafted by an engine that had not seen it.
The figure is the share of right choices where the role changed the engine's choice:

| use | Indonesian | Swahili | Tagalog |
|---|---|---|---|
| prepositions chosen by Hebrew preposition and role | +7.4 | +16.2 | +5.4 |
| Tagalog case markers (ang / ng) by actor and undergoer | | | +3.6 |

Word-level F1 of the whole draft against the published translation rises by +0.46 (Indonesian) and +0.85 (Swahili) from the
prepositions alone. The Tagalog figure (+0.20) also includes kay / sa chosen by role and by whether the noun refers to a person.

The Greek side has not been measured in drafting yet.

## Licence

CC BY-SA 4.0, because of the UBS senses and the GLAUx parses (the Hebrew layout's clause keys are CC BY 4.0). Credit: MACULA (Clear Bible /
Biblica), United Bible Societies (word senses), GLAUx (KU Leuven, Alek Keersmaekers), make-tanakh-research (the measurements), and
this dataset.
"""


if __name__ == "__main__":
    raise SystemExit(main())
