"""A lexeme check of Delitzsch's tagged parts (hebrew-nt-source v0.4 heb_mod), 2026-12-03, on lexeme-aligner's report that
the unpointed text's homographs are tagged as another word of the same letters.

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_lexeme_check items --links LINKS.parquet --out DIR
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_lexeme_check ask --out DIR [--which controls|candidates] [--max-usd X] [--workers N]
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_lexeme_check score --out DIR        (the controls)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_lexeme_check fixes --out DIR        (candidates -> fix rows, appended by hand)

The aligner's Greek links only choose what is asked: a content part (noun, verb, adj, or a minted key) whose tagged lexeme
the Septuagint seldom pairs with the linked Greek lemma (share < 0.02 where the Greek lemma has >= 30 Septuagint links).
The decision is made on the Hebrew alone: Opus 5.5 (low effort, the subscription CLI) reads the Delitzsch verse with the
part marked and chooses among the Tanakh lexemes whose letters match the part's (skeleton match, matres lectionis aside),
the tagger's lexeme among them, or names another Tanakh lemma. No Greek word or meaning is in the prompt. The instructions
are Hebrew.

Controls (asked first, to measure): the 35 known errors of heb_mod_part_fixes.tsv with their before-fix lexeme (does the
check find the fix?) and 120 links the Septuagint supports well (share >= 0.3; does the check leave them?).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import json
import random
import re
import unicodedata as ud
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
SRC = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4" / "heb_mod"
BEFORE = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4-before-partfixes" / "heb_mod"
TANAKH = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo" / "words.parquet"
FIXES = HERE / "text_faults" / "heb_mod_part_fixes.tsv"
OPUS_PRICE = (4.0, 20.0)
PER_CALL = 10
FINAL = str.maketrans("ךםןףץ", "כמנפצ")
INSTR = ("לפניך פסוקים מתרגום דליטש לברית החדשה, בכתיב בלי ניקוד. בכל פסוק מסומן חלק של מילה בסוגריים ⟦ ⟧.\n"
         "לכל מופע ניתנת רשימת ערכים מילוניים מן התנ״ך שאותיותיהם מתאימות לחלק המסומן (מספר סטרונג ולמה).\n"
         "קבע לכל מופע, לפי הקשר הפסוק העברי בלבד, איזה ערך מילוני הוא הנכון.\n"
         "ענה בשורה אחת לכל מופע: מספר המופע, נקודתיים, ומספר הסטרונג מן הרשימה.\n"
         "אם אף ערך ברשימה אינו מתאים, כתוב אחרי הנקודתיים: למה= ואת הלמה המנוקדת כפי שהיא כתובה בתנ״ך.\n"
         "אל תוסיף הסברים.")


def cons(s):
    s = ud.normalize("NFD", s or "")
    return "".join(c for c in s if "א" <= c <= "ת").translate(FINAL)


def skel(s):
    c = cons(s)
    return c[0] + c[1:].replace("ו", "").replace("י", "") if c else c


def tanakh_options():
    by_skel = collections.defaultdict(collections.Counter)
    lemma = {}
    by_lemma = collections.defaultdict(collections.Counter)
    for r in pq.read_table(TANAKH, columns=["text", "strong", "lemma", "class"]).to_pylist():
        if not r["strong"] or r["class"] in ("prep", "cj", "art", "om", "rel", "pron"):
            continue
        by_skel[skel(r["text"])][r["strong"]] += 1
        by_skel[skel(r["lemma"])][r["strong"]] += 1
        by_lemma[ud.normalize("NFC", r["lemma"])][r["strong"]] += 1
        lemma.setdefault(r["strong"], collections.Counter())[r["lemma"]] += 1
    return by_skel, {k: v.most_common(1)[0][0] for k, v in lemma.items()}, by_lemma


def verses(src):
    ps = [r for r in pq.read_table(src / "parts.parquet").to_pylist() if r["level"] == 1]
    words = collections.defaultdict(list)
    for r in ps:
        words[r["word_id"]].append(r)
    by_verse = collections.defaultdict(list)
    for w in sorted(words):
        by_verse[w[:12]].append(w)
    return {r["part_id"]: r for r in ps}, words, by_verse


def marked(pid, P, words, by_verse):
    w = P[pid]["word_id"]
    out = []
    for x in by_verse[w[:12]]:
        t = "".join(f"⟦{p['text']}⟧" if p["part_id"] == pid else p["text"] for p in sorted(words[x], key=lambda p: p["n"]))
        out.append(t)
    return " ".join(out)


def make_item(pid, P, words, by_verse, opts, lemma, kind):
    p = P[pid]
    cur = (p["strong"] or "") if not (p["lexeme"] or "").startswith("hbo:new-") else ""
    o = [s for s, _ in opts[skel(p["text"])].most_common(8)]
    if cur and cur not in o:
        o.append(cur)
    return {"id": pid, "kind": kind, "text": p["text"], "current": cur or p["lexeme"], "current_lemma": p["lemma"],
            "options": {s: lemma.get(s, "") for s in o}, "verse": marked(pid, P, words, by_verse)}


def items(links, out):
    opts, lemma, _ = tanakh_options()
    P, words, by_verse = verses(SRC)
    Pb, wb, vb = verses(BEFORE)
    L = pq.read_table(links).to_pylist()
    cand, seen = [], set()
    for r in L:
        p = P.get(r["part_id"])
        if not p or p["lexeme"] != r["hebrew_lexeme"] or r["part_id"] in seen:
            continue
        minted = (p["lexeme"] or "").startswith("hbo:new-")
        if (p["class"] in ("noun", "verb", "adj") or minted) and (r["lxx_greek"] or 0) >= 30 and (r["share"] or 0) < 0.02:
            seen.add(r["part_id"])
            cand.append(make_item(r["part_id"], P, words, by_verse, opts, lemma, "candidate"))
    ctrl = []
    with open(FIXES, encoding="utf-8", newline="") as f:
        for fx in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if fx["action"] == "lexeme" and fx["reason"] == "homograph" and fx["id"] in Pb:
                it = make_item(fx["id"], Pb, wb, vb, opts, lemma, "control_error")
                it["right"] = fx["to"]
                ctrl.append(it)
    rnd = random.Random(20261203)
    good = [r for r in L if (r["share"] or 0) >= 0.3 and (r["lxx_greek"] or 0) >= 30 and r["hebrew_class"] in ("noun", "verb", "adj")
            and r["part_id"] in P and P[r["part_id"]]["lexeme"] == r["hebrew_lexeme"]]
    for r in rnd.sample(good, 120):
        it = make_item(r["part_id"], P, words, by_verse, opts, lemma, "control_good")
        it["right"] = P[r["part_id"]]["strong"]
        ctrl.append(it)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("candidates", cand), ("controls", ctrl)):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    print(f"candidates {len(cand)}, controls {len(ctrl)} ({sum(c['kind'] == 'control_error' for c in ctrl)} known errors)")
    print("candidates with one option only:", sum(len(c["options"]) <= 1 for c in cand))


def prompt(its):
    lines = [INSTR, ""]
    for n, it in enumerate(its, 1):
        lines.append(f"{n}. {it['verse']}")
        lines.append("   " + "; ".join(f"{s} {l}" for s, l in it["options"].items()))
    lines += ["", f"{len(its)} שורות."]
    return "\n".join(lines)


def ask(out, which, max_usd, workers):
    from macula import usability_judge as uj
    its = [json.loads(l) for l in (out / f"{which}.jsonl").read_text(encoding="utf-8").splitlines()]
    af = out / f"{which}_answers.jsonl"
    done = {json.loads(l)["id"] for l in af.read_text(encoding="utf-8").splitlines()} if af.exists() else set()
    spent = sum(json.loads(l)["usd"] for l in af.read_text(encoding="utf-8").splitlines()) if af.exists() else 0.0
    todo = [it for it in its if it["id"] not in done]
    by = collections.defaultdict(list)                    # one call: the same letters and lexeme, up to PER_CALL verses
    for it in todo:
        by[(skel(it["text"]), it["current"])].append(it)
    calls = []
    for v in by.values():
        calls += [v[k:k + PER_CALL] for k in range(0, len(v), PER_CALL)]
    calls.sort(key=len, reverse=True)
    packed, cur = [], []                                  # small groups share a call
    for c in calls:
        if len(cur) + len(c) > PER_CALL and cur:
            packed.append(cur)
            cur = []
        cur += c
    if cur:
        packed.append(cur)
    print(f"[opus] {len(todo)} to ask in {len(packed)} calls, USD {spent:.2f} spent, cap {max_usd:.2f}", flush=True)

    def one(group):
        text, i, o = uj.call_claude_cli(prompt(group))
        got = {}
        for m in re.finditer(r"(?m)^\s*(\d+)\s*[:.)]\s*(.+?)\s*$", text or ""):
            got[int(m.group(1))] = m.group(2)
        usd = round((i * OPUS_PRICE[0] + o * OPUS_PRICE[1]) / 1e6, 6)
        return [{"id": x["id"], "answer": got.get(n), "input_tokens": i, "output_tokens": o, "usd": usd if n == 1 else 0.0}
                for n, x in enumerate(group, 1)]

    with open(af, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for k in range(0, len(packed), workers):
            if spent >= max_usd:
                print(f"[opus] stopped at the cap: USD {spent:.2f}")
                break
            for rs in ex.map(one, packed[k:k + workers]):
                if not rs[0]["input_tokens"]:
                    raise SystemExit("[opus] a call failed; stopped")
                spent += rs[0]["usd"]
                f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rs)
            f.flush()
            if k % (workers * 10) == 0:
                print(f"[opus] {k + workers}/{len(packed)} calls, USD {spent:.2f}", flush=True)
    print(f"[opus] USD {spent:.2f} in all")


def resolve(ans, it, by_lemma):
    """an answer -> (strong or None, how)"""
    if not ans:
        return None, "no answer"
    m = re.match(r"^\s*(\d{4}[a-z]?)\b", ans)
    if m:
        return m.group(1), ("option" if m.group(1) in it["options"] else "number not offered")
    m = re.search(r"למה\s*=\s*(\S+)", ans)
    if m:
        c = by_lemma.get(ud.normalize("NFC", m.group(1).strip("׃.,")))
        return (c.most_common(1)[0][0], "lemma") if c else (None, "lemma not in the Tanakh")
    return None, "unread"


def load(out, which):
    its = {json.loads(l)["id"]: json.loads(l) for l in (out / f"{which}.jsonl").read_text(encoding="utf-8").splitlines()}
    ans = {json.loads(l)["id"]: json.loads(l) for l in (out / f"{which}_answers.jsonl").read_text(encoding="utf-8").splitlines()}
    return its, ans


def score(out):
    _, _, by_lemma = tanakh_options()
    its, ans = load(out, "controls")
    c = collections.Counter()
    miss = []
    for k, it in its.items():
        s, how = resolve((ans.get(k) or {}).get("answer"), it, by_lemma)
        c[(it["kind"], "asked")] += 1
        c[(it["kind"], "right")] += s == it["right"]
        c[(it["kind"], "changed")] += s is not None and s != (it["current"] if not it["current"].startswith("hbo:") else "")
        if s != it["right"]:
            miss.append((it["kind"], it["verse"][:80], it["current_lemma"], it["right"], s, how))
    res = {f"{a} {b}": v for (a, b), v in sorted(c.items())}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    for m in miss:
        print(*m, sep=" | ")
    (out / "controls_score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def fixes(out):
    _, lemma, by_lemma = tanakh_options()
    its, ans = load(out, "candidates")
    rows, c = [], collections.Counter()
    for k, it in its.items():
        s, how = resolve((ans.get(k) or {}).get("answer"), it, by_lemma)
        c[how] += 1
        cur = it["current"] if not it["current"].startswith("hbo:") else ""
        if s is None or s == cur:
            c["kept"] += s is not None
            continue
        if how == "number not offered" and s not in lemma:
            c["number not in the Tanakh"] += 1
            continue
        c["changed"] += 1
        rows.append({"id": k, "text": it["text"], "from": it["current"], "from_lemma": it["current_lemma"], "to": s,
                     "to_lemma": lemma.get(s, ""), "how": how, "verse": it["verse"]})
    with open(out / "fixes.tsv", "w", encoding="utf-8") as f:
        f.write("id\ttext\tfrom\tfrom_lemma\tto\tto_lemma\thow\tverse\n")
        f.writelines("\t".join(str(r[x]) for x in ("id", "text", "from", "from_lemma", "to", "to_lemma", "how", "verse")) + "\n" for r in rows)
    print(dict(c))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("items", "ask", "score", "fixes"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--links", type=Path)
    ap.add_argument("--which", default="controls")
    ap.add_argument("--max-usd", type=float, default=5.0)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "items":
        return items(a.links, a.out)
    if a.cmd == "ask":
        return ask(a.out, a.which, a.max_usd, a.workers)
    return score(a.out) if a.cmd == "score" else fixes(a.out)


if __name__ == "__main__":
    main()
