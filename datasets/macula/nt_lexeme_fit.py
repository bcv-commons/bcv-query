"""Lexeme fixes for both Hebrew NTs where the tagger's lexeme cannot be the word (for hebrew-nt-source v0.5, 2026-12-07).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_lexeme_fit --source macula/data/releases-2026-12-03/hebrew-nt-source-v0.4 --out DIR

Writes DIR/<edition>_lexeme_fixes.tsv (id ref text action to reason; the format of text_faults/heb_mod_part_fixes.tsv), DIR/open_<edition>.tsv (misfits
no rule decides) and DIR/figures.json. Decided on the Hebrew alone. Three kinds of reason:
  reviewed  WORDS below: words read in their verses (a model's reading, no human check), with the verses that are exceptions
  tanakh    the lexeme does not fit the part's letters (fits), and the Tanakh has this written form in the same class at least 3 times, at least 90%
            of them under one lexeme that fits
  edition   the same misfit, where both Hebrew NTs together have the form in the same class at least 5 times under lexemes that fit, 90% of them one
Not touched: a misfit whose lexeme fits once a prefix or suffix letter is taken off (the cut is at fault, not the lexeme).
Actions: `key` = another lexeme, class and form kept; `lexeme` = another lexeme with the Tanakh's class; `new` = to is class:lemma, a minted key.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import unicodedata as ud
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
TANAKH = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo" / "words.parquet"
CONTENT = ("noun", "verb", "adj", "adv", "num")
FINAL = str.maketrans("ךםןףץ", "כמנפצ")
WEAK, AFFIX = set("אהוינ"), set("אהוינתמ")
N = ("noun",)
# consonants (final letters plain) : (classes or None for any, the lexemes it stands under wrongly or None for any misfit, action, to, exceptions)
WORDS = [
    ({"ישוע"}, None, {"3444", "3091", "1954", "3442a"}, "key", "3442", {}),
    ({"שד", "שדימ"}, None, {"7699", "7701", "7708", "0784"}, "lexeme", "7700", {"LUK 11:27": "7699", "LUK 23:29": "7699", "ROM 3:16": None}),
    ({"שדי"}, N, {"7706"}, "key", "", {"1PE 2:2": "7699"}),
    ({"נצרי", "נצרימ"}, None, {"3335a", "5341"}, "new", "noun:נצרי", {}),
    ({"כפר", "כפרי", "כפרימ"}, N, {"3724a", "3724b", "3724c", "3725", "3754", "3709", "6529", "new"}, "key", "3723",
     {"MAT 20:28": None, "MRK 10:45": None, "1TI 2:6": None, "1JN 2:2": None, "LUK 20:27": None}),
    ({"גופ"}, None, {"1471", "6310"}, "new", "noun:גוף", {}),
    ({"צלב"}, N, {"6635", "6738", "6643", "3852"}, "new", "noun:צלב", {}),
    ({"שליח", "שליחי", "שליחימ"}, None, {"8002", "0430", "7964", "7965", "new"}, "key", "7971", {}),
    ({"אבר", "אברי", "אברימ"}, None, {"0001", "0929", "0085", "0047", "0046", "new"}, "lexeme", "0083", {}),
    ({"בשורה", "בשורת"}, None, {"1285", "1002", "7892a", "7891", "1320", "new"}, "lexeme", "1309", {}),
    ({"בשרת"}, ("noun", "prep"), {"1285", "new"}, "lexeme", "1309", {}),
    ({"כיפא"}, None, {"3509a"}, "new", "noun:כיפא", {}),
    ({"משרת"}, N, {"4958", "0561", "8269", "4751", "7891", "7604"}, "key", "8334", {}),
    ({"שאור"}, N, {"0804", "0842"}, "key", "7603", {}),
    ({"סלימ"}, N, {"5561"}, "key", "5536", {}),
    ({"משאלות", "משאלותי"}, N, {"4960"}, "key", "4862", {}),
    ({"שטנה"}, N, {"8135", "7722a"}, "key", "7855", {}),
    ({"מטביל"}, None, {"3999"}, "lexeme", "2881", {}),
    ({"צרכ"}, N, {"6862a", "6697"}, "key", "6878", {}),
    ({"זמנ"}, N, {"3117"}, "key", "2165", {}),
    ({"חתנה"}, N, {"8384"}, "key", "2861", {}),
    ({"זרוע"}, None, {"3407"}, "lexeme", "2232", {}),
    ({"כרמימ"}, N, {"4325"}, "key", "3755", {}),
    ({"פעל"}, N, {"5930"}, "key", "6466", {}),
    ({"כפרת"}, N, {"3772"}, "key", "3725", {}),
    ({"פשר"}, N, {"0834"}, "key", "6592", {}),
]
LEAVEN = {"heb_mod": {"MAT 13:33", "MAT 16:6", "MAT 16:11", "MAT 16:12", "MRK 8:15", "LUK 13:21", "1CO 5:6", "1CO 5:8", "GAL 5:9"}}


def cons(s):
    return "".join(c for c in ud.normalize("NFD", s or "") if "א" <= c <= "ת").translate(FINAL)


def fits(lemma, text):
    """the part's letters can be a form of the lemma: the lemma's strong letters occur in order, and no letter is left over but those of inflection"""
    lm, t = cons(lemma), cons(text)
    a = [c for c in lm if c not in WEAK]
    a = [c for i, c in enumerate(a) if i == 0 or c != a[i - 1]]
    if a and (lm[-2:] == "ימ" or lm[-1:] == "ת"):
        a = a[:-1]
    if lm == "לקח" and "ל" not in t:
        a = a[1:]
    it = iter(t)
    if not all(c in it for c in a):
        return False
    return all(c in lm or c in AFFIX or (c in "טד" and lm[:1] in "צזד") for c in t)


def cut_fault(lemma, text):
    t = cons(text)
    return any(len(x) >= 2 and fits(lemma, x) for x in (t[1:] if t[:1] in "ובכלמשה" else "", t[:-1] if t[-1:] in "כהוינמ" else "", t[:-2]
               if t[-2:] in ("נו", "כמ", "המ", "ני") else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    lemma, tan = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for w in pq.read_table(TANAKH, columns=["strong", "lemma", "text", "class"]).to_pylist():
        lemma[w["strong"]][w["lemma"]] += 1
        tan[(cons(w["text"]), w["class"])][w["strong"]] += 1
    lemma = {k: c.most_common(1)[0][0] for k, c in lemma.items()}
    parts, ref = {}, {}
    for ed in ("heb_scg", "heb_mod"):
        ref[ed] = {w["id"]: f"{w['book']} {w['chapter']}:{w['verse']}" for w in pq.read_table(a.source / ed / "words.parquet", columns=["id", "book", "chapter", "verse"]).to_pylist()}
        parts[ed] = [p for p in pq.read_table(a.source / ed / "parts.parquet").to_pylist() if p["level"] == 1]
    nt, minted = collections.defaultdict(collections.Counter), {}
    for ps in parts.values():
        for p in ps:
            if int(p["strong"][:6]) >= 900000 if (p["strong"] or "")[:6].isdigit() and len(p["strong"]) >= 6 else False:
                minted[p["strong"]] = p["lemma"]
            lm = lemma.get(p["strong"]) or p["lemma"]
            if p["class"] in CONTENT and fits(lm, p["text"]):
                nt[(cons(p["text"]), p["class"])][p["strong"]] += 1

    def one(c, least):
        if not c or sum(c.values()) < least:
            return None
        s, n = c.most_common(1)[0]
        return s if n / sum(c.values()) >= 0.9 else None

    fig = {}
    for ed, ps in parts.items():
        rows, left = [], []
        for p in ps:
            t, s, r = cons(p["text"]), p["strong"], ref[ed][p["word_id"]]
            if not t or not s:
                continue
            is_new = s in minted
            row = None
            for forms, classes, wrong, action, to, exc in WORDS:
                if t in forms and (classes is None or p["class"] in classes) and (s in wrong or (is_new and "new" in wrong)):
                    to = exc.get(r, to)
                    row = (action, to, "reviewed") if to else (None, None, "kept")
                    break
            if row is None and t == "שאר" and p["class"] == "noun" and s != "7603":
                if "ׂ" in ud.normalize("NFD", p["text"]) or r in LEAVEN.get(ed, ()):
                    row = ("key", "7603", "reviewed")
            lm = lemma.get(s) or p["lemma"]
            if row is None and p["class"] in CONTENT and len(t) >= 3 and not is_new and not fits(lm, p["text"]) and not tan[(t, p["class"])][s] and not cut_fault(lm, p["text"]):
                x = one(tan[(t, p["class"])], 3)
                y = one(nt[(t, p["class"])], 5)
                if x and fits(lemma[x], p["text"]):
                    row = ("key", x, "tanakh")
                elif y:
                    row = ("new", f"{p['class']}:{minted[y]}", "edition") if y in minted else ("key", y, "edition")
                else:
                    left.append((p["part_id"], r, p["text"], p["class"], s, lm))
            if row and row[0] and row[1] != s:
                rows.append((p["part_id"], r, p["text"], *row, s, lm))
        with open(a.out / f"{ed}_lexeme_fixes.tsv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, lineterminator="\n")
            w.writerow(["id", "ref", "text", "action", "to", "reason", "from", "from_lemma"])
            w.writerows(rows)
        with open(a.out / f"open_{ed}.tsv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, lineterminator="\n")
            w.writerow(["id", "ref", "text", "class", "strong", "lemma"])
            w.writerows(left)
        fig[ed] = {"fixes": len(rows), "by reason": dict(collections.Counter(r[5] for r in rows)), "by action": dict(collections.Counter(r[3] for r in rows)), "open misfits": len(left)}
    (a.out / "figures.json").write_text(json.dumps(fig, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, indent=1))


if __name__ == "__main__":
    main()
