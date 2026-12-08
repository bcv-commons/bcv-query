"""Concept codes on the Hebrew New Testaments' contested words, read from the Hebrew (make-tanakh-research's ask 3, 2026-12-03).

    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_hebrew_concepts pilot-items [--n 300]
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_hebrew_concepts ask --items FILE --answers FILE --max-usd N      (Jev; key in env)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_hebrew_concepts opus --items FILE --jev FILE --answers FILE --max-usd N   (Opus where Jev < 0.8)
    cd datasets && ../shoresh/.venv/bin/python -m macula.nt_hebrew_concepts pilot-score --items FILE --answers FILE [--opus FILE]

The concepts are those of hebrew-word-concepts-model v0.6 (`H<strong>.<n>`, the Tanakh's contested content words). The Tanakh
run showed the labeller English definitions; the user allowed that once only (2026-11-17: future concept labelling must not
depend on English descriptions). Here a concept is shown by Hebrew evidence alone: EXAMPLES Tanakh occurrences already
labelled with it (the verse around the word, the word marked). No Greek word is shown (research, 2026-12-03: a Greek
lemma naming a concept is meaning carried by a Greek word). The labeller reads the Hebrew verse and picks the concept whose
occurrences match, or none.

Output layout (user + research, 2026-12-03): the labels table (part_id, concept, confidence, labeller) holds no Greek. The
Septuagint check (does the Greek NT word the aligner links to the part match a Greek word the Septuagint uses for the chosen
concept: agrees / disagrees / no data) goes in its own file, septuagint_check.parquet, keyed by part_id; research's tools do
not read it.

pilot-items: N Tanakh tokens with a known label (seeded), their own verse left out of the examples, to measure the design
against the Tanakh's labels before any New Testament call. Written to data/nt-hebrew-concepts/pilot/.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import sys
import time
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
CON = HERE / "data" / "bridge-corpus" / "inputs" / "hebrew-word-concepts-model@v0.6" / "data"
TANAKH = HERE / "data" / "releases-2026-12-02" / "tanakh-analysis-v0.3" / "hbo" / "words.parquet"
OUT = HERE / "data" / "nt-hebrew-concepts"
SEED = 20261203
EXAMPLES = 3
WINDOW = 6
INSTR = ("The word marked ⟦ ⟧ in the Hebrew verse is a form of the Hebrew lexeme Strong {strong}. Each choice is one meaning of "
         "this lexeme, shown by verses of the Hebrew Bible where the lexeme has that meaning (the word marked ⟦ ⟧). Which meaning does the marked word have in this verse? Choose exactly one; choose the "
         "last choice if none fits.")
NONE = "none of these meanings"


def norm(s):
    return (s or "").rstrip("abcdefg").lstrip("0") or "0"


def tanakh_verses():
    """{macula_id: (verse key, word index)}, {verse key: [words]} from tanakh-analysis (one word per i)"""
    where, verse = {}, collections.defaultdict(dict)
    for r in pq.read_table(TANAKH, columns=["book", "chapter", "verse", "i", "word", "macula_id"]).to_pylist():
        k = (r["book"], r["chapter"], r["verse"])
        verse[k][r["i"]] = r["word"]
        where[r["macula_id"]] = (k, r["i"])
    return where, {k: [v[i] for i in sorted(v)] for k, v in verse.items()}, {k: sorted(v) for k, v in verse.items()}


def snippet(words, idx, at):
    j = idx.index(at)
    lo, hi = max(0, j - WINDOW), min(len(words), j + WINDOW + 1)
    return ("… " if lo else "") + " ".join(f"⟦{w}⟧" if k == j else w for k, w in enumerate(words[lo:hi], start=lo)) + (" …" if hi < len(words) else "")


def concept_tables():
    concepts = collections.defaultdict(list)
    for r in pq.read_table(CON / "concepts.parquet").to_pylist():
        concepts[norm(r["strong"])].append(r["code"])
    tokens = pq.read_table(CON / "tokens.parquet", columns=["key", "concept"]).to_pylist()
    return concepts, tokens


def criteria(inv, examples_of, skip_verse, where, words, idx, rnd):
    """skip_verse: one verse key, or a set of them (a group's verses)"""
    skip = skip_verse if isinstance(skip_verse, set) else {skip_verse}
    """{c<n>: Hebrew examples} for the concepts with at least one example outside skip_verse"""
    shown, crit = [], {}
    for c in inv:
        ex = [k for k in examples_of.get(c, []) if where[k][0] not in skip]
        if not ex:
            continue
        pick, seen = [], set()
        for k in rnd.sample(ex, min(len(ex), 4 * EXAMPLES)):
            if where[k][0] not in seen:
                seen.add(where[k][0])
                pick.append(k)
            if len(pick) == EXAMPLES:
                break
        shown.append(c)
        crit[f"c{len(shown)}"] = " | ".join(f"{' '.join(map(str, where[k][0]))}: {snippet(words[where[k][0]], idx[where[k][0]], where[k][1])}"
                                          for k in pick)
    crit[f"c{len(shown) + 1}"] = NONE
    return shown, crit


def pilot_items(n):
    concepts, tokens = concept_tables()
    where, words, idx = tanakh_verses()
    strong_of = {r["macula_id"]: norm(r["strong"]) for r in pq.read_table(TANAKH, columns=["macula_id", "strong"]).to_pylist()}
    examples_of = collections.defaultdict(list)
    for t in tokens:
        if t["concept"]:
            examples_of[t["concept"]].append(t["key"])
    rnd = random.Random(SEED)
    pool = [t for t in tokens if t["concept"] and len(concepts.get(strong_of.get(t["key"]), [])) > 1]
    items = []
    for t in rnd.sample(pool, n):
        s = strong_of[t["key"]]
        vk, at = where[t["key"]]
        inv = sorted(concepts[s], key=lambda c: int(c.split(".")[1]))
        random.Random(f"{SEED} {s}").shuffle(inv)
        shown, crit = criteria(inv, examples_of, vk, where, words, idx, random.Random(f"{SEED} {t['key']}"))
        items.append({"id": t["key"], "strong": s, "inventory": shown, "gold": t["concept"],
                      "state": {"hebrew_verse": f"{' '.join(map(str, vk))}: " + " ".join(f"⟦{w}⟧" if i == at else w for i, w in zip(idx[vk], words[vk]))},
                      "question": {"type": "choice", "criteria": crit, "instructions": INSTR.format(strong=s)}})
    d = OUT / "pilot"
    d.mkdir(parents=True, exist_ok=True)
    (d / "items.jsonl").write_text("".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items), encoding="utf-8")
    c = collections.Counter(len(it["inventory"]) for it in items)
    print(f"{len(items)} items -> {d / 'items.jsonl'}; choices per item {sorted(c.items())}; gold not shown "
          f"{sum(it['gold'] not in it['inventory'] for it in items)}")


def group_pilot_items(lemmas, per):
    """`lemmas` contested Strong's numbers (seeded, weighted by tokens) x `per` labelled tokens each, in distinct verses; the
    examples shown leave out all the group's verses, and the group shares one choice list (as an NT group of one lemma would)"""
    concepts, tokens = concept_tables()
    where, words, idx = tanakh_verses()
    strong_of = {r["macula_id"]: norm(r["strong"]) for r in pq.read_table(TANAKH, columns=["macula_id", "strong"]).to_pylist()}
    examples_of, by_strong = collections.defaultdict(list), collections.defaultdict(list)
    for t in tokens:
        if t["concept"]:
            examples_of[t["concept"]].append(t["key"])
            s = strong_of.get(t["key"])
            if len(concepts.get(s, [])) > 1:
                by_strong[s].append(t)
    rnd = random.Random(SEED + 1)
    pool = [s for s, ts in by_strong.items() if len({where[t["key"]][0] for t in ts}) >= 4 * per]
    pick = []
    while len(pick) < lemmas:
        s = rnd.choices(pool, weights=[len(by_strong[x]) for x in pool])[0]
        if s not in pick:
            pick.append(s)
    items = []
    for s in pick:
        chosen_t, seen = [], set()
        for t in rnd.sample(by_strong[s], len(by_strong[s])):
            if where[t["key"]][0] not in seen:
                seen.add(where[t["key"]][0]); chosen_t.append(t)
            if len(chosen_t) == per:
                break
        inv = sorted(concepts[s], key=lambda c: int(c.split(".")[1]))
        random.Random(f"{SEED} {s}").shuffle(inv)
        shown, crit = criteria(inv, examples_of, seen, where, words, idx, random.Random(f"{SEED} group {s}"))
        for t in chosen_t:
            vk, at = where[t["key"]]
            items.append({"id": t["key"], "strong": s, "group": s, "inventory": shown, "gold": t["concept"],
                          "state": {"hebrew_verse": f"{' '.join(map(str, vk))}: " + " ".join(f"⟦{w}⟧" if i == at else w for i, w in zip(idx[vk], words[vk]))},
                          "question": {"type": "choice", "criteria": crit, "instructions": INSTR.format(strong=s)}})
    d = OUT / "pilot-grouped"
    d.mkdir(parents=True, exist_ok=True)
    (d / "items.jsonl").write_text("".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items), encoding="utf-8")
    print(f"{len(items)} items in {len(pick)} groups -> {d / 'items.jsonl'}; gold not shown {sum(it['gold'] not in it['inventory'] for it in items)}")


SOURCE = HERE / "data" / "releases-2026-12-03" / "hebrew-nt-source-v0.4"
CONTENT = {"noun", "verb", "adj", "adv"}
DOMINANT = 0.9


def copied_labels(src_ed):
    """(Greek verse, Strong's number) -> concept, from another edition's labels.parquet, where that edition gives every part
    of the lemma in the verse one concept (both editions translate the same Greek verse; the verse key is the shared
    numbering, `greek_verses`, no Greek word)"""
    lab = {r["part_id"]: r for r in pq.read_table(OUT / src_ed / "labels.parquet").to_pylist()}
    ws = {w["id"]: w["greek_verses"] for w in pq.read_table(SOURCE / src_ed / "words.parquet", columns=["id", "greek_verses"]).to_pylist()}
    got = collections.defaultdict(collections.Counter)
    for r in pq.read_table(SOURCE / src_ed / "parts.parquet", columns=["part_id", "word_id", "level", "strong"]).to_pylist():
        if r["level"] == 1 and r["part_id"] in lab and lab[r["part_id"]]["concept"]:
            got[(ws[r["word_id"]], norm(r["strong"]))][lab[r["part_id"]]["concept"]] += 1
    return {k: next(iter(c)) for k, c in got.items() if len(c) == 1}


def nt_items(ed, copy_from=None):
    """the level-1 content parts of one edition whose Strong's number has two or more Tanakh concepts. A part whose lemma's
    top concept holds >= DOMINANT of the Tanakh's labelled tokens takes it free (free.jsonl: labeller `dominant`, confidence
    = that share); the others become items (items.jsonl), one choice list per Strong's number, so an item's `group` lets
    Opus read up to N occurrences of one lemma in a call. The examples are Tanakh verses (no New Testament verse is among
    them, so none needs leaving out)."""
    concepts, tokens = concept_tables()
    where, words, idx = tanakh_verses()
    strong_of = {r["macula_id"]: norm(r["strong"]) for r in pq.read_table(TANAKH, columns=["macula_id", "strong"]).to_pylist()}
    examples_of, per = collections.defaultdict(list), collections.defaultdict(collections.Counter)
    for t in tokens:
        if t["concept"]:
            examples_of[t["concept"]].append(t["key"])
            per[strong_of.get(t["key"])][t["concept"]] += 1
    ws = pq.read_table(SOURCE / ed / "words.parquet", columns=["id", "book", "chapter", "verse", "position", "surface", "greek_verses"]).to_pylist()
    copied = copied_labels(copy_from) if copy_from else {}
    verse = collections.defaultdict(list)
    for w in ws:
        verse[(w["book"], w["chapter"], w["verse"])].append(w)
    word = {w["id"]: w for w in ws}
    crit_of = {}
    items, free, copy_items, n = [], [], [], collections.Counter()
    for r in pq.read_table(SOURCE / ed / "parts.parquet").to_pylist():
        if r["level"] != 1 or r["class"] not in CONTENT:
            continue
        n["content parts"] += 1
        st = norm(r["strong"]) if r["strong"] else None
        if not st or len(concepts.get(st, [])) < 2:
            n["no concept split (one sense or no Tanakh lemma)"] += 1
            continue
        top, k = per[st].most_common(1)[0] if per[st] else (None, 0)
        tot = sum(per[st].values())
        if top and k / tot >= DOMINANT:
            free.append({"part_id": r["part_id"], "concept": top, "confidence": round(k / tot, 3), "labeller": "dominant"})
            n["free: dominant concept"] += 1
            continue
        ck = (word[r["word_id"]]["greek_verses"], st)
        if st not in crit_of:
            inv = sorted(concepts[st], key=lambda c: int(c.split(".")[1]))
            random.Random(f"{SEED} {st}").shuffle(inv)
            crit_of[st] = criteria(inv, examples_of, set(), where, words, idx, random.Random(f"{SEED} nt {st}"))
        shown, crit = crit_of[st]
        w = word[r["word_id"]]
        vs = sorted(verse[(w["book"], w["chapter"], w["verse"])], key=lambda x: x["position"])
        text = " ".join(f"⟦{x['surface']}⟧" if x["id"] == w["id"] else x["surface"] for x in vs)
        it = {"id": r["part_id"], "strong": st, "group": st, "inventory": shown,
              "state": {"hebrew_verse": f"{w['book']} {w['chapter']} {w['verse']}: {text}"},
              "question": {"type": "choice", "criteria": crit, "instructions": INSTR.format(strong=st)}}
        if ck in copied:
            free.append({"part_id": r["part_id"], "concept": copied[ck], "confidence": None, "labeller": f"copied_{copy_from}"})
            copy_items.append({**it, "gold": copied[ck]})
            n[f"free: copied from {copy_from}"] += 1
            continue
        items.append(it)
        n["model items"] += 1
    d = OUT / ed
    d.mkdir(parents=True, exist_ok=True)
    (d / "items.jsonl").write_text("".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items), encoding="utf-8")
    (d / "free.jsonl").write_text("".join(json.dumps(x) + "\n" for x in free), encoding="utf-8")
    if copy_items:                           # a seeded sample for Opus to label blind: how often the copy is right
        sample = random.Random(SEED).sample(copy_items, min(300, len(copy_items)))
        (d / "copy_check_items.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in sample), encoding="utf-8")
    print(ed, dict(n), "lemmas", len(crit_of))


def ask(items_f, answers_f, max_usd, model, price_in, price_out, workers=1):
    import concurrent.futures
    items = [json.loads(l) for l in items_f.read_text(encoding="utf-8").splitlines()]
    done = {json.loads(l)["id"] for l in answers_f.read_text(encoding="utf-8").splitlines()} if answers_f.exists() else set()
    todo = [it for it in items if it["id"] not in done]
    spent, n, usage = 0.0, 0, collections.Counter()

    def one(it):
        body = json.dumps({"model": model, "state": it["state"], "questions": {"concept": it["question"]}}).encode("utf-8")
        req = urllib.request.Request("https://api.typesafe.ai/v1/systemone", data=body, method="POST",
                                     headers={"Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"], "Content-Type": "application/json"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return it, json.load(r)
            except Exception as e:  # noqa: BLE001
                if attempt == 4:
                    raise
                print("retry", attempt, e, file=sys.stderr)
                time.sleep(3 * (attempt + 1))

    print(f"[jev] {len(todo)} to ask, {workers} at a time, cap USD {max_usd:.2f}", flush=True)
    with open(answers_f, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(workers) as ex:
        step = max(workers * 4, 1)
        for k in range(0, len(todo), step):
            if spent >= max_usd:
                print(f"stopped at the cap: USD {spent:.2f}")
                break
            for it, res in ex.map(one, todo[k:k + step]):
                u = res.get("usage", {})
                usage.update({kk: v for kk, v in u.items() if isinstance(v, (int, float))})
                spent += u.get("input_tokens", 0) / 1e6 * price_in + u.get("output_tokens", 0) / 1e6 * price_out
                a = res["answers"]["concept"]
                f.write(json.dumps({"id": it["id"], "model": res.get("model"), "choice": a.get("choice"),
                                    "probabilities": a.get("probabilities")}, ensure_ascii=False) + "\n")
                n += 1
            f.flush()
            if n % 2000 < step:
                print(n, f"USD {spent:.2f}", flush=True, file=sys.stderr)
    print(f"asked {n}, USD {spent:.2f} at the stated price, usage {dict(usage)}")


OPUS_MODEL = "claude-opus-5-5"
OPUS_PRICE = (4.0, 20.0)                 # USD per million input / output tokens, as the Tanakh and Greek runs counted


def opus_prompt(it):
    lines = [it["question"]["instructions"], "", "Hebrew verse:", it["state"]["hebrew_verse"], "", "Choices:"]
    lines += [f"{k}: {v}" for k, v in it["question"]["criteria"].items()]
    lines += ["", "Answer with the choice's name only (for example c2)."]
    return "\n".join(lines)


def opus_group_prompt(its):
    it = its[0]
    lines = [it["question"]["instructions"].replace("The word marked ⟦ ⟧ in the Hebrew verse is",
                                                    "In each numbered Hebrew verse below, the word marked ⟦ ⟧ is"), "",
             "Choices:"] + [f"{k}: {v}" for k, v in it["question"]["criteria"].items()] + ["", "Hebrew verses:"]
    lines += [f"{n}. {x['state']['hebrew_verse']}" for n, x in enumerate(its, 1)]
    lines += ["", f"Answer with one line per verse, {len(its)} lines, each the verse's number and the choice's name only "
                  "(for example: 1: c2)."]
    return "\n".join(lines)


def opus(items_f, jev_f, answers_f, max_usd, workers, sure=0.8, group=0, keep_jev_sure=None):
    """Opus 5.5 (low effort, the `claude` command, as label_greek_nt_concepts) on the items Jev answered below `sure`"""
    import concurrent.futures
    import re
    from macula import usability_judge as uj
    uj.MODELS["claude-cli"] = OPUS_MODEL
    items = {json.loads(l)["id"]: json.loads(l) for l in items_f.read_text(encoding="utf-8").splitlines()}
    todo = []
    if jev_f is None:                        # Opus alone (2026-12-03: 0.867 on the grouped pilot, Jev + Opus 0.817)
        todo = list(items.values())
        if keep_jev_sure is not None:        # leave out the items Jev already answered at >= sure (they keep Jev's label)
            js = set()
            for l in keep_jev_sure.read_text(encoding="utf-8").splitlines():
                a = json.loads(l)
                _, p = chosen(items[a["id"]], a)
                if p is not None and p >= sure:
                    js.add(a["id"])
            todo = [it for it in todo if it["id"] not in js]
    else:
        for l in jev_f.read_text(encoding="utf-8").splitlines():
            a = json.loads(l)
            _, p = chosen(items[a["id"]], a)
            if p is None or p < sure:            # unsure (and unanswered) items go to Opus
                todo.append(items[a["id"]])
    done = {json.loads(l)["id"] for l in answers_f.read_text(encoding="utf-8").splitlines()} if answers_f.exists() else set()
    spent = sum(json.loads(l)["usd"] for l in answers_f.read_text(encoding="utf-8").splitlines()) if answers_f.exists() else 0.0
    todo = [it for it in todo if it["id"] not in done]
    print(f"[opus] {len(todo)} to ask, USD {spent:.2f} spent so far, cap {max_usd:.2f}", flush=True)

    def one_group(its):
        text, i, o = uj.call_claude_cli(opus_group_prompt(its))
        got = {int(m.group(1)): f"c{m.group(2)}" for m in re.finditer(r"(?m)^\s*(\d+)\s*[:.)-]\s*c(\d+)\b", text or "")}
        usd = round((i * OPUS_PRICE[0] + o * OPUS_PRICE[1]) / 1e6, 6)
        return [{"id": x["id"], "choice": got.get(n), "input_tokens": i, "output_tokens": o, "usd": usd if n == 1 else 0.0,
                 "group_size": len(its)} for n, x in enumerate(its, 1)]

    if group:
        by = collections.defaultdict(list)
        for it in todo:
            by[(it.get("group") or it["strong"], json.dumps(it["question"]["criteria"], ensure_ascii=False))].append(it)
        calls = [v[k:k + group] for v in by.values() for k in range(0, len(v), group)]
        print(f"[opus] {len(calls)} grouped calls", flush=True)
        with open(answers_f, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(workers) as ex:
            for k in range(0, len(calls), workers):
                if spent >= max_usd:
                    print(f"[opus] stopped at the cap: USD {spent:.2f}")
                    break
                for rs in ex.map(one_group, calls[k:k + workers]):
                    if not rs[0]["input_tokens"]:
                        raise SystemExit("[opus] a call failed; stopped")
                    spent += rs[0]["usd"]
                    for r in rs:
                        f.write(json.dumps(r) + "\n")
                f.flush()
        print(f"[opus] USD {spent:.2f} in all")
        return

    def one(it):
        text, i, o = uj.call_claude_cli(opus_prompt(it))
        m = re.search(r"\bc(\d+)\b", text or "")
        return {"id": it["id"], "choice": f"c{m.group(1)}" if m else None, "input_tokens": i, "output_tokens": o,
                "usd": round((i * OPUS_PRICE[0] + o * OPUS_PRICE[1]) / 1e6, 6)}

    with open(answers_f, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for k in range(0, len(todo), workers):
            if spent >= max_usd:
                print(f"[opus] stopped at the cap: USD {spent:.2f}")
                break
            for r in ex.map(one, todo[k:k + workers]):
                if not r["input_tokens"]:
                    raise SystemExit("[opus] a call failed; stopped")
                spent += r["usd"]
                f.write(json.dumps(r) + "\n")
            f.flush()
    print(f"[opus] USD {spent:.2f} in all")


def chosen(it, a):
    ch = str(a.get("choice") or "")
    k = int(ch[1:]) if ch[1:].isdigit() else 0
    p = (a.get("probabilities") or {}).get(ch)
    return (it["inventory"][k - 1] if 1 <= k <= len(it["inventory"]) else ""), p


def pilot_score(items_f, answers_f, opus_f=None, sure_at=0.8):
    items = {json.loads(l)["id"]: json.loads(l) for l in items_f.read_text(encoding="utf-8").splitlines()}
    c = collections.Counter()
    op = {}
    if opus_f is not None and opus_f.exists():
        op = {json.loads(l)["id"]: json.loads(l) for l in opus_f.read_text(encoding="utf-8").splitlines()}
    for l in answers_f.read_text(encoding="utf-8").splitlines():
        a = json.loads(l)
        it = items[a["id"]]
        got, p = chosen(it, a)
        sure = p is not None and p >= sure_at
        c["n"] += 1
        c["right"] += got == it["gold"]
        c["sure"] += sure
        c["sure right"] += sure and got == it["gold"]
        c["none chosen"] += got == ""
        if op:
            fin = chosen(it, op[a["id"]])[0] if (not sure and a["id"] in op) else got
            c["opus asked"] += a["id"] in op
            c["opus right"] += a["id"] in op and chosen(it, op[a["id"]])[0] == it["gold"]
            c["jev+opus right"] += fin == it["gold"]
    print(dict(c), f"agreement {c['right'] / max(c['n'], 1):.3f}; where p >= 0.8: {c['sure right'] / max(c['sure'], 1):.3f} on {c['sure']}")
    if op:
        print(f"opus on Jev's unsure: {c['opus right'] / max(c['opus asked'], 1):.3f} on {c['opus asked']}; "
              f"Jev + Opus: {c['jev+opus right'] / max(c['n'], 1):.3f}")


ANALYSIS = HERE / "data" / "releases-2026-12-02" / "hebrew-nt-analysis-v0.17"
LINKS = HERE / "data" / "hebrew-nt-bridge"
MIN_SHARE = 0.05          # a Septuagint Greek word counts for a concept when it renders >= 5% of the concept's tokens


def build(ed, sure_at, opus_share, opus_alone_share=0.867, copy_share=None, jev_sure_share=0.949):
    """labels.parquet: part_id, concept (null = `none of these`), confidence, confidence_basis, labeller.
       dominant  the lemma's top Tanakh concept (>= DOMINANT of its tokens); confidence = that share (tanakh_share)
       jev       Jev at >= sure_at, or below it where Opus gave no answer; confidence = Jev's own probability (jev_probability)
       opus      where Jev was sure, Opus asked again (opus_on_jev_sure.jsonl): confidence = Opus alone's share on the grouped
                 pilot's Jev-sure items, 0.949 (pilot_share_jev_sure);
                 Opus where Jev was below sure_at; confidence = the pilots' share right of Opus on such items (pilot_share);
                 Opus on an item Jev never read (TypeSafe credit ran out, 2026-12-03): the grouped pilot's share of Opus
                 alone, 0.867 (pilot_share)
    septuagint_check.parquet (apart: it compares Greek words; research's tools do not read it): part_id, check
       (agrees: a Greek New Testament word the aligner links to the part is one the Septuagint uses for the chosen concept;
       other_concept: it is one the Septuagint uses only for another concept of the lemma; no_septuagint_word: neither;
       no_link), other_concepts."""
    import pyarrow as pa
    d = OUT / ed
    items = {json.loads(l)["id"]: json.loads(l) for l in (d / "items.jsonl").read_text(encoding="utf-8").splitlines()}
    jev = {}
    if (d / "jev_answers.jsonl").exists():
        jev = {json.loads(l)["id"]: json.loads(l) for l in (d / "jev_answers.jsonl").read_text(encoding="utf-8").splitlines()}
    resure = {}                              # Opus asked again on the items Jev was sure of (research, 2026-12-03)
    if (d / "opus_on_jev_sure.jsonl").exists():
        resure = {json.loads(l)["id"]: json.loads(l) for l in (d / "opus_on_jev_sure.jsonl").read_text(encoding="utf-8").splitlines()}
    op = {}
    if (d / "opus_answers.jsonl").exists():
        op = {json.loads(l)["id"]: json.loads(l) for l in (d / "opus_answers.jsonl").read_text(encoding="utf-8").splitlines()}
    rows, n = [], collections.Counter()
    for l in (d / "free.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(l)
        rows.append({"part_id": x["part_id"], "concept": x["concept"], "confidence": x["confidence"] if x["labeller"] == "dominant" else copy_share,
                     "confidence_basis": "tanakh_share" if x["labeller"] == "dominant" else "copy_check", "labeller": x["labeller"]})
        n[x["labeller"]] += 1
    for pid, it in items.items():
        if pid not in jev:
            if op.get(pid, {}).get("choice"):
                rows.append({"part_id": pid, "concept": chosen(it, op[pid])[0] or None, "confidence": opus_alone_share,
                             "confidence_basis": "pilot_share", "labeller": "opus"})
                n["opus (alone)"] += 1
            else:
                n["not asked"] += 1
            continue
        got, p = chosen(it, jev[pid])
        if p is not None and p >= sure_at and resure.get(pid, {}).get("choice"):
            rows.append({"part_id": pid, "concept": chosen(it, resure[pid])[0] or None, "confidence": jev_sure_share,
                         "confidence_basis": "pilot_share_jev_sure", "labeller": "opus"})
            n["opus (asked again where Jev was sure)"] += 1
            continue
        if (p is None or p < sure_at) and op.get(pid, {}).get("choice"):
            got = chosen(it, op[pid])[0]
            rows.append({"part_id": pid, "concept": got or None, "confidence": opus_share, "confidence_basis": "pilot_share", "labeller": "opus"})
            n["opus"] += 1
        else:
            rows.append({"part_id": pid, "concept": got or None, "confidence": p, "confidence_basis": "jev_probability", "labeller": "jev"})
            n["jev sure" if p is not None and p >= sure_at else "jev unsure (no Opus answer)"] += 1
    pq.write_table(pa.Table.from_pylist(rows), d / "labels.parquet", compression="zstd")
    # the Septuagint check, kept apart
    cg = collections.defaultdict(set)
    for r in pq.read_table(CON / "concept_greek.parquet").to_pylist():
        if r["share_in_concept"] >= MIN_SHARE:
            cg[r["concept"]].add(str(r["greek_strong"]).lstrip("0"))
    aw = pq.read_table(ANALYSIS / ed / "words.parquet")
    if "part_id" in aw.column_names:
        pid_of = {(r["book"], r["chapter"], r["verse"], r["i"], r["part"]): r["part_id"] for r in
                  aw.select(["book", "chapter", "verse", "i", "part", "part_id"]).to_pylist()}
    else:                                    # heb_mod: the analysis has old ids only; hebrew-nt-source's id_map gives the new
        import csv
        from macula.vector_keys import wid, PREFIX
        new = {}
        with open(SOURCE / ed / "id_map.tsv", encoding="utf-8", newline="") as f:
            for m in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if m["new_ids"]:
                    new[m["old_id"]] = m["new_ids"].split()[0]
        pid_of = {}
        for r in aw.select(["book", "chapter", "verse", "i", "part"]).to_pylist():
            o = wid(PREFIX[ed], r["book"], r["chapter"], r["verse"], r["i"]) + str(r["part"] + 1)
            if o in new:
                pid_of[(r["book"], r["chapter"], r["verse"], r["i"], r["part"])] = new[o]
    linked = collections.defaultdict(set)
    for r in pq.read_table(LINKS / ed / "links.parquet", columns=["greek_strong", "book", "chapter", "verse", "i", "part"]).to_pylist():
        pid = pid_of.get((r["book"], r["chapter"], r["verse"], r["i"], r["part"]))
        if pid and r["greek_strong"]:
            linked[pid].add(r["greek_strong"].lstrip("G").lstrip("0"))
    concepts, _ = concept_tables()
    chk = []
    c2 = collections.Counter()
    for r in rows:
        if not r["concept"]:
            continue
        g = linked.get(r["part_id"])
        lemma = r["concept"].rsplit(".", 1)[0].lstrip("H")
        others = [c for c in concepts.get(lemma, []) if c != r["concept"] and g and g & cg.get(c, set())]
        if not g:
            v = "no_link"
        elif g & cg.get(r["concept"], set()):
            v = "agrees"
        elif others:
            v = "other_concept"
        else:
            v = "no_septuagint_word"
        c2[(r["labeller"], v)] += 1
        chk.append({"part_id": r["part_id"], "check": v, "other_concepts": " ".join(others) if v == "other_concept" else None})
    pq.write_table(pa.Table.from_pylist(chk), d / "septuagint_check.parquet", compression="zstd")
    rep = {"labels": dict(n), "septuagint_check": {f"{a} {b}": k for (a, b), k in sorted(c2.items())},
           "sure_at": sure_at, "opus_share": opus_share, "min_share": MIN_SHARE}
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pilot-items")
    p.add_argument("--n", type=int, default=300)
    o = sub.add_parser("opus")
    o.add_argument("--items", type=Path, required=True)
    o.add_argument("--jev", type=Path, help="Jev's answers: Opus reads only the items Jev is unsure of; omit for Opus on every item")
    o.add_argument("--answers", type=Path, required=True)
    o.add_argument("--max-usd", type=float, required=True)
    o.add_argument("--workers", type=int, default=4)
    o.add_argument("--sure", type=float, default=0.8)
    o.add_argument("--keep-jev-sure", type=Path, help="with no --jev: Jev's answers; items Jev is sure of are not asked")
    o.add_argument("--group", type=int, default=0, help="up to N items of one lemma per call (0: one item per call)")
    bd = sub.add_parser("build")
    bd.add_argument("--edition", required=True)
    bd.add_argument("--sure", type=float, default=0.7)
    bd.add_argument("--opus-share", type=float, default=0.765, help="Opus right on Jev's unsure in the two pilots (235 of 307)")
    bd.add_argument("--opus-alone-share", type=float, default=0.867, help="Opus alone on the grouped pilot (156 of 180)")
    bd.add_argument("--copy-share", type=float, help="copied rows: the share Opus agrees with on a checked sample (copy-check)")
    ni = sub.add_parser("nt-items")
    ni.add_argument("--edition", required=True)
    ni.add_argument("--copy-from", help="another edition with labels.parquet: same Strong's number in the same verse, one concept there")
    gp = sub.add_parser("group-pilot-items")
    gp.add_argument("--lemmas", type=int, default=15)
    gp.add_argument("--per", type=int, default=12)
    for name in ("ask", "pilot-score"):
        q = sub.add_parser(name)
        q.add_argument("--items", type=Path, required=True)
        q.add_argument("--answers", type=Path, required=True)
        if name == "pilot-score":
            q.add_argument("--opus", type=Path)
            q.add_argument("--sure", type=float, default=0.8)
        if name == "ask":
            q.add_argument("--max-usd", type=float, required=True)
            q.add_argument("--model", default="jev-latest")
            q.add_argument("--price-in", type=float, default=0.04)
            q.add_argument("--price-out", type=float, default=0.15)
            q.add_argument("--workers", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "pilot-items":
        pilot_items(a.n)
    elif a.cmd == "ask":
        ask(a.items, a.answers, a.max_usd, a.model, a.price_in, a.price_out, a.workers)
    elif a.cmd == "opus":
        opus(a.items, a.jev, a.answers, a.max_usd, a.workers, a.sure, a.group, a.keep_jev_sure)
    elif a.cmd == "build":
        build(a.edition, a.sure, a.opus_share, a.opus_alone_share, a.copy_share)
    elif a.cmd == "nt-items":
        nt_items(a.edition, a.copy_from)
    elif a.cmd == "group-pilot-items":
        group_pilot_items(a.lemmas, a.per)
    else:
        pilot_score(a.items, a.answers, a.opus, a.sure)


if __name__ == "__main__":
    main()
