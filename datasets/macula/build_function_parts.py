"""Function parts: one row per function part (cj, prep, pron, art, om, rel, adv, ptcl, ij) of the two Hebrew New
Testaments (hebrew-nt-analysis, heb_scg and heb_mod) and of the Tanakh (tanakh-analysis + tanakh-clause-scheme): which
clause and segment it stands in, whether it works at clause or phrase level, the constituent that holds its word (host),
its own role where it is a free word, what it hangs on (pieces head + rel; the "of" relation for a suffix on a noun), and
for a clause-level connective whether it is the scheme's `connective` of its clause. Requested by make-tanakh-research
(2026-12-02) for placing target function words and for lexeme-aligner's function-part layer.

    shoresh/.venv/bin/python -I datasets/macula/build_function_parts.py --nt NT_PACKAGE --tanakh TA_PACKAGE \
        --scheme TCS_PACKAGE --out OUT_DIR

Reads the unpacked release folders only; no model, no network. Values are read or derived by the rules below; every
_p column is the source's own probability (model-tagged New Testaments), empty where the source gives none.

Rules
- bound: within one word, the carrier is its first part that is not a function part, else its first part that is not
  a conjunction or article (the preposition of בּוֹ, the object marker of אוֹתוֹ, the pronoun of וְהוּא); parts before
  the carrier are `prefix`, after it `suffix`, the carrier itself `free`.
- host: the shortest constituent of the part's clause whose word span holds the part's word (word level, as the scheme
  has it); `host_role` is that constituent's role. A prefix or suffix inherits its host word's constituent: read
  `head_*` / `rel` / `nr_relation` for what it hangs on.
- own_role: the role of a constituent whose span is exactly the part's word, for a free part only.
- level: `clause` or `phrase`. By the node rule (`node_rule`, MACULA's rule of the node the part joins) when the rule
  names a clause (CL / Cl) or a phrase (Np, NP, Pp, PP, Adjp, Advp, Nump, Relp, VP); else by position: outside every
  constituent span of its clause -> clause; a prefix on the first word of the clause's first constituent -> clause;
  otherwise phrase. `level_basis` says which (rule | position); `level_p` = rel_p where the rule decided.
- is_connective: the clause's scheme `connective` lexemes; the first function part with that lexeme in the clause's
  first segment is marked. connective_p / connective_agree beside it (agree: the value carried from the Greek; New
  Testaments only).
"""
import argparse
import collections as C
import hashlib
import json
import re
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

FN = ("cj", "prep", "pron", "art", "om", "rel", "adv", "ptcl", "ij")
CLAUSE_RULE = re.compile(r"CL|Cl")
PHRASE_RULE = re.compile(r"Np|NP|Pp|PP|Adjp|Advp|Nump|Relp|VP")
KEY = ("book", "chapter", "verse", "i", "part")


def read(p, cols=None):
    return pq.read_table(p, columns=cols).to_pylist()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def node_rule(r):
    v = r.get("rel_full") or r.get("rel") or ""
    return v.split(":")[0] or None


def build(edition, words, pieces, nrel, segments, constituents, clauses, marks, id_offset, cnt):
    """-> rows. id_offset: word id WWW = i + id_offset (NT 1: the verse-number token is i 0; Tanakh 0)."""
    pc = {tuple(r[k] for k in KEY): r for r in pieces}
    nr = {tuple(r[k] for k in KEY): r for r in nrel}
    byv = C.defaultdict(list)
    for s_ in segments:
        byv[(s_["book"], s_["chapter"], s_["verse"])].append(s_)

    def seg_of(r):
        """the scheme segment holding the part's word (first_w/last_w are word ids' WWW = i + id_offset)"""
        w_ = r["i"] + id_offset
        for s_ in byv.get((r["book"], r["chapter"], r["verse"]), ()):
            if s_["first_w"] <= w_ <= s_["last_w"]:
                return s_
        return None
    first_seg = {}
    for s in segments:
        if s["clause"] not in first_seg or s["seg"] < first_seg[s["clause"]][3]:
            first_seg[s["clause"]] = (s["book"], s["chapter"], s["verse"], s["seg"])
    # word order per edition, to turn word ids into positions
    order = {}
    for r in words:
        k = (r["book"], r["chapter"], r["verse"], r["i"])
        if k not in order:
            order[k] = len(order)
    def pos(wid, book):
        n = wid.split(":")[1]
        return order.get((book, int(n[2:5]), int(n[5:8]), int(n[8:11]) - id_offset))
    cons = C.defaultdict(list)
    for c in constituents:
        book = c["clause"].split(":")[2].split(".")[0]
        a, b = pos(c["first"], book), pos(c["last"], book)
        if a is None or b is None:
            cnt["constituents whose span names a word not in words"] += 1
            continue
        cons[c["clause"]].append((a, b, c))
    for v in cons.values():
        v.sort(key=lambda x: (x[0], x[1]))
    conn = {c["clause"]: c for c in clauses}
    mk = {(m["book"], m["chapter"], m["verse"], m["seg"]): m for m in marks}
    # bound kind per part
    by_word = C.defaultdict(list)
    for r in words:
        by_word[(r["book"], r["chapter"], r["verse"], r["i"])].append(r)
    bound = {}
    for k, ps in by_word.items():
        ps.sort(key=lambda r: r["part"])
        car = next((j for j, r in enumerate(ps) if r["class"] not in FN), None)
        if car is None:     # a word of function parts only (בּוֹ, אוֹתוֹ, וְהוּא): the first part not a cj or article
            car = next((j for j, r in enumerate(ps) if r["class"] not in ("cj", "art")), len(ps) - 1)
        for j, r in enumerate(ps):
            bound[k + (r["part"],)] = "prefix" if j < car else "suffix" if j > car else "free"
    # connective marks: first function part per (clause, lexeme) in the first segment
    marked = {}
    for r in words:
        if r["class"] not in FN:
            continue
        sg = seg_of(r)
        if sg is None:
            continue
        cl = sg["clause"]
        if first_seg.get(cl) != (sg["book"], sg["chapter"], sg["verse"], sg["seg"]):
            continue
        keys = conn.get(cl, {}).get("connective") or []
        for lk in keys:
            tail = lk.split(":")[-1]
            if tail in (str(r.get("strong") or ""), (r.get("lexeme") or "").split(":")[-1]) and (cl, lk) not in marked:
                marked[(cl, lk)] = tuple(r[k] for k in KEY)
    is_conn = {v: lk for (cl, lk), v in marked.items()}
    cnt[f"{edition} scheme connectives"] = sum(len(c.get("connective") or []) for c in clauses)
    cnt[f"{edition} scheme connectives placed on a part"] = len(marked)
    out = []
    for r in words:
        if r["class"] not in FN:
            continue
        k = tuple(r[x] for x in KEY)
        sg = seg_of(r)
        if sg is None:
            cnt[f"{edition} function parts in no segment"] += 1
            continue
        cl = sg["clause"]
        if r.get("clause") and r["clause"] != cl:
            cnt[f"{edition} parts whose words.clause differs from the segment's clause"] += 1
        p = pos(f"x:00{r['chapter']:03d}{r['verse']:03d}{r['i'] + id_offset:03d}", r["book"])
        holding = [x for x in cons.get(cl, ()) if x[0] <= p <= x[1]]
        host = min(holding, key=lambda x: (x[1] - x[0], x[0])) if holding else None
        b = bound[k]
        own = host[2] if host and b == "free" and host[0] == host[1] == p else None
        pr = pc.get(k, {})
        rule = node_rule(pr) if pr else None
        if rule and CLAUSE_RULE.search(rule):
            level, basis, lp = "clause", "rule", pr.get("rel_p")
        elif rule and PHRASE_RULE.search(rule):
            level, basis, lp = "phrase", "rule", pr.get("rel_p")
        else:
            basis, lp = "position", None
            cs = cons.get(cl, ())
            if host is None:
                level = "clause"
            elif b == "prefix" and cs and host[2] is cs[0][2] and host[0] == p:
                level = "clause"
            else:
                level = "phrase"
        n = nr.get(k)
        m = mk.get(first_seg.get(cl)) if k in is_conn else None
        c = conn.get(cl, {})
        out.append(dict(
            edition=edition, book=r["book"], chapter=r["chapter"], verse=r["verse"], i=r["i"], part=r["part"],
            macula_id=r.get("macula_id"), cls=r["class"], lemma=r["lemma"], lexeme=r["lexeme"],
            clause=cl, seg=sg["seg"], bound=b,
            host_ord=host[2]["ord"] if host else None, host_role=host[2]["role"] if host else None,
            host_role_p=host[2]["role_p"] if host else None,
            own_role=own["role"] if own else None, own_role_p=own["role_p"] if own else None,
            level=level, level_basis=basis, level_p=lp, node_rule=rule,
            head_i=pr.get("head_i"), head_part=pr.get("head_part"), head_p=pr.get("head_p"),
            rel=pr.get("rel"), rel_p=pr.get("rel_p"),
            nr_relation=n["relation"] if n else None, nr_relation_basis=n["relation_basis"] if n else None,
            nr_head_i=n["head_i"] if n else None, nr_head_part=n["head_part"] if n else None,
            is_connective=k in is_conn, connective=is_conn.get(k),
            connective_p=c.get("connective_p") if k in is_conn else None,
            connective_agree=m.get("connective_agree") if m else None))
        cnt[f"{edition} rows"] += 1
        cnt[f"{edition} level {level} by {basis}"] += 1
        cnt[f"{edition} bound {b}"] += 1
        if host is None:
            cnt[f"{edition} rows outside every constituent span"] += 1
    return out


def check_ids(edition, words, constituents, id_offset, cnt):
    """the head word of a constituent must exist and, for verb constituents, be a verb (guards the id offset)"""
    cls = {(r["book"], r["chapter"], r["verse"], r["i"]): r["class"] for r in words if r["class"] == "verb"}
    vc = [c for c in constituents if c["role"] == "v" and c["head"]]
    ok = 0
    for c in vc:
        book = c["clause"].split(":")[2].split(".")[0]
        n = c["head"].split(":")[1]
        ok += (book, int(n[2:5]), int(n[5:8]), int(n[8:11]) - id_offset) in cls
    share = ok / max(1, len(vc))
    cnt[f"{edition} verb constituents whose head is a verb"] = f"{ok}/{len(vc)} ({share:.4f})"
    if share < 0.95:
        raise SystemExit(f"{edition}: id offset {id_offset} looks wrong ({share:.3f} of verb heads are verbs)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nt", type=Path, required=True)
    ap.add_argument("--tanakh", type=Path, required=True)
    ap.add_argument("--scheme", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    cnt, pins = C.defaultdict(int), {}
    jobs = []
    for ed in ("heb_scg", "heb_mod"):
        d = a.nt / ed
        jobs.append((ed, d / "words.parquet", d / "pieces.parquet", d / "noun_relations.parquet",
                     d / "scheme/segments.parquet", d / "scheme/constituents.parquet", d / "scheme/clauses.parquet",
                     d / "clause_marks.parquet", 1))
    t, s = a.tanakh / "hbo", a.scheme / "data"
    jobs.append(("tanakh", t / "words.parquet", t / "pieces.parquet", t / "noun_relations.parquet",
                 s / "segments.parquet", s / "constituents.parquet", s / "clauses.parquet", None, 0))
    for ed, wp, pp, np_, sp, cp, clp, mp, off in jobs:
        for f in (wp, pp, np_, sp, cp, clp, mp):
            if f:
                pins[str(f)] = sha256(f)
        words = read(wp)
        cons = read(cp, ["clause", "ord", "role", "role_p", "head", "first", "last"])
        check_ids(ed, words, cons, off, cnt)
        rows = build(ed, words, read(pp), read(np_), read(sp),
                     cons, read(clp, ["clause", "connective", "connective_p"]),
                     read(mp, ["book", "chapter", "verse", "seg", "connective_agree"]) if mp else [], off, cnt)
        rows = [{("class" if k == "cls" else k): v for k, v in r.items()} for r in rows]
        pq.write_table(pa.Table.from_pylist(rows), a.out / f"{ed}.parquet", compression="zstd")
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", __file__], capture_output=True, text=True).stdout.strip()
    (a.out / "build.json").write_text(json.dumps({"code": code + ("+uncommitted" if dirty else ""), "inputs": pins,
                                                  "counts": cnt}, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in cnt.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
