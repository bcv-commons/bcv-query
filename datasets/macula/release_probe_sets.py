"""Package bcv-commons/hebrew-nt-probe-sets: grammar probes on the Hebrew New Testaments, in a compact form
(macula/probe_sets.py, macula/probe_labels.py, macula/probe_fields.py, macula/probe_changes.toml, macula/probe_dimensions.toml).

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.release_probe_sets --out DIR [--no-rebuild] [--allow-dirty]

Rebuilds the labels, the pairs, the made probes (with the layer model's read-back) and the one-field pairs, then
writes DIR/<edition>/{pairs,fields,probes,changes,clauses}.parquet and CHECKS.json, DIR/<edition>/labels/{kinds,frames,we,we_without,plural_size,relatives}.parquet,
DIR/PIN.json, the two catalogue files, resolve.py, README.md, build.json and SHA256SUMS. Before it writes the hashes
it runs resolve.py --check on what it packed. No Hebrew text and no translation is in the package. Nothing is uploaded.
The pinned hebrew-nt-analysis (probe_diff.PIN) must have its published revision; a test package of a pin not yet
published is made with --allow-dirty and says so on its card.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pyarrow.parquet as pq

from macula import probe_diff as PD
from macula import probe_fields as PF
from macula import probe_labels as PL
from macula import probe_relatives as PR
from macula import probe_sets as PS
from macula import release_guard  # refuses TBTA and private inputs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCHEMA = 1
VERSION = "v0.4"
REPO = "bcv-commons/hebrew-nt-probe-sets"
LABELS = ("kinds", "frames", "we", "we_without", "plural_size", "relatives")      # the Greek side (`*_source`) stays here


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-rebuild", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "datasets/macula"], cwd=ROOT, text=True).strip()
    if dirty and not a.allow_dirty:
        raise SystemExit(f"uncommitted changes in datasets/macula:\n{dirty}")
    if not PD.PIN["revision"] and not a.allow_dirty:
        raise SystemExit(f"hebrew-nt-analysis {PD.PIN['version']} has no published revision in probe_diff.PIN; publish it first")
    code = subprocess.check_output(["git", "log", "-1", "--format=%h"], cwd=ROOT, text=True).strip() + ("+uncommitted" if dirty else "")
    eds = list(PS.EDITIONS)
    if not a.no_rebuild:
        PL.build(eds)
        PR.build(eds)
        PS.build_pairs(eds)
        PS.build_changes(eds, True)
        PF.build(eds)
    a.out.mkdir(parents=True, exist_ok=False)
    counts = {}
    for ed in eds:
        (a.out / ed / "labels").mkdir(parents=True)
        for f in ("pairs.parquet", "fields.parquet", "probes.parquet", "changes.parquet", "clauses.parquet", "CHECKS.json"):
            shutil.copyfile(PS.OUT / ed / f, a.out / ed / f)
        for f in LABELS:
            shutil.copyfile(PL.OUT / ed / f"{f}.parquet", a.out / ed / "labels" / f"{f}.parquet")
        probes = pq.read_table(a.out / ed / "probes.parquet").to_pylist()
        place = {c["clause"]: (c["book"], c["chapter"], c["verse"]) for c in pq.read_table(a.out / ed / "clauses.parquet").to_pylist()}
        books = json.loads((PS.OUT / "PIN.json").read_text(encoding="utf-8"))["books"]
        for r in probes:                                             # every probe keeps its verse: its clauses and every word it changes
            v = place[r["clause"]]
            at = f"{books[v[0]]:02d}{v[1]:03d}{v[2]:03d}"
            if (r["clause_above"] and place[r["clause_above"]] != v) or any(w.split(":")[1][:8] != at for w in r["edit_at"]):
                raise SystemExit(f"{r['probe']}: not within one verse")
        fam = PS.families()
        null = [r for r in probes if fam[r["family"]].get("null")]
        probes = [r for r in probes if not fam[r["family"]].get("null")]      # the null changes are counted apart
        checks = json.loads((a.out / ed / "CHECKS.json").read_text(encoding="utf-8"))
        before = {r["pair"]: r for r in pq.read_table(PS.PREVIOUS / ed / "pairs.parquet").to_pylist()}
        now = pq.read_table(a.out / ed / "pairs.parquet").to_pylist()
        same_pair = lambda o, r: all(o[k] == r[k] or (isinstance(o[k], list) and list(o[k]) == list(r[k] or [])) for k in o)  # noqa: E731
        pairs_moved = {"before": len(before), "kept": sum(1 for r in now if r["pair"] in before and same_pair(before[r["pair"]], r)),
                       "gone": dict(sorted(collections.Counter(o["dimension"] for k, o in before.items() if k not in {r["pair"] for r in now}).items())),
                       "new": dict(sorted(collections.Counter(r["dimension"] for r in now if r["pair"] not in before).items()))}

        def per(rs):
            out = {}
            for f in sorted({r["family"] for r in rs}):
                x, d = [r for r in rs if r["family"] == f], [r for r in rs if r["family"] == f and r["default"]]
                out[f] = {"probes": len(x), "default": len(d), "homograph": sum(1 for r in x if r["homograph"]),
                          "homograph_tanakh": sum(1 for r in x if r["homograph_tanakh"]),
                          "default_homograph": sum(1 for r in d if r["homograph"]),
                          "default_homograph_tanakh": sum(1 for r in d if r["homograph_tanakh"]),
                          "read": sum(1 for r in d if r["read_ok"] is not None), "read_as_meant": sum(1 for r in d if r["read_ok"])}
            return out
        counts[ed] = {"fields": checks["fields"]["families"], "fields_counts": checks["fields"]["counts"], "pairs_moved": pairs_moved,
                      "fields_rows": pq.read_metadata(a.out / ed / "fields.parquet").num_rows,
                      "families": per(probes), "null_families": per(null), "null": len(null), "null_default": sum(1 for r in null if r["default"]),
                      "kept": checks["ids"]["kept"], "before": checks["ids"]["of the release before"],
                      "kept_unchanged": checks["ids"].get("kept, every column of the release before unchanged", 0),
                      "homograph": sum(1 for r in probes if r["homograph"]), "homograph_default": sum(1 for r in probes if r["default"] and r["homograph"]),
                      "homograph_tanakh": sum(1 for r in probes if r["homograph_tanakh"]),
                      "homograph_pointed": sum(1 for r in probes if r["homograph_pointed"]),
                      "tanakh_differs": sum(1 for r in probes if "differs" in (r["donor_tanakh"], r["place_tanakh"])),
                      "spread": checks["default spread"], "one_verse": True,
                      "stem_pairs": sum(1 for d in pq.read_table(a.out / ed / "pairs.parquet", columns=["dimension"]).column("dimension").to_pylist() if d == "stem"),
                      "pairs": pq.read_metadata(a.out / ed / "pairs.parquet").num_rows, "probes": len(probes),
                      "changes": pq.read_metadata(a.out / ed / "changes.parquet").num_rows,
                      "clauses": pq.read_metadata(a.out / ed / "clauses.parquet").num_rows,
                      "default": sum(1 for r in probes if r["default"]),
                      "unit_probes": sum(1 for r in probes if r["clause_above"]),
                      "unit_default": sum(1 for r in probes if r["clause_above"] and r["default"]),
                      "read": sum(1 for r in probes if r["default"] and r["read_ok"] is not None),
                      "read_as_meant": sum(1 for r in probes if r["default"] and r["read_ok"])}
    shutil.copyfile(PS.OUT / "PIN.json", a.out / "PIN.json")
    shutil.copyfile(HERE / "probe_changes.toml", a.out / "probe_changes.toml")
    shutil.copyfile(HERE / "probe_dimensions.toml", a.out / "probe_dimensions.toml")
    shutil.copyfile(HERE / "probe_resolve.py", a.out / "resolve.py")
    for ed in eds:                                                   # the package against the text, by its own resolver
        r = subprocess.run([sys.executable, "-I", str(a.out / "resolve.py"), str(PD.pinned(ed, "words.parquet")), str(a.out / ed), "--check"],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"{ed}: the package does not resolve against the word table: {r.stdout}{r.stderr}")
        counts[ed]["resolve_check"] = r.stdout.strip()
    (a.out / "README.md").write_text(card(counts), encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    meta = {"schema": SCHEMA, "version": VERSION, "built": datetime.date.today().isoformat(), "code": code,
            "licence": "CC BY-SA 4.0", "pin": json.loads((a.out / "PIN.json").read_text(encoding="utf-8")),
            "stores_hebrew_text": False, "stores_translation_text": False, "not_read": ["BHSA", "TBTA", "any translation"],
            "counts": counts, "files": {str(p.relative_to(a.out)): sha256(p) for p in files}}
    (a.out / "build.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    (a.out / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(a.out)}\n" for p in files), encoding="utf-8")
    print(f"{a.out}: {json.dumps(counts, ensure_ascii=False)}; code {code}")
    return 0


def family_table(c: dict, key: str) -> str:
    """per family and edition: probes, default rows, donors whose letters are another word's (edition; Tanakh), read back"""
    s, m = c["heb_scg"][key], c["heb_mod"][key]
    out = ["| family | `heb_scg` probes | default | homograph donor: all, default | in the Tanakh: all, default | `heb_mod` probes | default | "
           "in the Tanakh: all, default |", "|---|---|---|---|---|---|---|---|"]
    z = {"probes": 0, "default": 0, "homograph": 0, "default_homograph": 0, "homograph_tanakh": 0, "default_homograph_tanakh": 0}
    for f in sorted(set(s) | set(m)):
        x, y = s.get(f, z), m.get(f, z)
        out.append(f"| `{f}` | {x['probes']:,} | {x['default']:,} | {x['homograph']:,}, {x['default_homograph']:,} | "
                   f"{x['homograph_tanakh']:,}, {x['default_homograph_tanakh']:,} | {y['probes']:,} | {y['default']:,} | "
                   f"{y['homograph_tanakh']:,}, {y['default_homograph_tanakh']:,} |")
    return "\n".join(out)


def spread_table(c: dict) -> str:
    """the default spread's rows per family under the three rules, for families where the rules differ"""
    out = ["| family | `heb_scg`: first sets' rule | such donors left out | taken last (this set) | `heb_mod`: first sets' rule | left out | taken last |",
           "|---|---|---|---|---|---|---|"]
    k = ("as the first sets chose", "homograph donors out", "homograph donors last (this set)")
    s, m = c["heb_scg"]["spread"], c["heb_mod"]["spread"]
    for f in sorted(set(s) | set(m)):
        x, y = [s.get(f, {}).get(i, 0) for i in k], [m.get(f, {}).get(i, 0) for i in k]
        if len(set(x)) > 1 or len(set(y)) > 1:
            out.append(f"| `{f}` | {x[0]} | {x[1]} | {x[2]} | {y[0]} | {y[1]} | {y[2]} |")
    return "\n".join(out)


def dims(d: dict) -> str:
    return ", ".join(f"{v} `{k}`" for k, v in d.items()) or "none"


FIELD_TITLE = {
    "chain_position": "1. the wayyiqtol chain: first against later (the same subject switch, the narrator's clauses)",
    "chain_switch": "1. the wayyiqtol chain: the same subject against another one (both later in their chain)",
    "qatal_time": "2. qatal: time alone (aspect, mood and the rest held)",
    "qatal_aspect": "2. qatal: aspect alone, complete against result",
    "yiqtol_connective": "3. yiqtol: the connective alone (אִם, כִּי, אֲשֶׁר, none)",
    "yiqtol_time": "3. yiqtol: future against present",
    "participle_line_kind": "4. participle: line kind alone",
    "participle_time": "4. participle: time alone",
    "mood": "5. mood alone",
    "purpose_word": "5. with and without לְמַעַן or פֶּן before the verb",
    "object_definiteness": "6. the object with and without its article",
    "object_who_kind": "6. the object a person against a thing",
    "object_fronted": "6. the object before the verb against after it",
    "lamed_predicate": "8. a clause of הָיָה with a לְ phrase against the verbless clause with that phrase as predicate",
    "possessor_host": "9. the host of a possessor: a suffix on the noun, לְ with a suffix, שֶׁל",
}


def fields_section(c: dict) -> str:
    s, m = c["heb_scg"]["fields"], c["heb_mod"]["fields"]
    z = {"pairs": 0, "one_field": 0, "default": 0, "sites": 0, "contrast_one_field": {}, "no_finite_verb": 0}
    rows = ["| family | `heb_scg` pairs | one field | default | sites | consonants / points / setting | no finite verb | "
            "`heb_mod` pairs | one field | default | sites | consonants / points / setting | no finite verb |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    k = lambda x: " / ".join(str(x["contrast_one_field"].get(t, 0)) for t in ("consonants", "points", "context"))  # noqa: E731
    for f in PF.FAMILIES:
        x, y = s.get(f, z), m.get(f, z)
        rows.append(f"| `{f}` | {x['pairs']} | {x['one_field']} | {x['default']} | {x['sites']} | {k(x)} | {x['no_finite_verb']} | "
                    f"{y['pairs']} | {y['one_field']} | {y['default']} | {y['sites']} | {k(y)} | {y['no_finite_verb']} |")
    titles = "\n".join(f"- `{f}`: {t}" for f, t in FIELD_TITLE.items())
    sc, mc = c["heb_scg"]["fields_counts"], c["heb_mod"]["fields_counts"]
    g = lambda d, key: d.get(key, 0)  # noqa: E731
    return f"""## One-field pairs

Research asked to see a set of fields one at a time. A family here pairs two real clauses that are alike in their
words (the same words, or the words but one in a named way: `words_differ`) and whose clause marks are the same but
for the one field; the frame the clause is said in (a quotation, a letter, the narrator) is held too. The clauses are
of one segment and one to eight words. Of each group of alike clauses and pair of values the first two clauses (the
surest) that hold every other field are taken, at most three pairs per group. `one_field` is the code's check through
the difference function; `sites` counts the clauses. The varied field is the tagger's reading in most families
(`field_basis` `model`): two places with the same words read differently are a pair, and some such readings are
the tagger's mistakes (see below).

{titles}

{chr(10).join(rows)}

**What could not be built, and why.** Where a family has few or no pairs the edition does not write two clauses that
differ in that field alone; nothing is made to fill it. `qatal_aspect` and `yiqtol_time`: no two clauses with the
same words (or the words but the verb) that differ in that value alone. `mood`: mood is said by the verb's form or a
question word, so two clauses alike in their words seldom differ in it; the pairs found are readings of the tagger
(Mark 8:19 and 8:20, both questions; 2 Corinthians 11:11 and 12:3, both statements), and none is in the default spread. `object_definiteness`, `object_who_kind`, `object_fronted`: the object's
article, its noun's kind and its place change other things with them in nearly every pair of real clauses
(`heb_scg` groups with two values: {g(sc, 'object_definiteness: art: groups with two values')}, {g(sc, 'object_who_kind: objnoun: groups with two values')}, {g(sc, 'object_fronted: order: groups with two values')}). The made families of v0.3 (`definiteness`,
`swap_object_noun`, `null_order`) remain the probes for them. `lamed_predicate`: of the verbal clauses with a לְ
phrase ({g(sc, 'lamed_predicate: verbal clauses with a לְ phrase'):,} and {g(mc, 'lamed_predicate: verbal clauses with a לְ phrase'):,}) {g(sc, 'lamed_predicate: verbal clauses with a verbless match, הָיָה')} and
{g(mc, 'lamed_predicate: verbal clauses with a verbless match, הָיָה')} are a clause of הָיָה whose verbless twin the edition writes (`אֲשֶׁר הָיָה לָכֶם`, `אֲשֶׁר לָכֶם`); another
verb with its verbless twin ({g(sc, 'lamed_predicate: verbal clauses with a verbless match, another verb')} and {g(mc, 'lamed_predicate: verbal clauses with a verbless match, another verb')}) says more than the copula and is not taken. The pairs of
הָיָה keep `one_field` false: the verb brings its time with it (past against present), which is listed in
`dimensions`. `possessor_host`: {g(sc, 'possessor_host: nouns with a possessor, suffix'):,} and {g(mc, 'possessor_host: nouns with a possessor, suffix'):,} nouns with a possessor suffix, {g(sc, 'possessor_host: nouns with a possessor, lamed')} and
{g(mc, 'possessor_host: nouns with a possessor, lamed')} with לְ and a suffix after them, none with שֶׁל in a short clause; the same noun with the same possessor in two
hosts stands {g(sc, 'possessor_host: a noun with the same possessor in two hosts anywhere (the rest of the clause free)')} and {g(mc, 'possessor_host: a noun with the same possessor in two hosts anywhere (the rest of the clause free)')} times anywhere, and the pairs whose other words agree are not
the same construction (`עֵינֵיכֶם` your eyes, `עֵינַיִם לָכֶם` you have eyes): `one_field` false.

**Read by the building agent** (a language model, not a person; up to 15 pairs per family, against the Hebrew):
the chain pairs are what they say (`וַיִּקְרָא` after a qatal against the same word after a wayyiqtol, John 1:15 and
7:37), and so are the subject switches (John 1:23 John answers the priests, 1:26 `וַיַּעַן ... וַיֹּאמַר`); the
connective pairs are good minimal pairs (`כִּי יְשַׁלַּח אִישׁ אִשְׁתּוֹ`, `אִם יְשַׁלַּח אִישׁ אִשְׁתּוֹ`, Matthew 5:31-32);
`object_fronted` has one, `וְזֶרַע לֹא הִשְׁאִיר` against `וְלֹא הִשְׁאִיר זֶרַע` (Matthew 22:25, Mark 12:20). Where the
same words stand in two parallel passages and the tagger reads the time or line kind differently (`אֲשֶׁר קָטֹנְתִּי`,
Luke 3:16 and Matthew 3:11), the contrast is the tagger's, not the Hebrew's: such pairs have `contrast_in` `context`
and `field_basis` `model`, and the default takes them after the pairs whose letters differ.
"""


def card(c: dict) -> str:
    s, m = c["heb_scg"], c["heb_mod"]
    pin = PD.PIN
    configs = "".join(f"- config_name: {t}_{ed}\n  data_files: {ed}/{t}.parquet\n" for ed in ("heb_scg", "heb_mod")
                      for t in ("pairs", "fields", "probes", "changes", "clauses"))
    rev = f"revision `{pin['revision'][:8]}`" if pin["revision"] else "**a test build: this version of it is not yet published**"
    fam = lambda e, f, k: e["families"].get(f, e["null_families"].get(f, {})).get(k, 0)  # noqa: E731
    return f"""---
license: cc-by-sa-4.0
language: [he]
pretty_name: Grammar probes on the Hebrew New Testaments
tags: [bible, hebrew, new-testament, grammar, probes, translation]
configs:
{configs}---

# Grammar probes on the Hebrew New Testaments ({VERSION})

Short Hebrew clauses with one thing changed, to ask a translation model how a target language marks that thing. A
model that translates from Hebrew is given a clause and the same clause with one change (the subject in the plural,
`לֹא` added, a person where a thing stood); where its two answers differ is a hypothesis about the target language's
grammar. The clauses are those of two Hebrew New Testaments: Salkinson-Ginsburg (`heb_scg`, pointed) and Delitzsch
(`heb_mod`, read without points).

**The set holds no Hebrew text.** A probe is a place in the text and one named change. A clause is its id with its
first and last word; a changed word is a pointer to a real word of the same edition that has the wanted form (a
donor). The text is made from the word table of
[bcv-commons/hebrew-nt-analysis](https://huggingface.co/datasets/bcv-commons/hebrew-nt-analysis) ({pin['version']},
{rev}; `<edition>/words.parquet`, the same file since v0.8; `PIN.json` has its SHA-256)
with `resolve.py`, which stands alone:

```
python resolve.py heb_scg/words.parquet heb_scg --check                 # every clause against its hash
python resolve.py heb_scg/words.parquet heb_scg pr:heb_scg:000042 --plain
```

| | `heb_scg` | `heb_mod` |
|---|---|---|
| real pairs | {s['pairs']:,} | {m['pairs']:,} |
| one-field pairs (`fields`, new in v0.4) | {s['fields_rows']:,} | {m['fields_rows']:,} |
| made probes (without the null changes) | {s['probes']:,} | {m['probes']:,} |
| probes of v0.3 (the null changes too) standing with the same id | {s['kept']:,} of {s['before']:,} | {m['kept']:,} of {m['before']:,} |
| changes of the catalogue that have probes | {s['changes']:,} | {m['changes']:,} |
| probes marked `default` | {s['default']:,} | {m['default']:,} |
| of these, read back by the layer model | {s['read']:,} | {m['read']:,} |
| read back as meant | {s['read_as_meant']:,} | {m['read_as_meant']:,} |
| probes on a noun with its relative clause | {s['unit_probes']:,} | {m['unit_probes']:,} |
| of these, in the default spread | {s['unit_default']:,} | {m['unit_default']:,} |
| probes whose donor's letters are another word's in the edition (`homograph`) | {s['homograph']:,} | {m['homograph']:,} |
| probes whose donor's letters are another word's in the Tanakh (`homograph_tanakh`) | {s['homograph_tanakh']:,} | {m['homograph_tanakh']:,} |
| null probes (families `null_*`, counted apart) | {s['null']:,} | {m['null']:,} |
| of these, marked `default` | {s['null_default']:,} | {m['null_default']:,} |
| clauses named | {s['clauses']:,} | {m['clauses']:,} |

Nothing here was made from a translation: the set is the same for every target language. What is not the same for
every language is which changes matter; see "Limits".

## Ids

- clause `cl:<edition>:<BOOK>.<chapter>.<verse>.<segment>` (the clause scheme's id);
- word `scg:` (Salkinson-Ginsburg) or `del:` (Delitzsch) + book number (2 digits, `PIN.json` `books`), chapter (3),
  verse (3), word (3); the word is the row of the word table with `i` = word - 1;
- word part `<word id>.<part>`, the part counted from 1 (the word table's `part` + 1);
- pair `pp:<edition>:<n>`, one-field pair `pf:<edition>:<n>` (v0.4; numbered anew in each version until research has
  read them), probe `pr:<edition>:<n>`. From v0.2 on, a pair or probe that stands as it stood (the same
  place, edits and text) keeps its number; a new one is numbered after the last of the release before, and a number
  that is gone is not given again. The numbers of v0.1 are not those of v0.2.

Every probe lies within one verse: its clause, the clause above it, and every word it changes.

## Tables (per edition)

**`pairs`**: two real clauses that differ in one thing.

| column | |
|---|---|
| `pair`, `a`, `b` | the pair's id and the two clauses |
| `carrier` | `clause`: the two clauses alone show the change; `verse`: the words are the same, the setting differs, and the model must be given the verses |
| `dimension`, `from`, `to` | the change, in the names of `probe_dimensions.toml` (`subject_number`, `polarity`, `swap_noun`, ...; of the setting: `hearer_kind`, `we`, `plural_size`); the value in `a` and in `b` |
| `a_at`, `b_at` | the word parts that differ |
| `with` | what goes with the change (a form that has no gender, the marks a negator brings) |
| `marks_differ` | clause marks the tagger reads differently beside the change (its reading of the time, the order's name): listed, not counted as a second change |
| `bearer`, `from_kind`, `to_kind` | for a swapped word: what it bears in the clause, and a noun's or verb's kind in each clause (Hebrew head words, see `labels/kinds`) |
| `found_by` | `same_words` (another form), `swap`, `small_word`, `constituent` (one more), `same_words_other_setting` |
| `moves` | which of the seventeen target features of the first experiment the change can move (a hint, not a limit) |
| `sure` | the lowest sureness among the constituents of both clauses and the marks the change is named by |
| `known_words` | every word of both clauses is a form the Tanakh has (its lexeme and form are that form's, not a model's guess) |
| `plain_differs` | the two texts differ without points |
| `a_check`, `b_check` | the first 8 hex digits of the SHA-256 of each clause's text |

**`fields`** (new in v0.4): two real clauses that differ in one named field and are the same in every other: the
fields research asked to see one at a time. Nothing is made: both clauses are the edition's. See *One-field pairs*.

| column | |
|---|---|
| `pair`, `a`, `b`, `family` | the pair's id, the two clauses, the family (below) |
| `field`, `from`, `to` | the field varied (a clause mark of the clause scheme, or one read from the words: `object_article`, `object_kind`, `possessor_host`) and its value in `a` and in `b` |
| `held` | the fields checked to be the same in both: every clause mark of the scheme and the frame the clause is said in, but the field, what goes with it, the chain's id and place, and the marks of `marks_differ` |
| `marks_differ` | marks that rest on the neighbours or follow from the words (`relation`, `transitivity`, `pattern`, `rule`, `neg_scope`), where they differ: listed, not held |
| `words_differ` | how the words of the two clauses may differ in the family: `exact` (the same words), `verb` (the predicate's lexeme, nothing else), `cj` (the connective that opens the clause), `art` (the object's article), `objnoun` (the object's noun), `order` (the same words in another order), `verb_dropped` (the verb of a clause of `הָיָה`), `host` |
| `dimensions` | what the difference function of `probe_dimensions.toml` names between the two clauses |
| `one_field` | the difference function finds no other difference in the words than `words_differ` allows, and every held field is the same |
| `carrier` | `verse`: the same words, the contrast is in the setting and the model must be given the verses; `clause`: the words differ |
| `contrast_in` | where the two clauses differ: `consonants`, `points` (only in the vowel points), `context` (in neither: the setting alone) |
| `expected_kind` | what a target should change, a code: `sequence_marker`, `subject_reference`, `tense`, `aspect`, `conjunction`, `mood`, `purpose_link`, `object_marking`, `word_order`, `copula`, `possession` |
| `moves` | research's feature numbers, as in `pairs` |
| `field_basis` | the basis of the field in the two clauses: `model` (the tagger's reading), `derived` (by rule), `words` (read here from the words) |
| `no_finite_verb` | one of the two clauses has no finite verb (a participle, an infinitive, a verbless clause): the place research's pilot found answered otherwise |
| `default` | in the default spread: one-field pairs of sureness 0.8 and more, at most 60 per family, one per clause `a`; consonant-differing pairs first, then points, then the setting |
| `sure`, `known_words`, `a_check`, `b_check` | as in `pairs` |

**`probes`**: a place with one change made by code.

| column | |
|---|---|
| `probe`, `clause` | the probe's id and the place |
| `since` | the version since which the probe has stood as it is (its id is that release's), or `{VERSION}` |
| `clause_above` | for a probe on a noun with its relative clause: the clause the noun stands in. The place is then that clause followed by `clause` (the relative clause); `at` is the noun |
| `family`, `change` | the family of `probe_changes.toml` and the change (`subject_person:3>1`, `swap_object_noun:>אָדָם`, `add_negator`) |
| `dimension`, `from`, `to`, `moves` | as in `pairs`; `none` for a null change |
| `at` | the word part the change is about |
| `edit_op`, `edit_at`, `edit_from` | the edits, in order: `put` (the donor `edit_from` stands where the word `edit_at` stood), `add_before`, `add_after`, `drop`, `move_before` |
| `sure`, `known_words`, `plain_differs` | as in `pairs`, of the place and the made clause |
| `made_one` | the difference function reads the made clause against the place and names this one change, or for a null change of spelling no change at all (only for `put`) |
| `read_moved`, `read_role`, `read_ok` | the read-back (default probes only): the clause marks the layer model reads differently in the changed verse, whether a replaced word keeps its relations in the tree, and whether both are as the change allows |
| `with` | what comes with the change: `conjunction:added` or `conjunction:dropped` (a change of tense to or from `וַיֹּאמֶר`, `וְאָמַר`, forms written with the conjunction), `agrees:verb` or `agrees:pronoun` (the word of the relative clause that takes the noun's new number), `agrees:verb_above` (the verb of the clause above, where the noun is its subject), `attested:verb` (a null change of order: the edition writes this verb with both orders) |
| `homograph`, `donor_lexemes`, `donor_classes` | of the made word (the donor): its letters without points are, elsewhere in the same edition, a word of another lexeme or another class; and how many other lexemes and classes. Of several donors the most. A probe with no donor (a word dropped or moved) has `false` and 0 |
| `donor_forms`, `donor_share` | how many other forms of the same word (the same lexeme and class in another tense, person, number, state) the edition writes with those letters; and the share of the places of those letters that are the donor's lexeme and class |
| `homograph_pointed`, `donor_lexemes_pointed`, `donor_classes_pointed` | `heb_scg` only: the same of the pointed form, in the edition or in the Tanakh (the word table reads a pointed form the Tanakh has in one way, so the edition alone shows none) |
| `homograph_tanakh`, `donor_lexemes_tanakh`, `donor_classes_tanakh` | the Tanakh (MACULA Hebrew) has another lexeme or class for the donor's letters without points. In `heb_mod` this is the column to filter on: its word table gives a written form the Tanakh has one lexeme and class in every place, so `homograph` is nearly always false there |
| `donor_tanakh`, `place_tanakh` | `agrees`, `differs` or `absent`: whether the Tanakh has the written form (pointed in `heb_scg`, the letters in `heb_mod`) with the reading the word table gives the donor, and the word it replaces: lexeme, class and, of a verb, the tense form. `differs` is most often a wrong tense form in the table (`שָׁלוּחַ` read as an active participle); such a probe is never in the default spread |
| `subject_frame_to`, `subject_frame_to_basis` | family `stem_voice`: the frame label (A0, A1, AA) of the subject under the new stem, looked up in [bcv-commons/hebrew-verb-frame-labels](https://huggingface.co/datasets/bcv-commons/hebrew-verb-frame-labels) (`derived`); empty where that table settles none. The label before the change is the clause's `subject_frame` |
| `default` | in the default spread: at most 30 per change (90 for `subject_gender`), sureness 0.9 and more, all words known, one change, different without points, no word the Tanakh reads otherwise, one per word first; a donor whose letters are another word's (in the edition, then in the Tanakh) is taken after the others |
| `check`, `made_check` | hash of the place's text and of the made clause's |

**`changes`**: the catalogue as built: `change`, `family`, `dimension`, `how`, `moves`, and the counts `probes`,
`sure_probes`, `default_probes`, `read_as_meant`, `words` (different words changed).

**`clauses`**: every clause named: `clause`, `book`, `chapter`, `verse`, `first`, `last` (word ids), `words`, `check`,
`check_plain`, `sure`, `same_text` (short clauses with this very text), the setting: `frame` (quotation | letter
| none), `quote_level` (1, or 2 and 3 for a quotation inside a quotation) and `quote_around` (the quotation around
it), `hearer_kind`, `hearer_number`, `we` (i | e, where the clause's first person plural has one value), and the
frame labels of the clause scheme: `subject_frame`, `object_frame` (A0, A1, AA, A2; of the subject said, else of the
unsaid one; of the first object) with `subject_frame_basis`, `object_frame_basis` (`derived`: looked up by the
verb's lexeme and stem in a table counted on the Tanakh; `model`: the same, the stem read by a model). Empty where
the table settles no label. The informative case is the niphal: its subject is A1 with most verbs and A0 with others.

**`labels/`**, keyed like hebrew-nt-analysis (`book`, `chapter`, `verse`, `i`, `part`) or by clause: `kinds` (a noun's
or verb's kind as a Hebrew head word: `אָדָם`, `מִשְׁפָּחָה`, `עַם`, `אֱלֹוהַּ`, `גּוּף`, `חַיָּה`, `צֶמַח`, `מַאֲכָל`, `כְּלִי`, `בִּנְיָן`,
`מָקוֹם`, `חֹמֶר`, `עִנְיָן`; verbs `אֲמִירָה`, `תְּנוּעָה`, `הֲוָיָה`; `kind_basis` `linked`: read off the Greek word at the
place through word links, `entity`, `entity_lexeme`), `frames` (per clause: quotation, letter or none, the
quotation's level and the quotation around it, speakers and hearers as coded ids, the hearers' kind and number),
`we` (the value of
[bcv-commons/inclusive-we](https://huggingface.co/datasets/bcv-commons/inclusive-we) on the Hebrew word), `we_without`
(the value without one voting edition, where it differs: a language must not be tested on its own vote),
`plural_size` (how many a plural covers where the text says it: few rows), `relatives` (a relative clause with the
noun it hangs on: `rel_clause`, `above_clause`, `head` and its class, number, gender, definiteness and role above;
`rel_role`, what the noun is inside the relative clause: `s` subject, `o` object, `pp` after a preposition, `poss`
owner, `place` taken up by `שָׁם`, `adv` a day or place with nothing taking it up, `other`; `rel_role_basis`
nominal | antecedent | agreement | resumed | gap | none; `rel_also`, a second reading the text allows; `rel_resumed`,
the pronoun that takes the noun up; `sure`, the tree's sureness of the link; `short`, both clauses of 6 words or fewer).

## Families

Probes, rows of the default spread, and how many have a donor whose letters without points are another word's: in
the edition's own table (`homograph`; all probes, default rows) and in the Tanakh (`homograph_tanakh`).

{family_table(c, "families")}

The null changes, counted apart:

{family_table(c, "null_families")}

{fields_section(c)}

## Changes from v0.3

- **Built on hebrew-nt-analysis {pin['version']}** (v0.3 had v0.11): the speech tables mended in v0.12 and v0.13, the
  clause scheme file 0.7 with the wayyiqtol chain (`wayyiqtol_pos`, `wayyiqtol_chain`, `wayyiqtol_ord`: context marks
  for the difference function, like `line_kind`). The word table is the same file, so are the hashes. What the move
  shifts in the families of v0.3: of the real pairs {s['pairs_moved']['kept']:,} of {s['pairs_moved']['before']:,}
  (`heb_scg`) and {m['pairs_moved']['kept']:,} of {m['pairs_moved']['before']:,} (`heb_mod`) stand with their ids and
  every column; gone {dims(s['pairs_moved']['gone'])} and {dims(m['pairs_moved']['gone'])}, new {dims(s['pairs_moved']['new'])} and
  {dims(m['pairs_moved']['new'])} (the hearers of the mended speeches). Of the made probes {s['kept']:,} of {s['before']:,} and
  {m['kept']:,} of {m['before']:,} (the null changes too) stand with their ids ({s['kept_unchanged']:,} and
  {m['kept_unchanged']:,} with every column of v0.3 unchanged); no probe is new.
- **One-field pairs** (`fields`, families below): every row has an expected kind a reader can test on the target side,
  says where its contrast shows (`contrast_in`), and is marked where a clause has no finite verb.
- What research's report on v0.3 asked to keep stays: the homograph columns (donors with another reading cost
  nothing measurable), `stem_voice` as it is, `subject_gender` with 90 rows per change.
- **Research's item 7 needs nothing new**: the made family `swap_subject_noun` (a person where a thing stood and the
  other way) is the probe for it.

## Changes in v0.3 (from v0.2)

- Built on hebrew-nt-analysis {pin['version']}: the speech table with quotations inside quotations, the frame labels
  of the clause scheme (0.4). The word table is unchanged, so are the hashes. {s['kept']:,} of {s['before']:,}
  (`heb_scg`) and {m['kept']:,} of {m['before']:,} (`heb_mod`) probes of v0.2 stand as they stood and keep their ids
  ({s['kept_unchanged']:,} and {m['kept_unchanged']:,} with every column of v0.2 unchanged); the others were made
  again with another donor (see the next point) and have new ids.
- **Homograph columns** on the made word. A first run on v0.2 (a model reading the text without points) misread made
  words whose letters are another word's too. The columns say so per probe, from the edition's own table and from
  the Tanakh. Where several words fit as a donor, one whose letters are no other word's in the edition is now
  taken. In the default spread such donors are taken last and not left out: leaving them out would cost the rows of
  the table below, most in families where every form is such a word (`אֹתוֹ` is also `אִתּוֹ`, `אַתָּה` also `אֹתָהּ`).

{spread_table(c)}

- **A word the Tanakh reads otherwise** (`donor_tanakh`, `place_tanakh` `differs`: {s['tanakh_differs']:,} and
  {m['tanakh_differs']:,} probes) is no longer in the default spread. The misreading the first run named
  (`שָׁלוּחַ` put for a past tense and read as a noun) is of this kind, not a homograph in the edition's table: the
  table calls the passive participle an active one.
- **Null changes** (families `null_spelling`, `null_order`): changes that should move nothing in a target, as a floor
  of noise per run. They are counted apart and are not among the changes of the seventeen features.
- **`stem_voice`**: a made change between an active stem and its passive (qal and niphal, piel and pual, hiphil and
  hophal) in clauses with a finite verb and no object, the subject's frame label under the new stem beside it. The
  real pairs of the dimension `stem` stay as few as they were; see "Limits".
- `subject_gender`: 90 rows per change in the default spread instead of 30 ({fam(s, 'subject_gender', 'default')} and
  {fam(m, 'subject_gender', 'default')} rows). `rel_head_number`: the clauses of a unit may have up to 9 words
  (6 before), and a noun that is the subject of the clause above is changed together with that clause's verb
  ({fam(s, 'rel_head_number', 'probes')} and {fam(m, 'rel_head_number', 'probes')} probes, {fam(s, 'rel_head_number', 'default')} and
  {fam(m, 'rel_head_number', 'default')} in the default spread); the family stays thin.
- `read_ok` and `default`, read against that first run (one target language, text without points, the clause
  alone): a default probe read back as meant showed the expected kind of change hardly more often than one not read
  back as meant (0.81 against 0.79), while a probe of the default spread did so more often than one outside it
  (0.81 against 0.74). Both columns stay. `read_ok` is the layer model's reading and no filter for a good probe; the
  default spread is not tightened by it.
- New columns of `clauses`: `quote_level`, `quote_around`, `subject_frame`, `object_frame` with their basis.

## How it was made

Real pairs: short clauses (2 to 6 words, one segment) are compared where they share their words, all words but
one, or all but a small word or one constituent; a difference function names what differs, and a pair is kept when
the words differ in one thing. Made probes: for each family of `probe_changes.toml`, every place that can take the
change, and for the changed word a donor of the same word shape (the same prefixes and suffixes, the same lexeme
for a change of form, another noun of a wanted kind for a swap). The changed word and the donor must be forms the
Tanakh has. A form the edition never writes gives no probe: a translation model trained on this text has not seen
such a form, and its answer would not tell a misread word from the target language's grammar.

A noun with its relative clause: units where each clause is one piece of at most 9 words, the relative clause
follows the clause above in its verse, the tree's link has sureness 0.8 and more, the noun's role inside the clause
has one reading, and the noun is one common noun alone in its constituent. The noun is swapped for a noun of another
kind and the same gender; its number is changed together with the one word of the relative clause that agrees with
it (the verb where the noun is the subject, the pronoun that takes it up otherwise) and with the verb of the clause
above where the noun is its subject (not where a pronoun or an adjective above agrees with the noun); or the
relative clause is dropped. The link to the noun is right in 97% from sureness 0.9 on the Tanakh's test chapters;
the role inside the clause has no yardstick (a reading of samples by the building agent: about 9 in 10 among units
with one reading).

How else a written form is read: per written form (with points, and its letters alone) the lexemes, classes and
forms the edition's word table gives its places, and the readings MACULA Hebrew gives that written form in the
Tanakh. Nothing is made from the Tanakh: it only says of a donor whether its letters are another word's.

Null changes. `null_spelling`: the word is replaced by the same word in the edition's other spelling: the same
parts, lexemes and form in the word table, the letters differing in `ו` and `י` only and not at the word's end, both
written forms read by the Tanakh as the table reads them; a verb only where its stem is known, a noun with a suffix
only where the count of `י` is the same, a noun not where the longer spelling has `וֹת` (the letter may be the
plural's), a verb not where it has a `י` more (the letter may be the stem's). A null change is in the default spread
only where the made word's letters are no other word's and no other form's in the edition. `null_order`: two constituents that follow
each other after the verb (object, a constituent with a preposition, an adverbial; each of one or two words) change
places, only where the edition writes that very verb with both orders of constituents of those kinds (role,
preposition, pronoun or not); `אִישׁ` (each one) and `עוֹד` are not moved. `move_subject` is no null change: it moves
the subject across the verb, which Hebrew uses to mark what the clause is about and which a target with a fixed
subject place answers by not moving; `null_order` leaves subject and verb where they are. A synonym is not among
the null changes: no Hebrew source here says of two words that they mean the same.

The clauses, their constituents and marks, and the sureness are those of the clause scheme on
bcv-commons/hebrew-nt-analysis: read by a tagger and a layer model trained on the Tanakh (encoder
`dicta-il/dictabert`), not by hand. The read-back uses the same layer model. **No value here has been checked by
hand.** No BHSA, no TBTA and no translation was read.

A reading of samples by the building agent, of the families new in this version (30 default rows per family and
edition, 180 rows; one reader, no second check): all 60 changes of spelling are the same word in its other spelling;
all 60 changes of order are a grammatical clause with the two constituents the other way round; all 60 changes of
stem are a grammatical clause in the other voice, 4 of them with hardly another sense (`הָיְתָה` and `נִהְיְתָה`). The
layer model, reading the changed verse back, gives the respelled word another place in its tree or reads a clause
mark differently in {c['heb_scg']['null_families']['null_spelling']['read'] - c['heb_scg']['null_families']['null_spelling']['read_as_meant']} of {c['heb_scg']['null_families']['null_spelling']['read']} (`heb_scg`) and
{c['heb_mod']['null_families']['null_spelling']['read'] - c['heb_mod']['null_families']['null_spelling']['read_as_meant']} of {c['heb_mod']['null_families']['null_spelling']['read']} (`heb_mod`) default changes of spelling: the read-back has a floor of noise of
its own.

## Limits

- The catalogue starts from seventeen target features of a first experiment (agreement, noun class, object marking,
  tense, negation, order, definiteness, possession, purpose, number). A language that marks other things needs
  other changes. Not covered: a change of stem other than active against passive (a made hiphil asks for an object;
  the real pairs of the dimension `stem` are {s['stem_pairs']} and {m['stem_pairs']}, and the stems a model read for
  hebrew-nt-verb-stems-model add none, since the verbs without a stem in the table are mostly verbs without a
  lexeme), how many a plural covers and inclusive "we" beyond the labels, repeated action. A noun with its relative
  clause is covered thinly: few places allow a change of number.
- A made passive keeps the grammar and not the sense, like a swapped noun (a person may be said, a thing may
  speak). A changed gender or person leaves a pronoun elsewhere in the clause as it was. In the text without points
  a qal and a niphal are often the same letters (`plain_differs` false; such a probe is not in the default spread).
- The homograph columns are as good as the word table. In `heb_mod` the table cannot show a homograph inside the
  edition; the Tanakh's readings of the letters are the wider net there, and catch words a New Testament seldom
  means.
- A null change is null in the grammar the scheme reads, not in every respect: a spelling may be rarer than the
  other, and an order after the verb may weigh a constituent differently.
- A noun's kind is read off the Greek word at one place and is wrong at times; a donor noun must have its kind in
  most of its places.
- A donor comes from another context: in the pointed text a point that depends on the neighbour can be off. The
  text without points is not touched by this.
- The layer model does not read about one default probe in seven as meant (`read_ok` false): most often a swapped
  subject it no longer reads as the subject, and changes of tense. The rows stay, marked.
- On the Tanakh's test chapters, keeping clauses of sureness 0.9 and more leaves 70% of the short clauses, with
  every constituent right in 93% of them; in the New Testaments the true figure is lower and cannot be measured.

## Sources and licence

CC BY-SA 4.0. Built on bcv-commons/hebrew-nt-analysis (the Hebrew New Testaments are in the public domain; MACULA
Hebrew, CC BY 4.0), the frame labels of bcv-commons/hebrew-verb-frame-labels (CC BY-SA 4.0), the kinds through
MACULA Greek and the UBS lexicon's domains (CC BY-SA 4.0) and lexeme-aligner's word links, the "we" label from
bcv-commons/inclusive-we (CC BY-SA 4.0).
"""


if __name__ == "__main__":
    raise SystemExit(main())
