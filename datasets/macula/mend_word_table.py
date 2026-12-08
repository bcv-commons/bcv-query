"""Mends of a Hebrew New Testament's word table (`macula.clause_tagger export`: <edition>/words.parquet), by rules from Hebrew itself.

The tagger's table has faults of a few kinds where the word is not a known Tanakh form (source `model`). This step reads a
finished export and writes a mended copy to another folder; the export itself is not touched, and `clause_tagger export` builds the
same table as before. No model is asked: every rule reads the written Hebrew form, the MACULA Tanakh (the tagger's own training
rows, data/clause-tagger/verses.jsonl) and, to choose between verbs that fit, the order in which the tagger's lemma head ranked
them (`clause_tagger export --candidates`; a run on another machine can rank near ties otherwise, so the ranks are kept).

  python -m macula.clause_tagger export --helloao DIR --edition heb_scg --candidates --out CANDS/heb_scg
  python -m macula.mend_word_table --src data/clause-tagger/export --cands CANDS --out data/clause-tagger/export-next
  python -m macula.mend_word_table --measure          # every rule on the Tanakh's test chapters, against MACULA

The rules (each mend is a row of <edition>/mends.parquet: the part's key, the column, the old and the new value, the rule):

  numeral        a part of class `num` whose lexeme is no numeral's in the Tanakh (שְׁנֵי under שָׁנָה): the lemma the Tanakh gives
                 this written form as a numeral, where at least 90% of its numeral uses agree (with the points; else by its
                 consonants, an article before it counted apart: שני is "two" without one and "second" with one).
  verb-root      a verb whose lemma the tagger chose and whose root the written form does not carry (אֶכְבֹּשׁ under בּוֹשׁ). The
                 check: the form's letters are the lemma's radicals in order, at least two of them (one of נָכָה), a weak radical
                 missing or changed by its class (first נ / י / א, a middle ו / י, a doubled radical, a last ה), with a prefix
                 and an ending that verbs have. In its place: the Tanakh's one verb whose root the form carries
                 (`verb-root:only`); with several, the first of the tagger's ranked lemmas that is a Tanakh verb and passes
                 (`verb-root:ranked`); with none, the lexeme is taken out (`verb-root:none`): the lemma is then the part's own
                 letters, as the tagger writes a part it has no lemma for. A verb under a lemma that is never a verb, whose
                 letters are the form's (מִדַּבֵּר under מִדְבָּר), is left: the lemma or the class is wrong and the letters do not say which.
  verb-fill      a verb the tagger left without a lexeme: the Tanakh's one verb whose root the form carries (`verb-fill:only`).
  not-a-verb     a part of class `verb`, not a form of the verb it is filed under, that the Tanakh writes at least three times
                 and never as a verb (וְקֵץ, the article of הַמּוּלָה): the class and lemma the Tanakh gives the written part, where
                 90% agree. The verb's form and person go to the word's next verb part, or are taken out. Without points only for a part of one letter (a prefix
                 read as a verb): a longer unpointed part the Tanakh has only as a noun is too often a verb here (פארתי, זכה).
  closed-class   a preposition, pronoun, conjunction, article, relative or object marker filed under a lemma that is never of that
                 class in the Tanakh (מִמֶּ of מִמֶּנּוּ under מַיִם, the suffix כֶם under כֹּהֵן): the lemma the Tanakh gives this written
                 part in that class, where 90% of at least three uses agree.
  lemma-letters  a noun, adjective, adverb or numeral whose lemma the tagger chose and explains neither the written part nor the
                 whole word: a strong consonant of the lemma is missing, or two or more strong consonants are left over after
                 prefixes and endings (זְאֵב under נָבִיא, פְּרוּשִׁים under שְׁמִינִי): the lexeme is taken out. A pair of part and lemma
                 the Tanakh has is kept.
  cut-mark       a cut that falls between a letter and its points (בִּקַּשְׁנו | ּךָ, בִד | ְמוּת, דְבָרו | ֹ): the points go with their
                 letter; the letter goes with its points where the next part would have no letter left, or where the part
                 before is a prefix the Tanakh writes without that letter and not with it. (The tagger cuts by counted
                 characters; an edition that leaves out a dagesh the Tanakh writes shifts the count.)
  cut-suffix     a pronoun suffix that is none the Tanakh writes on such a word (יו, וך, תם after a verb; יו after a noun): the
                 cut moves to the longest ending that is one (הִקְרַבְתִּי | ו). With points, כֶם, כֶן, הֶם, הֶן are suffixes whole, and
                 נוּ, הוּ on a noun or preposition.
  cut-ending     the verb's own ending cut off as a pronoun suffix: with points, נוּ after a letter with shva and תֶּם / תֶּן
                 (בִּקַּשְׁ | נוּ, נִצְדַּקְ | תֶּם); without points, a qatal of the first person cut as ידענ | ו. The suffix row goes and
                 the verb part takes its letters: the one rule that changes which rows there are.
  cut-rest       a word whose parts do not add up to it (a table built before the tagger kept MACULA's parts past its four
                 slots: וּמִלְמַעְלָה): the last part takes the rest, as `clause_tagger export` now writes it. For every source.

`source` stays what it was (it says where the word's analysis came from); mends.parquet says what was changed since.
verb_candidates.parquet keeps the ranked lemmas the verb rules read, so the mend can be made again without the tagger
(`--cands` takes the folder of an earlier run as well).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import shutil
import unicodedata
from pathlib import Path

from macula import clause_tagger as T

HERE = Path(__file__).resolve().parent
SRC = HERE / "data" / "clause-tagger" / "export"
FINAL = str.maketrans("ךםןףץ", "כמנפצ")
SHIN, SIN, SHVA, SEGOL, DAGESH = "ׁ", "ׂ", "ְ", "ֶ", "ּ"
PREFIX = set("איתנהמו")         # the persons of the yiqtol, the stems' prefixes, the participle's מ, the hophal's ו of a hollow root
ENDINGS = {"", "ה", "ו", "י", "ת", "נ", "תי", "נו", "תמ", "תנ", "תה", "נה", "ונ", "ינ", "ימ", "ות", "יות",       # of person, number, gender
           "ותי", "ות", "ונו", "ותמ", "ותנ", "ינה"}                                                             # הֲקִימוֹתִי, תְּקוּמֶינָה
SIBILANT = set("סשצז")
NOMINAL = ("noun", "adj", "adv", "num")
CLOSED = ("prep", "pron", "cj", "art", "rel", "om")
PREFIXES = ("prep", "cj", "art", "rel", "ptcl")
HOSTS = {"verb": "verb", "noun": "noun", "adj": "noun", "prep": "prep"}      # what a pronoun suffix hangs on -> whose suffixes it takes
RULES = ("numeral", "verb-root", "verb-fill", "not-a-verb", "lemma-letters", "closed-class", "cut-mark", "cut-suffix", "cut-ending", "cut-rest")
SHARE = 0.9
COLS = ("text", "class", "lemma", "lexeme", "strong")


def syms(s: str) -> list[str]:
    """the consonants of a word, finals as their plain letters; a ש keeps its dot where the text writes one"""
    out: list[str] = []
    for c in unicodedata.normalize("NFD", s).translate(FINAL):
        if "א" <= c <= "ת":
            out.append(c)
        elif c in (SHIN, SIN) and out and out[-1] == "ש":
            out[-1] = "ש" + c
    return out


def same(a: str, b: str) -> bool:
    return a == b or (a[0] == b[0] == "ש" and (len(a) == 1 or len(b) == 1))


def letters(s: str) -> str:
    return "".join(x[0] for x in syms(s))


def root_fits(lemma: str, form: str) -> bool:
    """the form's letters are the lemma's radicals in order (a weak radical may be missing or changed, by its class) and every
    other letter of the form is one that verbs add before, inside or after the root"""
    R, F = syms(lemma), syms(form)
    if not R or not F:
        return False
    n, r0 = len(R), "".join(x[0] for x in R)

    def may_skip(k: int) -> bool:
        r = R[k][0]
        if k == 0:
            return r in "ניא" or r0 in ("הלכ", "לקח")
        if k < n - 1:
            return r in "וי" or R[k] == R[k + 1]
        return r in "הנ" or R[k] == R[k - 1]

    # how many radicals the form must show: two, or the one that is left of a verb like נָכָה, נָטָה, נָתַן
    least = max(1, min(2, n - sum(may_skip(k) for k in range(n)) + (n >= 2 and R[-1] == R[-2])))

    def alt(k: int) -> str:
        r = R[k][0]
        if k == 0 and (r == "י" or r0 == "הלכ"):
            return r + "ו"
        if 0 < k < n - 1 and r in "וי":
            return "וי"
        if k == n - 1 and r == "ה":
            return "היתו"
        return ""

    def rec(k: int, i: int, last: int, used: int) -> bool:
        if k == n:
            return used >= least and "".join(c[0] for c in F[last + 1:]) in ENDINGS
        if may_skip(k) and rec(k + 1, i, last, used):
            return True
        for j in range(i, len(F)):
            gap = F[last + 1:j]
            if last < 0:
                ok = len(gap) <= 3 and all(c[0] in PREFIX or (c[0] == "ש" and r0 == "חוה") for c in gap)
            else:
                ok = len(gap) <= 2 and all(c[0] in "וי" or any(same(c, r) for r in R) or (c[0] in "תטד" and F[last][0] in SIBILANT)
                                           for c in gap)
            if not ok:
                return False
            if (same(F[j], R[k]) or F[j][0] in alt(k)) and rec(k + 1, j + 1, j, used + 1):
                return True
        return False

    return rec(0, 0, -1, 0)


def lemma_explains(lemma: str, piece: str) -> bool:
    """a noun's lemma explains the written part: every strong consonant of the lemma stands in the part, in order, and at most
    one strong consonant of the part is left over once prefixes that were not cut off (ב ה ו כ ל מ ש) and the endings
    (ים, ות, ת, a final ן or ם) are set aside"""
    weak = set("אהוי")
    L = [c for c in syms(lemma) if c[0] not in weak]
    P = syms(piece)
    if not L:
        return True
    at, hit = 0, []
    for c in L:
        while at < len(P) and not same(P[at], c):
            at += 1
        if at == len(P):
            return False
        hit.append(at)
        at += 1
    end = len(P)
    while end > hit[-1] + 1 and P[end - 1][0] in "מתנכהוי":
        end -= 1
    start = 0
    while start < min(hit[0], 3) and P[start][0] in "בהוכלמש":
        start += 1
    left = [k for k in range(start, end) if k not in hit and P[k][0] not in weak]
    return len(left) <= 1


class Tanakh:
    """what the rules read of the MACULA Tanakh; `skip`: the splits left out (to measure on them)"""

    def __init__(self, plain: bool, skip: tuple[str, ...] = ()):
        self.plain = plain
        self.form = T.unpointed if plain else T.pointed
        C = collections.Counter
        self.part_form: dict = collections.defaultdict(C)          # the part as written -> (class, lemma, lexeme)
        self.pair: dict = collections.defaultdict(C)               # (the part's letters, lemma) -> classes
        self.num: dict = collections.defaultdict(C)                # a numeral as written -> (lemma, lexeme)
        self.num_c: dict = collections.defaultdict(C)              # (its letters, an article before it) -> (lemma, lexeme)
        self.lemma_cls: dict = collections.defaultdict(C)
        lex_cls: dict = collections.defaultdict(C)
        lex: dict = collections.defaultdict(C)
        vlex: dict = collections.defaultdict(C)
        sfx: dict = collections.defaultdict(C)
        for v in T.load():
            if v["split"] in skip:
                continue
            for w in v["words"]:
                at, prev = 0, None
                for x in w["parts"]:
                    piece = w["text"][at:at + x["len"]]
                    at += x["len"]
                    lem, lx = unicodedata.normalize("NFC", x["lemma"]), x.get("lexeme") or None
                    self.lemma_cls[lem][x["class"]] += 1
                    self.pair[(letters(piece), lem)][x["class"]] += 1
                    self.part_form[self.form(piece)][(x["class"], lem, lx)] += 1
                    if lx:
                        lex[lem][lx] += 1
                        lex_cls[lx][x["class"]] += 1
                        if x["class"] == "verb":
                            vlex[lem][lx] += 1
                        if x["class"] == "num":
                            self.num[self.form(piece)][(lem, lx)] += 1
                            self.num_c[(letters(piece), prev == "art")][(lem, lx)] += 1
                    if x["class"] == "pron" and prev in HOSTS:
                        sfx[HOSTS[prev]][letters(piece)] += 1
                    prev = x["class"]
        self.lexeme = {lem: c.most_common(1)[0][0] for lem, c in lex.items()}          # as clause_tagger.lexeme_of
        self.numerals = {lx for lx, c in lex_cls.items() if c["num"] > sum(c.values()) / 2}
        self.verbs = {lem: sum(c.values()) for lem, c in vlex.items()}
        self.verb_lexeme = {lem: c.most_common(1)[0][0] for lem, c in vlex.items()}
        self.suffixes = {h: {s for s, n in c.items() if n >= 3 and s} for h, c in sfx.items()}
        self._one: dict[str, str | None] = {}
        self.part_letters: dict = collections.defaultdict(C)       # the same by the part's consonants
        for f, c in self.part_form.items():
            self.part_letters[letters(f)].update(c)
        self._need = {lem: {c for c in letters(lem) if c not in "נויאהלכקח"} for lem in self.verbs}     # radicals no class lets go

    def is_verb(self, lemma: str) -> bool:
        return lemma in self.verbs

    def known(self, piece: str, cls: str | None = None) -> bool:
        c = self.part_form.get(self.form(piece))
        return bool(c) and (cls is None or any(k[0] == cls for k in c))

    def only_verb(self, piece: str) -> str | None:
        """the Tanakh's one verb whose root the form carries (lemmas of one lexeme count once), or None"""
        key = self.form(piece)
        if key not in self._one:
            have = set(letters(piece))
            fit = [lem for lem in self.verbs if self._need[lem] <= have and root_fits(lem, piece)]
            lex = {self.verb_lexeme[lem] for lem in fit}
            self._one[key] = max(fit, key=lambda lem: self.verbs[lem]) if len(lex) == 1 else None
        return self._one[key]

    def most(self, c, of: int = 1) -> tuple | None:
        """the value at least 90% of at least `of` uses agree on"""
        if c and sum(c.values()) >= of:
            val, m = c.most_common(1)[0]
            if m / sum(c.values()) >= SHARE:
                return val
        return None

    def closed(self, piece: str, cls: str) -> tuple | None:
        """the lemma the Tanakh gives this written part in this class, where 90% of at least three uses agree"""
        for table, key in ((self.part_form, self.form(piece)), (self.part_letters, letters(piece))):       # as written; else its letters
            got = self.most(collections.Counter({k[1:]: m for k, m in table.get(key, {}).items() if k[0] == cls and k[2]}), 3)
            if got:
                return got
        return None

    def numeral(self, piece: str, article: bool) -> tuple | None:
        return self.most(self.num.get(self.form(piece))) or self.most(self.num_c.get((letters(piece), article)))


def set_lemma(x: dict, got: tuple | None, rule: str, log: list, k: int) -> None:
    """give part k a Tanakh lemma with its lexeme (lemma, lexeme), or (None) take the lexeme out: the lemma is then the part's
    own letters, as the tagger writes a part it has no lemma for"""
    new = ({"lemma": got[0], "lexeme": got[1], "strong": got[1].split(":", 1)[1]} if got else
           {"lemma": T.unpointed(x["text"]) or x["text"], "lexeme": None, "strong": None})
    for col, val in new.items():
        if (x.get(col) or None) != val:
            log.append((k, col, x.get(col) or None, val, rule))
            x[col] = val


def is_mark(c: str) -> bool:
    return unicodedata.category(c)[0] == "M"


def last_letter(t: str) -> int:
    """where the last letter of a part begins (its points follow it)"""
    j = len(t)
    while j > 0 and is_mark(t[j - 1]):
        j -= 1
    return max(j - 1, 0)


def mend_cuts(w: dict, tk: Tanakh, rules: set[str], log: list) -> None:
    parts = w["parts"]

    def move(k: int, a_text: str, b_text: str, rule: str) -> None:
        a, b = parts[k - 1], parts[k]
        log.append((k - 1, "text", a["text"], a_text, rule))
        log.append((k, "text", b["text"], b_text, rule))
        a["text"], b["text"] = a_text, b_text

    if "cut-mark" in rules:
        for k in range(1, len(parts)):
            a, b = parts[k - 1]["text"], parts[k]["text"]
            n = 0
            while n < len(b) and is_mark(b[n]):
                n += 1
            if not n or not a:
                continue
            j = last_letter(a)
            right = (a + b[:n], b[n:])                 # the points go to their letter
            left = (a[:j], a[j:] + b)                  # the letter goes to its points
            cls = parts[k - 1]["class"]
            if not letters(left[0]):
                pick = right
            elif not letters(right[1]):
                pick = left
            elif cls in PREFIXES and tk.known(left[0], cls) and not tk.known(right[0], cls):
                pick = left
            else:
                pick = right
            move(k, pick[0], pick[1], "cut-mark")
    if len(parts) < 2 or parts[-1]["class"] != "pron" or parts[-2]["class"] not in HOSTS:
        return
    k = len(parts) - 1
    a, b = parts[k - 1], parts[k]
    la, lb = letters(a["text"]), letters(b["text"])
    if "cut-ending" in rules and a["class"] == "verb":
        own = False
        if tk.plain:
            own = w.get("form") == "qatal" and w.get("person") == "first" and lb == "ו" and la.endswith("נ")      # ידענ | ו
        else:
            t = unicodedata.normalize("NFD", a["text"] + b["text"])
            base = [i for i, c in enumerate(t) if "א" <= c <= "ת"]
            if lb == "נו" and len(base) >= 3:
                own = DAGESH in t[base[-1] + 1:] and SHVA in t[base[-3] + 1:base[-2]]              # שְׁנוּ: shva, then נוּ
            elif (la + lb).endswith(("תמ", "תנ")) and lb in ("מ", "תמ", "נ", "תנ"):
                own = SEGOL in t[base[-2] + 1:base[-1]]                                            # תֶּם, תֶּן
        if own:
            log.append((k - 1, "text", a["text"], a["text"] + b["text"], "cut-ending"))
            log.append((k, "row", b["text"], None, "cut-ending"))
            a["text"] += b["text"]
            del parts[k]
            return
    if "cut-suffix" not in rules:
        return
    ok = tk.suffixes[HOSTS[a["class"]]]
    if not tk.plain and lb in ("מ", "נ") and la.endswith(("כ", "ה")):
        j = last_letter(a["text"])
        if SEGOL in a["text"][j:] and letters(a["text"][:j]):          # כֶם, כֶן, הֶם, הֶן: no host ends in כֶ or הֶ before ם
            move(k, a["text"][:j], a["text"][j:] + b["text"], "cut-suffix")
            return
    if not tk.plain and lb == "ו" and DAGESH in b["text"] and la.endswith(("נ", "ה")) and a["class"] != "verb":
        j = last_letter(a["text"])
        if letters(a["text"][:j]):                                     # נוּ, הוּ: no suffix is וּ alone (on a verb וּ may be its own ending)
            move(k, a["text"][:j], a["text"][j:] + b["text"], "cut-suffix")
            return
    if lb and lb not in ok and len(lb) <= 3 and not (a["class"] == "prep" and len(la) == 1):      # not ל | זֶה, מֵ | אֵיזֶה: a pronoun, no suffix
        t = b["text"]
        for i in [i for i, c in enumerate(t) if "א" <= c <= "ת"][1:]:           # a later letter of the suffix part
            if letters(t[i:]) in ok:
                move(k, a["text"] + t[:i], t[i:], "cut-suffix")
                return


def mend_word(w: dict, tk: Tanakh, rules: set[str]) -> list[tuple]:
    """w: {"source", "word", "form", "person", "parts": [{"text", "class", "lemma", "lexeme", "strong", "cands"?}]}; mends it in
    place and returns the changes as (part, column, old, new, rule); a part taken out is (part, "row", its text, None, rule)"""
    log: list[tuple] = []
    parts = w["parts"]
    first = lambda: next((k for k, x in enumerate(parts) if x["class"] == "verb"), None)
    held = first()                         # the part that carries the verb's form and person: the word's first verb part
    _mend_parts(w, tk, rules, log)
    now = first()
    if held is not None and now != held:   # that part is no verb any more: the next verb part carries them, or none does
        for col in ("form", "person"):
            if w.get(col):
                log.append((held, col, w[col], None, "not-a-verb"))
                if now is not None:
                    log.append((now, col, None, w[col], "not-a-verb"))
    w["verb_part"] = now
    return log


def _mend_parts(w: dict, tk: Tanakh, rules: set[str], log: list) -> None:
    parts = w["parts"]
    if "cut-rest" in rules and w.get("word") and parts:
        got = "".join(x["text"] for x in parts)
        if got != w["word"] and w["word"].startswith(got):
            log.append((len(parts) - 1, "text", parts[-1]["text"], parts[-1]["text"] + w["word"][len(got):], "cut-rest"))
            parts[-1]["text"] += w["word"][len(got):]
    if w["source"] != "model":
        return
    mend_cuts(w, tk, rules, log)
    for k, x in enumerate(parts):
        lem = unicodedata.normalize("NFC", x["lemma"] or "")
        has = bool(x.get("lexeme"))
        cls = x["class"]
        if cls == "num":
            if "numeral" in rules and x.get("lexeme") not in tk.numerals:
                new = tk.numeral(x["text"], k > 0 and parts[k - 1]["class"] == "art")
                if new:
                    set_lemma(x, new, "numeral", log, k)
        elif cls == "verb":
            holds = has and tk.is_verb(lem) and root_fits(lem, x["text"])          # the tagger's verb is one the form can be
            if "not-a-verb" in rules and not holds and (not tk.plain or len(letters(x["text"])) == 1):
                c = tk.part_form.get(tk.form(x["text"]))
                new = None if not c or any(key[0] == "verb" for key in c) else tk.most(c, 3)
                if new and new[2]:
                    log.append((k, "class", "verb", new[0], "not-a-verb"))
                    x["class"] = new[0]
                    set_lemma(x, new[1:], "not-a-verb", log, k)
                    continue
            rule = "verb-root" if has else "verb-fill"
            if rule not in rules or len(letters(x["text"])) < 2:          # one letter carries no root
                continue
            if holds or (has and not tk.is_verb(lem) and lemma_explains(lem, x["text"])):
                continue              # the root is the form's; or the lemma is a noun's and its letters are the form's: left as it is
            new, how = tk.only_verb(x["text"]), "only"
            if new is None and has:
                new, how = next((c for c in map(lambda s: unicodedata.normalize("NFC", s), x.get("cands") or [])
                                 if tk.is_verb(c) and root_fits(c, x["text"])), None), "ranked"
            if new is not None:
                set_lemma(x, (new, tk.verb_lexeme[new]), f"{rule}:{how}", log, k)
            elif has:
                set_lemma(x, None, f"{rule}:none", log, k)
        elif cls in CLOSED:
            if has and "closed-class" in rules and not tk.lemma_cls[lem][cls]:
                new = tk.closed(x["text"], cls)
                if new:
                    set_lemma(x, new, "closed-class", log, k)
        elif cls in NOMINAL and has and "lemma-letters" in rules:
            if (letters(x["text"]), lem) in tk.pair or lemma_explains(lem, x["text"]) or lemma_explains(lem, w.get("word") or x["text"]):
                continue              # the lemma explains the part, or the whole word (then only the cut is off)
            set_lemma(x, None, "lemma-letters", log, k)


# ---------------------------------------------------------------- the table
def candidates(folder: Path | None) -> dict:
    """(book, chapter, verse, i, part) -> (the part's text, the tagger's ranked lemmas), from an `export --candidates` folder"""
    out: dict = {}
    if folder is None:
        return out
    if (folder / "verb_candidates.parquet").exists():            # as a run of this script keeps them
        import pyarrow.parquet as pq
        for r in pq.read_table(folder / "verb_candidates.parquet").to_pylist():
            out[(r["book"], r["chapter"], r["verse"], r["i"], r["part"])] = (r["text"], r["lemmas"])
        return out
    for f in sorted(folder.glob("*.jsonl")):
        for line in f.open():
            v = json.loads(line)
            c, vs = T._ref(v["ref"])
            for w in v["words"]:
                for k, x in enumerate(w.get("parts", [])):
                    if x.get("cands"):
                        out[(f.stem, c, vs, w["i"], k)] = (x["text"], x["cands"])
    return out


def run(src: Path, out: Path, cands: Path | None, rules: set[str]) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    for ed_dir in sorted(p for p in src.iterdir() if (p / "words.parquet").exists()):
        ed = ed_dir.name
        manifest = json.loads((ed_dir / "manifest.json").read_text())
        plain = manifest["model"].get("vowel_points", "read") == "stripped"
        tk = Tanakh(plain)
        cd = candidates(cands / ed if cands else None)
        rows = pq.read_table(ed_dir / "words.parquet").to_pylist()
        words: dict = collections.OrderedDict()
        for r in rows:
            words.setdefault((r["book"], r["chapter"], r["verse"], r["i"]), []).append(r)
        new_rows, mends, n, kept_cands = [], [], collections.Counter(), []
        for key, ps in words.items():
            if ps[0]["source"] is None:                        # the verse number some texts carry
                new_rows.extend(ps)
                continue
            verb = next((r for r in ps if r["class"] == "verb"), None)
            w = {"source": ps[0]["source"], "word": ps[0]["word"], "form": verb and verb["form"], "person": verb and verb["person"],
                 "parts": []}
            for r in ps:
                x = {c: r[c] for c in COLS}
                got = cd.get(key + (r["part"],))
                if got and got[0] == r["text"]:
                    x["cands"] = got[1]
                    if r["class"] == "verb":
                        kept_cands.append({"book": key[0], "chapter": key[1], "verse": key[2], "i": key[3], "part": r["part"],
                                           "text": r["text"], "lemmas": got[1]})
                elif cd and r["class"] == "verb" and w["source"] == "model":
                    n["verb parts without the tagger's ranked lemmas"] += 1
                w["parts"].append(x)
            log = mend_word(w, tk, rules)
            gone = {k for k, col, *_ in log if col == "row"}
            kept = [r for k, r in enumerate(ps) if k not in gone]
            for k, (r, x) in enumerate(zip(kept, w["parts"])):
                r.update({c: x[c] for c in COLS})
                r["form"], r["person"] = (w["form"], w["person"]) if k == w["verb_part"] else (None, None)
            new_rows.extend(kept)
            for k, col, old, new, rule in log:
                mends.append({"book": key[0], "chapter": key[1], "verse": key[2], "i": key[3], "part": ps[k]["part"], "word": ps[0]["word"],
                              "column": col, "old": old, "new": new, "rule": rule})
            for rule in {(k, rule) for k, _, _, _, rule in log}:
                n[rule[1]] += 1
        (out / ed).mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(new_rows, schema=pa.schema([(c, getattr(pa, t)()) for c, t in T.WORD_SCHEMA])),
                       out / ed / "words.parquet", compression="zstd")           # as clause_tagger.write_parquet writes it
        shutil.copyfile(ed_dir / "clauses.parquet", out / ed / "clauses.parquet")
        sch = pa.schema([("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
                         ("word", pa.string()), ("column", pa.string()), ("old", pa.string()), ("new", pa.string()), ("rule", pa.string())])
        pq.write_table(pa.Table.from_pylist(mends, schema=sch), out / ed / "mends.parquet", compression="zstd")
        if kept_cands:                                # the ranked lemmas the verb rules read: with them this run can be made again
            pq.write_table(pa.Table.from_pylist(kept_cands, schema=pa.schema(
                [("book", pa.string()), ("chapter", pa.int16()), ("verse", pa.int16()), ("i", pa.int16()), ("part", pa.int8()),
                 ("text", pa.string()), ("lemmas", pa.list_(pa.string()))])), out / ed / "verb_candidates.parquet", compression="zstd")
        sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
        manifest["mend"] = {"of": {"words.parquet": sha(ed_dir / "words.parquet")}, "rules": sorted(rules),
                            "words.parquet": sha(out / ed / "words.parquet"), "mends.parquet": sha(out / ed / "mends.parquet"),
                            "rows": len(new_rows), "rows_before": len(rows), "mends": len(mends)}
        (out / ed / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
        print(f"[mend_word_table] {ed}: {len(rows)} -> {len(new_rows)} rows, {len(mends)} changed values; {dict(n)}")


# ---------------------------------------------------------------- the measure
def measure(models: list[Path], rules: set[str], out: Path | None, cache: Path | None = None) -> None:
    """every rule on the Tanakh's test chapters: the tagger reads them as it reads a New Testament (forms of the other books looked
    up, the rest its own), the rules read a Tanakh without those chapters, and each change is held against MACULA"""
    report = {}
    for path in models:
        plain = "unpointed" in path.stem
        gold = T.load("test", plain)
        kept = cache / f"test-{path.stem}.jsonl" if cache else None
        if kept and kept.exists():
            pred = [json.loads(line) for line in kept.open()]
        else:
            model, bat, device, ck = T.load_model(path)
            assert bool(ck.get("unpointed")) == plain
            T.CANDIDATES = True
            pred = T.predict(model, bat, gold, device)
            T.CANDIDATES = False
            if kept:
                kept.parent.mkdir(parents=True, exist_ok=True)
                kept.write_text("".join(json.dumps(p_, ensure_ascii=False) + "\n" for p_ in pred))
        for p_ in pred:
            for w in p_["words"]:
                w["source"] = "model"
        T.apply_lookup(pred, T.lookup_table(("train", "dev"), plain=plain))
        tk = Tanakh(plain, skip=("test",))
        nfc = lambda s: unicodedata.normalize("NFC", s or "")
        n: dict = collections.defaultdict(collections.Counter)
        shown: dict = collections.defaultdict(list)
        for g, p_ in zip(gold, pred):
            for gw, pw in zip(g["words"], p_["words"]):
                if pw["source"] != "model":
                    continue
                spans, at = {}, 0
                for x in gw["parts"]:
                    spans[(at, x["len"])] = x
                    at += x["len"]
                before = [dict(x) for x in pw["parts"]]
                w = {"source": "model", "word": pw["text"], "form": None if pw["form"] == "-" else pw["form"],
                     "person": None if pw["person"] == "-" else pw["person"], "parts": pw["parts"]}
                for x in w["parts"]:
                    x["lexeme"], x["strong"] = x["lexeme"] or None, x["strong"] or None
                log = mend_word(w, tk, rules)
                cut = lambda ps: [len(x["text"]) for x in ps]
                gcut = [x["len"] for x in gw["parts"]]
                for rule in {r for *_, r in log if r.startswith("cut")}:
                    kind = ("was right" if cut(before) == gcut else "was wrong") + ", " + ("now right" if cut(w["parts"]) == gcut else "now wrong")
                    n[rule][kind] += 1
                    if len(shown[(rule, kind)]) < 6:
                        shown[(rule, kind)].append(" | ".join(x["text"] for x in before) + "  ->  " + " | ".join(x["text"] for x in w["parts"]))
                offs, at = [], 0
                for x in w["parts"]:
                    offs.append((at, len(x["text"])))
                    at += len(x["text"])
                for k, col, old, new, rule in log:
                    if rule.startswith("cut") or col not in ("lexeme", "class"):
                        continue
                    gx = spans.get(offs[k])
                    if gx is None:
                        n[rule]["the part is cut otherwise in MACULA"] += 1
                        continue
                    truth = (gx.get("lexeme") or None) if col == "lexeme" else gx["class"]
                    kind = (("was right" if old == truth else "was wrong" if old else "was empty") + ", " +
                            ("now right" if new == truth else "now wrong" if new else "now empty"))
                    n[rule][kind] += 1
                    if len(shown[(rule, kind)]) < 6:
                        shown[(rule, kind)].append(f"{before[k]['text']}: {before[k]['lemma']} -> {w['parts'][k]['lemma'] if col == 'lexeme' else new}"
                                                   f" (MACULA: {nfc(gx['lemma']) if col == 'lexeme' else truth})")
                touched = {k for k, *_ in log}
                for k, x in enumerate(before):                    # what the rules left as it was
                    gx = spans.get(offs[k])
                    if k in touched or gx is None or not x.get("lexeme"):
                        continue
                    if x["class"] == "verb":
                        n["verbs left"]["right" if x["lexeme"] == gx.get("lexeme") else "wrong"] += 1
                    elif x["class"] in NOMINAL:
                        n["nominals left"]["right" if x["lexeme"] == gx.get("lexeme") else "wrong"] += 1
        name = "without points" if plain else "with points"
        report[name] = {"model": path.name, "counts": {r: dict(c) for r, c in sorted(n.items())},
                        "examples": {f"{r}: {k}": v for (r, k), v in sorted(shown.items())}}
        print(f"[mend_word_table] {path.name} ({name}), the Tanakh's test chapters:")
        for r, c in sorted(n.items()):
            print(f"  {r}: " + "; ".join(f"{k} {v}" for k, v in sorted(c.items())))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--measure", action="store_true", help="measure the rules on the Tanakh's test chapters (reads the two tagger models)")
    ap.add_argument("--report", type=Path, help="with --measure: a JSON file for the counts and examples")
    ap.add_argument("--cache", type=Path, help="with --measure: a folder that keeps the tagger's reading of the test chapters between runs")
    ap.add_argument("--src", type=Path, default=SRC, help="the export's folder (<edition>/words.parquet, clauses.parquet, manifest.json)")
    ap.add_argument("--cands", type=Path, help="folder of `clause_tagger export --candidates` runs (<edition>/<BOOK>.jsonl)")
    ap.add_argument("--out", type=Path, help="folder to write to (must not be the export's own)")
    ap.add_argument("--rules", default=",".join(RULES), help="the rules to apply, comma-separated; `none` writes the table as it is")
    a = ap.parse_args()
    rules = set() if a.rules == "none" else set(a.rules.split(","))
    if rules - set(RULES):
        raise SystemExit(f"unknown rules: {sorted(rules - set(RULES))}")
    if a.measure:
        measure([T.OUT / "model-dictabert.pt", T.OUT / "model-dictabert-unpointed.pt"], rules, a.report, a.cache)
        return
    if a.out is None or a.out.resolve() == a.src.resolve():
        raise SystemExit("name another folder with --out: the export itself is not mended in place")
    run(a.src, a.out, a.cands, rules)


if __name__ == "__main__":
    main()
