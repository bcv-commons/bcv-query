"""Package bcv-commons/hebrew-function-parts from committed code: build_function_parts.py into OUT, then the card,
the validator and SHA256SUMS. Nothing is uploaded.

    shoresh/.venv/bin/python -I datasets/macula/release_function_parts.py --nt NT --tanakh TA --scheme TCS --out OUT \
        --version v0.1 --pins '{"hebrew-nt-analysis": "v0.16 f317f6d4", ...}' [--allow-dirty]
"""
import argparse
import collections as C
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))          # run as a file with -I
import release_guard  # noqa: E402  (refuses TBTA and private inputs)

FILES = ("heb_scg", "heb_mod", "tanakh")
NAMES = {"heb_scg": "Salkinson's New Testament (heb_scg)", "heb_mod": "Delitzsch's New Testament (heb_mod)",
         "tanakh": "the Tanakh (Hebrew and Aramaic)"}


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def figures(out):
    f = {}
    for ed in FILES:
        R = pq.read_table(out / f"{ed}.parquet").to_pylist()
        lv = C.Counter((r["level"], r["level_basis"]) for r in R)
        f[ed] = dict(rows=len(R), cls=C.Counter(r["class"] for r in R), bound=C.Counter(r["bound"] for r in R),
                     lv=lv, host_none=sum(r["host_role"] is None for r in R),
                     own=sum(r["own_role"] is not None for r in R), conn=sum(r["is_connective"] for r in R),
                     nr=sum(r["nr_relation"] is not None for r in R), head=sum(r["head_i"] is not None for r in R),
                     agree=C.Counter(r["connective_agree"] for r in R if r["is_connective"]))
    return f


def n(x):
    return f"{x:,}"


def card(v, f, counts, pins, code):
    rows = "\n".join(
        f"| `{ed}.parquet` | {NAMES[ed]} | {n(f[ed]['rows'])} | {n(sum(c for (l, _), c in f[ed]['lv'].items() if l == 'clause'))} "
        f"| {n(f[ed]['bound']['prefix'])} / {n(f[ed]['bound']['free'])} / {n(f[ed]['bound']['suffix'])} | {n(f[ed]['conn'])} |"
        for ed in FILES)
    pin_lines = "\n".join(f"- bcv-commons/{k} {v_}" for k, v_ in pins.items())
    s, m, t = f["heb_scg"], f["heb_mod"], f["tanakh"]
    return f"""---
license: cc-by-sa-4.0
language:
- he
- arc
pretty_name: Hebrew function parts
tags:
- hebrew
- bible
- syntax
- macula
---

# Hebrew function parts ({v})

One row per function part (`cj`, `prep`, `pron`, `art`, `om`, `rel`, `adv`, `ptcl`, `ij`) of the two Hebrew New
Testaments and of the Tanakh: the clause and segment it stands in, whether it works at clause or phrase level, the
constituent that holds its word, its own role where it is a free word, what it hangs on, and whether it is its clause's
connective. One table answers "where does this function part belong, and what does it hang on" for free and bound
parts alike. Made for placing target-language function words (conjunctions, "of" forms, possessives, relatives,
pronouns) from the Hebrew side, and for an aligner's function-part layer.

| File | Text | Rows | Clause level | Prefix / free / suffix | Connectives |
|---|---|---|---|---|---|
{rows}

Keys: `edition`, `book`, `chapter`, `verse`, `i`, `part`, as in the tables they come from (`macula_id` beside them on
the Tanakh); `clause` and `seg` are the clause scheme's keys.

## Columns

| Column | What |
|---|---|
| `class`, `lemma`, `lexeme` | of the part, from the words table |
| `clause`, `seg` | the scheme clause and segment whose word span holds the part's word |
| `bound` | `prefix`, `free` or `suffix`: within one word the carrier is the first part that is not a function part, else the first part that is not a conjunction or article (the preposition of בּוֹ, the object marker of אוֹתוֹ, the pronoun of וְהוּא); parts before it are prefixes, after it suffixes |
| `host_ord`, `host_role`, `host_role_p` | the shortest constituent of the clause whose word span holds the part's word, and its role. Constituents are spans of whole words, so a prefix or suffix takes its host word's constituent: read `head_*`, `rel` and `nr_relation` for what it hangs on |
| `own_role`, `own_role_p` | a free part's own role: the role of a constituent whose span is exactly its word |
| `level`, `level_basis`, `level_p` | `clause` or `phrase`. `rule`: the node rule names clauses (`CL`, `Cl`: CLaCL, cjpCLx, relCL, PrepCL, ...) or phrases (`Np`, `NP`, `Pp`, `PP`, `Adjp`, `Advp`, `Nump`, `Relp`, `VP`: NpaNp, PPandPP, DetNP, ...); `level_p` is then the source's `rel_p`. `position`, where the rule names neither (run, root, the New Testament tagger's s, o, pp ...): outside every constituent span of the clause -> clause; a prefix on the first word of the clause's first constituent -> clause; otherwise phrase |
| `node_rule` | the rule of the node the part joins: MACULA's (`rel_full`) on the Tanakh, the tagger's `rel` on the New Testaments, without the child index |
| `head_i`, `head_part`, `head_p`, `rel`, `rel_p` | what the part hangs on, from the pieces table |
| `nr_relation`, `nr_relation_basis`, `nr_head_i`, `nr_head_part` | for a part that is the dependent of an "of" pair (a pronoun suffix on a noun, mostly): the relation from noun_relations |
| `is_connective`, `connective` | the part is its clause's scheme `connective` (lexeme key): the first function part with that lexeme in the clause's first segment |
| `connective_p`, `connective_agree` | the scheme's probability; on the New Testaments whether the value carried from the Greek agrees (`clause_marks`). Empty on the Tanakh, whose connectives are derived from MACULA's tree |

`_p` columns are the source's own probabilities (the New Testaments are model-tagged); empty where the source gives
none. Codes are those of the source tables; no English content values.

## Figures and known limits

- Connectives placed on a part: heb_scg {n(s['conn'])} of {n(counts['heb_scg scheme connectives'])}, heb_mod
  {n(m['conn'])} of {n(counts['heb_mod scheme connectives'])}, Tanakh {n(t['conn'])} of
  {n(counts['tanakh scheme connectives'])}. The rest have their lexeme outside the clause's first segment. Of the New
  Testament connectives, agree with the Greek: heb_scg {n(s['agree'][True])}, differ {n(s['agree'][False])}. A
  difference is mostly a Greek clause with no connective at that place (in heb_scg's clause_marks 7,510 of the 8,932
  clauses whose connective differs), so `connective_agree` = false does not by itself mark a wrong value; true is the
  sure subset.
- Rows outside every constituent span (no host): heb_scg {n(s['host_none'])}, heb_mod {n(m['host_none'])}, Tanakh
  {n(t['host_none'])}; mostly clause-level conjunctions and relatives.
- On the New Testaments roles, heads and rules are model values (the clause tagger trained on MACULA): filter by the
  `_p` columns. As a check of the word-id offset, the head of a verb constituent is a verb in
  {counts['heb_scg verb constituents whose head is a verb']} (heb_scg),
  {counts['heb_mod verb constituents whose head is a verb']} (heb_mod),
  {counts['tanakh verb constituents whose head is a verb']} (Tanakh).
- heb_mod has {counts.get('heb_mod function parts in no segment', 0)} function parts in no scheme segment; they have no row.
- `level` by position is a rule of thumb where the node rule does not say; `level_basis` keeps it apart.

## Built from

{pin_lines}

Read, not changed: words, pieces, noun_relations, clause_marks and the scheme's segments, constituents and clauses.
Build: geza `{code}` (`datasets/macula/build_function_parts.py`, `release_function_parts.py`); no model, no
network. `python validate.py .` checks keys, value sets and joins (needs pyarrow only). Not read, here or beneath: the
ETCBC's BHSA; TBTA.

## Licence

CC BY-SA 4.0, as the pieces and clause-scheme tables it derives from. Built on MACULA Hebrew and Greek (Clear Bible /
Biblica, CC BY 4.0).
"""


VALIDATOR = '''"""python validate.py FOLDER: keys unique, value sets, and the columns that go together."""
import sys
from pathlib import Path

import pyarrow.parquet as pq

FN = {"cj", "prep", "pron", "art", "om", "rel", "adv", "ptcl", "ij"}
bad = 0
for f in ("heb_scg", "heb_mod", "tanakh"):
    R = pq.read_table(Path(sys.argv[1]) / f"{f}.parquet").to_pylist()
    keys = [(r["edition"], r["book"], r["chapter"], r["verse"], r["i"], r["part"]) for r in R]
    checks = {
        "keys unique": len(set(keys)) == len(keys),
        "class": all(r["class"] in FN for r in R),
        "bound": all(r["bound"] in ("prefix", "free", "suffix") for r in R),
        "level": all(r["level"] in ("clause", "phrase") and r["level_basis"] in ("rule", "position") for r in R),
        "clause key": all(r["clause"].startswith("cl:") and r["seg"] for r in R),
        "own_role only on free parts": all(r["own_role"] is None or r["bound"] == "free" for r in R),
        "connective iff is_connective": all(bool(r["connective"]) == r["is_connective"] for r in R),
        "host_role with host_ord": all((r["host_ord"] is None) == (r["host_role"] is None) for r in R),
    }
    for k, ok in checks.items():
        print(f"{f}: {k}: {'PASS' if ok else 'FAIL'}")
        bad += not ok
print("ALL PASS" if not bad else f"{bad} FAIL")
sys.exit(1 if bad else 0)
'''


def main():
    ap = argparse.ArgumentParser()
    for a_ in ("--nt", "--tanakh", "--scheme", "--out"):
        ap.add_argument(a_, type=Path, required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--pins", required=True, help="JSON {dataset: 'version revision'}")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    dirty = subprocess.run(["git", "status", "--porcelain", "--", str(HERE / "build_function_parts.py"), __file__],
                           capture_output=True, text=True).stdout.strip()
    if dirty and not a.allow_dirty:
        raise SystemExit("build_function_parts.py or release_function_parts.py is not committed")
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    code += "+uncommitted" if dirty else ""
    r = subprocess.run([sys.executable, "-I", str(HERE / "build_function_parts.py"), "--nt", str(a.nt), "--tanakh",
                        str(a.tanakh), "--scheme", str(a.scheme), "--out", str(a.out)])
    if r.returncode:
        raise SystemExit(r.returncode)
    b = json.loads((a.out / "build.json").read_text(encoding="utf-8"))
    b.update(version=a.version, code=code, pins=json.loads(a.pins))
    (a.out / "build.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.out / "README.md").write_text(card(a.version, figures(a.out), b["counts"], json.loads(a.pins), code),
                                     encoding="utf-8")
    (a.out / "validate.py").write_text(VALIDATOR, encoding="utf-8")
    sums = [f"{sha256(p)}  {p.name}" for p in sorted(a.out.iterdir()) if p.is_file() and p.name != "SHA256SUMS"]
    (a.out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(a.out / "validate.py"), str(a.out)])
    print(f"{a.out}: {a.version}, code {code}")
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
