#!/usr/bin/env python3
"""Addressee per quotation, and a person table (wave 3, development-phase plan: "addressee per quotation and a person table,
then listener, speaker's role and age relation"). By rule, from the source text only.

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.build_addressees [--nt-layout DIR] [--quote-frames DIR] [--out DIR]

Output macula/data/addressees/ (git-ignored):
  quotations.tsv  one row per quotation (Hebrew speaker layer ids, Greek layout quotation ids):
    corpus, quote, first (its first clause key), speaker_id, speaker (ACAI entity of the speaker's character), addressee (entity, or lemma:<lemma> where none
    resolves), addressee_id (character id where the addressee speaks elsewhere), basis, addressee_words (the words that name the
    addressee), second_person (entity most second-person words inside the quotation point to), agree (1 / 0 where inquit and
    second_person both give an entity), plural (1 when the addressee is a group or plural), relation (see below),
    number (singular / plural / ''), number_basis, strongest first (second_person: most of the quotation's second-person words,
    verbs and, in Greek, the pronoun σύ / ὑμεῖς; at least 2 of them and 2/3; inquit_word: the number of the word that names the hearer; entity: the entity's type), member_of_plural (the person
    an entity lookup gave a plural hearer, kept here, not as the addressee), level (1 a quotation in the narrative, 2 and deeper
    one inside another), around (the quotation it stands in, '' where none)
  basis:
    inquit         the inquit's addressee: Hebrew אֶל / לְ / עַל phrase, or object of צִוָּה; Greek dative, πρός + accusative, or the
                   accusative of a verb of asking or urging; resolved through reference-status referents, then ACAI word links
    second_person  no addressee in the inquit; the person, deity or group most of the quotation's second-person words of the
                   quotation's own number are linked to by ACAI (a plural majority takes a group only); the entity must have at least a
                   third of the quotation's second-person words
    review         a row of resources/speaker_quotations/nt_review.tsv (field addressee: the Greek word ids that name the
                   hearer in the text, "-" for none), where the rules below go wrong; the number is that word's own
    messenger      (Hebrew, v0.6) the hearer of the messenger's own speech: the words a formula opens (כֹּה אָמַר יְהוָה, the
                   first clause of the quotation around them) are said to the one that quotation is said to, where its inquit
                   names that one; and the formula's own אֶל phrase for the quotation it stands in
    turn           neither; the quotation answers the one before it (same or previous verse, another speaker, said to this
                   speaker): that one's speaker is the addressee. A Greek quotation inside another answers the one before it
                   inside the same quotation (the people of a parable), and only where its own speaker is known. Never the
                   quotation around it (v0.6: words quoted inside a speech are no reply to it)
    ''             unknown
  relation (speaker to addressee): parent_to_child, child_to_parent, spouse, sibling, divine_to_human, human_to_divine,
    to_group, '' otherwise. From ACAI's kinship and entity types; no social rank is guessed.
  persons.tsv     one row per entity that speaks or is addressed: entity, type, gender, character ids, quotations spoken,
                  quotations addressed, father, mother, partners, children (counts from ACAI kinship)
  checks.md, build.json
A quotation's first clause can be the inquit of the quotation inside it (וְאָמַרְתָּ אֵלָיו · כֹּה אָמַר יְהוָה; λέγει δὲ αὐτός ·
Εἶπεν Κύριος τῷ Κυρίῳ μου): each quotation takes the inquit before it, never its own first clause (Greek from 2026-11-28, the
Tanakh from v0.5: until then a quotation that opened with such a clause took the hearer named in it, כֹּה תֹאמַר אֶל יוֹאָב said
to Joab and not to the messenger, and the quotation inside had none).
A Greek quotation inside another (layout `quotation_level` 2 and deeper) is a row of its own, with its own speaker and hearer;
its words are not counted with the quotation around it (so the "you" of a cited psalm no longer speaks for Peter's hearers).
v0.6, the Tanakh's hearers (each rule can be left out with --without NAME, to measure it; all left out gives v0.5's rows):
  lemor         לֵאמֹר alone names no hearer, the clause it hangs on does (וַיְדַבֵּר יְהוָה אֶל מֹשֶׁה · לֵּאמֹר): a verb of speaking,
                sending, swearing, prophesying, writing or coming, or the word that "was to" someone, with its אֶל / לְ phrase
                (עַל with five of them; קָרָא with אֶל only: with לְ it names). It gives way to the speech's own "you" where the
                two differ, and to a speech that sends its hearers on to that one (כֹּה תֹאמְרוּן אֶל חִזְקִיָּהוּ)
  about         the inquit's phrase is whom the speech is about and not its hearer where the speech has that one in the third
                person and never as "you" (אָמַר יְהוָה אֶל שְׁמַעְיָה … הִנְנִי פֹקֵד עַל שְׁמַעְיָה, Jeremiah 29:31); not where the
                clause that names them is a command to speak (דַּבֵּר אֶל אַהֲרֹן). Greek: πρός + accusative where the speech
                has the same noun and no "you" (πρὸς μὲν τοὺς ἀγγέλους λέγει · Ὁ ποιῶν τοὺς ἀγγέλους αὐτοῦ, Hebrews 1:7)
  messenger     the basis above
  first_person  the speech's own first clause says whom it is said to (מַה נֹּאמַר לַאדֹנִי, וְאָמַרְתִּי לְלֹא עַמִּי)
  plural_word   a plural "you" is not one person even where most of the speech's "you" are singular (the person is kept in
                member_of_plural by the rule that was there); a people under its father's name is (Israel)
  collective    number plural for a group entity and, in Greek, for λαός, ὄχλος, πλῆθος named in the inquit (basis entity)
  phrase        לִפְנֵי X and עַל לֵב X name X where X is a person, a deity or a group (not פָּנֶה, not לֵב; לִפְנֵי מוֹתוֹ names
                no one), and a phrase without a head of its own counts only under a hearer's preposition
  inside        the turn step's limit above
Not read: BHSA, TBTA, English text (ACAI ids are English names: the release codes them).
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import json
import sqlite3
import subprocess
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = DATA / "addressees"
NFC = lambda s: unicodedata.normalize("NFC", s)   # noqa: E731
PREP_HBO = {NFC(p) for p in ("אֶל", "לְ", "עַל")}
OBJ_HBO = {"6680"}                                    # צִוָּה: the one commanded is the object
PREP_GRC = {"πρός"}
YOU_GRC = NFC("σύ")
OBJ_GRC = {"ἐρωτάω", "ἐπερωτάω", "παρακαλέω", "παραγγέλλω", "ἐπιτιμάω"}
KIN = {"father", "mother", "offspring", "partner", "sibling"}
SPK_TO = {"father": "child_to_parent", "mother": "child_to_parent", "offspring": "parent_to_child", "partner": "spouse", "sibling": "sibling"}
SPK_FROM = {"father": "parent_to_child", "mother": "parent_to_child", "offspring": "child_to_parent", "partner": "spouse", "sibling": "sibling"}
COLS = ["corpus", "quote", "first", "speaker_id", "speaker", "addressee", "addressee_id", "basis", "addressee_words", "second_person",
        "agree", "plural", "relation", "number", "number_basis", "member_of_plural", "level", "around"]
SINGLE = ("person", "deity")                          # entity kinds that cannot be a plural hearer
THUS_HBO = "3541"                                     # כֹּה: with a third person of אָמַר the messenger formula
SAY_HBO = "0559"
COLLECTIVE_GRC = {NFC(x) for x in ("λαός", "ὄχλος", "πλῆθος")}   # a gathering named by a singular noun is heard as many
# the verbs לֵאמֹר hangs on whose אֶל / לְ / עַל phrase names the hearer: the verbs of speaking of build_quote_frames, and those
# of sending, of the word that comes to someone, of swearing, prophesying, writing and coming (וַיָּבֹא אֵלָיו … לֵאמֹר)
LEMOR_ON = {"0559", "1696", "7121", "6680", "6030", "7592", "5046", "2199", "6817", "6419", "0560", "4449",
            "7971", "1961", "7650", "5012", "3789", "0935"}
FACE_HBO = {"6440", "3820", "3824"}                   # פָּנֶה in לִפְנֵי; לֵב, לֵבָב in דִּבֶּר עַל לֵב
LEMOR_AL = {"6680", "7971", "1961", "5012", "1696"}     # … and those whose עַל phrase does (צִוָּה עָלָיו; not הִתְפַּלֵּל עֲלֵיהֶם)
NAME_HBO = "7121"                                     # קָרָא: with אֶל "call to", with לְ "name"
RULES = ("about", "lemor", "messenger", "first_person", "plural_word", "collective", "phrase", "inside")   # v0.6, each can be left out (--without)


REVIEW = HERE.parents[1] / "resources" / "speaker_quotations" / "nt_review.tsv"


def tsv(p: Path):
    return csv.DictReader((l for l in open(p, encoding="utf-8") if not l.startswith("#")), delimiter="\t")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nt-layout", type=Path, default=DATA / "nt-clause-layout", help="the Greek clause layout to read")
    ap.add_argument("--quote-frames", type=Path, default=DATA / "quote-frames")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--without", default="", help="rules left out, to measure against (comma-separated): " + ", ".join(RULES))
    args = ap.parse_args(argv)
    out_dir = args.out
    off = {x for x in args.without.split(",") if x}
    if off - set(RULES):
        raise SystemExit(f"--without: not a rule: {sorted(off - set(RULES))}")
    m = sqlite3.connect(f"file:{HERE / 'macula-spine.db'}?mode=ro", uri=True)
    w = {k: (lang, cls or "", (st or "").zfill(4)[:4] if lang == "hbo" else "", NFC(lem or ""), pers or "", num or "")
         for k, lang, cls, st, lem, pers, num in m.execute("select key, lang, class, strong, lemma, person, number from macula_words")}
    participle = {k[:12]: (t or "").startswith("participle") for k, t in
                  sqlite3.connect(f"file:{HERE / 'lowfat-hbo.db'}?mode=ro", uri=True).execute(
                      "select key, type from lowfat_words where class = 'verb'")}
    # word -> entity: reference-status referents first (they follow chains), then ACAI's own links
    ref, heads = {}, collections.defaultdict(collections.Counter)
    for r in tsv(DATA / "reference-status/np.tsv"):
        if r["referent"] and not r["referent"].startswith("unresolved"):
            ref[r["head"]] = r["referent"]
        if r["animacy"] and r["head"] in w and w[r["head"]][0] != "grc" and w[r["head"]][1] == "noun":
            heads[w[r["head"]][2]][r["animacy"] in ("person", "deity")] += 1
    animate = {st_ for st_, c in heads.items() if c[True] > c[False]}     # Hebrew nouns that mostly name a person or a deity
    acai = {}
    for r in tsv(DATA / "entities/entity_words.tsv"):
        if r["kind"] in ("explicit", "pronominal", "subject"):
            acai.setdefault(r["word"], r["entity"])                  # full ACAI ids: Saul.2 is not Saul
    ents = {r["entity"]: r for r in tsv(DATA / "entities/entities.tsv")}
    peoples = {"person:" + e.split(":", 1)[1] for e in ents if e.startswith("group:")}   # a person whose name is a people's (Israel)
    char_ent = {r["character"]: r["entity"] for r in tsv(DATA / "entities/characters.tsv")}
    ent_chars = collections.defaultdict(set)
    for c, e in char_ent.items():
        if e:                                                         # a character joined to no entity is no one's id (to v0.7 an
            ent_chars[e].add(c)                                       # empty hearer listed all of them)
    kin = collections.defaultdict(dict)
    kcount = collections.defaultdict(collections.Counter)
    for r in tsv(DATA / "entities/kinship.tsv"):
        a, b = r["entity"], r["other"]
        if r["relation"] in KIN:
            kin[a][b] = r["relation"]
            kcount[a][r["relation"]] += 1

    def entity(word: str) -> str:
        return ref.get(word) or acai.get(word) or ""

    # clause order, quotation per clause, words per clause
    words, order, above = {}, [], {}
    for corpus, sub, field in (("hbo", DATA / "clause-layout", "clause_key"), ("grc", args.nt_layout, "first")):
        for f in sorted((sub / "clauses").glob("*/*.jsonl")):
            for line in open(f, encoding="utf-8"):
                r = json.loads(line)
                k = r[field]
                if k not in words:
                    words[k] = []
                    order.append((corpus, k))
                    if corpus == "hbo" and r.get("parent_key"):
                        above[k] = r["parent_key"]              # the clause a Hebrew clause hangs on (לֵאמֹר on its verb of speaking)
                words[k].extend(r["words"])
    frame = {r["clause_key"]: r for r in tsv(args.quote_frames / "clauses.tsv")}
    roles = collections.defaultdict(list)
    for r in tsv(DATA / "arg-roles/roles.tsv"):
        roles[r["clause_key"]].append(r)
    # quotations: speaker id, words, opening clause, inquit clause
    q_speaker, q_words, q_first, q_inquit, q_order = {}, collections.defaultdict(list), {}, {}, []
    q_around = {}                                                  # a quotation inside another -> the one around it
    for r in tsv(DATA / "speaker-layer/quotations.tsv"):
        q_speaker[r["id"]] = r["speaker_id"]
        if r.get("parent"):
            q_around[("hbo", r["id"])] = r["parent"]
    for f in sorted((args.nt_layout / "clauses").glob("*/*.jsonl")):
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            if r["quotation"]:
                q_speaker.setdefault(r["quotation"], r["speaker_id"] or "")
                if r.get("quotation_parent"):
                    q_around[("grc", r["quotation"])] = r["quotation_parent"]
    pending = {}
    for corpus, k in order:
        fr = frame.get(k)
        if fr is None:
            continue
        q = fr["quote"]
        if q:
            q_words[(corpus, q)].extend(words[k])
            if fr["opens"] == "1" and (corpus, q) not in q_first:
                q_first[(corpus, q)] = k
                q_order.append((corpus, q))
                if pending.get(corpus) and pending[corpus][:5] == k[:5]:
                    q_inquit[(corpus, q)] = pending.pop(corpus)
        if fr["inquit"] == "1":                             # a quotation's first clause can introduce the one inside it (λέγει δὲ
            pending[corpus] = k                             # αὐτός · Εἶπεν Κύριος τῷ Κυρίῳ μου · Κάθου …; וְאָמַרְתָּ אֵלָיו כֹּה־אָמַר יְהוָה),
                                                            # so it is noted after the quotation it opens has taken its own inquit

    def from_inquit(corpus: str, ck: str, inside: set = frozenset()):
        for r in roles.get(ck, []):
            head = r["head"]
            if corpus == "grc" and head in inside:                    # a word of the quotation itself is not its inquit's hearer
                continue                                              # (γέγραπται ὅτι · τοῖς ἀγγέλοις αὐτοῦ ἐντελεῖται, one clause)
            hw = w.get(head, ("", "", "", "", "", ""))
            if not head and corpus == "hbo":                          # אֵלָיו "to him": the hearer is the preposition's suffix,
                if "phrase" not in off and not (r["relation"] == "pp" and NFC(r["prep_lemma"]) in PREP_HBO):
                    continue                                          # only of a hearer's preposition (not any phrase without a head)
                for x in [y for y in r["words"].split() if y != r["prep"]] + ([r["prep"]] if r["prep"] else []):
                    e = entity(x)                                     # ACAI links the suffix (its own word id) or the preposition
                    if e:
                        return e, x, ""
                continue
            if not head:
                continue
            if corpus == "hbo" and hw[2] in FACE_HBO and "phrase" not in off:
                # לִפְנֵי "before": the hearer is not פָּנֶה but the one it is the face of, where that is a person, a deity or a
                # group (an entity, or a noun reference-status mostly has as a person: וַיֹּאמֶר לִפְנֵי יְהוֹנָתָן, לִפְנֵי הַמֶּלֶךְ) and
                # the verb is not קָרָא (וַיִּקְרְאוּ לְפָנָיו "they cried out before him"); לִפְנֵי מוֹתוֹ names no one. The same
                # for the heart one speaks to (וַיְדַבֵּר עַל לְבָבָם)
                ws_ = r["words"].split()
                dep = next((x for x in ws_[ws_.index(head) + 1:] if entity(x).split(":")[0] in ("person", "deity", "group")
                            or (w.get(x, ("",) * 6)[1] == "noun" and w[x][2] in animate)), None) if head in ws_ else None
                called = bool(r["verb"]) and w.get(r["verb"], ("",) * 6)[2] == NAME_HBO
                if dep and not called and r["relation"] == "pp":
                    return (entity(dep) or f"lemma:{w[dep][3]}"), dep, w[dep][5]
                continue
            if hw[1] == "verb" and not (corpus == "hbo" and participle.get(head, False)):
                continue                                              # לֵאמֹר and other infinitives; a participle (נֹשֵׂא "bearer") can be the hearer
            verb = w.get(r["verb"], ("", "", "", "", "", "")) if r["verb"] else None
            ok = False
            if corpus == "hbo":
                ok = (r["relation"] == "pp" and NFC(r["prep_lemma"]) in PREP_HBO and r["role"] not in ("location", "time", "standard")) \
                    or (r["relation"] == "o" and verb is not None and verb[2] in OBJ_HBO)
            else:
                ok = (r["relation"] == "io" and r["case"] == "dative") or (NFC(r["prep_lemma"]) in PREP_GRC and r["case"] != "dative") \
                    or (r["relation"] == "o" and verb is not None and verb[3] in OBJ_GRC)
            if ok:
                e = entity(head)
                if e or hw[3]:
                    return (e or f"lemma:{hw[3]}"), head, hw[5]
        return "", "", ""

    def second(x: str) -> bool:
        """a second-person word: a verb form, or the Greek pronoun σύ / ὑμεῖς (the spine gives a pronoun no person, so until
        2026-11-28 the Greek count was of verbs alone and missed σου, ὑμῖν, ὑμᾶς)"""
        i = w.get(x, ("",) * 6)
        return i[4] == "second" or (i[0] == "grc" and i[3] == YOU_GRC)

    def second_number(qws: list) -> str:
        """the number most of the quotation's second-person words have: at least 2 such words and 2/3 of them"""
        c = collections.Counter(w.get(x, ("",) * 6)[5] for x in qws if second(x))
        tot = c["singular"] + c["plural"]
        for n in ("singular", "plural"):
            if tot >= 2 and c[n] / tot >= 2 / 3:
                return n
        return ""

    def from_second(qws: list, number: str) -> str:
        """the entity most second-person words of that number point to; plural: a group only (2026-11-26: a few singular
        words linked to the deity outvoted many plural ones linked to nothing, as in Acts 2 and Matthew 5)"""
        c = collections.Counter()
        total = sum(1 for x in qws if second(x))
        for x in qws:
            e = acai.get(x, "")
            if not second(x) or e.split(":")[0] not in ("person", "deity", "group"):
                continue
            if number and w[x][5] != number:
                continue
            if (number == "plural" or (w[x][5] == "plural" and "plural_word" not in off and e not in peoples)) \
                    and e.split(":")[0] in SINGLE:
                continue                                           # a plural "you" is never one person, whatever the speech's
                                                                   # majority (but a people under its father's name: Israel)
            c[e] += 1
        if not c:
            return ""
        e, k = c.most_common(1)[0]
        return e if k >= total / 3 else ""                         # at least a third of all its second-person words

    def spoken_of(e: str, qws: list, src: str) -> bool:
        """the speech speaks of e in the third person (a third-person verb or pronoun linked to e) and none of its
        second-person words is linked to e: אֶל / עַל / לְ with a verb of saying then names whom the speech is about
        (וּלְגָד אָמַר · בָּרוּךְ מַרְחִיב גָּד). Not where the clause that names e commands the speech (צַו אֶת אַהֲרֹן, דַּבֵּר
        אֶל … a second person): what is to be said to someone may speak of them in the third person, as the laws do"""
        if any(w.get(x, ("",) * 6)[1] == "verb" and w.get(x, ("",) * 6)[4] == "second" for x in words.get(src, [])):
            return False
        return any(w.get(x, ("",) * 6)[4] == "third" and entity(x) == e for x in qws) \
            and not any(second(x) and entity(x) == e for x in qws)

    def basis_is_pros(ik: str, aw: str) -> bool:
        """the hearer word aw stands under πρός in the Greek inquit clause ik"""
        return any(NFC(r["prep_lemma"]) == "πρός" and aw in r["words"].split() for r in roles.get(ik, []))

    def formula(ck: str) -> bool:
        """the messenger formula: כֹּה with a third person of אָמַר"""
        i = [w.get(x, ("",) * 6) for x in words.get(ck, [])]
        return any(x[2] == THUS_HBO for x in i) and any(x[1] == "verb" and x[2] == SAY_HBO and x[4] == "third" for x in i)

    # the words a messenger formula opens: quotation around (whose first clause is the formula) -> the quotation it introduces
    opened = {}
    if "messenger" not in off:
        for (corpus, q), ik in q_inquit.items():
            around = q_around.get((corpus, q))
            if corpus == "hbo" and around and q_first.get((corpus, around)) == ik and formula(ik):
                opened[around] = q
    result = {}                                                    # (corpus, quotation) -> (addressee, its words, number, member, basis)
    reviewed = {}                                                  # Greek quotation -> the word ids that name its hearer
    if REVIEW.exists():
        for r in tsv(REVIEW):
            if r["field"] == "addressee":
                reviewed[r["word_start"]] = [] if r["value"] == "-" else r["value"].split(",")
    rows, st = [], collections.Counter()
    last_by_corpus = {}
    spoke, heard = collections.Counter(), collections.Counter()
    for corpus, q in q_order:
        sid = q_speaker.get(q, "")
        spk = char_ent.get(sid, "")
        ik = q_inquit.get((corpus, q))
        add, aw, num = from_inquit(corpus, ik, set(q_words[(corpus, q)])) if ik else ("", "", "")
        src = ik                                                      # the clause the hearer is named in
        if corpus == "hbo" and ik and not add and frame[ik]["inquit_form"] == "lemor" and "lemor" not in off:
            # לֵאמֹר alone names no hearer: the clause it hangs on does (וַיְדַבֵּר יְהוָה אֶל מֹשֶׁה · לֵּאמֹר), where that clause
            # stands in the same quotation (or in none) as לֵאמֹר and not more than a verse before it
            up = above.get(ik)
            verbs = {w[x][2] for x in words.get(up, []) if x in w and w[x][1] == "verb"} if up else set()
            if up and up in frame and frame[up]["quote"] == frame[ik]["quote"] and 0 <= int(ik[:8]) - int(up[:8]) <= 1 \
                    and verbs & LEMOR_ON and w.get(words[ik][0], ("",) * 6)[3] == NFC("לְ"):
                add, aw, num = from_inquit(corpus, up, set(q_words[(corpus, q)]))
                if add and NAME_HBO in verbs and not any(
                        NFC(r["prep_lemma"]) == NFC("אֶל") and aw in r["words"].split() for r in roles.get(up, [])):
                    add, aw, num = "", "", ""                         # וַתִּקְרָא לַנַּעַר אִי־כָבוֹד · לֵאמֹר: named, not spoken to
                if add and not verbs & LEMOR_AL and any(
                        NFC(r["prep_lemma"]) == NFC("עַל") and aw in r["words"].split() for r in roles.get(up, [])):
                    add, aw, num = "", "", ""                         # כָּתַבְתָּ עָלֶיהָ, לִקְרֹא עָלֶיךָ: written on, said of
                k1 = q_first[(corpus, q)]
                told = add and any(x in w and w[x][1] == "verb" and w[x][2] in (SAY_HBO, "1696") and w[x][4] == "second"
                                   for x in words.get(k1, []))
                if told and from_inquit(corpus, k1, frozenset())[0] == add:
                    # וַיִּשְׁלַח מַלְאָכִים אֶל חִזְקִיָּהוּ · לֵאמֹר · כֹּה תֹאמְרוּן אֶל חִזְקִיָּהוּ: the speech sends its hearers to the one
                    # the clause named
                    add, aw, num = "", "", ""
                    st[(corpus, "lemor: the speech is a commission to others")] += 1
                src = up
                st[(corpus, "lemor: hearer from the clause it hangs on")] += bool(add)
        if corpus == "grc" and add and aw and "about" not in off and basis_is_pros(ik, aw) \
                and not any(second(x) for x in q_words[(corpus, q)]) \
                and any(w.get(x, ("",) * 6)[3] == w[aw][3] and w[x][1] == "noun" for x in q_words[(corpus, q)]):
            # πρός + accusative is "with regard to" where the speech names the same ones in the third person and has no "you":
            # πρὸς μὲν τοὺς ἀγγέλους λέγει · Ὁ ποιῶν τοὺς ἀγγέλους αὐτοῦ πνεύματα (Hebrews 1:7)
            add, aw, num = "", "", ""
            st[(corpus, "about: inquit phrase not the hearer")] += 1
        if corpus == "hbo" and add and not add.startswith("lemma:") and "about" not in off and spoken_of(add, q_words[(corpus, q)], src):
            add, aw, num = "", "", ""                                 # אָמַר אֶל / עַל / לְ: whom the speech is about (Jeremiah 29:31)
            st[(corpus, "about: inquit phrase not the hearer")] += 1
        via = ""
        if corpus == "hbo" and not add and q in opened:               # כֹּה אָמַר אֲדֹנָי יְהוִה לִירוּשָׁלִַם opens the quotation inside this
            inner = q_words[(corpus, opened[q])]                      # one: the hearer the formula names is this one's too
            add, aw, num = from_inquit(corpus, q_first[(corpus, q)], set(inner))
            if add and not add.startswith("lemma:") and "about" not in off and spoken_of(add, inner, q_first[(corpus, q)]):
                add, aw, num = "", "", ""
            via = "messenger" if add else ""
        if add and add == spk:
            add, aw, num, via = "", "", "", ""                        # "the angel who spoke with me" names the speaker, not the hearer
        snum = second_number(q_words[(corpus, q)])
        sec = from_second(q_words[(corpus, q)], snum)
        if sec == spk:
            sec = ""
        if add and src != ik and not via and sec and sec != add:
            # the hearer found one clause away from לֵאמֹר gives way to the one the speech's own "you" points to, where they
            # differ (שְׁלַחְתֶּם אֹתִי אֶל יְהוָה … לֵאמֹר · הִתְפַּלֵּל בַּעֲדֵנוּ is said to "me"; of the places read, the "you" was
            # right in six and the phrase in one)
            add, aw, num = "", "", ""
            st[(corpus, "lemor: gives way to the speech's own you")] += 1
        member = ""
        if add and num == "plural" and add.split(":")[0] in SINGLE:
            # "said to them" resolved to one of them (Andrew, James): not the hearer (2026-11-26, research's Swahili check)
            member = add
            group = sec if sec.split(":")[0] == "group" else ""
            hw = w.get(aw, ("",) * 6)
            add = group or (f"lemma:{hw[3]}" if hw[3] else "")
            st[(corpus, "plural_member_dropped")] += 1
        basis = (via or "inquit") if add else ""
        if corpus == "grc" and q in reviewed:
            named = [(entity(x), x) for x in reviewed[q]]
            if any(x not in w for _, x in named):
                raise SystemExit(f"nt_review.tsv: quotation {q}: an addressee word is not a Greek word: {reviewed[q]}")
            add, aw = next(((e, x) for e, x in named if e), ("", ",".join(reviewed[q])))
            if not add and reviewed[q]:
                add = f"lemma:{w[reviewed[q][0]][3]}"
            num = w[aw.split(",")[0]][5] if aw else ""
            basis, member, sec = ("review" if reviewed[q] else ""), "", ""
        if not add and sec:
            add, basis = sec, "second_person"
        outer = result.get((corpus, q_around.get((corpus, q), "")))
        if corpus == "hbo" and not add and outer and outer[0] and outer[4] in ("inquit", "messenger") \
                and opened.get(q_around[(corpus, q)]) == q:
            # the words a messenger formula opens are said to the hearer of the messenger's own speech (כֹּה אָמַר יְהוָה ·
            # בְּנִי בְכֹרִי יִשְׂרָאֵל is said to Pharaoh, as וְאָמַרְתָּ אֶל פַּרְעֹה before it), where the text names that hearer
            # (not one found by turn or from the speech's "you": of 26 read, the two wrong ones had taken such a hearer)
            (add, aw, num, member), basis = outer[:4], "messenger"
        if corpus == "hbo" and not add and "first_person" not in off:
            k1 = q_first[(corpus, q)]                                 # מַה נֹּאמַר לַאדֹנִי: the speaker says whom they speak to
            v1 = frame[k1]["speech_verb"]
            if v1 and w.get(v1, ("",) * 6)[4] == "first":
                add, aw, num = from_inquit(corpus, k1, frozenset())
                if add and add == spk:
                    add, aw, num = "", "", ""
                basis = "inquit" if add else ""
                st[(corpus, "first person: hearer named in the speech's own first clause")] += bool(add)
        turns = (corpus, q_around.get((corpus, q), "")) if corpus == "grc" else corpus      # Greek: among the quotations of one level
        prev = last_by_corpus.get(turns)
        # a reply: the one before (same or previous verse, another speaker) was said to this speaker. Where the inquit names the
        # addressee, this holds 0.85 (Hebrew) and 0.75 (Greek); without "said to this speaker" only 0.5 to 0.65, so not used
        if not add and basis != "review" and q not in reviewed and prev and prev[1] and prev[1] != spk and prev[2] == spk and int(q_first[(corpus, q)][:8]) - int(prev[0][:8]) <= 1 \
                and (spk or corpus != "grc" or (corpus, q) not in q_around) \
                and (prev[3] != q_around.get((corpus, q)) or "inside" in off):
            # (not a reply: words quoted inside the speech before them, כֹּה אָמַר … · וְקִבַּצְתִּי אֶתְכֶם is not said to the one quoting)
            add, basis = prev[1], "turn"
        last_by_corpus[turns] = (q_first[(corpus, q)], spk, add, q)
        result[(corpus, q)] = (add, aw, num, member, basis)
        agree = ""
        if basis == "inquit" and not add.startswith("lemma:") and sec:
            agree = "1" if sec == add else "0"
        et = ents.get(add, {}).get("type", "")
        if basis == "review" and num in ("singular", "plural"):
            number, nbasis = num, "review"
        elif snum:                                   # the speech's own "you" first: John 14:23 is said to Judas, its "you" plural
            number, nbasis = snum, "second_person"
        elif basis in ("inquit", "messenger") and num != "plural" and (et == "group" or (
                corpus == "grc" and "collective" not in off and w.get(aw, ("",) * 6)[3] in COLLECTIVE_GRC)):
            number, nbasis = "plural", "entity"                         # "to the crowd" (ὄχλῳ), πρὸς τὸν λαόν: a collective, heard as many
        elif basis in ("inquit", "messenger") and num in ("singular", "plural"):
            number, nbasis = num, "inquit_word"
        elif et:
            number, nbasis = ("plural" if et == "group" else "singular"), "entity"
        else:
            number, nbasis = "", ""
        plural = "1" if et == "group" or num == "plural" or number == "plural" else "0"
        stype = ents.get(spk, {}).get("type", "")
        rel = ""
        if spk and add and not add.startswith("lemma:"):
            if add in kin.get(spk, {}):                                 # ACAI: (A, father, B) = B is A's father
                rel = SPK_TO.get(kin[spk][add], "")
            elif spk in kin.get(add, {}):
                rel = SPK_FROM.get(kin[add][spk], "")
            elif stype == "deity" and et == "person":
                rel = "divine_to_human"
            elif stype == "person" and et == "deity":
                rel = "human_to_divine"
            elif et == "group":
                rel = "to_group"
        aid = ",".join(sorted(ent_chars.get(add, set())))
        rows.append([corpus, q, q_first[(corpus, q)], sid, spk, add, aid, basis, aw, sec, agree, plural, rel, number, nbasis, member,
                     frame[q_first[(corpus, q)]]["level"], q_around.get((corpus, q), "")])
        st[(corpus, "number:" + (number or "none") + ":" + (nbasis or "-"))] += 1
        st[(corpus, "quotations")] += 1
        st[(corpus, "basis:" + (basis or "unknown"))] += 1
        if agree:
            st[(corpus, "agree:" + agree)] += 1
        if rel:
            st[(corpus, "relation:" + rel)] += 1
        if spk:
            spoke[spk] += 1
        if add and not add.startswith("lemma:"):
            heard[add] += 1
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "quotations.tsv", "w", encoding="utf-8") as f:
        f.write("\t".join(COLS) + "\n")
        f.writelines("\t".join(r) + "\n" for r in rows)
    with open(out_dir / "persons.tsv", "w", encoding="utf-8") as f:
        f.write("entity\ttype\tgender\tcharacters\tspoke\taddressed\tfather\tmother\tpartners\tchildren\n")
        for e in sorted(set(spoke) | set(heard)):
            r, k = ents.get(e, {}), kcount.get(e, collections.Counter())
            f.write(f"{e}\t{r.get('type', '')}\t{r.get('gender', '')}\t{','.join(sorted(ent_chars.get(e, set())))}\t{spoke[e]}\t"
                    f"{heard[e]}\t{k['father']}\t{k['mother']}\t{k['partner']}\t{k['offspring']}\n")
    lines = ["# Addressees: checks", "", "| corpus | value | count |", "|---|---|---|"]
    lines += [f"| {c} | {v} | {n:,} |" for (c, v), n in sorted(st.items())]
    (out_dir / "checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    code = subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    (out_dir / "build.json").write_text(json.dumps({"schema": 1, "built": datetime.date.today().isoformat(), "code": code,
                                                "not_read": ["BHSA", "TBTA", "English text"]}, indent=1) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
