"""Package the dataset bcv-commons/greek-nt-clauses: the Greek words of each clause segment of the New Testament, one JSON file per chapter,
for make-tanakh-review's editor (request of 2026-12-12; the counterpart of tanakh-hebrew-clauses). Nothing is uploaded: the files are
written to a folder for review.

    python -m macula.release_greek_nt_clauses --layout DIR --spine DB --out DIR [--glosses] [--allow-dirty]

--layout is a download of bcv-commons/greek-nt-clause-layout at the revision in LAYOUT_REV (its data/clauses.parquet); --spine is
lexeme-spine-macula.db from the spine release SPINE_TAG, checked against SPINE_SHA256. Only the layout's book, chapter, verse, seg,
clause, first, kind, rule and words are read, and from the spine key, surface, is_content (and gloss with --glosses).
--glosses adds MACULA Greek's English gloss per word (make-tanakh-review asked for it; the Hebrew counterpart has none).

data/<BOOK>/<CCC>.json, per verse one entry per segment in `seg` order (an interrupted clause appears again for its later piece):
  {"book": "MAT", "chapter": 1,
   "verses": {"2": [{"key": "40001002001", "kind": "VC", "rule": "S-V-O",
                     "words": [{"id": "40001002001", "surface": "Ἀβραὰμ", "gloss": "Abraham", "content": true}, ...]}, ...]}}
  key = the layout's `clause`, or the segment's `first` word where it has none (a heading or a segment outside a clause);
  id = the MACULA Greek word key (Nestle 1904); content = a content word (noun, verb or adjective) in the spine.
Also README.md (greek_nt_clauses_card.md filled in), build.json (with `schema`, the version of the file shape: SCHEMA goes up only
when a field is renamed, dropped or changes meaning) and SHA256SUMS.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

import pyarrow.parquet as pq
from macula import release_guard  # refuses TBTA and private inputs

HERE = Path(__file__).resolve().parent
CARD = HERE / "greek_nt_clauses_card.md"
SCHEMA = 1
LAYOUT_REPO, LAYOUT_TAG, LAYOUT_REV = "bcv-commons/greek-nt-clause-layout", "v0.11", "5149284dd1bd92f54c6a77d0e1a98defbcc228cb"
SPINE_TAG = "lexeme-spine-macula-2026-10-12"
SPINE_SHA256 = "f1003a2b19036788bfc063427cb5da1e883181d39c5c87e7ccb79eb5f7bf956d"
COLUMNS = ["book", "chapter", "verse", "seg", "clause", "first", "kind", "rule", "words"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def example(out: Path) -> str:
    """the card's example: MAT 1:2, its first segment, first two words"""
    doc = json.loads((out / "data" / "MAT" / "001.json").read_text(encoding="utf-8"))
    seg = dict(doc["verses"]["2"][0])
    seg["words"] = seg["words"][:2]
    words = ",\n     ".join(json.dumps(w, ensure_ascii=False) for w in seg["words"])
    head = json.dumps({k: seg[k] for k in ("key", "kind", "rule")}, ensure_ascii=False)[:-1]
    return f'{{"book": "MAT", "chapter": 1,\n "verses": {{"2": [\n   {head}, "words": [\n     {words}, ...]}}, ...]}}}}'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", type=Path, required=True)
    ap.add_argument("--spine", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--glosses", action="store_true", help="add MACULA Greek's English gloss per word")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    release_guard.check(a)
    assert sha256(a.spine) == SPINE_SHA256, f"{a.spine} is not {SPINE_TAG}"
    spine = {k: (s, g, bool(c)) for k, s, g, c in sqlite3.connect(a.spine).execute(
        "SELECT key, surface, gloss, is_content FROM spine_words WHERE length(key) = 11")}
    rows_all = pq.read_table(a.layout / "data" / "clauses.parquet", columns=COLUMNS).to_pylist()
    books = list(dict.fromkeys(r["book"] for r in rows_all))
    assert len(books) == 27, f"{len(books)} books in the layout"
    a.out.mkdir(parents=True, exist_ok=False)
    chapters, segments, words, missing, no_clause = {}, 0, 0, [], 0
    for book in books:
        rows = sorted((r for r in rows_all if r["book"] == book), key=lambda r: (r["chapter"], r["seg"]))
        by_ch: dict[int, dict] = {}
        for r in rows:
            ws: list[dict] = []
            for k in r["words"]:
                if k not in spine:
                    missing.append(k); continue
                s, g, c = spine[k]
                w = {"id": k, "surface": s}
                if a.glosses:
                    w["gloss"] = g or ""
                w["content"] = c
                ws.append(w)
            words += len(ws); segments += 1
            no_clause += r["clause"] is None
            by_ch.setdefault(r["chapter"], {}).setdefault(str(r["verse"]), []).append(
                {"key": r["clause"] or r["first"], "kind": r["kind"], "rule": r["rule"], "words": ws})
        (a.out / "data" / book).mkdir(parents=True)
        for ch, verses in by_ch.items():
            doc = {"book": book, "chapter": ch, "verses": verses}
            (a.out / "data" / book / f"{ch:03d}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        chapters[book] = len(by_ch)
    assert not missing, f"{len(missing)} layout words not in the spine, e.g. {missing[:5]}"
    ours = [str(Path(__file__).relative_to(HERE.parent)), str(CARD.relative_to(HERE.parent))]
    code = subprocess.check_output(["git", "log", "-1", "--format=%h", "--", *ours], cwd=HERE.parent, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", *ours], cwd=HERE.parent, text=True).strip()
    assert a.allow_dirty or (code and not dirty), "commit the builder and its card first (or --allow-dirty)"
    build = {"schema": SCHEMA, "built": datetime.date.today().isoformat(), "code": code,
             "layout": {"repo": LAYOUT_REPO, "tag": LAYOUT_TAG, "revision": LAYOUT_REV, "columns": COLUMNS},
             "spine": {"release": SPINE_TAG, "repo": "bcv-commons/spine-releases", "sha256": SPINE_SHA256,
                       "columns": ["key", "surface"] + (["gloss"] if a.glosses else []) + ["is_content"]},
             "glosses": a.glosses, "books": len(chapters), "chapters": sum(chapters.values()), "segments": segments,
             "segments_without_clause": no_clause, "words": words, "chapters_per_book": chapters}
    (a.out / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    card = CARD.read_text(encoding="utf-8")
    for k, v in {"@LAYOUT_TAG@": LAYOUT_TAG, "@LAYOUT_REV@": LAYOUT_REV, "@SPINE_TAG@": SPINE_TAG, "@SPINE_SHA@": SPINE_SHA256,
                 "@BUILT@": build["built"], "@CODE@": code, "@CHAPTERS@": f"{build['chapters']:,}", "@SEGMENTS@": f"{segments:,}",
                 "@WORDS@": f"{words:,}", "@NO_CLAUSE@": str(no_clause), "@SPINE_COLUMNS@": ", ".join(f"`{c}`" for c in build["spine"]["columns"]),
                 "@EXAMPLE@": example(a.out),
                 "@GLOSS_ROW@": "| `words[].gloss` | MACULA Greek's English gloss of the word in its place (a reading aid, not a translation) |\n" if a.glosses else "",
                 "@GLOSS_TEXT@": ("The glosses are English, as MACULA Greek writes them; everything else is Greek or a code." if a.glosses else
                                  "The data holds no English. Glosses, lemmas and morphology are in the spine release, keyed by the word id; join them from there."),
                 "@GLOSS_SOURCE@": ", glosses" if a.glosses else ""}.items():
        card = card.replace(k, v)
    assert "@" not in card.replace("@main", ""), "unfilled field in the card"
    (a.out / "README.md").write_text(card, encoding="utf-8")
    sums = sorted(p for p in a.out.rglob("*") if p.is_file())
    (a.out / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(a.out)}\n" for p in sums), encoding="utf-8")
    print(f"{build['books']} books, {build['chapters']} chapters, {segments:,} segments, {words:,} words -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
