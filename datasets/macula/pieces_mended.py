"""Salkinson (heb_scg) for hebrew-nt-pieces-model v0.3, on the mended ids of bcv-commons/hebrew-nt-source (local; nothing sent).

    cd datasets && ../shoresh/.venv/bin/python -m macula.pieces_mended table   --out internal-docs/aligner-tables/v0.5
    cd datasets && ../shoresh/.venv/bin/python -m macula.pieces_mended layer   --out internal-docs/aligner-layer-links/heb_scg-9f54363a
    cd datasets && ../shoresh/.venv/bin/python -m macula.pieces_mended rules   --out internal-docs/nt-part-level/v0.2
    cd datasets && ../shoresh/.venv/bin/python -m macula.pieces_mended compare --tables ... --rules ... --piece-rule ... --out FILE.json
    cd datasets && ../shoresh/.venv/bin/python -m macula.pieces_mended check   DIR      (a packaged candidate)

table    the aligner table (bcv-split/0.1, one row per level-2 piece, the columns of aligner tables v0.4) built from
         hebrew-nt-source v0.2 in place of hebrew-nt-analysis v0.2: i = words.position (0 = the verse-number row, no ids), part =
         rank of the level-2 piece in its word in part_id order (= the numbering of the aligner's paid heb_scg layer).
layer    the lexeme-aligner's paid layer heb_scg+llm+jev-v4 (bcv-commons/part-alignments 9f54363a + -meta 62ce5b5f, downloaded
         to data/part-alignments-2026-12-02) decoded to Greek part -> hebrew-nt-source level-2 piece links, in the shape
         nt_piece_rule.py reads (<out>/by/part_links.parquet). Verse pairing: Greek key -> Salkinson verse as the aligner's
         versification.remapper pairs heb_scg today (PAIRED, read off it 2026-12-02; every other key = same number).
rules    our rule links (nt_part_level.py: rule:one_greek_part, rule:one_hebrew_part, rule:verb_government, rule:om_case) on
         the mended level-1 ids:
         - every Greek word outside GAL 4:27-31: the 2026-11-23 links (data/nt-part-level/heb_scg/part_links.parquet, on
           hebrew-nt-analysis v0.2 = words bf6aebcc) carried through id_map.tsv, and the two word rules applied again on the
           carried Hebrew parts H: |P| = 1 -> one_greek_part, else |H| = 1 -> one_hebrew_part (a merge can make a word
           one_hebrew_part; a split can end it: then no row). verb_government / om_case rows carried onto the new parts of class
           prep / om.
         - GAL 4:27-31 (Salkinson 4:28-32): the old links were made against Salkinson's verse of the same number and are dropped
           (except γέγραπται γάρ -> his 4:27 כִּי כָתוּב, which was right and stays). New ones from the paid layer's links
           (asked again 2026-12-02): H = the level-1 parts its pieces lie in; the same word rules; for the other words the two
           grammar rules of nt_part_level.grammar() over the paid layer's choice in place of Jev's.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula.build_text_ids import NUMBER
from macula.nt_part_level import finite

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = HERE / "data" / "releases-2026-12-02" / "hebrew-nt-source-v0.2"
SRC_PIN = {"dataset": "bcv-commons/hebrew-nt-source", "version": "v0.2", "revision": "2a8ef2a5288a8621af065c8b36c9b6b161c184bb"}
PA_DIR = HERE / "data" / "part-alignments-2026-12-02"
PA_PIN = {"part-alignments": "9f54363a0e05023687726652035c4d1fb94e1030",
          "part-alignments-meta": "62ce5b5f7d1a6c542d55341ada314dfdaa6ceab2",
          "part-alignments-extra": "1615516ee67ca6a1ad4450a407909866f592fc88"}
PAID = "heb_scg+llm+jev-v4"
OLD_LINKS = HERE / "data" / "nt-part-level" / "heb_scg" / "part_links.parquet"
WP = HERE / "data" / "bridge-corpus" / "inputs" / "word-parts@v1.1" / "greek"     # = word-parts v1.1 (18098988); Greek = v1.0's
OLD_TABLES = ROOT / "internal-docs" / "aligner-tables" / "v0.4"
OLD_RULE = ROOT / "internal-docs" / "aligner-piece-rule" / "v0.3" / "piece_rule.parquet"
VERSION = "v0.5"
BOOKS = "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split()
# Greek key -> Salkinson verse where they differ: lexeme-aligner versification.remapper("heb_scg") at 7fce9d7 (2026-12-02)
PAIRED = {("JHN", 7, 53): ("JHN", 8, 1), ("2CO", 13, 13): ("2CO", 13, 14), ("GAL", 4, 27): ("GAL", 4, 28),
          ("GAL", 4, 28): ("GAL", 4, 29), ("GAL", 4, 29): ("GAL", 4, 30), ("GAL", 4, 30): ("GAL", 4, 31),
          ("GAL", 4, 31): ("GAL", 4, 32), ("3JN", 1, 15): ("3JN", 1, 14), ("REV", 12, 18): ("REV", 13, 1)}
RULES = ("rule:one_greek_part", "rule:one_hebrew_part", "rule:verb_government", "rule:om_case")
SLOT2 = {"prefix": "prefix", "stem": "stem", "ending": "suffix", "fused": "stem", "whole": "stem"}
csv.field_size_limit(sys.maxsize)


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tsv(p):
    with open(p, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)


def gal4(gid: str) -> bool:
    return gid[:2] == "48" and gid[2:5] == "004" and 27 <= int(gid[5:8]) <= 31


def source():
    """hebrew-nt-source: words by id, level-1 parts by word (part_id order), level-2 pieces by level-1 part"""
    d = SRC / "heb_scg"
    words = {w["id"]: w for w in pq.read_table(d / "words.parquet").to_pylist()}
    l1, l2 = collections.defaultdict(list), collections.defaultdict(list)
    for p in pq.read_table(d / "parts.parquet").to_pylist():
        (l1[p["word_id"]] if p["level"] == 1 else l2[p["parent_id"]]).append(p)
    for v in (*l1.values(), *l2.values()):
        v.sort(key=lambda p: p["part_id"])
    return words, l1, l2


# ---------------------------------------------------------------- table
def basis_of(src, b2):
    if src == "model" or (b2 or "").startswith("jev"):
        return "model"
    return "derived" if b2 == "tanakh" else "external"


def cmd_table(out: Path):
    from macula import text_faults
    sys.path.insert(0, str(HERE / "vendor_bibles"))
    import bcv_tokenize
    words, l1, l2 = source()
    faults = text_faults.load("heb_scg")
    split = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r for r in pq.read_table(SRC / "heb_scg" / "split.parquet").to_pylist()}
    by_verse = collections.defaultdict(list)
    for w in words.values():
        by_verse[(w["book"], w["chapter"], w["verse"])].append(w)
    rows, st = [], collections.Counter()
    for vk in sorted(by_verse, key=lambda k: (NUMBER[k[0]], k[1], k[2])):
        vn = split[vk + (0, 0)]
        rows.append({"book": vk[0], "chapter": vk[1], "verse": vk[2], "i": 0, "token": vn["text"], "word": vn["text"], "part": 0,
                     "slot": "whole", "text": vn["text"], "class": "verse-number", "lemma": None, "lexeme": None, "strong": None,
                     "basis": "external", "p_split": None, "part_id": None, "part2_id": None, "level1_part": 0, "level1_source": None,
                     "level2_kind": "whole", "level2_features": "", "level2_basis": "verse_number", "fault_fix": None, "fault_fixed": None})
        for w in sorted(by_verse[vk], key=lambda w: w["position"]):
            ps = l1[w["id"]]
            host = max((j for j, p in enumerate(ps) if p["class"] != "pron"), default=0)
            pieces = [(j, p, q, "prefix" if j < host else "suffix" if j > host else SLOT2[q["kind"]])
                      for j, p in enumerate(ps) for q in l2[p["part_id"]]]
            fault = faults.get(w["id"])
            joined = "".join(q["text"] for *_, q, _ in pieces)
            if joined != w["surface"]:
                raise SystemExit(f"{w['id']}: pieces {joined!r} do not rebuild {w['surface']!r}")
            if bcv_tokenize.tokenize(w["surface"]) != [w["token"]]:
                st["words whose surface does not tokenize to the token (text fault)"] += 1
                if not fault:
                    raise SystemExit(f"{w['id']}: surface and token differ and no fault is listed")
            sp = split.get(vk + (w["position"], 0), {})
            one = len(pieces) == 1
            for n, (j, p, q, slot) in enumerate(pieces):
                rows.append({"book": w["book"], "chapter": w["chapter"], "verse": w["verse"], "i": w["position"], "token": w["token"],
                             "word": w["surface"], "part": n, "slot": "whole" if one else slot, "text": q["text"], "class": p["class"],
                             "lemma": p["lemma"], "lexeme": p["lexeme"], "strong": p["strong"], "basis": basis_of(p["basis"], q["cut_basis"]),
                             "p_split": sp.get("p_split") if n == 0 else None, "part_id": p["part_id"], "part2_id": q["part_id"],
                             "level1_part": j, "level1_source": p["basis"], "level2_kind": q["kind"], "level2_features": q["features"] or "",
                             "level2_basis": q["cut_basis"], "fault_fix": fault["fix"] if fault else None,
                             "fault_fixed": (fault["fixed"] or None) if fault else None})
    d = out / "heb_scg"
    d.mkdir(parents=True)
    old = pq.read_table(OLD_TABLES / "heb_scg" / "words.parquet").schema
    pq.write_table(pa.Table.from_pylist(rows, schema=old), d / "words.parquet")
    old_meta = json.loads((OLD_TABLES / "heb_scg" / "_split.json").read_text())
    fp = {r["book"]: r["text_fingerprint"][:8] for r in tsv(SRC / "heb_scg" / "fingerprints.tsv") if not r["chapter"]}
    if fp != old_meta["text_fp"]:
        raise SystemExit("hebrew-nt-source's book fingerprints are not those of tables v0.4")
    meta = {**old_meta, "table_version": VERSION,
            "source": f"geza Hebrew NT, the mended Salkinson table: {SRC_PIN['dataset']} {SRC_PIN['version']} "
                      f"({SRC_PIN['revision'][:8]}) heb_scg/words.parquet + parts.parquet (level 1 + level 2) + split.parquet "
                      f"(verse numbers, p_split), {datetime.date.today().isoformat()}",
            "sha256": sha256(d / "words.parquet"), "books": [b for b in BOOKS if b in fp], "text_fp": fp,
            "date": datetime.date.today().isoformat(), "rows": len(rows),
            "numbering": "i = words.position (0 = the verse-number row, which has no part ids); part = 0-based rank of the level-2 "
                         "piece in its word, part_id order (the aligner's paid heb_scg layer numbers tok.part so)"}
    meta["extra_columns"] = {**old_meta["extra_columns"], "part_id": "hebrew-nt-source level-1 part id",
                             "part2_id": "hebrew-nt-source level-2 piece id", "level1_part": "0-based rank of the level-1 part in its word",
                             "level1_source": "macula / model (hebrew-nt-source parts.basis)",
                             "level2_basis": "hebrew-nt-source parts.cut_basis (tanakh / jev / jev_name / jev_unasked / jev_no_parse / whole) / verse_number"}
    (d / "_split.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sums(out)
    print(json.dumps({"rows": len(rows), **st, "sha256": meta["sha256"]}, ensure_ascii=False))


def sums(out: Path):
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(out)}\n" for p in files), encoding="utf-8")


# ---------------------------------------------------------------- layer
def index_units(book):
    return json.loads((PA_DIR / "pa" / "_index" / f"{book}_parts.json").read_text(encoding="utf-8"))


def layer_files(edition):
    m = json.loads((PA_DIR / "pa" / "manifest.json").read_text())["languages"]["heb"]["editions"][edition]["books"]
    return {b: (PA_DIR / "pa" / "h" / "heb" / edition / f, PA_DIR / "meta" / "h" / "heb" / edition / f.replace(".json", ".meta.json"))
            for b, f in m.items()}


def decode(edition=PAID):
    """yield (greek key, srcOrd, greek part id, Salkinson verse, [(tok, piece rank or None)], meta rule, method)"""
    for book, (fm, fx) in sorted(layer_files(edition).items(), key=lambda x: BOOKS.index(x[0])):
        idx = index_units(book)
        main, meta = json.loads(fm.read_text()), json.loads(fx.read_text())
        keys = list(idx)
        if len(keys) != len(main):
            raise SystemExit(f"{book}: {len(main)} verses in the layer, {len(keys)} in the index")
        for vi, (key, line) in enumerate(zip(keys, main)):
            b, cv = key.split(); c, v = map(int, cv.split(":"))
            hv = PAIRED.get((b, c, v), (b, c, v))
            units = idx[key]["units"]
            parts = dict(e.split(":", 1) for e in (meta["parts"][vi] or "").split())
            rules = dict(e.split(":", 1) for e in (meta["rule"][vi] or "").split()) if "rule" in meta else {}
            for k, e in enumerate((line or "").split()):
                so, span = e.split(":", 1)
                g = units[int(so)][0]
                method = meta["method"][vi][k] if k < len(meta["method"][vi]) else ""
                if span == "_":
                    yield key, int(so), g, hv, [], rules.get(so, ""), method
                    continue
                toks = []
                for s in span.split(","):
                    a, _, z = s.partition("-")
                    toks += range(int(a), int(z or a) + 1)
                q = collections.defaultdict(list)
                for t in (parts.get(so) or "").split(","):
                    if t:
                        tt, _, pp = t.partition(".")
                        q[int(tt)].append(int(pp) if pp else None)
                yield key, int(so), g, hv, [(t, p) for t in toks for p in (q.get(t) or [None])], rules.get(so, ""), method


def piece_index():
    """(book, chapter, verse, position) -> [level-2 pieces in part_id order]"""
    words, l1, l2 = source()
    out = {}
    for w in words.values():
        out[(w["book"], w["chapter"], w["verse"], w["position"])] = [q for p in l1[w["id"]] for q in l2[p["part_id"]]]
    return out


def cmd_layer(out: Path):
    P = piece_index()
    rows, st = [], collections.Counter()
    for key, so, g, hv, tp, rule, method in decode():
        if not tp:
            st["entries `_` (renders nothing)"] += 1
            continue
        st["entries"] += 1
        for t, p in tp:
            ps = P.get(hv + (t,))
            if ps is None:
                st["token not in the paired Salkinson verse"] += 1; continue
            if p is not None and p >= len(ps):
                st["piece rank past the word's pieces"] += 1; continue
            for q in (ps if p is None else [ps[p]]):
                rows.append({"edition": "heb_scg", "greek_part_id": g, "hebrew_piece_id": q["part_id"], "hebrew_part_id": q["parent_id"],
                             "greek_ref": key, "hebrew_ref": f"{hv[0]} {hv[1]}:{hv[2]}", "whole_token": p is None,
                             "rule": rule, "method": method})
    (out / "by").mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows), out / "by" / "part_links.parquet")
    rep = {"layer": f"bcv-commons/part-alignments h/heb/{PAID}", "revisions": PA_PIN, "hebrew_nt_source": SRC_PIN, "rows": len(rows),
           **dict(st)}
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sums(out)
    print(json.dumps(rep, ensure_ascii=False))


# ---------------------------------------------------------------- rules
def old_id(r):
    return f"scg:{NUMBER[r['book']]:02d}{r['chapter']:03d}{r['verse']:03d}{r['i'] + 1:03d}{r['part'] + 1}"


ANALYSIS_V02 = HERE / "data" / "bridge-corpus" / "inputs" / "hebrew-nt-analysis@v0.2" / "heb_scg" / "words.parquet"   # words bf6aebcc


def letters(t):
    import unicodedata
    return sum(1 for ch in t or "" if not unicodedata.combining(ch))


def spans(texts):
    out, p = [], 0
    for t in texts:
        n = letters(t)
        out.append((p, p + n)); p += n
    return out


def old_to_new(words, l1, idmap):
    """old level-1 id -> (new level-1 ids it stands on, change). By letters, as the aligner carried its layers (carry_mended.py):
    a new part is taken when the old part covers more than half of it, or it covers more than half of the old part; an old part
    without letters (the article inside בַּ) goes to a letterless new part among id_map's, else to id_map's first."""
    old = collections.defaultdict(list)
    for r in pq.read_table(ANALYSIS_V02, columns=["book", "chapter", "verse", "i", "part", "text", "class"]).to_pylist():
        if r["class"] != "verse-number":
            old[(r["book"], r["chapter"], r["verse"], r["i"])].append(r)
    newp = {}
    for w in words.values():
        ps = l1[w["id"]]
        newp[w["id"]] = list(zip([p["part_id"] for p in ps], spans([p["text"] for p in ps])))
    out = {}
    for k, rs in old.items():
        rs.sort(key=lambda r: r["part"])
        wid = f"scg:{NUMBER[k[0]]:02d}{k[1]:03d}{k[2]:03d}{k[3] + 1:03d}"
        for r, (a, b) in zip(rs, spans([r["text"] for r in rs])):
            o = old_id(r)
            ids, change = idmap[o]
            if change in ("same", "same_letters", "renumbered") and len(ids) == 1:
                out[o] = (ids, change); continue
            if a == b:
                zero = [n for n, (c, d) in newp[wid] if c == d and n in ids]
                out[o] = (zero[:1] or ids[:1], change); continue
            take = [n for n, (c, d) in newp[wid]
                    if (ov := max(0, min(b, d) - max(a, c))) and (ov * 2 > d - c or ov * 2 > b - a)]
            out[o] = (take or ids[:1], change)
    return out


def greek():
    gparts = collections.defaultdict(list)
    for r in tsv(WP / "parts.tsv"):
        gparts[r["word_id"]].append((int(r["n"]), r["part_id"], r["kind"]))
    morph = {r["word_id"]: r["morph"] for r in tsv(WP / "words.tsv")}
    return gparts, morph


def cmd_rules(out: Path, layer: Path):
    words, l1, _ = source()
    part = {p["part_id"]: (w, j, p) for w in words.values() for j, p in enumerate(l1[w["id"]])}
    idmap = old_to_new(words, l1, {r["old_id"]: (r["new_ids"].split(), r["change"]) for r in tsv(SRC / "heb_scg" / "id_map.tsv")})
    gparts, morph = greek()
    st = collections.Counter()
    rows = []

    def row(g, gp, kind, h, basis, carried, src, word_link=None):
        w, j, p = part[h]
        return {"greek_id": g, "greek_part_id": gp, "greek_kind": kind, "hebrew_part_id": h, "book": w["book"], "chapter": w["chapter"],
                "verse": w["verse"], "i": w["position"], "part": j, "hebrew_class": p["class"], "word_link": word_link, "basis": basis,
                "carried": carried, "source": src}

    # --- carried: every Greek word outside GAL 4:27-31, and γέγραπται γάρ (into Salkinson 4:27)
    old = pq.read_table(OLD_LINKS).to_pylist()
    done = set()
    by_g = collections.defaultdict(list)
    for r in old:
        by_g[r["greek_id"]].append(r)
    for g, rs in by_g.items():
        if gal4(g) and not all((r["book"], r["chapter"], r["verse"]) == ("GAL", 4, 27) for r in rs):
            st["old: Greek words of GAL 4:27-31 dropped (paired with the wrong Salkinson verse)"] += 1
            continue
        if gal4(g):
            st["old: GAL 4:27 words kept (γέγραπται γάρ -> Salkinson 4:27)"] += 1
            done.add(g)
        P = sorted(gparts[g])
        new_of, change_of = {}, {}
        for r in rs:
            o = old_id(r)
            if o not in idmap:
                raise SystemExit(f"{o}: not in id_map.tsv")
            new_of[o], change_of[o] = idmap[o]
        H = sorted({n for v in new_of.values() for n in v})
        wl = {old_id(r): r["word_link"] for r in rs}
        ch = lambda hs: "+".join(sorted({change_of[o] for o in new_of if set(new_of[o]) & set(hs)}))
        oldb = collections.Counter(r["basis"] for r in rs)
        if len(P) == 1 or len(H) == 1:
            basis = "rule:one_greek_part" if len(P) == 1 else "rule:one_hebrew_part"
            was = basis if basis in oldb else "+".join(sorted(oldb))
            st[f"words: {basis}" + ("" if was == basis else f" (was {was})")] += 1
            for _, gp, kind in P:
                for h in H:
                    rows.append(row(g, gp, kind, h, basis, ch([h]), "nt-part-level 2026-11-23",
                                    next((wl[o] for o in new_of if h in new_of[o]), None)))
            continue
        if any(b in ("rule:one_greek_part", "rule:one_hebrew_part") for b in oldb):
            st["words: one_hebrew_part no more (a Hebrew part split; no row)"] += 1
            continue
        for r in rs:
            if r["basis"] not in ("rule:verb_government", "rule:om_case"):
                continue
            o = old_id(r)
            keep = [h for h in new_of[o] if part[h][2]["class"] in ("prep", "om")]
            st[f"{r['basis']} rows" + ("" if keep else " dropped (no prep / om part under the new ids)")] += 1
            for h in keep:
                rows.append(row(g, r["greek_part_id"], r["greek_kind"], h, r["basis"], change_of[o], "nt-part-level 2026-11-23", r["word_link"]))

    # --- GAL 4:27-31 from the paid layer
    links = pq.read_table(layer / "by" / "part_links.parquet").to_pylist()
    gal = collections.defaultdict(lambda: collections.defaultdict(set))     # greek word -> hebrew level-1 part -> greek parts
    for l in links:
        g = l["greek_part_id"][:-1]
        if gal4(g):
            gal[g][l["hebrew_part_id"]].add(l["greek_part_id"])
    gwords = sorted({gw for gw in gparts if gal4(gw)} - done)
    for g in gwords:
        P = sorted(gparts[g])
        Hs = gal.get(g)
        if not Hs:
            st["GAL 4:27-31 Greek words: no link in the paid layer"] += 1
            continue
        H = sorted(Hs)
        if len(P) == 1 or len(H) == 1:
            basis = "rule:one_greek_part" if len(P) == 1 else "rule:one_hebrew_part"
            st[f"GAL 4:27-31 words: {basis}"] += 1
            for _, gp, kind in P:
                for h in H:
                    rows.append(row(g, gp, kind, h, basis, "new", f"part-alignments {PA_PIN['part-alignments'][:8]} {PAID}"))
            continue
        st["GAL 4:27-31 words: open (the paid layer's links stand)"] += 1
        gp_of = {f"g{n}": (pid, kind) for n, pid, kind in P}
        for h in H:
            cls = part[h][2]["class"]
            if cls not in ("prep", "om"):
                continue
            chosen = Hs[h]
            if chosen == {pid for _, pid, _ in P}:
                choice = "whole"
            elif len(chosen) == 1:
                choice = next(k for k, (pid, _) in gp_of.items() if pid in chosen)
            else:
                st["GAL 4:27-31: prep / om linked from several but not all parts (no grammar rule)"] += 1
                continue
            kind = gp_of.get(choice, (None, None))[1]
            m = morph.get(g, "")
            if finite(m):
                if kind == "preverb" or choice == "whole":
                    continue
                basis, to = "rule:verb_government", list(gp_of)
            elif cls == "om":
                ends = [k for k, (_, kd) in gp_of.items() if kd == "ending"]
                if not ends or choice == ends[-1]:
                    continue
                basis, to = "rule:om_case", [ends[-1]]
            else:
                continue
            st[f"GAL 4:27-31: {basis}"] += 1
            for k in to:
                rows.append(row(g, gp_of[k][0], gp_of[k][1], h, basis, "new", f"part-alignments {PA_PIN['part-alignments'][:8]} {PAID}"))

    rows.sort(key=lambda r: (r["greek_part_id"], r["hebrew_part_id"]))
    d = out / "heb_scg"
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows), d / "rule_links.parquet", compression="zstd")
    rep = {"edition": "heb_scg", "rows": len(rows), "rows_by_basis": dict(collections.Counter(r["basis"] for r in rows).most_common()),
           "rows_by_carried": dict(collections.Counter(r["carried"] for r in rows).most_common()), "counts": dict(sorted(st.items())),
           "inputs": {"old_links": {"path": str(OLD_LINKS.relative_to(ROOT)), "sha256": sha256(OLD_LINKS),
                                    "on": "hebrew-nt-analysis v0.2 heb_scg words bf6aebcc; hebrew-nt-bridge v0.3 word links; word-parts v1.0"},
                      "hebrew_nt_source": SRC_PIN, "id_map_sha256": sha256(SRC / "heb_scg" / "id_map.tsv"),
                      "paid_layer": {"edition": PAID, **PA_PIN}, "layer_links_sha256": sha256(layer / "by" / "part_links.parquet"),
                      "word_parts": "bcv-commons/word-parts v1.1 (18098988) greek/parts.tsv, words.tsv"}}
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sums(out)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- compare
def cmd_compare(tables: Path, rules: Path, piece_rule: Path, out: Path):
    words, l1, _ = source()
    idmap = old_to_new(words, l1, {r["old_id"]: (r["new_ids"].split(), r["change"]) for r in tsv(SRC / "heb_scg" / "id_map.tsv")})
    rep = {}
    # rule links: old rule rows (level 1) mapped through id_map vs the new rows
    old = [r for r in pq.read_table(OLD_LINKS).to_pylist() if r["basis"] in RULES]
    new = pq.read_table(rules / "heb_scg" / "rule_links.parquet").to_pylist()
    newk = {(r["greek_part_id"], r["hebrew_part_id"]): r for r in new}
    oldk, c = {}, collections.Counter()
    for r in old:
        ids, change = idmap[old_id(r)]
        for h in ids:
            oldk.setdefault((r["greek_part_id"], h), (r, change))
    for k, (r, change) in oldk.items():
        n = newk.get(k)
        tag = "GAL 4:27-31 " if gal4(r["greek_id"]) else ""
        if n is None:
            c[f"{tag}dropped"] += 1
        elif n["basis"] != r["basis"]:
            c[f"{tag}kept, other basis ({r['basis']} -> {n['basis']})"] += 1
        elif change in ("same", "same_letters"):
            c[f"{tag}same"] += 1
        else:
            c[f"{tag}moved ({change})"] += 1
    for k, n in newk.items():
        if k not in oldk:
            c[("GAL 4:27-31 " if gal4(n["greek_id"]) else "") + f"new ({n['basis']})"] += 1
    rep["rule_links"] = {"old_rule_rows": len(old), "old_rows_after_mapping": len(oldk), "new_rows": len(new), "rows": dict(sorted(c.items()))}
    rep["rule_links_gal4"] = {
        "old": [{"greek": r["greek_part_id"], "hebrew": f"{r['book']} {r['chapter']}:{r['verse']} i{r['i']} p{r['part']}", "basis": r["basis"]}
                for r in old if gal4(r["greek_id"])],
        "new": [{"greek": r["greek_part_id"], "hebrew": r["hebrew_part_id"], "ref": f"{r['book']} {r['chapter']}:{r['verse']}",
                 "basis": r["basis"], "carried": r["carried"]} for r in new if gal4(r["greek_id"])]}
    # piece rule: v0.3 heb_scg rows (old piece ids) mapped through id_map (piece = level-1 id + digit, kept where the new
    # level-1 part has a piece of the same text) vs the v0.4 rows
    oldt = {r["part2_id"]: r["text"] for r in pq.read_table(OLD_TABLES / "heb_scg" / "words.parquet").to_pylist() if r["part2_id"]}
    newt = pq.read_table(tables / "heb_scg" / "words.parquet").to_pylist()
    pieces_of = collections.defaultdict(list)
    for r in newt:
        if r["part2_id"]:
            pieces_of[r["part_id"]].append((r["part2_id"], r["text"]))
    def mp(old_piece):
        if not old_piece:
            return [""], "same"
        ids, change = idmap[old_piece[:-1]]
        same = [q for h in ids for q, t in pieces_of[h] if t == oldt.get(old_piece)]
        return (same, change) if same else ([q for h in ids for q, _ in pieces_of[h]], change + " (other text)")
    pr_old = [r for r in pq.read_table(OLD_RULE).to_pylist() if r["edition"] == "heb_scg"]
    pr_new = [r for r in pq.read_table(piece_rule).to_pylist() if r["edition"] == "heb_scg"]
    nk = {(r["greek_part_id"], r["hebrew_piece_id"]): r for r in pr_new}
    ok, c = set(), collections.Counter()
    for r in pr_old:
        ids, change = mp(r["hebrew_piece_id"])
        for q in ids:
            ok.add((r["greek_part_id"], q))
            n = nk.get((r["greek_part_id"], q))
            tag = "GAL 4:27-31 " if gal4(r["greek_part_id"][:-1]) else ""
            c[f"{tag}" + ("dropped (the carried paid layer already has it, or no longer applies)" if n is None else
                          "same" if change in ("same", "same_letters") else f"moved ({change})")] += 1
    for k, r in nk.items():
        if k not in ok:
            c[("GAL 4:27-31 " if gal4(r["greek_part_id"][:-1]) else "") + f"new ({r['basis']})"] += 1
    rep["piece_rule"] = {"v0.3_heb_scg_rows": len(pr_old), "v0.4_heb_scg_rows": len(pr_new), "rows": dict(sorted(c.items())),
                         "gal4_new": [r for r in pr_new if gal4(r["greek_part_id"][:-1])]}
    # tables: v0.4 heb_scg vs v0.5
    oldr = {r["part2_id"]: r for r in pq.read_table(OLD_TABLES / "heb_scg" / "words.parquet").to_pylist() if r["part2_id"]}
    newr = {r["part2_id"]: r for r in newt if r["part2_id"]}
    c = collections.Counter()
    for k, r in oldr.items():
        n = newr.get(k)
        c["v0.4 piece id gone" if n is None else "same id, same text, same numbering" if (n["text"], n["i"], n["part"]) == (r["text"], r["i"], r["part"])
          else "same id, same text, other part number" if n["text"] == r["text"] else "same id, other text"] += 1
    c["v0.5 piece id new"] = sum(1 for k in newr if k not in oldr)
    rep["tables"] = {"v0.4_rows": pq.read_metadata(OLD_TABLES / "heb_scg" / "words.parquet").num_rows, "v0.5_rows": len(newt),
                     "pieces": dict(sorted(c.items()))}
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("rule_links_gal4",)}, ensure_ascii=False, indent=1)[:6000])


# ---------------------------------------------------------------- check
def cmd_check(d: Path):
    """the candidate's ids against hebrew-nt-source and word-parts, its SHA256SUMS, and the heb_mod files byte for byte v0.2's"""
    words, l1, l2 = source()
    l1ids = {p["part_id"] for v in l1.values() for p in v}
    l2ids = {q["part_id"] for v in l2.values() for q in v}
    gp = {r["part_id"] for r in tsv(WP / "parts.tsv")}
    res = {}
    def ok(name, cond, detail=""):
        res[name] = "PASS" if cond else f"FAIL {detail}"
    for line in (d / "SHA256SUMS").read_text().splitlines():
        h, f = line.split("  ", 1)
        ok(f"sha256 {f}", sha256(d / f) == h)
    t = pq.read_table(d / "tables/heb_scg/words.parquet").to_pylist()
    ids = [r for r in t if r["part2_id"]]
    ok("table: every piece id is a hebrew-nt-source level-2 id", all(r["part2_id"] in l2ids for r in ids))
    ok("table: every hebrew-nt-source level-2 id once", len({r["part2_id"] for r in ids}) == len(ids) == len(l2ids), f"{len(ids)} / {len(l2ids)}")
    ok("table: part = rank in the word, part_id order", all(
        [r["part"] for r in rs] == list(range(len(rs))) and [r["part2_id"] for r in rs] == sorted(r["part2_id"] for r in rs)
        for rs in _group(ids, lambda r: (r["book"], r["chapter"], r["verse"], r["i"])).values()))
    ok("table: one verse-number row per verse", sum(1 for r in t if r["class"] == "verse-number") == len({(w["book"], w["chapter"], w["verse"]) for w in words.values()}))
    pr = pq.read_table(d / "piece_rule.parquet").to_pylist()
    s = [r for r in pr if r["edition"] == "heb_scg"]
    ok("piece_rule heb_scg: Greek parts in word-parts", all(r["greek_part_id"] in gp for r in s))
    ok("piece_rule heb_scg: Hebrew parts and pieces in hebrew-nt-source", all(r["hebrew_part_id"] in l1ids and (not r["hebrew_piece_id"] or
       (r["hebrew_piece_id"] in l2ids and r["hebrew_piece_id"][:-1] == r["hebrew_part_id"])) for r in s))
    ok("piece_rule heb_mod: the rows of v0.3, byte for byte as rows", [r for r in pr if r["edition"] == "heb_mod"] ==
       [r for r in pq.read_table(OLD_RULE).to_pylist() if r["edition"] == "heb_mod"])
    rl = pq.read_table(d / "rule_links/heb_scg/rule_links.parquet").to_pylist()
    ok("rule_links: Greek parts in word-parts", all(r["greek_part_id"] in gp for r in rl))
    ok("rule_links: Hebrew parts in hebrew-nt-source, ref / i / part agree", all(
        r["hebrew_part_id"] in l1ids and r["hebrew_part_id"] == f"scg:{NUMBER[r['book']]:02d}{r['chapter']:03d}{r['verse']:03d}{r['i'] + 1:03d}{r['part'] + 1}"
        for r in rl))
    ok("rule_links: only the four rule bases", {r["basis"] for r in rl} <= set(RULES))
    ok("rule_links: no row twice", len({(r["greek_part_id"], r["hebrew_part_id"]) for r in rl}) == len(rl))
    ok("rule_links: GAL 4:27-31 Greek words in Salkinson 4:27-32 only", all(
        r["book"] == "GAL" and r["chapter"] == 4 and 27 <= r["verse"] <= 32 for r in rl if gal4(r["greek_id"])))
    for f in ("tables/heb_mod/words.parquet", "tables/heb_mod/_split.json", "fixed_pairs.tsv"):
        src = {"tables/heb_mod/words.parquet": OLD_TABLES / "heb_mod/words.parquet", "tables/heb_mod/_split.json": OLD_TABLES / "heb_mod/_split.json",
               "fixed_pairs.tsv": ROOT / "internal-docs/aligner-fixed-pairs/v0.2/pairs.tsv"}[f]
        ok(f"{f}: byte for byte that of v0.2", sha256(d / f) == sha256(src))
    bad = [k for k, v in res.items() if v != "PASS"]
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("ALL PASS" if not bad else f"{len(bad)} FAIL")
    return 1 if bad else 0


def _group(rows, key):
    g = collections.defaultdict(list)
    for r in rows:
        g[key(r)].append(r)
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("table", "layer", "rules", "compare", "check"))
    ap.add_argument("dir", nargs="?", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--layer", type=Path, default=ROOT / "internal-docs" / "aligner-layer-links" / "heb_scg-9f54363a")
    ap.add_argument("--tables", type=Path, default=ROOT / "internal-docs" / "aligner-tables" / "v0.5")
    ap.add_argument("--rules", type=Path, default=ROOT / "internal-docs" / "nt-part-level" / "v0.2")
    ap.add_argument("--piece-rule", type=Path, default=ROOT / "internal-docs" / "aligner-piece-rule" / "v0.4" / "piece_rule.parquet")
    a = ap.parse_args()
    if a.cmd == "check":
        return cmd_check(a.dir)
    if a.cmd != "compare" and a.out.exists() and any(a.out.iterdir()):
        raise SystemExit(f"{a.out} is not empty; give a fresh folder")
    if a.cmd == "table":
        cmd_table(a.out)
    elif a.cmd == "layer":
        cmd_layer(a.out)
    elif a.cmd == "rules":
        cmd_rules(a.out, a.layer)
    else:
        cmd_compare(a.tables, a.rules, a.piece_rule, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
