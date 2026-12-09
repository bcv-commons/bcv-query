"""Poetry lines of the BSB as ranges of source words (MACULA ids): a fixed table for readers and drafts.

For each poetry line of the formatted BSB (USJ paragraphs q1, q2, q3, qr; bsb2usfm release, pinned in
shoresh/interlinear/fetch.py) this gives the first and the last source word of the line, in source word order. The
line's English words are tied to source words by the BSB translation tables (bereanbible.com/bsb_tables.tsv, CC0;
pinned by sha256): every table row is one English span and at most one source word (Heb Sort / Greek Sort). So a line
holds every source word its English words are linked to, not only the first one's.

Source order and BSB order differ, so a source word may be linked from two lines, or lie between two other words of
another line. Lines must not overlap: within a run of poetry lines (a block: q-paragraphs with nothing but stanza breaks
between them) each source word between the block's first and last linked word goes to exactly one line, lines in BSB
order and in source order together (a monotone split). The split keeps as many words as possible on a line the BSB
links them to. A word the split puts on another line is listed under the line that receives it ("moved"). A source word
no English word is linked to goes with the line of the next linked word.

Joins (both reported in build.json, never guessed):
  English: per BSB verse, the letters of the table's spans (BSB version + pnc) against the letters of the USJ verse
           (footnotes left out), by difflib; a span goes to the paragraph that holds most of its letters.
  Source:  per book, the table's source words (Heb Sort / Greek Sort order) against the MACULA words of the spine
           (word = key[:11]), on the bare letters of the word, by difflib; unequal runs are paired only where both sides
           have the same length.

Ids are MACULA (CC BY 4.0). Hebrew ids are 12 digits (word + part): `first` is the first part of the first word,
`last` the last part of the last word, so first..last is an inclusive range of part ids in source order. Greek ids are
11 digits (word). Verse numbers in `bsb_verse` are the BSB's; the source verse is in the ids.

    cd datasets && PYTHONPATH=$PWD ../shoresh/.venv/bin/python -W ignore -m macula.poetry_lines --out macula/data/poetry-lines-<date>
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "shoresh"))
from interlinear import fetch as F  # noqa: E402

SPINE = HERE / "macula-spine.db"
TABLES = F.BSB_TABLES_FILE
USJ_DIR = F.BSB_USFM_DIR / F.BSB_USFM_TAG / "BSB_usj"
VERSION = "0.1"
LINE_MARKERS = {"q1": 1, "q2": 2, "q3": 3, "q4": 4, "qr": 1}
KEEP_IN_BLOCK = {"b"}          # a stanza break does not end a block of lines

OT = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL "
      "AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL").split()
NT = ("MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV").split()

# the table names books in its VerseId ("Psalm 23:1", "1 Samuel 3:4", "Song of Solomon 1:1")
TABLE_NAMES = dict(zip(
    ["Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel",
     "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Esther", "Job", "Psalm", "Proverbs",
     "Ecclesiastes", "Song of Solomon", "Isaiah", "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
     "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
     "Matthew", "Mark", "Luke", "John", "Acts", "Romans", "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians",
     "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians", "1 Timothy", "2 Timothy", "Titus", "Philemon",
     "Hebrews", "James", "1 Peter", "2 Peter", "1 John", "2 John", "3 John", "Jude", "Revelation"], OT + NT))


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def letters(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "").lower() if c.isalnum())


FINALS = str.maketrans("ךםןףץς", "כמנפצσ")


def bare(s: str) -> str:
    """the word's letters without vowels, accents or marks (Hebrew finals and Greek final sigma folded)"""
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if c.isalpha()).lower().translate(FINALS)


# ---- inputs -------------------------------------------------------------------------------------------------------

def read_tables(path: Path = TABLES) -> dict[str, list[dict]]:
    """{book: [row]} in BSB order; row = {ch, v, src (sort key or None), base, letters}"""
    out = collections.defaultdict(list)
    book = ch = v = None
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        next(rd)
        for c in rd:
            if len(c) < 20:
                continue
            if c[12].strip():
                m = re.match(r"(.+?) (\d+):(\d+)$", c[12].strip())
                book, ch, v = TABLE_NAMES[m.group(1)], int(m.group(2)), int(m.group(3))
            hebrew = c[4] in ("Hebrew", "Aramaic")
            sort = c[0] if hebrew else c[1]
            src = float(sort) if c[5].strip() and sort not in ("", "0", "999999") else None
            text = c[18] if c[18].strip() not in ("vvv", "-") else ""
            out[book].append({"ch": ch, "v": v, "src": src, "base": c[5], "letters": letters(text + c[17] + c[19] + c[20])})
    return out


def read_usj(book: str) -> tuple[list[dict], dict[tuple[int, int], list[tuple[str, int]]]]:
    """paragraphs [{marker, ch, v}] and {(ch, v): [(letter, paragraph index)]} with footnotes and cross references out"""
    doc = json.load(open(USJ_DIR / f"{book}.usj", encoding="utf-8"))
    paras, verse_letters = [], collections.defaultdict(list)
    state = {"ch": 0, "v": 0}

    def walk(node, pi):
        if isinstance(node, str):
            if pi is not None and state["v"]:
                verse_letters[(state["ch"], state["v"])].extend((c, pi) for c in letters(node))
            return
        t = node.get("type")
        if t == "chapter":
            state["ch"], state["v"] = int(node["number"]), 0
            return
        if t == "verse":
            state["v"] = int(re.match(r"\d+", node["number"]).group())
            return
        if t in ("note", "ref") or node.get("marker") in ("r", "s1", "s2", "ms", "mt1", "h", "toc1", "toc2", "toc3", "id"):
            return
        for x in node.get("content") or []:
            walk(x, pi)

    for node in doc["content"]:
        if isinstance(node, dict) and node.get("type") == "para":
            paras.append({"marker": node["marker"], "ch": state["ch"], "v": state["v"]})
            walk(node, len(paras) - 1)
        else:
            walk(node, None)
    return paras, verse_letters


def para_start_verses(book: str, paras, verse_letters):
    """the BSB verse each paragraph's first letter belongs to"""
    first = {}
    for (ch, v), ls in verse_letters.items():
        for _, pi in ls:
            if pi not in first or (ch, v) < first[pi]:
                first[pi] = (ch, v)
    return first


def spine_words(book: str, db: Path = SPINE) -> list[tuple[str, str, str]]:
    """[(word key, first part key, last part key, bare letters)] in key order"""
    rows = sqlite3.connect(db).execute("select key, text from macula_words where book=? order by key", (book,)).fetchall()
    words = collections.OrderedDict()
    for k, t in rows:
        w = k[:11]
        if w not in words:
            words[w] = [k, k, ""]
        words[w][1] = k
        words[w][2] += t or ""
    return [(w, a, b, bare(t)) for w, (a, b, t) in words.items()]


# ---- joins --------------------------------------------------------------------------------------------------------

def join_source(rows: list[dict], words: list[tuple]) -> tuple[dict[int, int], collections.Counter]:
    """{table sort key: index into words} by the bare letters, in order"""
    srcs = sorted({r["src"]: r["base"] for r in rows if r["src"] is not None}.items())
    a = [bare(b) for _, b in srcs]
    b = [w[3] for w in words]
    out, st = {}, collections.Counter()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                out[srcs[i1 + k][0]] = j1 + k
            st["equal"] += i2 - i1
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                out[srcs[i1 + k][0]] = j1 + k
            st["replace 1:1"] += i2 - i1
        else:
            st["table words unjoined"] += i2 - i1
            st["spine words unjoined"] += j2 - j1
    return out, st


def join_english(rows: list[dict], verse_letters) -> tuple[list[int | None], collections.Counter]:
    """paragraph index per table row (None: no letters, or not found in the USJ)"""
    para = [None] * len(rows)
    st = collections.Counter()
    by_verse = collections.defaultdict(list)
    for i, r in enumerate(rows):
        by_verse[(r["ch"], r["v"])].append(i)
    for key, idx in by_verse.items():
        u = verse_letters.get(key, [])
        t, owner = [], []
        for i in idx:
            t.extend(rows[i]["letters"])
            owner.extend([i] * len(rows[i]["letters"]))
        if not u:
            st["verses missing in USJ"] += 1
            continue
        got = collections.defaultdict(collections.Counter)
        sm = difflib.SequenceMatcher(None, t, [c for c, _ in u], autojunk=False)
        matched = 0
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                got[owner[blk.a + k]][u[blk.b + k][1]] += 1
            matched += blk.size
        st["letters"] += len(t)
        st["letters matched"] += matched
        for i, c in got.items():
            para[i] = c.most_common(1)[0][0]
        # a source word whose span has no letters (". . .", an empty span) stands where the BSB puts it: with the span
        # before it in the verse (else the one after)
        for n, i in enumerate(idx):
            if para[i] is None and rows[i]["src"] is not None:
                near = [para[j] for j in idx[:n][::-1] if para[j] is not None][:1] or \
                       [para[j] for j in idx[n + 1:] if para[j] is not None][:1]
                if near:
                    para[i] = near[0]
                    st["letterless rows placed by neighbour"] += 1
    return para, st


# ---- the split ------------------------------------------------------------------------------------------------------

def split_block(lines: list[int], votes: dict[int, set[int]], lo: int, hi: int) -> list[int]:
    """line (index into `lines`) per source word lo..hi: monotone, fewest votes broken; an unlinked word goes with the
    next linked word's line"""
    n, L = hi - lo + 1, len(lines)
    pos = {p: i for i, p in enumerate(lines)}
    want = [{pos[p] for p in votes.get(lo + k, ()) if p in pos} for k in range(n)]
    nxt, cur = [None] * n, None
    for k in range(n - 1, -1, -1):
        if want[k]:
            cur = min(want[k])
        nxt[k] = cur

    def cost(k, j):
        if want[k]:
            return 0.0 if j in want[k] else 1.0
        return 0.0 if nxt[k] == j else 0.001

    INF = float("inf")
    prev = [cost(0, j) for j in range(L)]
    back = []
    for k in range(1, n):
        best, arg, row, bk = INF, 0, [], []
        for j in range(L):
            if prev[j] < best:
                best, arg = prev[j], j
            row.append(best + cost(k, j))
            bk.append(arg)
        back.append(bk)
        prev = row
    j = min(range(L), key=lambda x: prev[x])
    out = [j]
    for k in range(n - 2, -1, -1):
        j = back[k][j]
        out.append(j)
    return out[::-1]


def build_book(book: str, rows: list[dict], st: collections.Counter) -> list[dict]:
    paras, verse_letters = read_usj(book)
    if not any(p["marker"] in LINE_MARKERS for p in paras):
        return []
    words = spine_words(book)
    src_map, s1 = join_source(rows, words)
    para_of, s2 = join_english(rows, verse_letters)
    st.update(s1)
    st.update(s2)
    start_verse = para_start_verses(book, paras, verse_letters)
    votes = collections.defaultdict(set)              # word index -> paragraphs linking it
    for r, p in zip(rows, para_of):
        if r["src"] is None or p is None:
            continue
        w = src_map.get(r["src"])
        if w is None:
            st["linked rows without a spine word"] += 1
            continue
        votes[w].add(p)
    # blocks of poetry paragraphs
    blocks, cur = [], []
    for i, p in enumerate(paras):
        if p["marker"] in LINE_MARKERS:
            cur.append(i)
        elif p["marker"] in KEEP_IN_BLOCK:
            continue
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    out = []
    for blk in blocks:
        bset = set(blk)
        linked = [w for w, ps in votes.items() if ps & bset]
        if not linked:
            for pi in blk:
                out.append(line_record(book, paras[pi], pi, start_verse, None, None, [], words))
                st["lines without source words"] += 1
            continue
        lo, hi = min(linked), max(linked)
        vb = {w: (ps & bset) for w, ps in votes.items() if lo <= w <= hi and ps & bset}
        for w in range(lo, hi + 1):
            if w in votes and not (votes[w] & bset):
                st["words inside a block linked only outside it"] += 1
        assign = split_block(blk, vb, lo, hi)
        by_line = collections.defaultdict(list)
        for k, j in enumerate(assign):
            by_line[j].append(lo + k)
        for j, pi in enumerate(blk):
            ws = by_line.get(j, [])
            moved = [words[w][1] for w in ws if w in vb and pi not in vb[w]]
            st["words moved"] += len(moved)
            if not ws:
                st["lines without source words"] += 1
            out.append(line_record(book, paras[pi], pi, start_verse, ws[0] if ws else None, ws[-1] if ws else None,
                                   moved, words))
        st["lines"] += len(blk)
        st["source words in lines"] += hi - lo + 1
    return out


def line_record(book, para, pi, start_verse, w0, w1, moved, words) -> dict:
    ch, v = start_verse.get(pi, (para["ch"], para["v"]))
    rec = {"first": words[w0][1] if w0 is not None else None, "last": words[w1][2] if w1 is not None else None,
           "level": LINE_MARKERS[para["marker"]], "marker": para["marker"], "bsb_verse": f"{ch}:{v}"}
    if moved:
        rec["moved"] = True
        rec["moved_words"] = moved
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--books", nargs="*")
    ap.add_argument("--tables", type=Path, default=TABLES, help="for trials only; the build records the file's sha256")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    tables = read_tables(a.tables)
    st_all, per_book = collections.Counter(), {}
    for book in a.books or OT + NT:
        st = collections.Counter()
        lines = build_book(book, tables.get(book, []), st)
        if not lines:
            continue
        json.dump({"book": book, "version": VERSION, "lines": lines}, open(a.out / f"{book}.json", "w"),
                  ensure_ascii=False, separators=(",", ":"))
        per_book[book] = dict(st)
        st_all.update(st)
        print(book, dict(st), file=sys.stderr)
    build = {
        "name": "bsb-poetry-lines", "version": VERSION,
        "what": "per BSB poetry line: first..last MACULA source id (inclusive, source order), level, marker, BSB verse; "
                "no overlap; moved = holds words the BSB links from another line",
        "sources": {
            "bsb_formatted": {"repo": "BSB-publishing/bsb2usfm", "tag": F.BSB_USFM_TAG, "commit": F.BSB_USFM_COMMIT,
                              "file": "BSB_usj.zip", "sha256": F.BSB_USFM_FILES["BSB_usj.zip"], "license": "CC0-1.0"},
            "bsb_tables": {"url": "https://bereanbible.com/bsb_tables.tsv", "sha256": sha256(a.tables),
                           "bytes": a.tables.stat().st_size, "license": "CC0-1.0 (public domain since 2023-04-30)"},
            "macula_spine": {"file": "datasets/macula/macula-spine.db", "sha256": sha256(SPINE), "license": "CC BY 4.0"},
        },
        "code": "datasets/macula/poetry_lines.py",
        "stats": dict(st_all), "books": per_book,
    }
    json.dump(build, open(a.out / "build.json", "w"), indent=1)
    print(dict(st_all), file=sys.stderr)


if __name__ == "__main__":
    main()
