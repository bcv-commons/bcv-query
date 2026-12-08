"""The misfits nt_lexeme_fit leaves open, and words cut wrongly, in both Hebrew NTs: a model reads each in its verse (2026-12-07, for hebrew-nt-source v0.6).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_misfit_check items --out DIR            (from hebrew-nt-source v0.5)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_misfit_check ask --out DIR --which controls|candidates [--max-usd X]
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_misfit_check score --out DIR            (the controls)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_misfit_check fixes --out DIR            -> DIR/<edition>_misfit_fixes.tsv, rest.tsv

Candidates: content parts of three letters or more under a Tanakh lexeme that does not fit their letters (nt_lexeme_fit.fits) and that the Tanakh never has
in this written form and class; and the parts v0.5 gave another lexeme by rule (reasons tanakh, edition: recheck.jsonl). Opus 5.5 (subscription CLI) sees the Hebrew verse with the word marked, its present cut, and the Tanakh lexemes of the same
letters; no Greek. It answers with a Strong's number, or a lemma the Tanakh does not have (new), or another cut of the word with the stem's number (cut).
Controls: 50 parts v0.5 mended by a list read in the verses or by the Tanakh's use of the form, shown as they were in v0.4 (found again?), and 50 parts
whose lexeme is the only one the Tanakh has for the form (left alone?).
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import re
import unicodedata as ud
from pathlib import Path

import pyarrow.parquet as pq

from macula import nt_lexeme_check as LC
from macula.nt_lexeme_fit import CONTENT, TANAKH, cons, fits

HERE = Path(__file__).resolve().parent
SRC = HERE / "data" / "releases-2026-12-07" / "hebrew-nt-source-v0.5"
OLD = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4"
EDS = ("heb_scg", "heb_mod")
INSTR = ("לפניך פסוקים מתרגומים עבריים של הברית החדשה. בכל פסוק מסומנת מילה אחת בסוגריים ⟦ ⟧, מחולקת לחלקיה בקו |, והחלק הנדון מסומן בכוכבית *.\n"
         "הערך המילוני הרשום לחלק הנדון או חלוקת המילה עלולים להיות שגויים. לכל מופע ניתנת רשימת ערכים מן התנ״ך (מספר סטרונג ולמה); ייתכן שאף אחד מהם אינו נכון.\n"
         "קבע לפי הפסוק העברי בלבד, וענה בשורה אחת לכל מופע: מספר המופע, נקודתיים, ואחת מן התשובות:\n"
         "א. מספר סטרונג, אם החלוקה נכונה והמילה מצויה בתנ״ך (מן הרשימה, או מספר אחר שאתה בטוח בו, ואחריו הלמה).\n"
         "ב. חדש= ואחריו הלמה (צורת היסוד, יחיד נפרד), אם החלוקה נכונה והמילה או השם אינם בתנ״ך.\n"
         "ג. חתך= ואחריו כל המילה מחולקת נכון בקו | (תחיליות, גזע, כינוי חבור; לא סיומות ריבוי או נטייה), רווח, ומספר הסטרונג של הגזע, אם החלוקה שגויה.\n"
         "ד. ספק, אם אי אפשר לקבוע.\n"
         "אל תוסיף הסברים.")


def load_src(src, ed):
    return LC.verses(src / ed)


def item(pid, ed, data, opts, lemma, kind):
    P, words, by_verse = data
    p = P[pid]
    ps = sorted(words[p["word_id"]], key=lambda q: q["n"])
    cut = "|".join(("*" if q["part_id"] == pid else "") + q["text"] for q in ps)
    verse = " ".join(f"⟦{cut}⟧" if w == p["word_id"] else "".join(q["text"] for q in sorted(words[w], key=lambda q: q["n"])) for w in by_verse[p["word_id"][:12]])
    o = [s for s, _ in opts[LC.skel(p["text"])].most_common(8)]
    if p["strong"] in lemma and p["strong"] not in o:
        o.append(p["strong"])
    return {"id": pid, "edition": ed, "kind": kind, "text": p["text"], "class": p["class"], "current": p["strong"], "cut": [q["text"] for q in ps], "options": {s: lemma.get(s, "") for s in sorted(o)}, "verse": verse}


def items(out):
    opts, lemma, _ = LC.tanakh_options()
    tan = collections.defaultdict(collections.Counter)
    for w in pq.read_table(TANAKH, columns=["strong", "text", "class"]).to_pylist():
        tan[(cons(w["text"]), w["class"])][w["strong"]] += 1
    rnd, cand, bad, good, again = random.Random(20261207), [], [], [], []
    for ed in EDS:
        new, old = load_src(SRC, ed), load_src(OLD, ed)
        for pid, p in new[0].items():
            if p["class"] not in CONTENT or p["strong"] not in lemma or len(cons(p["text"])) < 3:
                continue
            seen = tan[(cons(p["text"]), p["class"])]
            if not fits(lemma[p["strong"]], p["text"]) and not seen[p["strong"]]:
                cand.append(item(pid, ed, new, opts, lemma, "candidate"))
            elif len(seen) == 1 and seen[p["strong"]] >= 5:
                good.append((pid, ed, new))
        with open(HERE / "text_faults" / f"{ed}_lexeme_fixes.tsv", encoding="utf-8", newline="") as f:
            for fx in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if fx["reason"] in ("tanakh", "edition"):
                    again.append(item(fx["id"], ed, new, opts, lemma, "recheck"))
                if fx["reason"] in ("reviewed", "tanakh") and len(cons(fx["text"])) >= 3:
                    it = item(fx["id"], ed, old, opts, lemma, "control_error")
                    it["right"] = fx["to"]
                    bad.append(it)
    one = {}
    rnd.shuffle(bad)
    for it in bad:
        one.setdefault((cons(it["text"]), it["right"]), it)         # each word once
    ctrl = list(one.values())[:50]
    for pid, ed, d in rnd.sample(good, 50):
        it = item(pid, ed, d, opts, lemma, "control_good")
        it["right"] = it["current"]
        ctrl.append(it)
    rnd.shuffle(ctrl)
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in (("candidates", cand), ("recheck", again), ("controls", ctrl)):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    print("candidates", collections.Counter(c["edition"] for c in cand), "controls", len(ctrl))


def prompt(its):
    out = [INSTR, ""]
    for n, it in enumerate(its, 1):
        out += [f"{n}. {it['verse']}", "   " + "; ".join(f"{s} {l}" for s, l in it["options"].items())]
    return "\n".join(out + ["", f"{len(its)} שורות."])


def read(ans, it, lemma):
    """answer -> (kind, value): lexeme strong | new lemma | cut (pieces, strong) | open reason"""
    a = (ans or "").strip()
    m = re.match(r"^(?:א\.\s*)?(\d{1,4})([a-z]?)\b", a)
    if m:
        s = m.group(1).zfill(4) + m.group(2)
        if s not in lemma:
            return "open", "number not in the Tanakh"
        if s not in it["options"] and cons(lemma[s]) not in {cons(x) for x in re.split(r"[\s;,()]+", a[m.end():])}:
            return "open", "number from memory without its lemma"
        return "lexeme", s
    m = re.search(r"חדש\s*=\s*(.+)$", a)
    if m:
        return "new", re.sub(r"\s*[(].*$", "", m.group(1)).strip(" .,׃")
    m = re.search(r"חתך\s*=\s*(\S+)\s+(\d{1,4})([a-z]?)", a)
    if m:
        pieces, s = m.group(1).split("|"), m.group(2).zfill(4) + m.group(3)
        if cons("".join(pieces)) != cons("".join(it["cut"])):
            return "open", "cut does not spell the word"
        if s not in lemma:
            return "open", "cut, number not in the Tanakh"
        return ("cut", (pieces, s)) if [cons(x) for x in pieces] != [cons(x) for x in it["cut"]] else ("lexeme", s)
    return "open", "cut without a number" if "חתך" in a else "unsure" if "ספק" in a else "unread"


def score(out):
    _, lemma, _ = LC.tanakh_options()
    its, ans = LC.load(out, "controls")
    c, miss = collections.Counter(), []
    for k, it in its.items():
        kind, v = read((ans.get(k) or {}).get("answer"), it, lemma)
        want = it["right"]
        ok = (kind == "new" and cons(v) == cons(want.split(":")[1])) if ":" in want else kind == "lexeme" and v.rstrip("abcdefgh") == want.rstrip("abcdefgh")
        c[f"{it['kind']} asked"] += 1
        c[f"{it['kind']} right"] += ok
        if not ok:
            miss.append((it["kind"], it["verse"][max(0, it["verse"].find("⟦") - 25):][:70], it["current"], want, kind, str(v)))
    print(json.dumps(c, indent=1))
    for m in miss:
        print(*m, sep=" | ")
    (out / "controls_score.json").write_text(json.dumps({"score": c, "misses": miss}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


PREFIX = {"ו": ("cj", "2050b"), "ה": ("art", "1886a"), "ב": ("prep", "0871a"), "ל": ("prep", "3807a"), "כ": ("prep", "3509a"), "מ": ("prep", "4480"), "ש": ("rel", "7578a")}
SUFFIX = {"כמ": "3641b", "כנ": "3641b", "כ": "3509b", "י": "2967a", "ני": "2967a", "ו": "2050c", "ה": "1886d", "נו": "5105a", "מ": "3963a", "המ": "3963a", "נ": "2050c"}


def slices(raw, lens):
    """raw (pointed or not) cut after so many letters each; the points go with their letter"""
    out, i = [], 0
    for n in lens:
        j = i
        while j < len(raw) and n:
            n -= "א" <= raw[j] <= "ת"
            j += 1
        while j < len(raw) and not "א" <= raw[j] <= "ת":
            j += 1
        out.append(raw[i:j])
        i = j
    return out if i == len(raw) and not n else None


def cut_row(ps, pieces, strong, cls, lemma):
    """a `cut` fix for the whole word (text:class:strong|...), or the reason there is none"""
    if any(not cons(x) for x in pieces):
        return None, "an empty piece"
    stem = max(range(len(pieces)), key=lambda i: (len(cons(pieces[i])), -i))
    raw = slices("".join(q["text"] for q in ps), [len(cons(x)) for x in pieces])
    if not raw:
        return None, "letters"
    hidden = any(not q["text"] for q in ps)
    if not fits(lemma[strong], pieces[stem]):
        return None, "the stem's lexeme does not fit"
    out = []
    for i, x in enumerate(pieces):
        c = cons(x)
        if i < stem:
            if c not in PREFIX:
                return None, "not a prefix"
            out.append((raw[i], *PREFIX[c]))
            if hidden and i == stem - 1 and c in "בכל":
                out.append(("", "art", "1886a"))
        elif i > stem:
            if c not in SUFFIX or i != len(pieces) - 1:
                return None, "not a suffix"
            out.append((raw[i], "pron", SUFFIX[c]))
        else:
            out.append((raw[i], cls, strong))
    return "|".join(":".join(x) for x in out), None


def fixes(out):
    _, lemma, _ = LC.tanakh_options()
    tan = collections.defaultdict(collections.Counter)
    for w in pq.read_table(TANAKH, columns=["strong", "text", "class"]).to_pylist():
        tan[(cons(w["text"]), w["class"])][w["strong"]] += 1
    base = lambda x: re.sub("[a-z]+$", "", x or "")
    rest, fig = [], {}
    for ed in EDS:
        P, words, _ = load_src(SRC, ed)
        ref = {w["id"]: f"{w['book']} {w['chapter']}:{w['verse']}" for w in pq.read_table(SRC / ed / "words.parquet", columns=["id", "book", "chapter", "verse"]).to_pylist()}
        ps_of = {w: sorted(ps, key=lambda q: q["n"]) for w, ps in words.items()}
        rows, cuts, n = {}, {}, collections.Counter()

        def cut(p, pieces, strong, why):
            w = p["word_id"]
            spec, no = cut_row(ps_of[w], pieces, strong, p["class"], lemma)
            if not spec:
                return no
            if w not in cuts:
                cuts[w] = (w + "1", ref[w], "".join(q["text"] for q in ps_of[w]), "cut", spec, why, p["strong"], p["lemma"])
                n[f"{why} cut, {'same number of parts' if spec.count('|') + 1 == len(ps_of[w]) else 'other number of parts'}"] += 1
            return None

        for which in ("recheck", "candidates"):
            its, ans = LC.load(out, which)
            for k, it in its.items():
                if it["edition"] != ed:
                    continue
                p = P[k]
                kind, v = read((ans.get(k) or {}).get("answer"), it, lemma)
                no = v if kind == "open" else None
                if kind == "lexeme":
                    if base(v) == base(p["strong"]):
                        n[f"{which} kept"] += 1
                        no = None if which == "recheck" or fits(lemma[v], p["text"]) else "kept, letters do not fit"
                        t, ps = cons(p["text"]), ps_of[p["word_id"]]
                        i = ps.index(p)
                        if no and t[0] in "בכל" and fits(lemma[v], t[1:]) and all(cons(z["text"]) in PREFIX or not z["text"] for z in ps[:i]):
                            no = cut(p, [cons(z["text"]) for z in ps[:i] if z["text"]] + [t[0], t[1:]] + [cons(z["text"]) for z in ps[i + 1:]], v, "rule")
                    elif fits(lemma[v], p["text"]):
                        rows[k] = ("key", v)
                    else:
                        no = "the answer's lexeme does not fit"
                elif kind == "new":
                    if not cons(v) or " " in v or not fits(v, p["text"]):
                        no = "the new lemma does not fit"
                    elif p["strong"] not in lemma and cons(v) == cons(p["lemma"]):
                        n[f"{which} kept"] += 1
                    else:
                        rows[k] = ("new", f"{p['class']}:{v}")
                elif kind == "cut":
                    no = cut(p, v[0], v[1], "model")
                if k in rows:
                    n[f"{which} {rows[k][0]}"] += 1
                if no:
                    rest.append((ed, k, ref[p["word_id"]], p["text"], p["strong"], which, no, (ans.get(k) or {}).get("answer") or "", it["verse"][max(0, it["verse"].find("⟦") - 25):][:80]))
        # rules: the ending כם / כן and the lemma it was left on
        for w, ps in ps_of.items():
            for p, q in zip(ps, ps[1:] + [None]):
                t, minted = cons(p["text"]), p["strong"] not in lemma
                if q and q["class"] == "pron" and cons(q["text"]) == "כמ" and q["strong"] == "4100":
                    rows[q["part_id"]] = ("key", "3641b")
                    n["rule suffix under מָה"] += 1
                if not q or q["class"] != "pron" or w in cuts or p["part_id"] in rows or len(t) < 2:
                    continue
                short = t[:-1] if t[-1:] == "כ" and cons(q["text"]) in ("מ", "נ") else t if minted and cons(q["text"]) in ("כמ", "כנ") and cons(p["lemma"])[-1:] == "כ" else None
                if not short or (not minted and (fits(lemma[p["strong"]], t) or not fits(lemma[p["strong"]], short))):
                    continue
                c = tan[(short, p["class"])]
                x = p["strong"] if not minted else c.most_common(1)[0][0] if sum(c.values()) >= 3 and c.most_common(1)[0][1] / sum(c.values()) >= 0.9 else None
                if not x or x not in lemma or not fits(lemma[x], short):
                    n["rule ending, no lexeme"] += 1
                elif short == t:
                    rows[p["part_id"]] = ("key", x)
                    n["rule ending, key"] += 1
                else:
                    i = ps.index(p)
                    if all(len(cons(z["text"])) == 1 or not z["text"] for z in ps[:i]):
                        cut(p, [cons(z["text"]) for z in ps[:i] if z["text"]] + [short, "כ" + cons(q["text"])], x, "rule")
        with open(out / f"{ed}_misfit_fixes.tsv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, lineterminator="\n")
            w.writerow(["id", "ref", "text", "action", "to", "reason", "from", "from_lemma"])
            for k, (act, to) in sorted(rows.items()):
                p = P[k]
                if p["word_id"] not in cuts:
                    w.writerow([k, ref[p["word_id"]], p["text"], act, to, "rule" if p["class"] == "pron" else "model", p["strong"], p["lemma"]])
            w.writerows(cuts[k] for k in sorted(cuts))
        fig[ed] = dict(sorted(n.items()))
        rest = [r for r in rest if r[0] != ed or P[r[1]]["word_id"] not in cuts]
    with open(out / "rest.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, lineterminator="\n")
        w.writerow(["edition", "id", "ref", "text", "strong", "asked", "why", "answer", "context"])
        w.writerows(rest)
    fig["left open"] = dict(collections.Counter(r[6] for r in rest))
    (out / "fixes.json").write_text(json.dumps(fig, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(fig, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("items", "ask", "score", "fixes"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--which", default="controls")
    ap.add_argument("--max-usd", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "items":
        return items(a.out)
    if a.cmd == "ask":
        LC.prompt = prompt
        return LC.ask(a.out, a.which, a.max_usd, a.workers)
    return score(a.out) if a.cmd == "score" else fixes(a.out)


if __name__ == "__main__":
    main()
