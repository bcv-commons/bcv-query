"""Keys for the local vector store, and Hebrew NT clause -> Tanakh clause neighbours (make-tanakh-research's asks 5 and 6, 2026-12-03).

    cd datasets && ../shoresh/.venv/bin/python -m macula.vector_keys --out DIR [--top 10]

The store (data/vector-store, 2026-11-17: BEREL 3.0, mean of 4 layers, one vector per row) is keyed by the nodes of a
bridge-corpus dev build (b15) and a verse, not by any published id. This writes, without copying a vector:

  keys/tanakh.parquet    row (of tanakh.npy), macula_id (through the row's corpus node), clause (tanakh-clause-scheme id, as tanakh-analysis v0.3 gives it)
  keys/heb_scg.parquet   row (of salkinson.npy), old_id (the part's id in hebrew-nt-analysis v0.14, scg:...), part_ids
                         (hebrew-nt-source v0.4 level-1 ids, space-separated; two for a split part), change (id_map's)
  keys/heb_mod.parquet   row (of delitzsch.npy), old_id (hebrew-nt-analysis v0.17, del:...), part_ids, change
  A row's place is checked: the store's lexeme key (`key`, `h<strong>`) must equal the table's Strong's number row for row.
  A merged part (two old parts, one new id) has two rows with the same part_ids: average them.

  clauses/<edition>.parquet   clause (Hebrew NT scheme id), rank, tanakh_clause (Tanakh scheme id), score: the --top nearest
                         Tanakh clauses. A clause vector is the mean of the content parts' vectors (noun, verb, adjective,
                         adverb; all parts when it has none), each text centred on its own mean, normalised: as
                         build_clauses_similar does for the Tanakh. Hebrew to Hebrew: no Greek enters.
  checks.json            row checks per text, and the yardstick: the New Testament verses that follow a Tanakh verse
                         (hebrew-nt-bridge v0.4 quotes, weight >= the mark): how often a clause of the quoted Tanakh verse is
                         the nearest / among the --top for a clause of the quoting verse, against chance.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from macula.build_clauses_similar import knn, norm

HERE = Path(__file__).resolve().parent
STORE = HERE / "data" / "vector-store"
CORPUS = HERE / "data" / "releases-2026-12-02" / "hebrew-greek-cf-v0.5" / "tf"   # b15, the store's build, is gone: node numbers checked row by row
CONTENT = {"noun", "verb", "adj", "adv"}
TANAKH = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo" / "words.parquet"
SOURCE = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4"
ANALYSIS = HERE / "data" / "releases-2026-12-02" / "hebrew-nt-analysis-v0.17"
OLD = {"heb_scg": HERE / "data" / "releases-2026-11-29" / "hebrew-nt-analysis-v0.14" / "heb_scg" / "words.parquet",
       "heb_mod": ANALYSIS / "heb_mod" / "words.parquet"}
FILE = {"heb_scg": "salkinson", "heb_mod": "delitzsch"}
PREFIX = {"heb_scg": "scg", "heb_mod": "del"}
QUOTES = HERE.parent.parent / "resources" / "hebrew_nt_bridge" / "quotes"
BOOK = None


def skey(strong):
    s = (strong or "").rstrip("abcdefg").lstrip("0")   # the store's keys carry no letter suffix
    return f"h{s}" if s else ""


def wid(px, b, c, v, i):
    global BOOK
    if BOOK is None:
        from macula.build_text_ids import NUMBER
        BOOK = NUMBER
    return f"{px}:{BOOK[b]:02d}{c:03d}{v:03d}{i + 1:03d}"


def check_rows(meta, rows, n):
    """the store's rows and the table's rows, in order, verse by verse; returns the row -> table row pairing"""
    if len(meta) != len(rows):
        raise SystemExit(f"rows: store {len(meta)}, table {len(rows)}")
    bad_verse = sum(1 for m, r in zip(meta, rows) if (m["book"], m["chapter"], m["verse"]) != (r["book"], r["chapter"], r["verse"]))
    same_key = sum(1 for m, r in zip(meta, rows) if (m["key"] or "") == skey(r["strong"]))
    n["rows"], n["rows in another verse"], n["rows whose lexeme key differs"] = len(meta), bad_verse, len(meta) - same_key
    if bad_verse:
        raise SystemExit(f"{bad_verse} store rows stand in another verse than the table's")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    if a.out.exists():
        raise SystemExit(f"{a.out} exists")
    (a.out / "keys").mkdir(parents=True)
    (a.out / "clauses").mkdir()
    checks = {"store": json.loads((STORE / "build.json").read_text())["built"]}

    # Tanakh
    n = collections.Counter()
    meta = pq.read_table(STORE / "tanakh.parquet", columns=["node", "key", "pos", "book", "chapter", "verse"]).to_pylist()
    # the store's rows are corpus nodes: key them by the node's MACULA id (bridge-corpus b15 `mid`), not by place
    from macula import build_bridge_corpus as B
    api = B.load(CORPUS)
    mid = {m["node"]: str(api.F.mid.v(m["node"]) or "").lstrip("n") for m in meta}
    by_id = {r["macula_id"]: r for r in pq.read_table(TANAKH, columns=["book", "chapter", "verse", "macula_id", "strong", "clause"]).to_pylist()}
    tw = [by_id.get(mid.get(m["node"]), {}) for m in meta]
    n["rows"], n["rows without a MACULA id in tanakh-analysis"] = len(meta), sum(1 for r in tw if not r)
    n["rows in another verse"] = sum(1 for m, r in zip(meta, tw) if r and (m["book"], m["chapter"], m["verse"]) != (r["book"], r["chapter"], r["verse"]))
    n["rows whose lexeme key differs"] = sum(1 for m, r in zip(meta, tw) if r and (m["key"] or "") != skey(r["strong"]))
    pq.write_table(pa.table({"row": list(range(len(tw))), "macula_id": [r.get("macula_id") for r in tw], "clause": [r.get("clause") for r in tw]}),
                   a.out / "keys" / "tanakh.parquet", compression="zstd")
    checks["tanakh"] = dict(n)
    X = np.load(STORE / "tanakh.npy", mmap_mode="r")
    content = np.array([m["pos"] in CONTENT for m in meta])
    mean_t = np.asarray(X[np.flatnonzero(content)[::7]], dtype=np.float32).mean(0)

    def pool(X, mean, groups, content):
        V = np.zeros((len(groups), X.shape[1]), dtype=np.float32)
        for k, rows in enumerate(groups):
            sel = [r for r in rows if content[r]] or rows
            if sel:
                V[k] = (np.asarray(X[sel], dtype=np.float32) - mean).mean(0)
        return norm(V)

    tc = collections.OrderedDict()
    for i, r in enumerate(tw):
        if r.get("clause"):
            tc.setdefault(r["clause"], []).append(i)
    tkeys = list(tc)
    TV = pool(X, mean_t, [tc[k] for k in tkeys], content)
    tverse = {k: k.split(":")[2].rsplit(".", 1)[0] for k in tkeys}
    print("tanakh", len(tkeys), "clauses", flush=True)

    for ed in ("heb_scg", "heb_mod"):
        n = collections.Counter()
        meta = pq.read_table(STORE / f"{FILE[ed]}.parquet", columns=["key", "pos", "book", "chapter", "verse"]).to_pylist()
        rank = {b: k for k, b in enumerate(dict.fromkeys(m["book"] for m in meta))}   # the store's own book order
        old = sorted((r for r in pq.read_table(OLD[ed]).to_pylist() if r["class"] != "verse-number"),
                     key=lambda r: (rank[r["book"]], r["chapter"], r["verse"], r["i"], r["part"]))
        check_rows(meta, old, n)
        idmap = {}
        with open(SOURCE / ed / "id_map.tsv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                idmap[r["old_id"]] = (r["new_ids"], r["change"])
        olds = [wid(PREFIX[ed], r["book"], r["chapter"], r["verse"], r["i"]) + str(r["part"] + 1) for r in old]
        new = [idmap.get(o, ("", "not in id_map")) for o in olds]
        n.update(f"change {c}" for _, c in new)
        pq.write_table(pa.table({"row": list(range(len(old))), "old_id": olds, "part_ids": [x for x, _ in new], "change": [c for _, c in new]}),
                       a.out / "keys" / f"{ed}.parquet", compression="zstd")
        # clauses: word (verse, i) -> segment (hebrew-nt-analysis v0.17 words.seg) -> scheme clause (segments.parquet)
        seg_of = {(r["book"], r["chapter"], r["verse"], r["i"]): r["seg"] for r in
                  pq.read_table(ANALYSIS / ed / "words.parquet", columns=["book", "chapter", "verse", "i", "seg"]).to_pylist()}
        clause_of = {(r["book"], r["chapter"], r["verse"], r["seg"]): r["clause"] for r in
                     pq.read_table(ANALYSIS / ed / "scheme" / "segments.parquet", columns=["clause", "book", "chapter", "verse", "seg"]).to_pylist()}
        nc = collections.OrderedDict()
        for k, r in enumerate(old):
            s = seg_of.get((r["book"], r["chapter"], r["verse"], r["i"]))
            c = clause_of.get((r["book"], r["chapter"], r["verse"], s)) if s is not None else None
            n["rows in a scheme clause"] += c is not None
            if c:
                nc.setdefault(c, []).append(k)
        nkeys = list(nc)
        Xn = np.load(STORE / f"{FILE[ed]}.npy", mmap_mode="r")
        cn = np.array([m["pos"] in CONTENT for m in meta])
        mean_n = np.asarray(Xn[np.flatnonzero(cn)[::7]], dtype=np.float32).mean(0)
        NV = pool(Xn, mean_n, [nc[k] for k in nkeys], cn)
        n["clauses"], n["scheme clauses"] = len(nkeys), len(clause_of and {v for v in clause_of.values()})
        I, S = knn(NV, TV, a.top)
        pq.write_table(pa.table({"clause": [nkeys[i] for i in range(len(nkeys)) for _ in range(a.top)],
                                 "rank": [r + 1 for _ in range(len(nkeys)) for r in range(a.top)],
                                 "tanakh_clause": [tkeys[j] for j in I.ravel()],
                                 "score": np.round(S.ravel(), 4).astype(np.float32)}), a.out / "clauses" / f"{ed}.parquet", compression="zstd")
        # yardstick: quoting verses (the bridge's mark) -> the quoted Tanakh verse
        q = collections.defaultdict(set)
        mark = 20.0
        with open(QUOTES / f"{ed}.tsv", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                if float(r["weight"]) >= mark:
                    q[r["nt_ref"]].add(r["tanakh_ref"].replace(" ", ".").replace(":", "."))
        hit1 = hitk = tot = 0
        base = []
        tverse_arr = np.array([tverse[k] for k in tkeys])
        for i, k in enumerate(nkeys):
            b, cv = k.split(":")[2].split(".", 1)
            ref = f"{b} {cv.rsplit('.', 1)[0].replace('.', ':')}"
            if ref not in q:
                continue
            tot += 1
            got = [tverse[tkeys[j]] for j in I[i]]
            hit1 += got[0] in q[ref]
            hitk += any(g in q[ref] for g in got)
            base.append(sum(int((tverse_arr == t).sum()) for t in q[ref]) / len(tkeys))
        n["yardstick: clauses in a quoting verse"] = tot
        n["yardstick: nearest is in the quoted verse"] = round(hit1 / max(tot, 1), 3)
        n[f"yardstick: one of the top {a.top} in the quoted verse"] = round(hitk / max(tot, 1), 3)
        n["yardstick: chance of one clause being in the quoted verse"] = round(float(np.mean(base)) if base else 0.0, 6)
        checks[ed] = dict(n)
        print(ed, dict(n), flush=True)
    checks["sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(a.out.rglob("*.parquet"))}
    (a.out / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def BOOK_ORDER(b):
    global BOOK
    if BOOK is None:
        from macula.build_text_ids import NUMBER
        BOOK = NUMBER
    return BOOK[b]


if __name__ == "__main__":
    main()
