"""Package exported Hebrew NT analyses as a release of the dataset bcv-commons/hebrew-nt-analysis. Nothing is uploaded: the files are
written to a folder for review, and published by hand.

    python -m macula.release_nt_analysis --tag v0.13 --out DIR [--editions heb_scg,heb_mod] [--src macula/data/clause-tagger/export]
        [--features macula/data/hebrew-nt-features/2026-11-26c] [--layers macula/data/hebrew-nt-layers/2026-11-26]
        [--speech macula/data/hebrew-nt-speech/2026-11-28d] [--referents macula/data/hebrew-nt-referents/2026-11-28d]
        [--noun-relations macula/data/hebrew-nt-noun-relations/2026-11-30b]
        [--greek-carried macula/data/hebrew-nt-greek-carried/2026-11-30] [--tense macula/data/hebrew-nt-tense/2026-12-07] [--scheme macula/data/clause-scheme/nt] [--scheme-file macula/data/clause-scheme/clause-scheme.toml] [--allow-dirty]

DIR gets:
  README.md                  the dataset card (macula/nt_analysis_card.md with the version fields filled in)
  <edition>/words.parquet    one row per word part, from `python -m macula.clause_tagger export`
  <edition>/clauses.parquet  one row per clause segment
  <edition>/manifest.json    the text fingerprints, the model's sha256, the tokenizer and verse-text versions
  <edition>/features.parquet person, number, gender, state, definiteness (v0.3), verb stem (v0.4) per word part (`hebrew_nt_features.py`)
  <edition>/pieces.parquet   head, relation, semantic role, reference status, referent kind per word part (`hebrew_nt_layers.py`; v0.3)
  <edition>/clause_marks.parquet  the clause marks per clause segment (`hebrew_nt_layers.py`, its clauses.parquet; v0.3)
  <edition>/speech.parquet   speaker, addressee and the addressee's number per quotation segment (`hebrew_nt_speech.py`; v0.4)
  <edition>/referents.parquet referent and antecedent per pronoun, suffix and finite verb (`hebrew_nt_referents.py`; v0.5)
  <edition>/noun_relations.parquet  the relation in construct pairs and noun suffixes (`hebrew_nt_noun_relations.py`; v0.15)
  <edition>/greek_carried.parquet  values carried from the Greek NT per word part (`hebrew_nt_greek_carried.py`; v0.16)
  <edition>/tense.parquet    past, present or future per verb part, by grammar rules (`hebrew_nt_tense.py`; v0.19)
  <edition>/entities.parquet the entity ids of speech.parquet (and of k1's `who`): kind, Hebrew type word, name (v0.4)
  <edition>/scheme/{clauses,segments,constituents,added,orders,clause_join}.parquet, BUILD.json
                             the clause scheme's tables (`hebrew_nt_clauses.py build`; v0.9; the wayyiqtol chains of
                             scheme 0.7 by `hebrew_nt_clauses.py chains` in v0.14)
  clause-scheme.toml, validate_scheme.py   the scheme file and the check that reads only it (v0.9)
  SHA256SUMS                 SHA-256 of every file

The export must come from committed code (`git status` clean for macula/clause_tagger.py, macula/fetch_hebrew_nt.py,
macula/vendor_bibles/, macula/hebrew_nt_morph.py, macula/hebrew_nt_features.py, macula/hebrew_nt_layers.py,
macula/hebrew_nt_speech.py, macula/hebrew_nt_referents.py, macula/hebrew_nt_noun_relations.py, macula/build_noun_relations.py, macula/hebrew_nt_greek_carried.py, macula/hebrew_nt_tense.py, this script and the card), unless --allow-dirty. DIR must not exist yet. The v0.3 files must stand on the keys of the words and clauses released with
them: every key of features.parquet and pieces.parquet a word part of words.parquet, the keys of clause_marks.parquet those of
clauses.parquet, and those of speech.parquet clause segments. The scheme's tables must pass validate_scheme.py as packaged, their
segments must be the clause segments of clauses.parquet one for one, and every word id in them a word of words.parquet.

`heb_scg/words.parquet` is pinned by sha256 (PINNED): up to v0.16 lexeme-aligner pinned it (the part numbers of
bcv-commons/alignments-by-id are its); from v0.17 it is the mended table of bcv-commons/hebrew-nt-source with `part_id`
(--source), the ids the aligner now uses. The release refuses another file than the pinned one, unless --allow-heb-scg-change
(then tell lexeme-aligner and make-tanakh-research before publishing).

v0.17: python -m macula.release_nt_analysis --tag v0.17 --out DIR --source macula/data/releases-2026-12-02/hebrew-nt-source-v0.3
    --scheme-file macula/data/releases-2026-11-30/hebrew-nt-analysis-v0.16/clause-scheme.toml   (every other input: the defaults)

v0.19: python -m macula.release_nt_analysis --tag v0.19 --out DIR --source macula/data/releases-2026-12-02/hebrew-nt-source-v0.3
    --scheme macula/data/clause-scheme/nt-2026-12-03-parent-p --scheme-file macula/data/releases-2026-12-02/hebrew-nt-analysis-v0.17/clause-scheme.toml
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import shutil
import subprocess
import tomllib
from pathlib import Path
from macula import release_guard  # refuses TBTA and private inputs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CARD = HERE / "nt_analysis_card.md"
CODE = [HERE / "clause_tagger.py", HERE / "fetch_hebrew_nt.py", HERE / "vendor_bibles", HERE / "hebrew_nt_morph.py",
        HERE / "hebrew_nt_features.py", HERE / "hebrew_nt_layers.py", HERE / "hebrew_nt_speech.py",
        HERE / "hebrew_nt_referents.py", HERE / "clause_scheme.py", HERE / "validate_scheme.py", HERE / "hebrew_nt_clauses.py",
        HERE / "build_text_ids.py", HERE / "hebrew_nt_noun_relations.py", HERE / "build_noun_relations.py", HERE / "hebrew_nt_greek_carried.py", HERE / "hebrew_nt_tense.py", HERE / "build_frame_labels.py", HERE / "frame_labels_lookup.py", HERE / "verb_stems_model.py",
        HERE / "k1_parts.py", HERE / "nt_words_from_source.py", HERE / "mended_part_links.py", HERE / "nt_source_id_map.py", HERE / "rebuild_nt_analysis.py", HERE / "hebrew_nt_level1_fixes.py",
        Path(__file__).resolve(), CARD]
FRAME_READ = HERE / "data" / "frame-labels"                           # as-read-<pointed|unpointed>.json (build_frame_labels --as-read)
SCHEME_TABLES = ("clauses", "segments", "constituents", "added", "orders", "clause_join")
SCHEME_FILE = HERE / "data" / "clause-scheme" / "clause-scheme.toml"
ADDED = {"features.parquet": ("features", "features.parquet"), "pieces.parquet": ("layers", "pieces.parquet"),
         "clause_marks.parquet": ("layers", "clauses.parquet"), "speech.parquet": ("speech", "speech.parquet"),
         "entities.parquet": ("speech", "entities.parquet"), "referents.parquet": ("referents", "referents.parquet"),
         "noun_relations.parquet": ("noun_relations", "noun_relations.parquet"),
         "greek_carried.parquet": ("greek_carried", "greek_carried.parquet"), "tense.parquet": ("tense", "tense.parquet")}    # released name -> (source folder, file there)
KEYS = ("book", "chapter", "verse", "i", "part")
EDITIONS = {"heb_scg": "Salkinson–Ginsburg Hebrew New Testament (1885/86), public domain; text from bible.helloao.org (from eBible.org, hebsg)",
            "heb_mod": "Delitzsch's Hebrew New Testament as eBible's \"Modern Hebrew Bible\" has it, without vowel points, public domain; text from "
                       "bible.helloao.org (from eBible.org, heb)"}
PINNED = {"heb_scg/words.parquet": "14536775e314b057d3493954b4c60652f1a3b00e4dc9e16adae6f1ca9b7ce09c"}    # v0.20: on hebrew-nt-source v0.6 (v0.17-v0.19: 0e1b4f18…, v0.2-v0.16: bf6aebcc…, lexeme-aligner config/target_parts.json)
BEFORE = ("v0.19", HERE / "data" / "releases-2026-12-07" / "hebrew-nt-analysis-v0.19")          # the release whose part ids id_map_v0.19.tsv maps
FIELD = {"heb_scg": "SCG", "heb_mod": "MOD"}


def frame_counts(sch) -> dict:
    """per kind of argument (said subject, object, unsaid subject) of a clause with a verb as predicate: with a frame
    label, all, and with a label that rests on a stem a model read"""
    verbal = {r["clause"] for r in sch["clauses"] if r["pred_kind"] == "v"}
    out = {}
    for key, rows in (("s", [r for r in sch["constituents"] if r["role"] == "s"]), ("o", [r for r in sch["constituents"] if r["role"] in ("o", "o2")]),
                      ("unsaid s", [r for r in sch["added"] if r["role"] == "s"])):
        rows = [r for r in rows if r["clause"] in verbal]
        if any(r["frame_role"] and r["frame_role_basis"] not in ("derived", "model") for r in rows):
            raise SystemExit("a frame label without its basis")
        out[key] = (sum(1 for r in rows if r["frame_role"]), len(rows), sum(1 for r in rows if r["frame_role_basis"] == "model"))
    return out


def chain_counts(sch) -> dict:
    """the wayyiqtol chains of scheme 0.7 in the clauses table (clause_scheme.wayyiqtol_chains)"""
    rows = [r for r in sch["clauses"] if r.get("wayyiqtol_chain")]
    size = collections.Counter(r["wayyiqtol_chain"] for r in rows)
    return {"clauses": len(rows), "chains": len(size), "later": sum(1 for r in rows if r["wayyiqtol_ord"] > 1),
            "single": sum(1 for v in size.values() if v == 1), "five": sum(1 for v in size.values() if v >= 5),
            "longest": max(size.values() or [0])}


def source_ids(ed_out: Path, ed_src: Path) -> dict:
    """an edition on hebrew-nt-source's words (heb_scg from v0.17, heb_mod from v0.20): words.parquet gains `part_id`, the hebrew-nt-source level-1 part id of the row
    (`scg:` / `del:` + book, chapter, verse, word position + 1, part + 1; empty on the verse-number rows), checked part for part against
    hebrew-nt-source's parts.parquet (the same parts, text, class and lemma); its id_map.tsv (old part id -> new) is copied, and
    id_map_v0.19.tsv maps the part ids of v0.19 (nt_source_id_map, level 1)"""
    import pyarrow as pa
    import pyarrow.parquet as pq
    from macula import nt_source_id_map
    from macula.build_text_ids import TEXTS, wid
    ed = ed_out.name
    t = pq.read_table(ed_out / "words.parquet")
    rows = t.to_pylist()
    src = {p["part_id"]: p for p in pq.read_table(ed_src / "parts.parquet", columns=["part_id", "level", "text", "class", "lemma"]).to_pylist()
           if p["level"] == 1}
    ids = []
    for r in rows:
        if r["class"] == "verse-number":
            ids.append(None)
            continue
        pid = wid(TEXTS[ed], r["book"], r["chapter"], r["verse"], r["i"]) + str(r["part"] + 1)
        p = src.get(pid)
        if p is None or (p["text"] or "") != (r["text"] or "") or p["class"] != r["class"] or (p["lemma"] or "") != (r["lemma"] or ""):
            raise SystemExit(f"{ed} {pid}: not the part of hebrew-nt-source ({r['text']!r} / {p and p['text']!r})")
        ids.append(pid)
    if len({x for x in ids if x}) != len(src):
        raise SystemExit(f"{ed}: {len({x for x in ids if x}):,} part ids, hebrew-nt-source has {len(src):,}")
    pq.write_table(t.append_column(pa.field("part_id", pa.string()), pa.array(ids, pa.string())), ed_out / "words.parquet")
    shutil.copy(ed_src / "id_map.tsv", ed_out / "id_map.tsv")
    def parts(rs):
        for r in rs:
            if r["class"] != "verse-number":
                w = wid(TEXTS[ed], r["book"], r["chapter"], r["verse"], r["i"])
                yield {"part_id": w + str(r["part"] + 1), "word_id": w, "parent_id": w, "level": 1, "n": r["part"] + 1, "text": r["text"] or ""}
    old = pq.read_table(BEFORE[1] / ed / "words.parquet", columns=["book", "chapter", "verse", "i", "part", "class", "text"]).to_pylist()
    print(ed, nt_source_id_map.write(list(parts(old)), list(parts(rows)), ed_out / f"id_map_{BEFORE[0]}.tsv"))
    return {"rows with a part id": sum(x is not None for x in ids), "id_map sha256": hashlib.sha256((ed_src / "id_map.tsv").read_bytes()).hexdigest()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--editions", default="heb_scg,heb_mod")
    ap.add_argument("--src", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "export"))   # v0.20: rebuild_nt_analysis on hebrew-nt-source v0.6
    ap.add_argument("--features", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "features"))
    ap.add_argument("--speech", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "speech"))
    ap.add_argument("--referents", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "referents"))
    ap.add_argument("--noun-relations", dest="noun_relations", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "noun_relations"))
    ap.add_argument("--greek-carried", dest="greek_carried", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "greek_carried"))
    ap.add_argument("--tense", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "tense"))
    ap.add_argument("--scheme", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "scheme"))
    ap.add_argument("--layers", default=str(HERE / "data" / "nt-analysis-build" / "2026-12-07" / "layers"))
    ap.add_argument("--scheme-file", default=str(SCHEME_FILE), help="the scheme file packaged with the tables (default %(default)s)")
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--allow-heb-scg-change", action="store_true")
    ap.add_argument("--source", help="a hebrew-nt-source release folder: words.parquet gains `part_id` (its level-1 part "
                    "id) and its id_map.tsv is packaged (v0.17, the mended table)")
    a = ap.parse_args()
    release_guard.check(a)
    src, out = Path(a.src), Path(a.out)
    if not a.allow_dirty:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", *map(str, CODE)], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        if dirty:
            raise SystemExit("uncommitted changes in the tagger's code or card; commit first (or --allow-dirty):\n" + dirty)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if out.exists():
        raise SystemExit(f"{out} exists; give a folder that does not exist yet")
    files = []
    stats = {}
    ids_stats = {}                                                  # --source: the part ids added (v0.17)
    import sys
    import pyarrow.parquet as pq
    from macula.build_text_ids import TEXTS, wid
    out.mkdir(parents=True)
    scheme = tomllib.loads(Path(a.scheme_file).read_text(encoding="utf-8"))
    shutil.copy(a.scheme_file, out / "clause-scheme.toml")
    shutil.copy(HERE / "validate_scheme.py", out / "validate_scheme.py")
    files += [out / "clause-scheme.toml", out / "validate_scheme.py"]
    for ed in a.editions.split(","):
        if ed not in EDITIONS:
            raise SystemExit(f"{ed}: not an edition this card describes")
        (out / ed / "scheme").mkdir(parents=True)
        for name in ("words.parquet", "clauses.parquet", "manifest.json"):
            shutil.copy(src / ed / name, out / ed / name)
            files.append(out / ed / name)
            if name == "words.parquet" and a.source:
                ids_stats[ed] = source_ids(out / ed, Path(a.source) / ed)
                files += [out / ed / "id_map.tsv", out / ed / f"id_map_{BEFORE[0]}.tsv"]
            want = PINNED.get(f"{ed}/{name}")
            if want and hashlib.sha256((out / ed / name).read_bytes()).hexdigest() != want and not a.allow_heb_scg_change:
                raise SystemExit(f"{ed}/{name} is not the file lexeme-aligner pins (sha256 {want[:12]}…); see --allow-heb-scg-change")
        for name, (folder, from_name) in ADDED.items():
            shutil.copy(Path(getattr(a, folder)) / ed / from_name, out / ed / name)
            files.append(out / ed / name)
        words = pq.read_table(out / ed / "words.parquet", columns=["book", "chapter", "verse", "i", "part", "class", "source", "word", "seg"]).to_pylist()
        part_keys = {tuple(r[k] for k in KEYS) for r in words if r["class"] != "verse-number"}
        seg_keys = {tuple(r.values()) for r in pq.read_table(out / ed / "clauses.parquet", columns=["book", "chapter", "verse", "seg"]).to_pylist()}
        added = {}
        for name, want_keys, cols in (("features.parquet", part_keys, KEYS), ("pieces.parquet", part_keys, KEYS),
                                      ("referents.parquet", part_keys, KEYS), ("noun_relations.parquet", part_keys, KEYS),
                                      ("greek_carried.parquet", part_keys, KEYS), ("tense.parquet", part_keys, KEYS),
                                      ("clause_marks.parquet", seg_keys, ("book", "chapter", "verse", "seg")),
                                      ("speech.parquet", seg_keys, ("book", "chapter", "verse", "seg"))):
            got = [tuple(r.values()) for r in pq.read_table(out / ed / name, columns=list(cols)).to_pylist()]
            if len(set(got)) != len(got) or not set(got) <= want_keys:
                raise SystemExit(f"{ed}/{name}: keys repeat or are not keys of the released words/clauses")
            if name == "clause_marks.parquet" and set(got) != want_keys:
                raise SystemExit(f"{ed}/{name}: not one row per clause segment")
            added[name] = len(got)
        nr = pq.read_table(out / ed / "noun_relations.parquet").to_pylist()
        if not {(r["book"], r["chapter"], r["verse"], r["head_i"], r["head_part"]) for r in nr} <= part_keys:
            raise SystemExit(f"{ed}/noun_relations.parquet: a head is not a word part of words.parquet")
        carried = [r for r in nr if r["relation_carried"]]
        noun_rel = {"carried": len(carried), "agree": sum(r["carried_agree"] for r in carried) / max(len(carried), 1)}
        gc = pq.read_table(out / ed / "greek_carried.parquet").to_pylist()
        greek_c = {f: sum(r[f] is not None for r in gc) for f in ("grc_tense", "grc_case", "grc_domain", "grc_we")}
        tn = collections.Counter(r["rule"] for r in pq.read_table(out / ed / "tense.parquet", columns=["rule"]).to_pylist())
        tokens = {(r["book"], r["chapter"], r["verse"], r["i"]): r for r in words if r["class"] != "verse-number"}
        # the clause scheme: its tables as built, checked as packaged, standing on this release's words and segments
        sch = {}
        for t in SCHEME_TABLES:
            shutil.copy(Path(a.scheme) / ed / f"{t}.parquet", out / ed / "scheme" / f"{t}.parquet")
            files.append(out / ed / "scheme" / f"{t}.parquet")
            sch[t] = pq.read_table(out / ed / "scheme" / f"{t}.parquet").to_pylist()
        build = json.loads((Path(a.scheme) / ed / "BUILD.json").read_text(encoding="utf-8"))
        if build["scheme"] != scheme["version"] or build["edition"] != ed:
            raise SystemExit(f"{ed}: the scheme tables were built for scheme {build['scheme']} / {build['edition']}, the scheme file is {scheme['version']}")
        (out / ed / "scheme" / "BUILD.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        files.append(out / ed / "scheme" / "BUILD.json")
        check = subprocess.run([sys.executable, "-I", str(out / "validate_scheme.py"), str(out / "clause-scheme.toml"), str(out / ed / "scheme")],
                               capture_output=True, text=True)
        if check.returncode:
            raise SystemExit(f"{ed}: the scheme's tables do not pass validate_scheme.py:\n{check.stdout[-2000:]}{check.stderr[-2000:]}")
        written = {(r["book"], r["chapter"], r["verse"], r["seg"]) for r in words if r["class"] != "verse-number" and (r["word"] or "").strip()}
        got_segs = [(r["book"], r["chapter"], r["verse"], r["seg"]) for r in sch["segments"]]
        if set(got_segs) != seg_keys & written or len(got_segs) != len(set(got_segs)):     # a segment of empty tokens only (a stray Latin label in the text) is no clause
            raise SystemExit(f"{ed}: the scheme's segments are not the clause segments of clauses.parquet that have a written word")
        word_ids = {wid(TEXTS[ed], k[0], k[1], k[2], k[3]) for k in tokens}
        part_ids = {f"{wid(TEXTS[ed], k[0], k[1], k[2], k[3])}.{k[4] + 1}" for k in part_keys}
        for t, cols in scheme["tables"].items():
            for col, spec in cols["columns"].items():
                if t in sch and spec.get("kind") in ("word", "part"):
                    known = word_ids if spec["kind"] == "word" else part_ids
                    vals = [x for r in sch[t] for x in (r[col] if isinstance(r[col], list) else [r[col]]) if x]
                    if not set(vals) <= known:
                        raise SystemExit(f"{ed}: scheme/{t}.{col} names {len(set(vals) - known):,} ids that are no {spec['kind']} of words.parquet")
        no_const = len({r["clause"] for r in sch["clauses"]} - {r["clause"] for r in sch["constituents"]})
        stats[ed] = {"parts": len(words), "words": len(tokens), "macula": sum(r["source"] == "macula" for r in tokens.values()),
                     "segments": pq.read_metadata(out / ed / "clauses.parquet").num_rows, "added": added,
                     "word_parts": len(part_keys), "noun_rel": noun_rel, "greek_c": greek_c, "tense": tn, "verbs": sum(r["class"] == "verb" for r in words),
                     "scheme": {**{t: len(sch[t]) for t in SCHEME_TABLES}, "no_constituent": no_const, "empty": len(seg_keys - written),
                                "joined": len(sch["segments"]) - len(sch["clauses"]),
                                "who": sum(1 for r in sch["added"] if r["who"]), "frame": frame_counts(sch),
                                "chains": chain_counts(sch)},
                     "manifest": json.loads((out / ed / "manifest.json").read_text())}
    missing = [e for e in FIELD if e not in stats]
    if missing:
        raise SystemExit(f"the card describes {', '.join(FIELD)}; not exported: {', '.join(missing)}")
    s = stats["heb_scg"]
    pin = tomllib.loads((HERE / "clause_layout.toml").read_text())["sources"]["macula_hebrew"]
    fields = {"@TAG@": a.tag, "@BUILT@": datetime.date.today().isoformat(), "@COMMIT@": commit, "@SCHEME_VERSION@": scheme["version"],
              "@VERSE_TEXT@": s["manifest"]["bibles_verse_text"], "@TOKENIZER@": str(s["manifest"]["tokenizer_version"]),
              "@MACULA_COMMIT@": pin["commit"][:7]}
    for ed, f in FIELD.items():
        e = stats[ed]
        fields.update({f"@{f}_WORDS@": f"{e['words']:,}", f"@{f}_PARTS@": f"{e['parts']:,}", f"@{f}_SEGMENTS@": f"{e['segments']:,}",
                       f"@{f}_MACULA_WORDS@": f"{e['macula']:,}", f"@{f}_MACULA_SHARE@": f"{e['macula'] / e['words']:.1%}",
                       f"@{f}_MODEL_WORDS@": f"{e['words'] - e['macula']:,}", f"@{f}_MODEL_SHA@": e["manifest"]["model"]["sha256"],
                       f"@{f}_FEATURE_ROWS@": f"{e['added']['features.parquet']:,}", f"@{f}_PIECE_ROWS@": f"{e['added']['pieces.parquet']:,}",
                       f"@{f}_WORD_PARTS@": f"{e['word_parts']:,}", f"@{f}_SPEECH_ROWS@": f"{e['added']['speech.parquet']:,}",
                       f"@{f}_REFERENT_ROWS@": f"{e['added']['referents.parquet']:,}",
                       f"@{f}_NOUN_REL_ROWS@": f"{e['added']['noun_relations.parquet']:,}",
                       f"@{f}_GREEK_ROWS@": f"{e['added']['greek_carried.parquet']:,}",
                       **{f"@{f}_GREEK_{k.upper()[4:]}@": f"{v:,}" for k, v in e["greek_c"].items()},
                       f"@{f}_TENSE_ROWS@": f"{e['added']['tense.parquet']:,}", f"@{f}_VERB_PARTS@": f"{e['verbs']:,}",
                       **{f"@{f}_TENSE_{k.upper()}@": f"{e['tense'][k]:,}" for k in ("command", "grc_future", "grc_past", "narr_pres", "grc_pres", "heb_past")},
                       f"@{f}_NOUN_REL_CARRIED@": f"{e['noun_rel']['carried']:,}", f"@{f}_NOUN_REL_AGREE@": f"{e['noun_rel']['agree']:.1%}",
                       f"@{f}_SCHEME_CLAUSES@": f"{e['scheme']['clauses']:,}", f"@{f}_SCHEME_JOINED@": f"{e['scheme']['joined']:,}",
                       f"@{f}_SCHEME_CONSTITUENTS@": f"{e['scheme']['constituents']:,}",
                       f"@{f}_SCHEME_PER_CLAUSE@": f"{e['scheme']['constituents'] / e['scheme']['clauses']:.2f}",
                       f"@{f}_SCHEME_NO_CONSTITUENT@": f"{e['scheme']['no_constituent'] / e['scheme']['clauses']:.1%}",
                       f"@{f}_SCHEME_ADDED@": f"{e['scheme']['added']:,}", f"@{f}_SCHEME_WHO@": f"{e['scheme']['who']:,}",
                       f"@{f}_SCHEME_ORDERS@": f"{e['scheme']['orders']:,}", f"@{f}_SCHEME_JOIN@": f"{e['scheme']['clause_join']:,}",
                       f"@{f}_SCHEME_EMPTY@": f"{e['scheme']['empty']:,}"})
        ch = e["scheme"]["chains"]
        fields.update({f"@{f}_CHAIN_{k.upper()}@": f"{v:,}" for k, v in ch.items()})
        fr = e["scheme"]["frame"]
        read = json.loads((FRAME_READ / f"as-read-{'pointed' if ed == 'heb_scg' else 'unpointed'}.json").read_text())["figures"]
        for k, key in (("S", "s"), ("O", "o"), ("UNSAID", "unsaid s")):
            n, tot, model = fr[key]
            fields.update({f"@{f}_FRAME_{k}@": f"{n:,} of {tot:,} ({n / max(tot, 1):.1%})", f"@{f}_FRAME_{k}_MODEL@": f"{model:,}",
                           f"@{f}_FRAME_{k}_RIGHT@": f"{read[key]['right']:.1%}",
                           f"@{f}_FRAME_{k}_RIGHT_ROLE@": f"{read[key]['right where MACULA has the argument with a label']:.1%}"})
    card = CARD.read_text(encoding="utf-8")
    for k, v in fields.items():
        card = card.replace(k, v)
    if any(w.strip("`(),.") .startswith("@") and w.strip("`(),.").endswith("@") and len(w.strip("`(),.")) > 2 for w in card.split()):
        raise SystemExit("the card has a field that was not filled in")
    (out / "README.md").write_text(card, encoding="utf-8")
    files.append(out / "README.md")
    sums = [(hashlib.sha256(f.read_bytes()).hexdigest(), f.relative_to(out).as_posix()) for f in sorted(files)]
    (out / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for h, n in sums), encoding="utf-8")
    print(f"{out}: {len(files)} files (code {commit}); " + "; ".join(f"{ed} {e['words']:,} words, {e['parts']:,} parts, {e['segments']:,} segments"
                                                                    for ed, e in stats.items()))


if __name__ == "__main__":
    main()
