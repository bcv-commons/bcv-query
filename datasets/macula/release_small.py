"""Package two small source layers that held in research's track D measurement, each as its own HF dataset:

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_small connectives --out DIR [--allow-dirty]
    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_small noun-relations --out DIR [--allow-dirty]
    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_small time-aspect --out DIR [--allow-dirty]
    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_small clause-extras --out DIR [--allow-dirty]

connectives     bcv-commons/clause-connectives v0.1 (macula/build_connectives.py): the opening connective and the kind of link of
                every layout clause
noun-relations  bcv-commons/noun-relations v0.2 (macula/build_noun_relations.py): the relation in every Hebrew construct /
                suffix and Greek genitive pair
Rebuilds the layer, checks clause keys against the pinned layouts where the table has them, writes DIR/data/{hebrew,greek-nt}.parquet,
checks.md, README.md, build.json, SHA256SUMS. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime
import hashlib
import io
import json
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula import build_connectives as C
from macula import build_noun_relations as R
from macula import build_time_aspect as T
from macula import build_clause_extras as X
from macula import release_guard  # refuses TBTA and private inputs
from macula.release_clause_columns import LAYOUTS, check_pins, layout_keys, layout_pins, pins_text

ROOT = Path(__file__).resolve().parents[2]
VERSION = "v0.1"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


CONN_CARD = """---
license: cc-by-sa-4.0
language: [hbo, arc, grc]
pretty_name: Clause connectives of the Hebrew Bible and the Greek New Testament
tags: [bible, hebrew, greek, connectives, discourse, translation]
configs:
- config_name: hebrew
  data_files: data/hebrew.parquet
- config_name: greek-nt
  data_files: data/greek-nt.parquet
---

# Clause connectives ({v})

Every clause of the bcv-commons clause layouts ({nh:,} Hebrew, {ng:,} Greek) with the connective that opens it and the kind of link it
makes, for translations that must choose "then", "but", "because", "now" or nothing where Hebrew writes וְ for almost all of them.

Clause keys: {pins}.

| column | description |
|---|---|
| `clause_key` | the clause (as in bcv-commons/clause-columns) |
| `conn` | the opening connective lemma(s) (Hebrew among the first three words, Greek the first four, plus the connective the Greek layout moves to the clause) |
| `link` | sequence (Hebrew wayyiqtol, וְ + weqatal), disjunctive (וְ + a fronted constituent), circumstantial (וְ + a verbless clause), episode (וַיְהִי / וְהָיָה + setting), and_now (וְעַתָּה), look (הִנֵּה, ἰδού), coordination, development (δέ, οὖν, τότε), contrast, reason, content, purpose, condition, time, result, relative, comparison, asyndetic |
| `relation` | the layout's own relation, as is |
| `line` | the clause-columns `line` (main / background / setting / speech / non-narrative) |

{counts}

## Changes

- v0.4: built on bcv-commons/clause-columns v1.7 and keyed to greek-nt-clause-layout v0.11 (the speech mends of 2026-12-10, reported by bible-song-builder: speeches the speaker data had lost are filled in from the Greek, spans added, cut or ended where the Greek shows it): 29,706 Greek rows (29,698), 11 keys new and 3 gone where a quotation now starts or ends inside a line. Greek: `line` changes on 198 clauses (inside or outside a
  speech now), `relation` on 49, `link` on 16. Hebrew is identical.
- v0.3: built on bcv-commons/clause-columns v1.5 and keyed to greek-nt-clause-layout v0.10, which has the same lines as v0.9.
  Greek only; Hebrew is identical. The layout's speech columns changed (speeches joined over a verse the speaker data leaves out,
  turns across ὁ δέ apart again, a line opened by function words now inside the quotation it opens): `relation` changes on 55
  lines (17 from complement to speech, 6 from coordination to speech, 6 from speech to complement), `link` on 29, `line` on 56.
- v0.2: keyed to greek-nt-clause-layout v0.9 (v0.1: v0.7). Greek only; Hebrew is identical. The Greek layout has 16 more lines: a short quotation inside a quotation that began in the middle of a
  line is a line of its own from v0.8 on (no key is gone):
  29,682 -> 29,698 rows. The layout's speech columns changed (speech inside speech, the seven letters of Revelation 2-3, Paul's
  speech in Acts 22), and with them its `relation`: 373 lines change, 332 of them to `speech` (the line that opens a
  quotation; 230 were complement, 74 asyndetic). `link` follows on 134 lines (77 from asyndetic to content), `line` on 7.

## Measured use

A rule-based drafting engine learned one target word per `link` from Tanakh training text and placed it at the clause's opening
word; tested on the Tanakh in six rotating test groups:

| | connectives right (governed verses) | word F1 of the draft | chrF3 |
|---|---|---|---|
| Tagalog | 0.074 → 0.385 | +2.50 | +0.73 |

In Indonesian and Swahili the drafts already write a connective for nearly every וְ, and adding one by `link` did not help; one
learned word per link is too coarse there (only Indonesian *sekarang* for `and_now` was right more than half the time).

## Licence

CC BY-SA 4.0. Built from MACULA Hebrew and Greek (CC BY 4.0) and the bcv-commons clause layouts (Hebrew CC BY-SA 4.0, Greek CC BY
4.0). Credit: MACULA (Clear Bible / Biblica), make-tanakh-research (the measurements), and this dataset.
"""

NR_CARD = """---
license: cc-by-sa-4.0
language: [hbo, arc, grc]
pretty_name: Noun-to-noun relations in the Hebrew Bible and the Greek New Testament
tags: [bible, hebrew, greek, genitive, construct, possession, translation]
configs:
- config_name: hebrew
  data_files: data/hebrew.parquet
- config_name: greek-nt
  data_files: data/greek-nt.parquet
---

# Noun-to-noun relations ({v})

"The son of Jesse", "the hand of Moses", "the king of Babylon", "an altar of gold", "all the kingdoms", "the mountain of holiness":
Hebrew and Greek join two nouns the same way for all of these, and many languages do not. This dataset gives each pair its relation:
{nh:,} Hebrew pairs (construct + noun, pronominal suffix on a noun) and {ng:,} Greek (a genitive under a noun).

New in v0.2: Greek pairs from MACULA Greek's tree for the genitives the constituents did not pair (a genitive noun or pronoun in
a node of the rule NPofNP or ofNPNP, its head the first noun or pronoun of the other side): 1,002 more Greek pairs. The Hebrew
rows and the 6,255 Greek pairs of v0.1 are unchanged, row for row.

| column | description |
|---|---|
| `head`, `dependent` | MACULA word ids (Hebrew 12 digits, Greek 11) |
| `form` | construct, suffix, genitive |
| `relation` | quantity, kin, part, member, ruler, name, material, measure, origin, time, agent, event_other, attribute, possessor, other |
| `animacy` | the dependent's: person, deity, animal, place, thing, or empty |

Relations are by rule from the UBS domains (SDBH, Louw-Nida), ACAI entity types and short word lists. `agent` (an event noun with
a personal dependent: "the word of the LORD") does not separate subjective from objective genitives ("the fear of the LORD"). The
edges are noisy: sampled pairs look right for kin, ruler, name, part, material and quantity, and mixed for agent, other and Greek
measure. Nothing was checked by hand.

{counts}

## Measured use

A rule-based drafting engine choosing the target's associative marker by (`relation`, `animacy`), tested on the Tanakh in six
rotating test groups:

| | linkers right | precision of the added | word F1 of the draft |
|---|---|---|---|
| Swahili (-a of association with class agreement) | +8.9 points (+13.7 in governed verses) | 0.62 | +0.76 |

In Tagalog the engine's lexicon already carries *ng* / *ni* right 0.73 of the time and the learned marker lost more than it wrote
(word F1 −0.64); in Indonesian it made no difference.

## Licence

CC BY-SA 4.0 (UBS domains, ACAI). Built from MACULA Hebrew and Greek (CC BY 4.0), the UBS dictionaries' domains (CC BY-SA 4.0), ACAI
Biblical Entity Data (CC BY-SA 4.0) and bcv-commons/reference-status. Credit: MACULA (Clear Bible / Biblica), United Bible Societies,
ACAI (BibleAquifer), make-tanakh-research (the measurements), and this dataset.
"""

TA_CARD = """---
license: cc-by-sa-4.0
language: [hbo, arc, grc]
pretty_name: Time, aspect and salience band per clause, Hebrew Bible and Greek New Testament
tags: [bible, hebrew, greek, tense, aspect, discourse, translation]
configs:
- config_name: hebrew
  data_files: data/hebrew.parquet
- config_name: greek-nt
  data_files: data/greek-nt.parquet
---

# Time, aspect and band ({v})

Every clause of the bcv-commons clause layouts ({nh:,} Hebrew, {ng:,} Greek) with its time, aspect and salience band, under one
policy: absolute time for main clauses (discourse time in narration), relative time
(anterior / simultaneous / posterior) in relative, complement, purpose and temporal clauses and for participles and infinitives,
irrealis for commands and wishes, timeless for law, wisdom and poetry outside speech.

Clause keys: {pins}.

| column | description |
|---|---|
| `clause_key` | the clause (as in bcv-commons/clause-columns) |
| `band` | main, background, setting, speech, non-narrative (clause-columns `line`) |
| `time` | past, present, future, timeless, anterior, simultaneous, posterior, irrealis |
| `aspect` | perfective, imperfective, progressive, resultative, stative |
| `basis` | the rule: `<corpus>:<verb form>:<context>`; `...:lxx` where the Septuagint's verb form decided (modal, present or past yiqtol in speech) |
| `lxx`, `agree` | Hebrew only: the time the Septuagint's verb form gives, and whether it agrees (a check, empty on rows it decided) |

Rules from the Hebrew verb form and its context (wayyiqtol, qatal with the Septuagint's future as the prophetic perfect, yiqtol,
weqatal by its chain, participle, הִנֵּה + participle as imminent, verbless clauses), and from the Greek tense-form and mood (the
present indicative in narration as a historical present). Where the rule alone decides, it agrees with the Septuagint's verb form in
0.92 of the comparable Hebrew clauses.

{counts}

## Changes

- v0.5: built on bcv-commons/clause-columns v1.7 and keyed to greek-nt-clause-layout v0.11 (the speech mends of 2026-12-10, reported by bible-song-builder: speeches the speaker data had lost are filled in from the Greek, spans added, cut or ended where the Greek shows it): 29,706 Greek rows (29,698), 11 keys new and 3 gone where a quotation now starts or ends inside a line. Greek: `time` changes on 263 clauses, `band` on 198 (the
  speech band follows the new speeches), `basis` on 66, `aspect` on 2. Hebrew: the Septuagint verse map mended on 2026-12-08
  (clause-columns v1.7): `lxx` changes on 21 clauses, `agree` on 11, `time` on 9, `basis` on 4.
- v0.4: built on bcv-commons/clause-columns v1.5 and keyed to greek-nt-clause-layout v0.10, which has the same lines as
  v0.9. Greek only; Hebrew is identical. With the layout's mended speech columns, `band` changes on 56 lines (52 now inside a
  quotation) and `time` on 40, most of them lines whose relation became speech and that now take absolute time (22 from past to
  present, 8 from simultaneous to present); 8 present indicatives lose the historical present (`basis`), being speech now.
- v0.3: built on bcv-commons/clause-columns v1.4 and keyed to greek-nt-clause-layout v0.9 (v0.1 and v0.2: v0.7). Two things
  reach this table through clause-columns. (1) Hebrew: MACULA Hebrew's Septuagint-form attribute swaps ξ and χ in every form
  (our text fault F0016; mended in clause-columns v1.3). Read with the two letters swapped back, the Septuagint's form is found
  on 5,674 more clauses and lost on 11 (`lxx` set on 43,334 before, 48,997 now), and 162 change their value. Where the
  Septuagint's form decides (yiqtol and qatal in speech and prophecy), `time` changes on 478 Hebrew clauses and `aspect` on
  71; `agree` is set on 4,357 more clauses (agreeing on 0.92 of the comparable clauses, as before). (2) Greek: the Greek layout has 16 more lines: a short quotation inside a quotation that began in the middle of a
  line is a line of its own from v0.8 on (no key is gone):
  29,682 -> 29,698 rows. `band` changes on 7 lines that are now inside a quotation, and `time` on 157, of which 154 are lines
  whose relation in the layout changed (133 to speech, the line that opens a quotation): no complement clause any more, the
  line takes absolute time (76 from simultaneous to present, 42 from anterior to past, 37 from posterior to future).
- v0.2: built on bcv-commons/clause-columns v1.1, whose Septuagint parse is looked up in the right verse where the Septuagint numbers
  verses its own way (the Psalms, Jeremiah, Daniel 3-4). `lxx` changes on 82 Hebrew clauses, `time` on 23.

## Measured use

In a rule-based drafting engine tested on the Tanakh in six rotating test groups: with a Tagalog focus x aspect analyser, verb form
exact +4.8 points at the verbs the key changed; as features of a Swahili verb-slot builder (with the argument roles, clause extras and
connectives), verb exact +2.2 points. Choosing Indonesian *sudah / sedang / akan* or the Swahili tense prefix from `time` / `aspect`
alone did not help.

## Licence

CC BY-SA 4.0. Built from MACULA Hebrew and Greek (CC BY 4.0), GLAUx Septuagint (CC BY-SA 4.0), bcv-commons/clause-columns and the
clause layouts. Credit: MACULA (Clear Bible / Biblica), GLAUx (KU Leuven), make-tanakh-research (the measurements), and this dataset.
"""

EX_CARD = """---
license: cc-by-sa-4.0
language: [hbo, arc, grc]
pretty_name: Polarity, mood, reflexivity and degree, Hebrew Bible and Greek New Testament
tags: [bible, hebrew, greek, negation, mood, reflexive, comparison, translation]
configs:
- config_name: hebrew
  data_files: data/hebrew.parquet
- config_name: greek-nt
  data_files: data/greek-nt.parquet
---

# Clause extras ({v})

Small clause values, by rule: every clause of the bcv-commons clause layouts ({nh:,} Hebrew, {ng:,} Greek).

Clause keys: {pins}.

| column | description |
|---|---|
| `clause_key` | the clause (as in bcv-commons/clause-columns) |
| `polarity`, `neg_word` | negative / affirmative, and the negator's code (clause-columns `neg`) |
| `mood` | declarative, interrogative, directive, conditional, irrealis |
| `reflexive`, `reflexive_basis` | reflexive (Greek reflexive pronoun; Hebrew hithpael / hithpolel without an object, a candidate) or reciprocal (ἀλλήλων) |

{counts}

Degree words (intensifier, comparative, superlative) are built too but not part of this release.

## Changes

- v0.3: built on bcv-commons/clause-columns v1.7 and time-aspect v0.5, keyed to greek-nt-clause-layout v0.11 (the speech mends of 2026-12-10, reported by bible-song-builder: speeches the speaker data had lost are filled in from the Greek, spans added, cut or ended where the Greek shows it): 29,706 Greek rows (29,698), 11 keys new and 3 gone where a quotation now starts or ends inside a line. Greek: `mood` changes on 28 clauses,
  `polarity` and `neg_word` on 2. Hebrew: `mood` on 7 clauses (the Septuagint verse map of 2026-12-08, through time-aspect).
- v0.2: built on bcv-commons/clause-columns v1.4 and time-aspect v0.3, keyed to greek-nt-clause-layout v0.9 (v0.1: v0.7).
  Hebrew: `mood` changes on 159 clauses (155 from declarative to irrealis, 4 back), where the Septuagint's verb form, now found
  for more clauses (text fault F0016, see time-aspect v0.3), reads a yiqtol as modal. Greek: the Greek layout has 16 more lines: a short quotation inside a quotation that began in the middle of a
  line is a line of its own from v0.8 on (no key is gone):
  29,682 -> 29,698 rows; `mood` changes on 7 lines (4 whose relation in the layout is no longer conditional, 3 shortened
  lines whose command is now in the new line), `polarity` on 1 of the shortened lines.

## Measured use

As features of a Swahili verb-slot builder (with the argument roles, time / aspect and connectives) in a rule-based drafting engine:
verb exact +2.2 points together. As a drafting feature of its own (inserting reflexive, intensifier, comparative or conditional
words) it made no difference: these are rare, and the engine already writes most of them.

## Licence

CC BY-SA 4.0. Built from MACULA Hebrew and Greek (CC BY 4.0), bcv-commons/clause-columns and the clause layouts. Credit: MACULA
(Clear Bible / Biblica), make-tanakh-research (the measurements), and this dataset.
"""

LAYERS = {
    "time-aspect": {"repo": "bcv-commons/time-aspect", "version": "v0.5", "build": T, "file": "clauses.tsv", "card": TA_CARD, "keyed": True,
                    "count_col": "time"},
    "clause-extras": {"repo": "bcv-commons/clause-extras", "version": "v0.3", "build": X, "file": "clauses.tsv", "card": EX_CARD, "keyed": True,
                      "count_col": "mood"},
    "connectives": {"repo": "bcv-commons/clause-connectives", "version": "v0.4", "build": C, "file": "clauses.tsv", "card": CONN_CARD, "keyed": True,
                    "count_col": "link"},
    "noun-relations": {"repo": "bcv-commons/noun-relations", "version": "v0.2", "build": R, "file": "pairs.tsv", "card": NR_CARD, "keyed": False,
                       "count_col": "relation"},
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("layer", choices=sorted(LAYERS))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    L = LAYERS[a.layer]
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "datasets/macula"], cwd=ROOT, text=True).strip()
    if dirty and not a.allow_dirty:
        raise SystemExit(f"uncommitted changes in datasets/macula:\n{dirty}")
    check_pins(a.allow_dirty)
    commit = subprocess.check_output(["git", "log", "-1", "--format=%h"], cwd=ROOT, text=True).strip() + ("+uncommitted" if dirty else "")
    with contextlib.redirect_stdout(io.StringIO()):
        L["build"].main()
    rows = list(csv.DictReader(open(L["build"].OUT / L["file"], encoding="utf-8"), delimiter="\t"))
    if L["keyed"]:
        keys = {"hbo": layout_keys(LAYOUTS["hebrew"]), "grc": layout_keys(LAYOUTS["greek-nt"])}
        missing = {c: sum(1 for r in rows if r["corpus"] == c and r["clause_key"] not in keys[c]) for c in ("hbo", "grc")}
        if any(missing.values()):
            raise SystemExit(f"clause keys not in the pinned layouts: {missing}")
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "data").mkdir()
    cols = [c for c in rows[0] if c != "corpus"]
    n, tally = {}, {}
    for corpus, name in (("hbo", "hebrew"), ("grc", "greek-nt")):
        sub = [r for r in rows if r["corpus"] == corpus]
        pq.write_table(pa.table({c: pa.array([r[c] for r in sub], type=pa.string()) for c in cols}), a.out / f"data/{name}.parquet")
        n[name] = len(sub)
        t = {}
        for r in sub:
            t[r[L["count_col"]]] = t.get(r[L["count_col"]], 0) + 1
        tally[name] = t
    vals = sorted(set(tally["hebrew"]) | set(tally["greek-nt"]), key=lambda v: -(tally["hebrew"].get(v, 0) + tally["greek-nt"].get(v, 0)))
    counts = f"| `{L['count_col']}` | Hebrew | Greek |\n|---|---|---|\n" + "\n".join(
        f"| {v} | {tally['hebrew'].get(v, 0):,} | {tally['greek-nt'].get(v, 0):,} |" for v in vals)
    (a.out / "checks.md").write_text((L["build"].OUT / "checks.md").read_text(encoding="utf-8"), encoding="utf-8")
    # (a card without {pins}, noun-relations, is not keyed by layout lines: format ignores the argument)
    (a.out / "README.md").write_text(L["card"].format(v=L.get("version", VERSION), nh=n["hebrew"], ng=n["greek-nt"], counts=counts,
                                                      pins=pins_text()), encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    meta = {"schema": 1, "version": L.get("version", VERSION), "repo": L["repo"], "built": datetime.date.today().isoformat(), "code": commit,
            "licence": "CC BY-SA 4.0", "rows": n,
            "layouts": layout_pins(),
            "not_read": ["BHSA", "TBTA", "English text"], "files": {str(p.relative_to(a.out)): sha256(p) for p in files}}
    (a.out / "build.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    (a.out / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(a.out)}\n" for p in files), encoding="utf-8")
    print(f"{L['repo']} -> {a.out}: hebrew {n['hebrew']:,}, greek-nt {n['greek-nt']:,}; code {commit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
