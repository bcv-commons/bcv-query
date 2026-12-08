"""Every table of hebrew-nt-analysis made again on the words of a hebrew-nt-source release, both editions, in one run (2026-12-07).

    cd datasets && ../shoresh/.venv/bin/python -m macula.rebuild_nt_analysis --source macula/data/releases-2026-12-07/hebrew-nt-source-v0.6 --work DIR [--list]

The steps, each the builder's own command (the first chain of this kind was run by hand on 2026-12-02 for heb_scg, hebrew-nt-analysis v0.17). DIR/<step> is the
step's output, DIR/<step>.log its log, DIR/commands.txt the commands as run. A step whose folder exists is not run again: to repeat one, move its folder and those
after it aside. Nothing is trained and no language model is called: the taggers and rankers are the files the release already uses.
  export    words.parquet from the source, clauses and manifest of the tagger (nt_words_from_source)
  links     the Hebrew-Greek part links on the new part ids (mended_part_links --both)
  morph     Tanakh morphology of known forms;  features  the rest by affix rules
  layers    heads, relations, roles, clause marks (the trained tagger, GPU)
  speech    speaker and addressee per segment
  noun_relations, greek_carried     on the links
  referents  the ranker (GPU)
  scheme0   the clause scheme's tables (GPU);  scheme  the same with parent_p filled (the parents are the tagger's and do not change with the parts)
  tense     tense.parquet
Then: release_nt_analysis (the command is printed at the end).
DIR/interim is a release-shaped folder the later steps read; it is filled as the tables are made.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE / "data"
EDS = ("heb_scg", "heb_mod")
LINKS = D / "hebrew-nt-part-links" / "2026-11-22-wp1"
PARENT_P = D / "clause-scheme" / "nt-parent-p-2026-12-03"
SCHEME_FILE = D / "releases-2026-12-07" / "hebrew-nt-analysis-v0.19" / "clause-scheme.toml"
PUT = {"export": (("words.parquet", "words.parquet"), ("clauses.parquet", "clauses.parquet"), ("manifest.json", "manifest.json")),
       "features": (("features.parquet", "features.parquet"),), "layers": (("pieces.parquet", "pieces.parquet"), ("clauses.parquet", "clause_marks.parquet")),
       "speech": (("speech.parquet", "speech.parquet"), ("entities.parquet", "entities.parquet")), "noun_relations": (("noun_relations.parquet", "noun_relations.parquet"),),
       "greek_carried": (("greek_carried.parquet", "greek_carried.parquet"),), "referents": (("referents.parquet", "referents.parquet"),), "tense": (("tense.parquet", "tense.parquet"),)}


def steps(src: Path, w: Path):
    """(name, environment, [commands])"""
    m = lambda name, *a: [sys.executable, "-m", f"macula.{name}", *map(str, a)]
    env = {"HNT_EXPORT": w / "export", "HNT_LAYERS": w / "layers", "HNT_FEATURES": w / "features", "HNT_REFERENTS": w / "referents", "HNT_SPEECH": w / "speech"}
    i = w / "interim"
    return [
        ("export", {}, [m("nt_words_from_source", "--source", src, "--out", w / "export")]),
        ("links", {}, [m("mended_part_links", "--both", "--links", LINKS, "--source", src, "--out", w / "links")]),
        ("morph", {}, [m("hebrew_nt_morph", "--analysis", w / "export", "--out", w / "morph")]),
        ("features", {}, [m("hebrew_nt_features", "--analysis", w / "export", "--morph", w / "morph", "--out", w / "features")]),
        ("layers", {"HNT_EXPORT": w / "export"}, [m("hebrew_nt_layers", "export", "--edition", ed, "--out", w / "layers") for ed in EDS]),
        ("speech", {}, [m("hebrew_nt_speech", "--analysis", w / "export", "--features", w / "features", "--k1", D / "source-examples" / "k1", "--addressees", D / "addressees" / "quotations.tsv",
                          "--entities", D / "entities-before-2026-11-30" / "entities.tsv", "--layout", D / "nt-clause-layout", "--out", w / "speech")]),
        ("noun_relations", {}, [m("hebrew_nt_noun_relations", "--analysis", i, "--links", w / "links", "--out", w / "noun_relations")]),
        ("greek_carried", {}, [m("hebrew_nt_greek_carried", "--analysis", i, "--links", w / "links", "--out", w / "greek_carried")]),
        ("referents", {}, [m("hebrew_nt_referents", "export", "--release", i, "--out", w / "referents")]),
        ("scheme0", env, [m("hebrew_nt_clauses", "build", "--editions", ",".join(EDS), "--scheme-file", SCHEME_FILE, "--out", w / "scheme0")]),
        ("scheme", {}, [m("nt_parent_p", "--fill-scheme", w / "scheme0", "--parent-p", PARENT_P, "--out", w / "scheme")]),
        ("tense", {}, [m("hebrew_nt_tense", "--release", i, "--out", w / "tense")]),
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--list", action="store_true", help="print the commands and stop")
    a = ap.parse_args()
    src, w = a.source.resolve(), a.work.resolve()
    if a.list:
        for name, env, cmds in steps(src, w):
            for c in cmds:
                print(name, *(f"{k}={v}" for k, v in env.items()), *c[1:])
        return
    w.mkdir(parents=True, exist_ok=True)
    for name, env, cmds in steps(src, w):
        if (w / name).exists():
            print(f"{name}: there already", flush=True)
        else:
            t = time.time()
            with open(w / f"{name}.log", "a", encoding="utf-8") as log, open(w / "commands.txt", "a", encoding="utf-8") as rec:
                for c in cmds:
                    rec.write(" ".join([*(f"{k}={v}" for k, v in env.items()), *c]) + "\n")
                    rec.flush()
                    if subprocess.run(c, cwd=HERE.parent, env={**os.environ, **{k: str(v) for k, v in env.items()}}, stdout=log, stderr=subprocess.STDOUT).returncode:
                        raise SystemExit(f"{name} failed: {w / (name + '.log')} (move {w / name} aside before the next try)")
            print(f"{name}: {time.time() - t:,.0f} s", flush=True)
        for ed in EDS:
            (w / "interim" / ed).mkdir(parents=True, exist_ok=True)
            for f, g in PUT.get(name, ()):
                shutil.copy(w / name / ed / f, w / "interim" / ed / g)
            if name == "scheme":
                shutil.copytree(w / name / ed, w / "interim" / ed / "scheme", dirs_exist_ok=True)
    o = lambda f, d: f"--{f} {w / d}"
    print("release:", "python -m macula.release_nt_analysis --tag TAG --out DIR", o("src", "export"), *(o(x.replace("_", "-"), x) for x in ("features", "layers", "speech", "referents", "noun_relations", "greek_carried", "tense", "scheme")),
          f"--scheme-file {SCHEME_FILE} --source {src} --allow-heb-scg-change")


if __name__ == "__main__":
    main()
