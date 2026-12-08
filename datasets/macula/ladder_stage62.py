"""Stage 62 of the Hebrew ladder: the English aid (SPEC-ladder 10).

`--prepare` writes the input of the session per chapter into cache/english/input/<portion>/<BOOK>-<ch>.txt: per verse
the step-4 (real) `point` line, then each lower step's `point` line only where it differs from the step above (`changed`).
The session (the translator, model claude-opus-5-5) writes one answer file per chapter (`v<TAB>step<TAB>English`);
`--ingest FILE...` checks each against the input and merges it into english/raw/<portion>.tsv (key, step, text).
`--check [--spend USD]` checks the raw files whole and writes english/english_model.parquet, english/README.md, and
extends sources.json, categories.toml and build.json. Nothing English is written anywhere else.

Four steps since SPEC-ladder 0.2 (2026-11-24). The raw files keep the numbering the stage 62 session wrote in, the five
steps of SPEC-ladder 0.1 (`raw_step`). Rule RN (SPEC-ladder 10.2) maps them: step 1 <- raw 1, 2 <- raw 2, 3 <- raw 3,
else raw 4 (old step 4 had the same Hebrew where old step 3 pointed to it), 4 <- raw 5. A raw row of old step 4 that no
step takes is dropped (counted). `--ingest` writes new answers in the raw numbering (step 4 as raw 5).

Rule EN-STALE (2026-11-25, after the rule mends of OPEN-ladder F.1): a raw text is used only where the Hebrew the
session translated (its line in cache/english/input) equals the step's `point` line now. A wanted (verse, step) with no
such text gets a row with `text_model` "" and `aid` false (untranslated: a later session fills it through `--prepare`,
`--ingest`); raw rows no step uses are kept in the raw files and counted (old step 4, Hebrew changed, no longer wanted).
"""
import collections, hashlib, json, re
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PORTIONS = ["JON", "PSA1-41", "ISA40-55", "RUT", "GEN22-25"]
STEP1 = {"JON", "PSA1-41", "ISA40-55"}
MODEL = "claude-opus-5-5"
DATE = "2026-11-24"
CREDIT = ("English aid by the model claude-opus-5-5 (the stage 62 session of the Hebrew ladder pilot 1, 2026-11), "
          "translated from the Hebrew of each step only, with no English Bible; an aid beside the Hebrew, not a "
          "translation of record; no human check.")
CODE62 = ["datasets/macula/build_ladder.py", "datasets/macula/ladder_stage62.py"]
CAT_MARK = "\n# English aid (stage 62)\n"
LAST = 4                                     # the real text (SPEC-ladder 0.2)
RAW_OF = {1: (1,), 2: (2,), 3: (3, 4), 4: (5,)}   # rule RN: a step's text from the first raw step that has one
RAW_WRITE = {1: 1, 2: 2, 3: 3, 4: 5}              # --ingest: a step's answer stored under this raw step
RAW_STEPS = ("the five steps of SPEC-ladder 0.1 (raw 5 = the real text); mapped onto the four steps of SPEC-ladder 0.2 "
             "by rule RN: 1<-1, 2<-2, 3<-3 else 4, 4<-5")
HEB = re.compile(r"[֐-׿]")
SCHEMA = pa.schema([("key", pa.string()), ("portion", pa.string()), ("step", pa.int64()), ("text_model", pa.string()),
                    ("same_as", pa.int64()), ("hebrew_sha", pa.string()), ("aid", pa.bool_())])


def por(key):
    b, cv = key.split(" "); c = int(cv.split(":")[0])
    if b in ("JON", "RUT"): return b
    if b == "PSA" and 1 <= c <= 41: return "PSA1-41"
    if b == "ISA" and 40 <= c <= 55: return "ISA40-55"
    if b == "GEN" and 22 <= c <= 25: return "GEN22-25"
    return ""


def tsv(p):
    L = p.read_text(encoding="utf-8").split("\n")
    h = L[0].split("\t")
    return [dict(zip(h, l.split("\t"))) for l in L[1:] if l]


def lines(src):
    """{step: {key: point line}} for hbo, and the verse keys in text order (the real step)"""
    S, order = {}, []
    for s in range(1, LAST + 1):
        rows = tsv(src / "lines" / f"step{s}" / "hbo.point.tsv")
        S[s] = {r["key"]: r["line"] for r in rows}
        if s == LAST: order = [r["key"] for r in rows]
    return S, order


def steps_of(key):
    return list(range(1, LAST + 1)) if por(key) in STEP1 else list(range(2, LAST + 1))


def wanted(S, order):
    """(key, step) that need an English text: the real step, and a lower step whose line differs from the step above"""
    W = []
    for k in order:
        for s in sorted(steps_of(k), reverse=True):
            if s == LAST or S[s][k] != S[s + 1][k]: W.append((k, s))
    return W


def chap(key):
    b, cv = key.split(" "); return b, int(cv.split(":")[0])


def prepare(src):
    S, order = lines(src)
    W = set(wanted(S, order))
    base = src / "cache" / "english" / "input"
    files = {}
    for k in order:
        if not por(k): continue
        b, c = chap(k)
        f = base / por(k) / f"{b}-{c}.txt"
        v = k.split(":")[1]
        txt = files.setdefault(f, [f"# {b} {c}"])
        txt.append(f"@{v}")
        for s in sorted(steps_of(k), reverse=True):
            if (k, s) in W: txt.append(f"{s} {S[s][k]}")
    for f, txt in files.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("\n".join(txt) + "\n", encoding="utf-8")
    return {"chapters": len(files), "texts_wanted": len(W)}


def read_raw(p):
    if not p.is_file(): return {}
    return {(r["key"], int(r["step"])): r["text"] for r in tsv(p)}


def write_raw(p, R, order):
    pos = {k: i for i, k in enumerate(order)}
    rows = sorted(R.items(), key=lambda x: (pos[x[0][0]], -x[0][1]))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("key\tstep\ttext\n" + "".join(f"{k}\t{s}\t{t}\n" for (k, s), t in rows), encoding="utf-8")


def ingest(src, files):
    """merge answer files (per chapter a line `# BOOK ch`, then `v<TAB>step<TAB>text`) into english/raw/<portion>.tsv"""
    S, order = lines(src)
    W = set(wanted(S, order))
    res = []
    secs = []                           # a file may hold several chapters, each opened by its `# BOOK ch` line
    for fn in files:
        for l in Path(fn).read_text(encoding="utf-8").split("\n"):
            if not l.strip(): continue
            if l.startswith("# "): secs.append((f"{Path(fn).name} {l[2:]}", [l]))
            else: secs[-1][1].append(l)
    for fn, L in secs:
        b, c = L[0].lstrip("# ").split(); c = int(c)
        keys = [k for k in order if chap(k) == (b, c)]
        want = {(k, s) for (k, s) in W if k in keys}
        got, bad = {}, []
        for l in L[1:]:
            x = l.split("\t")
            if len(x) != 3: bad.append(("fields", l[:30])); continue
            k = f"{b} {c}:{x[0].strip()}"
            try: s = int(x[1])
            except ValueError: bad.append(("step", l[:30])); continue
            t = " ".join(x[2].split())
            if (k, s) not in want: bad.append(("unwanted", k, s)); continue
            if (k, s) in got: bad.append(("twice", k, s)); continue
            if not t or HEB.search(t): bad.append(("text", k, s)); continue
            got[(k, s)] = t
        miss = sorted(want - set(got), key=lambda x: (order.index(x[0]), -x[1]))
        if bad or miss:
            res.append({"file": fn, "bad": bad[:10], "missing": miss[:10], "n_bad": len(bad), "n_missing": len(miss)})
            continue
        p = src / "english" / "raw" / f"{por(keys[0])}.tsv"
        R = read_raw(p)
        for (k, s), t in got.items():
            R[(k, RAW_WRITE[s])] = t
            if s == 3: R.pop((k, 4), None)       # a new step-3 answer replaces a text taken from raw step 4
        write_raw(p, R, order)
        res.append({"file": fn, "rows": len(got)})
    return res


def session_hebrew(src):
    """EN-STALE: {(key, raw step): the `point` line the stage 62 session translated} from cache/english/input"""
    H = {}
    for p in sorted((src / "cache" / "english" / "input").glob("*/*.txt")):
        b = c = v = None
        for l in p.read_text(encoding="utf-8").split("\n"):
            if l.startswith("# "): b, c = l[2:].split()
            elif l.startswith("@"): v = l[1:]
            elif l.strip():
                s, line = l.split(" ", 1)
                H[(f"{b} {c}:{v}", int(s))] = line
    return H


def renumber(R, W, H, S):
    """rule RN with EN-STALE: {(key, step): text} for the wanted (key, step) from the raw rows {(key, raw step): text}
    whose session Hebrew H equals the step's line in S; the raw rows used; the raw rows no step takes, by why
    (old_step4, hebrew_changed, not_wanted); the raw rows without session Hebrew (an error)"""
    T, used = {}, set()
    for k, s in W:
        o = next((o for o in RAW_OF[s] if (k, o) in R and H.get((k, o)) == S[s][k]), None)
        if o is not None: T[(k, s)] = R[(k, o)]; used.add((k, o))
    Wk = set(W); why = collections.defaultdict(list); orphan = []
    step_of = {o: s for s, os in RAW_OF.items() for o in os}
    for x in R:
        if x in used: continue
        if x not in H: orphan.append(x); continue
        s = step_of[x[1]]
        if x[1] == 4 and (x[0], 3) in T: why["old_step4"].append(x)
        elif (x[0], s) not in Wk: why["not_wanted"].append(x)
        else: why["hebrew_changed"].append(x)
    return T, used, dict(why), orphan


def missing(src):
    """EN-STALE refill: the wanted (key, step) with no usable English, in text order"""
    S, order = lines(src)
    W = wanted(S, order)
    Rraw = {}
    for po in PORTIONS:
        Rraw.update(read_raw(src / "english" / "raw" / f"{po}.tsv"))
    T = renumber(Rraw, W, session_hebrew(src), S)[0]
    return S, order, [x for x in W if x not in T]


def refill_prepare(src, dest):
    """write the refill session's input to DEST/<BOOK>-<ch>.txt, only the (verse, step) EN-STALE left untranslated;
    cache/english/input (the first session's Hebrew) is not touched"""
    S, order, M = missing(src)
    files = {}
    for k, s in M:
        b, c = chap(k)
        txt = files.setdefault(dest / f"{b}-{c}.txt", [f"# {b} {c}"])
        txt.append(f"@{k.split(':')[1]}")
        txt.append(f"{s} {S[s][k]}")
    dest.mkdir(parents=True, exist_ok=True)
    for f, txt in files.items():
        f.write_text("\n".join(txt) + "\n", encoding="utf-8")
    return {"chapters": len(files), "texts_wanted": len(M)}


def refill_ingest(src, files, model, session, date, spend):
    """merge a refill session's answers (as --ingest) for the missing (verse, step) only; each chapter whole or not at
    all; the Hebrew translated is appended to cache/english/input/<portion>/<BOOK>-<ch>.txt under the raw step, so
    EN-STALE sees it; english/raw/refills.json records who translated what"""
    S, order, M = missing(src)
    Mset = set(M)
    res, secs, done = [], [], []
    for fn in files:
        for l in Path(fn).read_text(encoding="utf-8").split("\n"):
            if not l.strip(): continue
            if l.startswith("# "): secs.append((f"{Path(fn).name} {l[2:]}", [l]))
            else: secs[-1][1].append(l)
    for fn, L in secs:
        b, c = L[0].lstrip("# ").split(); c = int(c)
        want = {(k, s) for (k, s) in Mset if chap(k) == (b, c)}
        got, bad = {}, []
        for l in L[1:]:
            x = l.split("\t")
            if len(x) != 3: bad.append(("fields", l[:30])); continue
            k = f"{b} {c}:{x[0].strip()}"
            try: s = int(x[1])
            except ValueError: bad.append(("step", l[:30])); continue
            t = " ".join(x[2].split())
            if (k, s) not in want: bad.append(("unwanted", k, s)); continue
            if (k, s) in got: bad.append(("twice", k, s)); continue
            if not t or HEB.search(t): bad.append(("text", k, s)); continue
            got[(k, s)] = t
        miss = sorted(want - set(got))
        if bad or miss or not want:
            res.append({"file": fn, "bad": bad[:10], "missing": miss[:10], "n_bad": len(bad), "n_missing": len(miss)})
            continue
        po = por(next(iter(got))[0])
        p = src / "english" / "raw" / f"{po}.tsv"
        R = read_raw(p)
        inp = src / "cache" / "english" / "input" / po / f"{b}-{c}.txt"
        extra = []
        for (k, s), t in got.items():
            R[(k, RAW_WRITE[s])] = t
            if s == 3: R.pop((k, 4), None)
            extra += [f"@{k.split(':')[1]}", f"{RAW_WRITE[s]} {S[s][k]}"]
            done.append([k, s])
        write_raw(p, R, order)
        with inp.open("a", encoding="utf-8") as fh:
            fh.write(f"# {b} {c}\n" + "\n".join(extra) + "\n")
        res.append({"file": fn, "rows": len(got)})
    if done:
        rp = src / "english" / "raw" / "refills.json"
        log = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else []
        log.append({"model": model, "session": session, "date": date, "spend_usd": spend, "human_check": "none",
                    "rule": "EN-STALE refill: (verse, step) whose Hebrew changed with the rule mends of 2026-11-25",
                    "rows": sorted(done)})
        rp.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


def check(src, out):
    S, order = lines(src)
    W = wanted(S, order)
    Rraw = {}
    for po in PORTIONS:
        Rraw.update(read_raw(src / "english" / "raw" / f"{po}.tsv"))
    R, used, why, orphan = renumber(Rraw, W, session_hebrew(src), S)
    if orphan:
        return {"raw_rows_without_session_hebrew": len(orphan), "first": orphan[:5]}
    Wk = set(W)
    rows = []
    for k in order:
        po = por(k)
        if not po: continue
        for s in steps_of(k):
            line = S[s][k]
            if (k, s) in Wk:
                t, same = R.get((k, s), ""), None
                aid = (k, s) in R                 # EN-STALE: false where the Hebrew changed after the session
            else:
                same = next(u for u in range(s + 1, LAST + 1) if (k, u) in Wk)
                t, aid = "", (k, same) in R
            rows.append({"key": k, "portion": po, "step": s, "text_model": t, "same_as": same,
                         "hebrew_sha": hashlib.sha256(line.encode("utf-8")).hexdigest(), "aid": aid})
    (out / "english").mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), out / "english" / "english_model.parquet",
                   compression="zstd", use_dictionary=False, write_statistics=False)
    by = {}
    for r in rows:
        x = by.setdefault(f"{r['portion']} step {r['step']}", [0, 0]); x[0 if r["text_model"] else 1] += 1
    taken = collections.Counter(f"{s}<-raw {o}" for (k, s), o in
                                ((x, next(o for o in RAW_OF[x[1]] if (x[0], o) in used)) for x in R))
    untr = sorted(x for x in W if x not in R)
    return {"rows": len(rows), "texts": len(R), "same_as": sum(1 for r in rows if r["same_as"] is not None),
            "untranslated": len(untr), "untranslated_by_step": dict(sorted(collections.Counter(str(s) for _, s in untr).items())),
            "by_portion_step_text_same": by, "raw_rows": len(Rraw), "rule_rn": dict(sorted(taken.items())),
            "raw_unused": {k: len(v) for k, v in sorted(why.items())}}


README = """# English aid (stage 62 of the Hebrew ladder pilot 1)

**%s**

Spend of the stage session: USD %s. Basis `model`. An aid for orientation beside the Hebrew; it is not part of the
verse card, of any other table, or of any line; step 4 (the real Hebrew) decides.

What it is: each verse of the five Tanakh portions (Jonah, Psalms 1-41, Isaiah 40-55, Ruth, Genesis 22-25), at each
step it has, put into English by the model from that step's `point` line alone. Step 4 in full; a lower step only where
its Hebrew line differs from the step above, keeping the English of the step above elsewhere, so the English differs
where the Hebrew does. Step 1 carries Metzudat David's wording; its English renders what the commentator says. Mark is
not translated.

What it is not: a translation of record, a reviewed text, or evidence for any Hebrew fact.

## Files

- `raw/<portion>.tsv`: the session's texts as written (key, step, text): one row per (verse, step) translated. An
  input once written (not rebuilt). Its `step` is the numbering the session wrote in: the five steps of SPEC-ladder
  0.1 (raw 5 = the real text). The ladder has four steps since SPEC-ladder 0.2 (2026-11-24; old step 4, R only, was
  dropped). Rule RN maps the raw rows: step 1 <- raw 1, step 2 <- raw 2, step 3 <- raw 3, else raw 4 (the same
  Hebrew: old step 3 pointed to old step 4 there), step 4 <- raw 5. A raw-4 row no step takes is not used. Nothing was
  translated again. Since the rule mends of 2026-11-25 (rule EN-STALE) a raw text is used only where the Hebrew the
  session translated (`cache/english/input`) equals the step's line now; a step whose Hebrew changed has `aid` false
  and no English until a later session translates it.
- `raw/refills.json` (where present): later sessions that translated the (verse, step) EN-STALE left untranslated,
  with model, date, spend and the rows; their texts are in `raw/<portion>.tsv` like the first session's, and the
  Hebrew they translated is appended to `cache/english/input`.
- `english_model.parquet`: one row per verse and step the verse has, built by
  `build_ladder.py --build pilot-1 --stage 62 --check`.

## Columns of english_model.parquet

| column | type | basis | meaning |
|---|---|---|---|
| key | string | derived | the verse, `BOOK ch:v` |
| portion | string | derived | JON, PSA1-41, ISA40-55, RUT, GEN22-25 |
| step | int | derived | 1-4 (1 only in JON, PSA1-41, ISA40-55; 4 the real text) |
| text_model | string | model | the English of this step's Hebrew (the raw row rule RN names, where the Hebrew the session translated equals this step's line: rule EN-STALE); `""` where `same_as` is set or the step is untranslated |
| same_as | int | derived | the nearest step above whose Hebrew differs from the step above it (or step 4), where this step's `point` line equals that step's (the lines of all steps between are equal); null otherwise |
| hebrew_sha | string | derived | sha256 (UTF-8) of this step's `point` line in `lines/step<N>/hbo.point.tsv` |
| aid | bool | derived | true where an English text stands for the row (its own, or through `same_as`); false where the step's Hebrew changed after the session (the rule mends of 2026-11-25) and no session has translated it yet |
"""


def finish(src, out, sha, rel, repo, spend):
    (out / "english" / "README.md").write_text(README % (CREDIT, json.dumps(spend)), encoding="utf-8")
    sj = json.loads((src / "sources.json").read_text(encoding="utf-8"))
    for po in PORTIONS:
        p = src / "english" / "raw" / f"{po}.tsv"
        q = f"datasets/macula/data/hebrew-ladder/{src.name}/english/raw/{po}.tsv"
        sj[q] = {"sha256": sha(p), "basis": "model", "credit": CREDIT, "model": MODEL, "session": "stage 62",
                 "date": DATE, "spend_usd": spend, "human_check": "none", "aid": True, "raw_steps": RAW_STEPS}
    (out / "sources.json").write_text(json.dumps(sj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    cat = (src / "categories.toml").read_text(encoding="utf-8").split(CAT_MARK)[0].rstrip("\n") + "\n"
    cat += CAT_MARK + "\n[credit_english]\n" + "\n".join([
        f"english = {json.dumps(CREDIT)}", f'english_model = "{MODEL}"', 'english_session = "stage 62"',
        f'english_date = "{DATE}"', "english_human_check = false", f"english_spend_usd = {json.dumps(spend)}",
        "english_aid = true"]) + "\n"
    (out / "categories.toml").write_text(cat, encoding="utf-8")
    bj = json.loads((src / "build.json").read_text(encoding="utf-8"))
    files = dict(bj["files"])
    for r in ("english/english_model.parquet", "english/README.md", "sources.json", "categories.toml"):
        files[r] = sha(out / r)
    for po in PORTIONS:
        files[f"english/raw/{po}.tsv"] = sha(src / "english" / "raw" / f"{po}.tsv")
    refills = src / "english" / "raw" / "refills.json"
    if refills.is_file():
        files["english/raw/refills.json"] = sha(refills)
        bj["stage62_refills"] = [{k: v for k, v in r.items() if k != "rows"} | {"rows": len(r["rows"])}
                                 for r in json.loads(refills.read_text(encoding="utf-8"))]
    bj["files"] = dict(sorted(files.items()))
    bj["code"] = {c: sha(repo / c) for c in sorted(set(bj["code"]) | set(CODE62))}     # every pinned code file, refreshed
    bj["stage62"] = {"entry": "shoresh/.venv/bin/python -I datasets/macula/build_ladder.py --build pilot-1 --stage 62 --check --spend USD",
                     "model": MODEL, "session": "stage 62", "date": DATE, "credit": CREDIT, "spend_usd": spend,
                     "human_check": "none", "aid": True, "raw_steps": RAW_STEPS}
    (out / "build.json").write_text(json.dumps(bj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return bj
