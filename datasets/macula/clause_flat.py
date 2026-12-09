"""One flat clause table for the Tanakh and a Hebrew New Testament, every type column worked out by the same code on both sides (lexeme-aligner, 2026-12-08). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.clause_flat --out DIR [--edition heb_scg] [--closed closed.json]
    cd datasets && ../shoresh/.venv/bin/python -m macula.clause_flat --test --out DIR      # how right: Tanakh test chapters read as the New Testament is read (GPU or slow)

From tanakh-clause-scheme v0.5 (MACULA's trees) and hebrew-nt-analysis v0.20 scheme/ (model output). clauses.parquet, one row per clause:
  side            tanakh | nt;  edition  hbo, arc (Aramaic) | heb_scg
  clause, book, chapter, verse (a clause never crosses a verse), closed (the chapter is in make-tanakh-research's closed.json)
  parts           the clause's word parts in text order: 12-digit MACULA ids | `scg:` + 12 digits (part_id of hebrew-nt-source v0.6)
  words           the same as word positions in the verse
  verb_form       form of the predicate's verb (qatal, wayyiqtol, yiqtol, weqatal, participle active ...); `nominal`: a predicate without a verb; `none`: no predicate;
                  `unknown`: the predicate is marked as a verb but stands on another kind of word, or the verb has no form (NT: 3.5 of 100 clauses): leave these out
  start           `and+verb`: the first word is ו + a verb;  `and`: ו + something else;  `conj`: another conjunction, אֲשֶׁר or a particle;  `verb`;  `other`
  order           S, V, O, P in text order, one letter per constituent (P a nominal predicate); `o`, `s` in small letters: a pronoun suffix on another constituent's word
  before_verb     the roles that stand before the verb (s, o, pp, adv ...), `-` joined; empty: none
  type            verb_form | start | order
  subject, object, predicate      the head's part id (the first one, when there are several); empty: none.  subject_kind, object_kind: noun | pronoun | suffix | other
  join, join_lexeme               the part that joins the clause: the first ו, conjunction, אֲשֶׁר or particle before any other word; empty: none
  relation, relation_p, parent, parent_p      as in the scheme (the Tanakh: from MACULA, no _p)
  subject_p, object_p, predicate_p            the constituent's role_p from the scheme (NT: the model's share, NOT calibrated; the Tanakh: empty, from MACULA)
  subject_basis, object_basis, predicate_basis   the role's basis in the scheme (model | given | derived ...)
  subject_class, object_class (+ _conf)       the head's noun class per LEXEME (noun-type-v4, local): person | thing | place | animal | varies; conf high | mid | low
  subject_span, object_span, predicate_span   every part id of the constituent in text order (its words from first to last, inside the clause)
"""
from __future__ import annotations

import argparse
import collections
import csv
import functools
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula.nt_example_verses import NT, TAN

VERSION = "clause-flat 0.2, 2026-12-09"
SCHEME = {"tanakh": TAN.parent.parent / "tanakh-clause-scheme-v0.5" / "data"}
FUNCTION = {"cj", "prep", "art", "om", "rel", "ptcl", "ij", "-", "x"}
JOIN = {"cj", "rel", "ptcl"}
AND = "2050b"


def kind_of(cls, suffix):
    return "suffix" if suffix else "pronoun" if cls == "pron" else "noun" if cls in ("noun", "adj", "num") else "other"


def head_part(parts, role, taken):
    """the part of the head word that is the head: (index, suffix?). parts: classes of the word's parts; taken: another constituent has the word's stem (a suffix is meant)"""
    if taken and role != "v" and len(parts) > 1 and parts[-1] == "pron":
        return len(parts) - 1, True
    if role == "v" and "verb" in parts:
        return parts.index("verb"), False
    return next((i for i, c in enumerate(parts) if c not in FUNCTION and not (c == "pron" and i)), len(parts) - 1), False


def flat(words, cons, pred, pred_kind):
    """words: [(key, [(part id, class, lexeme)], verb form)] of the clause in text order; cons: [{role, head}] in order, head = a word key. -> the type columns"""
    at = {k: i for i, (k, _, _) in enumerate(words)}
    by = {k: p for k, p, _ in words}
    form = dict((k, f) for k, _, f in words)
    vf = (form.get(pred) or "unknown") if pred_kind == "v" else "nominal" if pred_kind == "p" else "none"
    order, firsts, verb_at = [], {}, at.get(pred) if pred_kind == "v" else None
    heads = collections.Counter(c["head"] for c in cons)
    before = []
    for c in cons:
        if c["head"] not in at:
            continue
        cl = [x[1] for x in by[c["head"]]]
        i, suffix = head_part(cl, c["role"], heads[c["head"]] > 1 and c["role"] in ("s", "o", "o2"))
        if c["role"] in ("s", "v", "o", "p"):
            letter = c["role"].lower() if suffix else c["role"].upper()
            order.append((at[c["head"]], i, letter))
            firsts.setdefault(c["role"], (by[c["head"]][i][0], kind_of(cl[i], suffix), c))
        if verb_at is not None and at[c["head"]] < verb_at and c["role"] != "v":
            before.append((at[c["head"]], c["role"]))
    first = [x[1] for x in words[0][1]] if words else []
    f_and = bool(words) and words[0][1][0][1] == "cj" and (words[0][1][0][2] or "").split(":")[-1] == AND
    start = ("and+verb" if "verb" in first else "and") if f_and else "conj" if first and first[0] in JOIN else "verb" if "verb" in first else "other"
    join = next((x for x in words[0][1] if x[1] in JOIN), None) if words and first and first[0] in JOIN else None
    o = "".join(x[2] for x in sorted(order))
    r = {"verb_form": vf, "start": start, "order": o, "before_verb": "-".join(x[1] for x in sorted(before)), "type": f"{vf}|{start}|{o}"}
    keys = [k for k, _, _ in words]
    for name, role in (("subject", "s"), ("object", "o"), ("predicate", "v" if "v" in firsts else "p")):
        head, kind, c = firsts.get(role, (None, None, None))
        r[name] = head
        if name != "predicate":
            r[name + "_kind"] = kind
        r[name + "_p"] = c.get("role_p") if c else None
        r[name + "_basis"] = c.get("role_basis") if c else None
        span = []
        if c and c.get("first") and c.get("last"):                    # every part of the words from the constituent's first to its last word
            span = [p[0] for k, ps, _ in words if c["first"] <= k <= c["last"] for p in ps]
        r[name + "_span"] = span or ([head] if head else [])
    r["join"], r["join_lexeme"] = (join[0], join[2]) if join else (None, None)
    return r


def side(name, closed, edition):
    nt = name == "nt"
    d = NT / edition / "scheme" if nt else SCHEME["tanakh"]
    W = collections.defaultdict(list)
    seg = {}
    if nt:
        for r in pq.read_table(d / "segments.parquet", columns=["clause", "seg", "book", "chapter", "verse"]).to_pylist():
            seg[(r["book"], r["chapter"], r["verse"], r["seg"])] = r["clause"]
    idc = "part_id" if nt else "macula_id"
    left = 0
    for r in pq.read_table((NT / edition if nt else TAN) / "words.parquet").to_pylist():
        if not r[idc]:
            continue
        c = seg.get((r["book"], r["chapter"], r["verse"], r["seg"])) if nt else r["clause"]
        left += c is None
        W[c].append(r)
    cons = collections.defaultdict(list)
    for r in pq.read_table(d / "constituents.parquet", columns=["clause", "ord", "role", "role_basis", "role_p", "head", "first", "last", "class"]).to_pylist():
        cons[r["clause"]].append(r)
    out = []
    for k in pq.read_table(d / "clauses.parquet").to_pylist():
        ws = collections.OrderedDict()
        for r in sorted(W[k["clause"]], key=lambda r: (r["i"], r["part"])):
            ws.setdefault((r["part_id"][:15] if nt else "wlc:" + r["macula_id"][:11]), []).append(r)
        words = [(key, [(r[idc], r["class"], r["lexeme"]) for r in rs], next((r["form"] for r in rs if r["class"] == "verb"), None)) for key, rs in ws.items()]
        cc = sorted(cons[k["clause"]], key=lambda r: r["ord"])
        out.append({"side": name, "edition": k["edition"], "clause": k["clause"], "book": k["book"], "chapter": k["chapter"], "verse": k["verse"],
                    "closed": (k["book"], k["chapter"]) in closed or (k["book"], 0) in closed,
                    "parts": [p[0] for _, ps, _ in words for p in ps], "words": [rs[0]["i"] for rs in ws.values()],
                    **flat(words, cc, k["pred"], k["pred_kind"]),
                    "relation": k["relation"], "relation_p": k["relation_p"], "parent": k["parent"], "parent_p": k["parent_p"]})
        lex = {p[0]: p[2] for _, ps, _ in words for p in ps}
        for col in ("subject", "object"):
            n = noun_types().get(lex.get(out[-1][col]), {})
            out[-1][col + "_class"], out[-1][col + "_class_conf"] = n.get("category") or None, n.get("category_confidence") or None
    return out, left


@functools.cache
def noun_types():
    """noun-type-v4 (local): person | thing | place | animal | varies per lexeme; empty when the file is not on this machine"""
    f = Path(__file__).resolve().parents[2] / "internal-docs" / "tbta-line" / "animacy" / "noun-type-v4" / "noun_type.tsv"
    if not f.exists():
        return {}
    with open(f, encoding="utf-8") as h:
        return {r["lexeme"]: r for r in csv.DictReader(h, delimiter="\t")}


COLS = ("verb_form", "start", "order", "before_verb", "type", "subject", "object", "predicate", "join")


def test(out, plain=False):
    """the Tanakh's test chapters as the New Testament is read (clause_scheme.e2e_verses) against the Tanakh's own rows"""
    from macula import clause_scheme as cs
    gold = collections.defaultdict(dict)
    for r in side("tanakh", set(), "")[0]:
        gold[f"{r['book']} {r['chapter']}:{r['verse']}"][tuple(sorted({p[:11] for p in r["parts"]}))] = r
    verses, by_ref, _ = cs.e2e_verses(plain, "scheme")
    n, right, conf, g_n, d_n = (collections.Counter() for _ in range(5))
    per = {c: collections.defaultdict(collections.Counter) for c in ("verb_form", "start", "order", "type")}
    strip = lambda o: (o or "")[:11]
    for v in verses:
        g = gold.get(v["ref"])
        wl = sorted({w for k in g for w in k}) if g else []
        if len(wl) != len(v["words"]):
            n["verses skipped"] += 1
            continue
        n["verses"] += 1
        seen = set()
        for c in v["out"]:
            ws = [(i, [(f"{wl[i]}{j}", q["class"], q.get("lexeme") or "") for j, q in enumerate(v["words"][i]["parts"], 1)],
                   (v["words"][i].get("form") or "").replace("_", " ") or None) for i in c["own"]]
            pd = c["pred"]
            pd = pd[0] if isinstance(pd, tuple) else pd
            r = flat(ws, [{"role": x["role"], "head": x["head"]} for x in c["rows"]], pd, c["pred_kind"])
            k = tuple(sorted(wl[i] for i in c["own"]))
            n["clauses read"] += 1
            t = g.get(k)
            for col in per:
                per[col][r[col]]["given"] += 1
                if t and t[col] == r[col]:
                    per[col][r[col]]["right"] += 1
            if not t:
                continue
            seen.add(k)
            n["same words"] += 1
            for col in COLS:
                a, b = (strip(r[col]), strip(t[col])) if col in ("subject", "object", "predicate", "join") else (r[col], t[col])
                right[col] += a == b
            if r["order"] != t["order"]:
                conf[(t["order"], r["order"])] += 1
        n["clauses of the Tanakh"] += len(g)
        for t in g.values():
            for col in per:
                per[col][t[col]]["gold"] += 1
    res = {"counts": n, "right on clauses with the same words": {c: round(right[c] / n["same words"], 3) for c in COLS},
           "per value (gold >= 15): [in the Tanakh, read, found, right when read]": {
               col: {str(k): [x["gold"], x["given"], round(x["right"] / max(x["gold"], 1), 3), round(x["right"] / max(x["given"], 1), 3)]
                     for k, x in sorted(per[col].items(), key=lambda kv: -kv[1]["gold"]) if x["gold"] >= 15} for col in per},
           "commonest mix-ups of order (Tanakh, read)": [[*k, m] for k, m in conf.most_common(15)]}
    (out / "accuracy.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--edition", default="heb_scg")
    ap.add_argument("--closed", type=Path)
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=a.test)
    if a.test:
        return test(a.out, a.edition == "heb_mod")
    closed = set()
    if a.closed:
        j = json.loads(a.closed.read_text())
        closed = {tuple(x) for x in j["chapters"]} | {(b, 0) for b in j["books"]}
    T, l1 = side("tanakh", closed, a.edition)
    N, l2 = side("nt", closed, a.edition)
    pq.write_table(pa.Table.from_pylist(T + N), a.out / "clauses.parquet", compression="zstd")
    (a.out / "build.json").write_text(json.dumps({"version": VERSION, "edition": a.edition, "closed": str(a.closed or ""), "closed_sha256": __import__("hashlib").sha256(a.closed.read_bytes()).hexdigest() if a.closed else None,
                                                  "closed means": "the chapter or book is in that file (make-tanakh-research's closed list) at build time; the row keeps its Hebrew side"},
                                                 indent=1) + "\n", encoding="utf-8")
    print("tanakh", len(T), "nt", len(N), "parts without a clause", l1, l2)
    share = {}
    for col in ("verb_form", "start", "order", "before_verb", "type", "relation"):
        x, y = (collections.Counter(str(r[col]) for r in R if r["edition"] != "arc") for R in (T, N))
        sx, sy = sum(x.values()), sum(y.values())
        share[col] = {k: [round(x[k] / sx, 4), round(y[k] / sy, 4), x[k], y[k]] for k, _ in (x + y).most_common(40)}
    (a.out / "shares.json").write_text(json.dumps({"[share Tanakh without Aramaic, share NT, count, count]": share}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for col in ("verb_form", "start", "order"):
        print(col, {k: v[:2] for k, v in list(share[col].items())[:16]})


if __name__ == "__main__":
    main()
