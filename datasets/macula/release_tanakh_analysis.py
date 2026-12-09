"""tanakh-analysis: the Tanakh word part by word part in the schema of hebrew-nt-analysis (words, features, pieces).

For make-tanakh-research (2026-11-29): rules learned on the two Hebrew New Testaments are to be read on the Tanakh itself
with the same fields and the same value sets. Here every value is MACULA Hebrew's own, or a rule over it, or one of our
layers on MACULA, the very values the New Testament taggers were trained on; no model is run.

One row per MACULA Hebrew part (word id BBCCCVVVWWW + MACULA's part digit = `macula_id`, the id word-parts level 1 and
lexeme-aligner's Hebrew links use): 469,476 parts, Hebrew and Aramaic (`lang`). MACULA's letterless article (the one a
preposition hides, בַּ) has no id of its own and is no row; the part that hides it has `hidden_article` true. `i` is MACULA's
word number in the verse (WWW) and `part` its part digit - 1, so (book, chapter, verse, i, part) is unique, as in the NT tables.

  words     class, lemma, lexeme, strong, role (MACULA trees); form (MACULA lowfat verb type, the New Testament set: the
            41 verbs of another lowfat type have none, as in the tagger's training); person of that verb (MACULA's spine);
            seg (the clause segment of the verse, 1-based, from tanakh-clause-scheme's cut); source `macula`
  features  person, number, gender, state, stem (MACULA's morphology), definite (the rule of hebrew_nt_features: article |
            suffix | name), each with `<feature>_basis` (`macula`, `rule`)
  pieces    head (head_i, head_part, in the verse), rel (the New Testament tagger's set: its 80 commonest labels, else
            `other`; the label itself in `rel_full`), sem_role and ref_status on the piece that heads a constituent, who_kind,
            all from the source-examples tables k1 (format 1.9) the New Testament layer tagger learned from; `_p` empty (no
            model), `_carried` and `_agree` empty (nothing is carried from the Greek)
  greek_carried, noun_relations (v0.2; research's packet 50)  grammar carried from the Septuagint through
            tanakh-lxx-part-links: the linked Greek verb's tense, mood, voice, the linked Greek nominal's case and article; the
            Tanakh's noun pairs (noun-relations) in the New Testament table's columns with `carried_by` (a Septuagint genitive
            pair behind it: pair | dependent); lxx_share.tsv, per book. Built by tanakh_greek_carried.py, copied here

  cd datasets && ../shoresh/.venv/bin/python -m macula.release_tanakh_analysis --tag v0.1 --out DIR [--allow-dirty]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path

if __package__ in (None, ""):
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / d) for d in ("datasets", "shoresh")]

import pyarrow as pa
import pyarrow.parquet as pq

from macula import release_guard  # refuses TBTA and private inputs
from macula.clause_tagger import FORMS, PERSONS, pointed, unpointed

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
K1 = HERE / "data" / "source-examples" / "k1-c-2026-11-30"   # the k1 of tanakh-clause-scheme v0.5 (stage 55 replay, 2026-11-30)
SCHEME = {"dataset": "bcv-commons/tanakh-clause-scheme", "version": "v0.5", "revision": "9ade3f46b38a911a2309431f0bd7f0b5ce2c690a"}
SCHEME_DIR = HERE / "data" / "releases-2026-12-02" / "tanakh-clause-scheme-v0.5"
NT = {"dataset": "bcv-commons/hebrew-nt-analysis", "version": "v0.14", "revision": "5f413a3fc90a83bb2174f2e2235f2dc45b3cdf02"}
NT_DIR = HERE / "data" / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14"
EDITION = "hbo"
CARD = HERE / "tanakh_analysis_card.md"
VALIDATOR = HERE / "tanakh_analysis_validate.py"
FEATS = ("person", "number", "gender", "state", "stem")
PIECE_VALUES = ("rel", "sem_role", "ref_status", "who_kind")
ART_AGREE = "articles_of_the_head's_case"

WORDS_SCHEMA = pa.schema([
    ("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
    ("token", pa.string()), ("word", pa.string()), ("text", pa.string()), ("class", pa.string()), ("lemma", pa.string()),
    ("lexeme", pa.string()), ("strong", pa.string()), ("role", pa.string()), ("source", pa.string()), ("p_split", pa.float64()),
    ("form", pa.string()), ("person", pa.string()), ("seg", pa.int16()),
    ("macula_id", pa.string()), ("lang", pa.string()), ("surface", pa.string()), ("hidden_article", pa.bool_()), ("clause", pa.string())])
FEATURES_SCHEMA = pa.schema([
    ("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
    *[(c, pa.string()) for f in FEATS[:4] for c in (f, f + "_basis")], ("stem", pa.string()), ("stem_basis", pa.string()),
    ("definite", pa.string()), ("definite_basis", pa.string()), ("state_both", pa.bool_()), ("rule_key", pa.string()),
    ("macula_id", pa.string())])
PIECES_SCHEMA = pa.schema([
    ("book", pa.string()), ("chapter", pa.int64()), ("verse", pa.int64()), ("i", pa.int64()), ("part", pa.int64()),
    ("head_i", pa.int64()), ("head_part", pa.int64()), ("head_p", pa.float64()),
    *[(c, t) for h in PIECE_VALUES for c, t in ((h, pa.string()), (h + "_p", pa.float64()))],
    *[(c, t) for h in ("head",) + PIECE_VALUES for c, t in ((h + "_carried", pa.string()), (h + "_agree", pa.bool_()))],
    ("macula_id", pa.string()), ("head_macula_id", pa.string()), ("rel_full", pa.string()), ("head_basis", pa.string()),
    ("sem_role_basis", pa.string()), ("who_basis", pa.string())])


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ro(p: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def nt_vocab() -> dict:
    """the label sets of the New Testament layer tagger (hebrew_nt_layers.make_vocab on its training split)"""
    import macula.hebrew_nt_layers as L
    return L.make_vocab(L.load("train"))


def segments() -> dict:
    """(book, chapter, verse) -> [(first_w, last_w, local seg 1-based, clause id)] from tanakh-clause-scheme's cut"""
    by = collections.defaultdict(list)
    for r in pq.read_table(SCHEME_DIR / "data" / "segments.parquet").to_pylist():
        by[(r["book"], r["chapter"], r["verse"])].append(r)
    out = {}
    for k, rs in by.items():
        rs.sort(key=lambda r: (r["seg"], r["first_w"]))
        out[k] = [(r["first_w"], r["last_w"], j + 1, r["clause"]) for j, r in enumerate(rs)]
    return out


def build_words(n: collections.Counter):
    """MACULA's parts in order: (word rows, features rows, letterless-article flags); one list entry per MACULA word"""
    form = dict(ro(HERE / "lowfat-hbo.db").execute("select key, type from lowfat_words where class = 'verb'"))
    vperson = dict(ro(HERE / "lexeme-spine-macula.db").execute("select key, person from spine_words where person != ''"))
    morph = {k: rest for k, *rest in ro(HERE / "macula-spine.db").execute(
        "select key, person, number, gender, state, stem from macula_words where lang = 'hbo'")}
    proper = {s for s, in ro(HERE / "trees-macula.db").execute(
        "select distinct strong from words where corpus = 'hbo' and wtype = 'proper'") if s}
    segs = segments()
    rows = ro(HERE / "trees-macula.db").execute(
        "select key, book, chapter, verse, word, part, surface, class, role, lemma, strong, lexeme, wlang, inserted "
        "from words where corpus = 'hbo' order by seq")
    words = collections.OrderedDict()
    for key, b, ch, v, w, part, s, cls, role, lemma, strong, lexeme, wlang, ins in rows:
        words.setdefault((b, ch, v, w), []).append(
            dict(key=key, part=part, surface=s or "", cls=cls or "-", role=role, lemma=lemma, strong=strong, lexeme=lexeme,
                 lang="arc" if wlang == "A" else "hbo", inserted=bool(ins)))
    W, F = [], []
    prev_seg = {}
    for (b, ch, v, w), ps in words.items():
        whole = "".join(p["surface"] for p in ps)
        written = [p for p in ps if not p["inserted"]]
        # the seg of the word: the cut's segment that holds its number, else the one before it (as the tagger's training)
        hit = next(((sg, cl) for f, l, sg, cl in segs.get((b, ch, v), ()) if f <= w <= l), None)
        if hit is None:
            hit = prev_seg.get((b, ch, v))
            n["word_without_segment"] += 1
            if hit is None:
                n["word_without_segment_first_in_verse"] += 1
        prev_seg[(b, ch, v)] = hit
        for j, p in enumerate(ps):
            if p["inserted"]:
                n["letterless_article"] += 1
                continue
            hidden = j + 1 < len(ps) and ps[j + 1]["inserted"]
            k = p["key"]
            f = form.get(k) if p["cls"] == "verb" else None
            f = f if f in FORMS and f != "-" else None
            if p["cls"] == "verb" and f is None:
                n["verb_without_form"] += 1
            pers = vperson.get(k) if f else None
            pers = pers if pers in PERSONS and pers != "-" else None
            W.append({"book": b, "chapter": ch, "verse": v, "i": w, "part": int(k[11]) - 1,
                      "token": unpointed(whole), "word": pointed(whole), "text": pointed(p["surface"]),
                      "class": p["cls"], "lemma": unicodedata.normalize("NFC", p["lemma"]) if p["lemma"] else None,
                      "lexeme": p["lexeme"] or None, "strong": p["strong"] or None, "role": p["role"] or None,
                      "source": "macula", "p_split": None, "form": f, "person": pers,
                      "seg": hit[0] if hit else None, "macula_id": k, "lang": p["lang"], "surface": p["surface"],
                      "hidden_article": hidden, "clause": hit[1] if hit else None})
            m = morph.get(k)
            if m is None:
                n["part_without_morphology_row"] += 1
                m = ("",) * 5
            row = {"book": b, "chapter": ch, "verse": v, "i": w, "part": int(k[11]) - 1, "macula_id": k,
                   "state_both": None, "rule_key": ""}
            for name, val in zip(FEATS, m):
                row[name], row[name + "_basis"] = (val or ""), ("macula" if val else "")
            # definite: the rule of hebrew_nt_features over the word's parts, the letterless article counted as a part
            cls = p["cls"]
            art_before = any(q["cls"] == "art" for q in ps[:j])
            sfx_after = j + 1 < len(ps) and ps[j + 1]["cls"] == "pron"
            definite = ""
            if cls in ("noun", "adj", "num"):
                if art_before:
                    definite = "article"
                elif sfx_after:
                    definite = "suffix"
                elif cls == "noun" and p["strong"] in proper:
                    definite = "name"
            row["definite"], row["definite_basis"] = definite, ("rule" if definite else "")
            F.append(row)
    return W, F


def build_pieces(vocab: dict, n: collections.Counter):
    words, pieces, cons = {}, [], {}
    for lang in ("hbo", "arc"):
        for r in pq.read_table(K1 / lang / "words.parquet", columns=["t", "id", "book", "chapter", "verse", "w"]).to_pylist():
            words[r["t"]] = r
        pieces += pq.read_table(K1 / lang / "pieces.parquet", columns=[
            "t", "n", "pid", "kind", "head_t", "head_n", "head_basis", "rel", "who", "who_basis"]).to_pylist()
        for c in pq.read_table(K1 / lang / "constituents.parquet", columns=["head", "sem_role", "sem_role_basis", "ref_status"]).to_pylist():
            if c["head"]:
                cons[c["head"]] = (c["sem_role"] or "-", c["sem_role_basis"] or "", c["ref_status"] or "-")
    by_t = collections.defaultdict(list)
    for p in pieces:
        by_t[p["t"]].append(p)
    pid = {(p["t"], p["n"]): p["pid"][1:] for p in pieces}               # k1's pid is "o" + MACULA's part id
    rels = set(vocab["rel"])
    P = []
    for t, ps in by_t.items():
        ps.sort(key=lambda p: p["n"])
        out = [p for p in ps if p["head_t"] != t]                         # hebrew_nt_layers.head_piece
        pool = out or ps
        stems = [p for p in pool if p["kind"] == "stem"]
        hn = (stems or pool)[0]["n"]
        sem, sem_b, ref = cons.get(t, ("-", "", "-"))
        w = words[t]
        for p in ps:
            head = hn == p["n"]
            hw = words.get(p["head_t"]) if p["head_t"] else None
            rel = p["rel"] or "-"
            if rel not in rels:
                n["rel_other"] += 1
            if hw and (hw["book"], hw["chapter"], hw["verse"]) != (w["book"], w["chapter"], w["verse"]):
                raise SystemExit(f"{p['pid']}: head in another verse")
            P.append({"book": w["book"], "chapter": w["chapter"], "verse": w["verse"], "i": w["w"], "part": p["n"] - 1,
                      "head_i": hw["w"] if hw else None, "head_part": p["head_n"] - 1 if hw else None, "head_p": None,
                      "rel": rel if rel in rels else "other", "rel_p": None,
                      "sem_role": sem if head else "-", "sem_role_p": None,
                      "ref_status": ref if head else "-", "ref_status_p": None,
                      "who_kind": (p["who"] or "").split(":")[0] or "-", "who_kind_p": None,
                      **{f"{h}_{x}": None for h in ("head",) + PIECE_VALUES for x in ("carried", "agree")},
                      "macula_id": p["pid"][1:], "head_macula_id": pid.get((p["head_t"], p["head_n"])) if hw else None,
                      "rel_full": rel, "head_basis": p["head_basis"] or "",
                      "sem_role_basis": sem_b if head and sem != "-" else "", "who_basis": p["who_basis"] or ""})
    return P


def value_sets(W, F, P, vocab):
    """every value of the compared columns: count here, whether the New Testament tables have it, whether the tagger's set has it"""
    nt = collections.defaultdict(set)
    for ed in ("heb_scg", "heb_mod"):
        for t, cols in (("words", ("class", "role", "form", "person")),
                        ("features", tuple(c for f in FEATS + ("definite",) for c in (f, f + "_basis"))),
                        ("pieces", PIECE_VALUES)):
            for r in pq.read_table(NT_DIR / ed / f"{t}.parquet", columns=list(cols)).to_pylist():
                for c in cols:
                    nt[(t, c)].add(r[c])
    out = []
    for t, rows, cols in (("words", W, ("class", "role", "form", "person")),
                          ("features", F, tuple(c for f in FEATS + ("definite",) for c in (f, f + "_basis"))),
                          ("pieces", P, PIECE_VALUES)):
        for c in cols:
            cnt = collections.Counter(r[c] for r in rows)
            for v, k in sorted(cnt.items(), key=lambda x: -x[1]):
                in_voc = "" if t != "pieces" else ("yes" if v in vocab[c] else "no")
                out.append({"table": t, "column": c, "value": "" if v is None else v, "null": v is None, "count": k,
                            "in_nt": "yes" if v in nt[(t, c)] else "no", "in_tagger_set": in_voc})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--greek-carried", type=Path, default=HERE / "data" / "tanakh-greek-carried" / "2026-11-30",
                    help="the build of macula.tanakh_greek_carried")
    a = ap.parse_args()
    release_guard.check(a)
    if a.out.exists():
        raise SystemExit(f"{a.out} exists; give a folder that does not exist yet")
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "datasets/macula", "resources"], cwd=ROOT, text=True).strip()
    if dirty and not a.allow_dirty:
        raise SystemExit(f"uncommitted changes in datasets/macula:\n{dirty}")
    code = subprocess.check_output(["git", "log", "-1", "--format=%h"], cwd=ROOT, text=True).strip() + ("+uncommitted" if dirty else "")
    n = collections.Counter()
    vocab = nt_vocab()
    W, F = build_words(n)
    P = build_pieces(vocab, n)
    if [r["macula_id"] for r in W] != [r["macula_id"] for r in F] or {r["macula_id"] for r in W} != {r["macula_id"] for r in P}:
        raise SystemExit("words, features and pieces do not hold the same parts")
    order = {r["macula_id"]: j for j, r in enumerate(W)}
    P.sort(key=lambda r: order[r["macula_id"]])
    vs = value_sets(W, F, P, vocab)
    d = a.out / EDITION
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(W, WORDS_SCHEMA), d / "words.parquet")
    pq.write_table(pa.Table.from_pylist(F, FEATURES_SCHEMA), d / "features.parquet")
    pq.write_table(pa.Table.from_pylist(P, PIECES_SCHEMA), d / "pieces.parquet")
    gc = carried(a.greek_carried, W, d, a.out)
    with (a.out / "value_sets.tsv").open("w", encoding="utf-8") as f:
        f.write("table\tcolumn\tvalue\tnull\tcount\tin_nt\tin_tagger_set\n")
        for r in vs:
            f.write("\t".join(str(r[k]) for k in ("table", "column", "value", "null", "count", "in_nt", "in_tagger_set")) + "\n")
    with (a.out / "rel_set.tsv").open("w", encoding="utf-8") as f:
        f.write("rel\n" + "".join(x + "\n" for x in vocab["rel"]))
    shutil.copyfile(VALIDATOR, a.out / "validate.py")
    inputs = {"trees-macula.db": HERE / "trees-macula.db", "lowfat-hbo.db": HERE / "lowfat-hbo.db",
              "lexeme-spine-macula.db": HERE / "lexeme-spine-macula.db", "macula-spine.db": HERE / "macula-spine.db",
              **{f"k1/{l}/{t}.parquet": K1 / l / f"{t}.parquet" for l in ("hbo", "arc") for t in ("words", "pieces", "constituents")},
              "k1/hbo/sources.json": K1 / "hbo" / "sources.json",
              "tanakh-clause-scheme/data/segments.parquet": SCHEME_DIR / "data" / "segments.parquet"}
    k1 = json.loads((K1 / "hbo" / "sources.json").read_text())
    counts = {"parts": len(W), "words": len({r["macula_id"][:11] for r in W}), "verses": len({(r["book"], r["chapter"], r["verse"]) for r in W}),
              "aramaic_parts": sum(1 for r in W if r["lang"] == "arc"), "hidden_article": sum(1 for r in W if r["hidden_article"]),
              "form": sum(1 for r in W if r["form"]), "person": sum(1 for r in W if r["person"]),
              "definite": dict(collections.Counter(r["definite"] for r in F if r["definite"])),
              "sem_role": sum(1 for r in P if r["sem_role"] != "-"), "ref_status": sum(1 for r in P if r["ref_status"] != "-"),
              "who_kind": sum(1 for r in P if r["who_kind"] != "-"), "roots": sum(1 for r in P if r["head_i"] is None),
              "values_not_in_nt": sum(1 for r in vs if r["in_nt"] == "no"), **dict(n)}
    build = {"dataset": "bcv-commons/tanakh-analysis", "version": a.tag, "code": code, "edition": EDITION,
             "inputs": {k: {"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for k, p in inputs.items()},
             "k1": {"format": k1["specification"]["version"], "builder": k1["builder"]["commit"], "not_read": k1["not_read"]},
             "tanakh_clause_scheme": SCHEME, "compared_with": NT, "counts": counts,
             "greek_carried": {"path": str(a.greek_carried.resolve().relative_to(ROOT)), **gc}}
    (a.out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n")
    card = CARD.read_text()
    for k, v in {"@VERSION@": a.tag, "@CODE@": code, "@SCHEME_VERSION@": SCHEME["version"],
                 "@K1_FORMAT@": k1["specification"]["version"], "@K1_CODE@": k1["builder"]["commit"][:7], "@PARTS@": f"{counts['parts']:,}", "@WORDS@": f"{counts['words']:,}",
                 "@VERSES@": f"{counts['verses']:,}", "@ARAMAIC@": f"{counts['aramaic_parts']:,}",
                 "@HIDDEN@": f"{counts['hidden_article']:,}", "@FORM@": f"{counts['form']:,}", "@PERSON@": f"{counts['person']:,}",
                 "@SEM@": f"{counts['sem_role']:,}", "@REF@": f"{counts['ref_status']:,}", "@WHO@": f"{counts['who_kind']:,}",
                 "@ROOTS@": f"{counts['roots']:,}", "@RELOTHER@": f"{n['rel_other']:,}",
                 "@NOSEG@": f"{n['word_without_segment']:,}", "@NOTFORM@": f"{n['verb_without_form']:,}",
                 "@NOTNT@": not_nt_table(vs), **carried_card(gc["counts"], gc["hebrew_form_to_greek"])}.items():
        card = card.replace(k, v)
    (a.out / "README.md").write_text(card)
    files = sorted(p for p in a.out.rglob("*") if p.is_file())
    (a.out / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(a.out)}\n" for p in files))
    print(f"{a.out}: {counts}; code {code}")


def carried(src: Path, W, d: Path, out: Path) -> dict:
    """copies the Septuagint-carried tables into the package, checked against the words table; their build.json"""
    b = json.loads((src / "build.json").read_text())
    if "+" in b["code"] or not b["code"]:
        raise SystemExit(f"{src}: built from {b['code'] or 'no commit'}")
    where = {r["macula_id"]: (r["book"], r["chapter"], r["verse"], r["i"], r["part"]) for r in W}
    cls = {r["macula_id"]: r["class"] for r in W}
    key = lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"])
    G = pq.read_table(src / EDITION / "greek_carried.parquet").to_pylist()
    N = pq.read_table(src / EDITION / "noun_relations.parquet").to_pylist()
    if any(where.get(r["macula_id"]) != key(r) for r in G + N):
        raise SystemExit(f"{src}: a row that is not a part of this build's words table")
    if any((r["grc_tense"] is not None and cls[r["macula_id"]] != "verb")
           or (r["grc_case"] is not None and cls[r["macula_id"]] not in ("noun", "pron", "adj")) for r in G):
        raise SystemExit(f"{src}: a value on a part of another class")
    if any(where.get(r["head_macula_id"], ())[:3] != key(r)[:3] or where[r["head_macula_id"]][3:] != (r["head_i"], r["head_part"])
           for r in N):
        raise SystemExit(f"{src}: a pair whose head is not a part of its verse")
    for f in ("greek_carried.parquet", "noun_relations.parquet"):
        shutil.copyfile(src / EDITION / f, d / f)
    shutil.copyfile(src / "lxx_share.tsv", out / "lxx_share.tsv")
    return {k: b[k] for k in ("code", "built", "inputs", "counts", "values", "hebrew_form_to_greek", "not_read")}


def carried_card(c: dict, forms: dict) -> dict:
    top = lambda f: f"{forms[f]['top'][0][0]} {forms[f]['top'][0][1]:.0%}"
    return {"@GC_ROWS@": f"{c['greek_carried_rows']:,}", "@GC_LINKED@": f"{c['linked']:,}", "@GC_LINKED_PC@": f"{c['linked'] / c['parts']:.0%}",
            "@GC_VERB@": f"{c['verb_carried']:,}", "@GC_VERB_PC@": f"{c['verb_carried'] / c['verb_parts']:.0%}",
            "@GC_NOM@": f"{c['nominal_carried']:,}", "@GC_NOM_PC@": f"{c['nominal_carried'] / c['nominal_parts']:.0%}",
            "@GC_ART@": f"{c['grc_article_true']:,}", "@GC_PAIRS@": f"{c['noun_pairs']:,}",
            "@GC_BY_PAIR@": f"{c['pairs_by_pair']:,}", "@GC_BY_PAIR_PC@": f"{c['pairs_by_pair'] / c['noun_pairs']:.0%}",
            "@GC_BY_DEP@": f"{c['pairs_by_dependent']:,}", "@GC_LXX_PAIRS@": f"{c['septuagint_genitive_pairs']:,}",
            "@GC_WAYYIQTOL@": top("wayyiqtol"), "@GC_WEQATAL@": top("weqatal"), "@GC_QATAL@": top("qatal"),
            "@GC_YIQTOL@": top("yiqtol"),
            "@GC_ART_AGREE@": f"{c[ART_AGREE] / c['articles']:.1%}",
            "@GC_AUTO@": f"{c['sentences_auto'] / (c['sentences_auto'] + c['sentences_manual']):.0%}"}


def not_nt_table(vs) -> str:
    rows = [r for r in vs if r["in_nt"] == "no"]
    if not rows:
        return "None: every value is one the New Testament tables have."
    lines = ["| Table | Column | Value | Parts | In the NT tagger's label set |", "|---|---|---|---|---|"]
    for r in rows:
        v = "(empty)" if r["null"] else (f"`{r['value']}`" if r["value"] != "" else "`''`")
        lines.append(f"| {r['table']} | `{r['column']}` | {v} | {r['count']:,} | {r['in_tagger_set'] or '—'} |")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
