"""How alike two places of one Hebrew word are: by structure and by vectors (query services, first step, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.place_similarity pairs --parallels DIR/parallels.tsv --closed FILE.tsv --vectors DIR --out DIR [--edition heb_scg] [--top 100] [--least 6]
    cd datasets && ../shoresh/.venv/bin/python -m macula.place_similarity tanakh --quotes DIR/quotes.tsv --closed FILE.tsv --vectors DIR --out DIR [--edition heb_scg] [--top 100] [--least 6]
    cd datasets && ../shoresh/.venv/bin/python -m macula.place_similarity like --words FILE.tsv --closed FILE.tsv --vectors DIR --out DIR [--edition heb_scg] [--top 25]

A place = one part (level 1 part_id of hebrew-nt-source v0.6, or a MACULA id of the Tanakh). Read: hebrew-nt-analysis v0.20, tanakh-analysis v0.4, the clause schemes, word_vectors,
noun-type-v4 (local; person / animal / thing / place of a subject or object, confidence high and mid). No target language, no Greek, no glosses: the scores were fixed before any target
stem was read here. A higher score = more alike.
  keys        the place's grammar and frame: verb form, stem, person, number, state; its relation in the clause, its preposition; which arguments a verb has, with which prepositions, and
              whether they are a person, an animal, a thing, a place; polarity, force and relation of the clause. Sum of ln(N / places with the value) over the values both have, divided by the
              root of the product of the two places' own sums (N = NT places of the word class)
  words       the same over lexemes: the word it hangs on, its subject, object, owner, attribute (tied to that relation), and the other content words of the clause
  structure   the mean of keys and words, 0 to 1
  vector      cosine of the two words' vectors in context, each text centred on its own mean, -1 to 1
`pairs`: OUT/pairs.parquet, one row per pair of places with the same lexeme: part_id, other, structure, vector, keys, words. Per place the --top nearest by structure and the --top nearest by
  vector (equal scores: the lower id first), every pair once, with all scores. Nouns, verbs, adjectives; lexemes with --least places or more. Left out before ranking: the place's own Greek
  verses, all partners of them in parallels.tsv, the closed chapters (by Greek and by Hebrew number). A place without a Greek verse is in no pair. OUT/places.parquet: part_id, lexeme, class,
  greek_verses, pool (how many places remained for it)
`tanakh`: the same table from a Tanakh part (part_id = MACULA id; Hebrew only, no Aramaic) to the places of its lexeme in the NT edition. --least counts the NT places outside the closed
  chapters. Left out before ranking: the NT verses that quotes.tsv (tanakh_nt_quotes) names for the Tanakh verse, and the closed chapters on both sides. Weights are those of the NT table
  (a value no NT place has weighs as if one had it); a Tanakh vector is centred on the Tanakh's mean, an NT vector on its edition's. OUT/places.parquet: part_id, lexeme, class, verse, pool
`like`: for the Tanakh words of --words (columns lemma, lexeme, macula_id, clause) the NT places of the same lexeme outside the closed chapters, ordered by the mean of the two ranks (structure, vector).
  OUT/like.tsv; stem, nt_stem: the verb's stem pattern here and there (empty: not a verb or not known). An interjection that fills a clause of its own (הִנֵּה) is compared by the clause after it.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import re
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
D = HERE / "data"
NT = D / "releases-2026-12-07" / "hebrew-nt-analysis-v0.20"
SRC = D / "releases-2026-12-07" / "hebrew-nt-source-v0.6"
TAN = D / "releases-2026-12-08" / "tanakh-analysis-v0.4-final"
TSCHEME = D / "releases-2026-12-02" / "tanakh-clause-scheme-v0.5" / "data"
NOUNS = HERE.parents[1] / "internal-docs" / "tbta-line" / "animacy" / "noun-type-v4" / "noun_type.tsv"
CONTENT = {"noun", "verb", "adj", "adv"}
PAIRS = {"noun", "verb", "adj"}
K = ("book", "chapter", "verse", "i", "part")
REF = re.compile(r"[1-3A-Z]{3} \d+:\d+")
pk = lambda r: tuple(r[k] for k in K)


def known(x):
    return x if x and not str(x).startswith("unknown") else None


def tsv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t", quoting=csv.QUOTE_NONE))


def rows(path, columns=None):
    return pq.read_table(path, columns=columns).to_pylist()


def load(side, also=()):
    """side: tanakh | heb_scg | heb_mod -> {part id: {lexeme, class, word, ref, clause, keys: set, words: set}}; also: lexemes of other classes to take in"""
    nt = side != "tanakh"
    dirs = [NT / side] if nt else [p for p in sorted(TAN.iterdir()) if (p / "words.parquet").exists()]
    ident, scheme = ("part_id", NT / side / "scheme") if nt else ("macula_id", TSCHEME)
    kind = {r["lexeme"]: r["category"] for r in tsv(NOUNS) if r["category"] in ("person", "animal", "thing", "place") and r["category_confidence"] in ("high", "mid")}
    cl = {r["clause"]: r for r in rows(scheme / "clauses.parquet", ["clause", "polarity", "force", "relation"])}
    out = {}
    for d in dirs:
        W = {pk(r): r for r in rows(d / "words.parquet") if r["class"] != "verse-number"}
        if nt:
            seg = {(r["book"], r["chapter"], r["verse"], r["seg"]): r["clause"] for r in rows(scheme / "segments.parquet", ["book", "chapter", "verse", "seg", "clause"])}
            clause = {q: seg.get((*q[:3], w["seg"])) for q, w in W.items()}
        else:
            clause = {q: w["clause"] for q, w in W.items()}
        G = {pk(r): r for r in rows(d / "features.parquet", [*K, "person", "number", "state", "stem"])} if (d / "features.parquet").exists() else {}
        head, kids = {}, collections.defaultdict(list)
        if (d / "pieces.parquet").exists():
            for p in rows(d / "pieces.parquet", [*K, "head_i", "head_part", "rel"]):
                if p["head_i"] is not None and p["rel"]:
                    h = (*pk(p)[:3], p["head_i"], p["head_part"])
                    if h in W and pk(p) in W:
                        head[pk(p)] = (p["rel"], h)
                        kids[h].append((p["rel"], pk(p)))
        inside = collections.defaultdict(set)
        for q, w in W.items():
            if w["class"] in CONTENT and w["lexeme"] and clause[q]:
                inside[clause[q]].add((w["lexeme"], q))
        order = collections.defaultdict(list)
        for q in sorted(W):
            order[q[:3]].append(q)
        prep = lambda q: next((W[x]["lexeme"] for _, x in sorted(kids[q], key=lambda y: y[1]) if W[x]["class"] == "prep"), None)
        for q, w in W.items():
            if not w["lexeme"] or not w[ident] or w["class"] not in CONTENT and w["lexeme"] not in also:
                continue
            at = clause[q]
            if w["class"] not in CONTENT and not inside.get(at):
                at = next((clause[x] for x in order[q[:3]] if x > q and inside.get(clause[x])), at)
            g, c, S, L = G.get(q) or {}, cl.get(at) or {}, set(), set()
            for k, v in (("form", known(w["form"])), ("stem", known(g.get("stem"))), ("person", known(g.get("person"))), ("number", known(g.get("number"))), ("state", known(g.get("state"))),
                         ("polarity", known(c.get("polarity"))), ("force", known(c.get("force"))), ("relation", known(c.get("relation"))), ("prep", prep(q))):
                if v:
                    S.add((k, v))
            if q in head:
                r, h = head[q]
                S |= {("rel", r), ("head class", r, W[h]["class"])}
                if W[h]["class"] == "prep" and W[h]["lexeme"]:
                    S.add(("prep", W[h]["lexeme"]))
                    if h in head:
                        S.add(("rel of pp", head[h][0]))
                        r, h = head[h]
                if W[h]["class"] in CONTENT and W[h]["lexeme"]:
                    L.add(("head", r, W[h]["lexeme"]))
            args = set()
            for r, x in kids[q]:
                n = x if W[x]["class"] != "prep" else next((y for _, y in kids[x] if W[y]["class"] in CONTENT), x)
                p = (W[x]["lexeme"] if W[x]["class"] == "prep" else prep(x)) if r == "pp" else None
                if r in ("s", "o", "o2", "pp"):
                    args.add(r)
                    if p:
                        S.add(("with prep", p))
                    if kind.get(W[n]["lexeme"]):
                        S.add(("arg kind", r, p or "", kind[W[n]["lexeme"]]))
                if W[n]["class"] in CONTENT and W[n]["lexeme"]:
                    L.add(("dep", r, W[n]["lexeme"]))
            if w["class"] == "verb":
                S.add(("frame", *sorted(args)))
            L |= {("clause", x) for x, y in inside.get(at, ()) if y != q}
            out[w[ident]] = {"lexeme": w["lexeme"], "class": w["class"], "word": w[ident][:-1], "ref": f"{q[0]} {q[1]}:{q[2]}", "clause": at, "keys": S, "words": L}
    return out


class Scorer:
    """the scores between a place and candidates; weights are counted on the NT edition"""

    def __init__(self, nt, vectors, edition, other=None):
        self.nt, self.df, self.n = nt, {"keys": collections.defaultdict(collections.Counter), "words": collections.defaultdict(collections.Counter)}, collections.Counter()
        for p in nt.values():
            self.n[p["class"]] += 1
            for g in self.df:
                self.df[g][p["class"]].update(p[g])
        self.V = {edition: self._vectors(vectors, edition)}
        if other:
            self.V["tanakh"] = self._vectors(vectors, "tanakh")

    @staticmethod
    def _vectors(d, text):
        t = pq.read_table(d / f"{text}.parquet", columns=["word", "ok"]).to_pydict()
        X = np.load(d / f"{text}.npy").astype(np.float32)
        ok = np.array(t["ok"])
        X -= X[ok].mean(0)
        X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
        X[~ok] = 0
        return {w: i for i, w in enumerate(t["word"])}, X

    def overlap(self, A, B, g, c):
        """[places A, places B]: shared weight / root of the two own weights; the weights of word class c"""
        col = {x: k for k, x in enumerate(sorted({x for p in (*A, *B) for x in p[g]}))}
        w = np.sqrt(np.array([math.log(self.n[c] / max(1, self.df[g][c][x])) for x in col], np.float32)) if col else np.zeros(1, np.float32)

        def matrix(ps):
            M = np.zeros((len(ps), len(w)), np.float32)
            for r, p in enumerate(ps):
                M[r, [col[x] for x in p[g]]] = 1
            M *= w
            return M / np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-9)
        return matrix(A) @ matrix(B).T

    def scores(self, A, B, text, edition):
        """the scores of the places A (of `text`; one word class) against B (of the NT edition), each [A, B]"""
        (ix, X), (jx, Y), c = self.V[text], self.V[edition], A[0]["class"]
        k, w = self.overlap(A, B, "keys", c), self.overlap(A, B, "words", c)
        return {"structure": (k + w) / 2, "vector": X[[ix[a["word"]] for a in A]] @ Y[[jx[b["word"]] for b in B]].T, "keys": k, "words": w}


def ranks(x):
    """0 = the highest; equal values share the mean rank"""
    u, inv, n = np.unique(-np.round(x, 6), return_inverse=True, return_counts=True)
    return (np.cumsum(n) - (n + 1) / 2)[inv]


def closed(path):
    """(book, chapter) -> bool; a row `all` closes the book"""
    rs = {(r["book"], r["chapter"]) for r in tsv(path)}
    return lambda b, c: (b, "all") in rs or (b, str(c)) in rs


def is_closed(p, greek, shut):
    return any(shut(v[:3], v[4:].split(":")[0]) for v in (p["ref"], *greek))


def verses(edition):
    """word id -> its Greek verses"""
    return {r["id"]: REF.findall(r["greek_verses"] or "") for r in rows(SRC / edition / "words.parquet", ["id", "greek_verses"])}


class Writer:
    """pairs.parquet, in pieces"""
    NAMES = ("structure", "vector", "keys", "words")

    def __init__(self, path):
        f32 = pa.float32()
        self.schema = pa.schema([("part_id", pa.string()), ("other", pa.string()), *((x, f32) for x in self.NAMES)])
        self.w, self.buf, self.held, self.total = pq.ParquetWriter(path, self.schema, compression="zstd"), collections.defaultdict(list), 0, 0

    def add(self, place, ids, s, free, top):
        """the `top` nearest by structure and by vector among ids[free] (free: ascending, ids sorted)"""
        take = np.unique(np.concatenate([free[np.argsort(-np.round(s[x][free], 5), kind="stable")[:top]] for x in ("structure", "vector")]))
        if not len(take):
            return
        self.buf["part_id"].append(np.full(len(take), place, dtype=object))
        self.buf["other"].append(ids[take])
        for x in self.NAMES:
            self.buf[x].append(np.round(s[x][take], 5).astype(np.float32))
        self.held, self.total = self.held + len(take), self.total + len(take)

    def flush(self, over, note=""):
        if self.held > over:
            self.w.write_table(pa.table({k: np.concatenate(self.buf[k]) for k in self.schema.names}, schema=self.schema))
            self.buf.clear()
            self.held = 0
            print(note, self.total, "pairs", flush=True)

    def close(self):
        self.flush(0, "all:")
        self.w.close()


def tanakh(a):
    T, P, gv, shut, quoted = load("tanakh"), load(a.edition), verses(a.edition), closed(a.closed), collections.defaultdict(set)
    for r in tsv(a.quotes):
        quoted[r["tanakh"]].add(r["nt"])
    lang = {r["macula_id"]: r["lang"] for r in rows(TAN / "hbo" / "words.parquet", ["macula_id", "lang"])}
    nt, mine, count = collections.defaultdict(list), collections.defaultdict(list), collections.Counter()
    for i, p in sorted(P.items()):
        g = gv.get(p["word"])
        if p["class"] in PAIRS and g and not is_closed(p, g, shut):
            nt[p["lexeme"]].append(i)
    for i, p in sorted(T.items()):
        why = ("other class" if p["class"] not in PAIRS else "Aramaic" if lang[i] != "hbo" else "closed chapter" if is_closed(p, (), shut)
               else "lexeme not in the NT edition" if not nt.get(p["lexeme"]) else "lexeme with too few NT places" if len(nt[p["lexeme"]]) < a.least else "open")
        count[why] += 1
        if why == "open":
            mine[p["lexeme"]].append(i)
    sc, w, places, dropped = Scorer(P, a.vectors, a.edition, other=True), Writer(a.out / "pairs.parquet"), [], 0
    for n, (lex, group) in enumerate(sorted(mine.items())):
        cand, B = np.array(nt[lex], dtype=object), [P[j] for j in nt[lex]]
        stands = collections.defaultdict(list)
        for k, b in enumerate(B):
            for v in gv[b["word"]]:
                stands[v].append(k)
        for c in sorted({T[i]["class"] for i in group}):
            part = [i for i in group if T[i]["class"] == c]
            for z in range(0, len(part), 1000):
                some = part[z:z + 1000]
                s = sc.scores([T[i] for i in some], B, "tanakh", a.edition)
                for r, i in enumerate(some):
                    ok = np.ones(len(B), bool)
                    for v in quoted.get(T[i]["ref"], ()):
                        ok[stands.get(v, [])] = False
                    free = np.flatnonzero(ok)
                    dropped += len(B) - len(free)
                    places.append({"part_id": i, "lexeme": lex, "class": c, "verse": T[i]["ref"], "pool": len(free)})
                    w.add(i, cand, {x: v[r] for x, v in s.items()}, free, a.top)
                w.flush(2_000_000, f"{n + 1} of {len(mine)} lexemes")
    w.close()
    pq.write_table(pa.Table.from_pylist(places), a.out / "places.parquet", compression="zstd")
    info = {"parts": dict(count), "lexemes": len(mine), "places": len(places), "pairs": w.total, "pairs left out as quotations": dropped, "places with no pair": sum(p["pool"] == 0 for p in places),
            "args": {k: str(v) for k, v in vars(a).items() if k != "run"}}
    (a.out / "build.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(json.dumps(info, indent=1))


def pairs(a):
    P, gv, shut, part = load(a.edition), verses(a.edition), closed(a.closed), collections.defaultdict(set)
    for r in tsv(a.parallels):
        part[r["verse"]].add(r["other"])
    count, by = collections.Counter(), collections.defaultdict(list)
    for i, p in sorted(P.items()):
        g = gv.get(p["word"])
        why = "other class" if p["class"] not in PAIRS else "no Greek verse" if not g else "closed chapter" if is_closed(p, g, shut) else "open"
        count[why] += 1
        if why == "open":
            by[p["lexeme"]].append(i)
    by = {x: g for x, g in sorted(by.items()) if len(g) >= a.least}
    verse = {v: n for n, v in enumerate(sorted({v for g in by.values() for i in g for v in gv[P[i]["word"]]}))}
    sc, w, places = Scorer(P, a.vectors, a.edition), Writer(a.out / "pairs.parquet"), []

    for n, (lex, group) in enumerate(by.items()):
        G, ids = [P[i] for i in group], np.array(group, dtype=object)
        block = np.zeros((len(group), len(verse)), bool)          # place x verse: may not serve
        stands = np.zeros((len(group), len(verse)), bool)
        for k, p in enumerate(G):
            for v in gv[p["word"]]:
                stands[k, verse[v]] = True
                block[k, [verse[x] for x in {v, *part[v]} if x in verse]] = True
        left = (block.astype(np.float32) @ stands.T.astype(np.float32)) > 0
        for c in sorted({p["class"] for p in G}):
            mine = [k for k, p in enumerate(G) if p["class"] == c]
            s = sc.scores([G[k] for k in mine], G, a.edition, a.edition)
            for r, k in enumerate(mine):
                free = np.flatnonzero(~left[k])                   # in the order of the ids
                places.append({"part_id": group[k], "lexeme": lex, "class": c, "greek_verses": " ".join(gv[G[k]["word"]]), "pool": len(free)})
                w.add(group[k], ids, {x: v[r] for x, v in s.items()}, free, a.top)
        w.flush(1_000_000, f"{n + 1} of {len(by)} lexemes")
    w.close()
    pq.write_table(pa.Table.from_pylist(places), a.out / "places.parquet", compression="zstd")
    info = {"parts": dict(count), "lexemes": len(by), "places": len(places), "pairs": w.total, "places with no pair": sum(p["pool"] == 0 for p in places),
            "places with fewer than --top left": sum(p["pool"] < a.top for p in places), "args": {k: str(v) for k, v in vars(a).items() if k != "run"}}
    (a.out / "build.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(json.dumps(info, indent=1))


def like(a):
    W, shut = tsv(a.words), closed(a.closed)
    also = {r["lexeme"] for r in W}
    T, P, gv, by = load("tanakh", also), load(a.edition, also), verses(a.edition), collections.defaultdict(list)
    for i, p in sorted(P.items()):
        if p["lexeme"] in also and not is_closed(p, gv.get(p["word"], ()), shut):
            by[p["lexeme"]].append(i)
    sc = Scorer(P, a.vectors, a.edition, other=True)
    head = ["word", "tanakh_id", "ref", "clause", "lexeme", "nt_places", "rank", "part_id", "nt_clause", "nt_verse", "greek_verses", "structure", "vector", "keys", "words", "stem", "nt_stem", "shared_keys", "shared_words"]
    with open(a.out / "like.tsv", "w", encoding="utf-8") as f:
        f.write("\t".join(head) + "\n")
        for r in W:
            p = T.get(r["macula_id"])
            if not p or p["lexeme"] != r["lexeme"]:
                raise SystemExit(f"{r['macula_id']}: not a place of {r['lexeme']}")
            if p["clause"] != r["clause"]:
                print(f"{r['macula_id']}: the clause here is {p['clause']}, in the list {r['clause']}")
            cand = by[p["lexeme"]]
            s = {x: v[0] for x, v in sc.scores([p], [P[j] for j in cand], "tanakh", a.edition).items()} if cand else {}
            mean = (ranks(s["structure"]) + ranks(s["vector"])) / 2 if cand else []
            stem = lambda o: next((x[1] for x in o["keys"] if x[0] == "stem"), "")
            sh = lambda o, g: "; ".join(sorted(" ".join(x) for x in p[g] & o[g]))
            for k, j in enumerate(sorted(range(len(cand)), key=lambda j: (mean[j], cand[j]))[:a.top], 1):
                o = P[cand[j]]
                f.write("\t".join([r["lemma"], r["macula_id"], p["ref"], p["clause"], p["lexeme"], str(len(cand)), str(k), cand[j], o["clause"] or "", o["ref"], " ".join(gv.get(o["word"], ())),
                                   *(f"{s[x][j]:.3f}" for x in ("structure", "vector", "keys", "words")), stem(p), stem(o), sh(o, "keys"), sh(o, "words")]) + "\n")
            if not cand:
                f.write("\t".join([r["lemma"], r["macula_id"], p["ref"], p["clause"], p["lexeme"], "0"] + [""] * (len(head) - 6)) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, run, top in (("pairs", pairs, 100), ("tanakh", tanakh, 100), ("like", like, 25)):
        p = sub.add_parser(name)
        p.set_defaults(run=run)
        p.add_argument("--vectors", type=Path, required=True)
        p.add_argument("--closed", type=Path, required=True, help="book, chapter (or `all`): neither hidden nor offered")
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--edition", default="heb_scg", choices=["heb_scg", "heb_mod"])
        p.add_argument("--top", type=int, default=top)
        p.add_argument({"pairs": "--parallels", "tanakh": "--quotes", "like": "--words"}[name], type=Path, required=True)
        if name != "like":
            p.add_argument("--least", type=int, default=6)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    a.run(a)


if __name__ == "__main__":
    main()
