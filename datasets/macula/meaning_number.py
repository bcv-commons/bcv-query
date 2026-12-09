"""Meaning number per Hebrew noun part, beside its form number, and the nouns that are plural in form but singular in meaning (for anaf's
second noun-number check, on the owner's yes, 2026-12-09). Local.

    cd datasets && ../shoresh/.venv/bin/python -m macula.meaning_number --out DIR

OUT/parts.parquet, one row per noun part (class noun, proper names included), the Tanakh and heb_scg:
  side, part_id, lexeme
  number                     FORM number (features.parquet; = part-context 0.4 `number`)
  verb_number, verb_part     the number of the verb whose subject the noun is (pieces: rel `s`, head a verb). Left empty when two or more
                             nouns are subjects of the same verb (coordination: the verb agrees with the whole, not with this noun)
  adj_number, adj_n          the number of the adjectives that modify the noun (rel `NpAdjp:1`); `mixed` where they differ
  agree_number, agree_basis  verb_number, else adj_number; basis `verb` | `adj`. Adjectives often follow the FORM (אלהים חיים), so
                             `adj` is the weaker basis for meaning
  greek_number, greek_n, greek_basis
                             the number of the linked Greek noun (else adjective): the Tanakh through tanakh-lxx-part-links v0.2 and the
                             Septuagint's morphology (GLAUx), basis `lxx`; heb_scg through the Hebrew-Greek bridge links on analysis v0.20 ids
                             and MACULA Greek, basis `grc`. `mixed` where linked Greek nouns differ. Codes only: no Greek word is kept
  meaning_number, meaning_basis
                             verb_number, else greek_number, else adj_number (basis verb | greek | adj); singular | plural (a dual counts as plural)
  agree                      where agree_number and greek_number are both given: do they say the same (true / false)
OUT/lexemes.tsv  per side and lexeme with >= 5 places plural or dual in FORM: places, places with a meaning number, the share singular in
                 meaning, counts per basis; `listed` = share >= 0.8 on >= 5 places with a meaning number (plural in form, singular in meaning)
OUT/build.json
Trust: the Tanakh's relations are MACULA's trees (given); heb_scg's are the tagger's (model; heads agree with the Greek about .45). Greek
has form-only plurals of its own (the heavens), so `greek` says "probably", not "certainly". Hebrew and Greek source only: evidence for any
language; research's closed list does not apply (no target text).
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SIDES = {"tanakh": DATA / "releases-2026-12-08" / "tanakh-analysis-v0.4-final" / "hbo",
         "nt": DATA / "releases-2026-12-07" / "hebrew-nt-analysis-v0.20" / "heb_scg"}
LXX = DATA / "releases-2026-12-08" / "tanakh-lxx-part-links-v0.2" / "data"
NT_LINKS = DATA / "nt-carried-2026-12-07" / "bridge" / "heb_scg" / "links.parquet"
SPINE = HERE / "macula-spine.db"
KEYS = ("book", "chapter", "verse", "i", "part")
GNUM = {"S": "singular", "P": "plural", "D": "plural", "singular": "singular", "plural": "plural"}


def key(r, i="i", part="part"):
    return r["book"], r["chapter"], r["verse"], r[i], r[part]


def mean(v):
    return {"dual": "plural"}.get(v, v) if v in ("singular", "plural", "dual") else None


def vote(vals):
    vals = [v for v in vals if v]
    if not vals:
        return None
    c = collections.Counter(vals)
    return c.most_common(1)[0][0] if len(c) == 1 else "mixed"


def greek_tanakh():
    """macula_id -> [Greek number] through the Septuagint part links (nouns first, else adjectives)"""
    morph = {}
    with open(LXX / "lxx_words.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            m = r["morph"] or ""
            pos, _, rest = m.partition(".")
            if pos in ("N", "A") and len(rest) == 3 and rest[1] in GNUM:
                morph[r["word_id"]] = (pos, GNUM[rest[1]])
    out = collections.defaultdict(dict)
    for r in pq.read_table(LXX / "part_links.parquet", columns=["hebrew_part_id", "lxx_word_id"]).to_pylist():
        g = morph.get(r["lxx_word_id"].removeprefix("lxx:"))
        if g:
            out[r["hebrew_part_id"][4:16]][r["lxx_word_id"]] = g
    return out


def greek_nt():
    """(book, chapter, verse, i, part) -> {greek id: (class, number)} through the bridge links on v0.20 ids"""
    s = sqlite3.connect(f"file:{SPINE}?mode=ro", uri=True)
    num = {k: ("N" if c == "noun" else "A", GNUM[n]) for k, c, n in
           s.execute("select key, class, number from macula_words where lang = 'grc' and class in ('noun', 'adj')") if n in GNUM}
    out = collections.defaultdict(dict)
    for r in pq.read_table(NT_LINKS, columns=list(KEYS) + ["greek_id", "link"]).to_pylist():
        g = num.get(r["greek_id"].lstrip("n"))
        if g and r["link"] != "dropped":
            out[key(r)][r["greek_id"]] = g
    return out


def pick(greek):
    """nouns first, else adjectives"""
    if not greek:
        return None, 0
    vals = [n for p, n in greek.values() if p == "N"] or [n for p, n in greek.values()]
    return vote(vals), len(vals)


def side_rows(side, d, gt, gn):
    w = {key(r): r for r in pq.read_table(d / "words.parquet", columns=list(KEYS) + ["class", "lexeme", "part_id" if side == "nt" else "macula_id"]).to_pylist()}
    f = {key(r): r.get("number") or None for r in pq.read_table(d / "features.parquet", columns=list(KEYS) + ["number"]).to_pylist()}
    subj, adjs = collections.defaultdict(list), collections.defaultdict(list)
    for r in pq.read_table(d / "pieces.parquet", columns=list(KEYS) + ["head_i", "head_part", "rel"]).to_pylist():
        if r["head_i"] is None:
            continue
        me, hk = w.get(key(r)), key(r, "head_i", "head_part")
        h = w.get(hk)
        if not me or not h:
            continue
        if r["rel"] == "s" and h["class"] == "verb" and me["class"] == "noun":
            subj[hk].append(key(r))
        elif r["rel"] == "NpAdjp:1" and me["class"] == "adj" and h["class"] == "noun":
            adjs[hk].append(f.get(key(r)))
    verb_of = {}
    coordinated = set()
    for vk, ns in subj.items():
        if len(ns) == 1:
            verb_of[ns[0]] = vk
        else:
            coordinated.update(ns)
    idc = "part_id" if side == "nt" else "macula_id"
    rows, count = [], collections.Counter()
    for k, r in w.items():
        if r["class"] != "noun" or not r[idc]:
            continue
        vk = verb_of.get(k)
        vn = f.get(vk) if vk else None
        vn = vn if vn in ("singular", "plural", "dual") else None
        an = vote(adjs.get(k, []))
        an = an if an in ("singular", "plural", "dual", "mixed") else None
        g = gt.get(r[idc], {}) if side == "tanakh" else gn.get(k, {})
        gnum, gcount = pick(g)
        agree_n, agree_b = (vn, "verb") if vn else ((an, "adj") if an and an != "mixed" else (None, None))
        if vn:
            m, mb = mean(vn), "verb"
        elif gnum and gnum != "mixed":
            m, mb = gnum, "greek"
        elif an and an != "mixed":
            m, mb = mean(an), "adj"
        else:
            m, mb = None, None
        a = None
        if agree_n and gnum and gnum != "mixed":
            a = mean(agree_n) == gnum
        rows.append({"side": side, "part_id": r[idc], "lexeme": r["lexeme"], "number": f.get(k),
                     "verb_number": vn, "verb_part": (w[vk][idc] if vk in w else None) if vn else None,
                     "adj_number": an, "adj_n": len([x for x in adjs.get(k, []) if x]),
                     "agree_number": agree_n, "agree_basis": agree_b,
                     "greek_number": gnum, "greek_n": gcount, "greek_basis": ("lxx" if side == "tanakh" else "grc") if gnum else None,
                     "meaning_number": m, "meaning_basis": mb, "agree": a})
        count[side, "noun parts"] += 1
        count[side, "coordinated subjects (verb left out)"] += k in coordinated
        for c in ("verb_number", "adj_number", "greek_number", "meaning_number"):
            count[side, "with " + c] += rows[-1][c] is not None
        if a is not None:
            count[side, "agree and greek both given"] += 1
            count[side, "agree and greek say the same"] += a
    return rows, count


def lexemes(rows):
    by = collections.defaultdict(list)
    for r in rows:
        if r["number"] in ("plural", "dual"):
            by[r["side"], r["lexeme"]].append(r)
    out = []
    for (side, lex), rs in sorted(by.items()):
        if len(rs) < 5:
            continue
        m = [r for r in rs if r["meaning_number"]]
        sg = sum(r["meaning_number"] == "singular" for r in m)
        b = collections.Counter(r["meaning_basis"] for r in m)
        bs = collections.Counter(r["meaning_basis"] for r in m if r["meaning_number"] == "singular")
        share = round(sg / len(m), 3) if m else None
        out.append({"side": side, "lexeme": lex, "form_plural_places": len(rs), "with_meaning": len(m), "singular_in_meaning": sg,
                    "share_singular": share, "by_verb": b["verb"], "by_greek": b["greek"], "by_adj": b["adj"],
                    "singular_by_verb": bs["verb"], "singular_by_greek": bs["greek"], "singular_by_adj": bs["adj"],
                    "listed": bool(share is not None and share >= 0.8 and len(m) >= 5)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    gt, gn = greek_tanakh(), greek_nt()
    rows, count = [], collections.Counter()
    for side, d in SIDES.items():
        rs, c = side_rows(side, d, gt, gn)
        rows += rs
        count.update(c)
    pq.write_table(pa.Table.from_pylist(rows), a.out / "parts.parquet", compression="zstd")
    lx = lexemes(rows)
    with open(a.out / "lexemes.tsv", "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(lx[0]), delimiter="\t")
        wr.writeheader()
        wr.writerows(lx)
    info = {"version": "meaning-number 0.1, 2026-12-09", "counts": {f"{s}: {k}": v for (s, k), v in sorted(count.items())},
            "listed lexemes": {s: sum(r["listed"] for r in lx if r["side"] == s) for s in SIDES},
            "inputs": {k: str(v) for k, v in SIDES.items()} | {"lxx links": str(LXX), "nt links": str(NT_LINKS),
                                                              "nt links sha": hashlib.sha256(NT_LINKS.read_bytes()).hexdigest()[:12]},
            "licence": "local, not published; MACULA Hebrew/Greek CC BY 4.0, GLAUx morphology (see tanakh-lxx-part-links card)",
            "not evidence": "none excluded: Hebrew and Greek source only"}
    (a.out / "build.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
