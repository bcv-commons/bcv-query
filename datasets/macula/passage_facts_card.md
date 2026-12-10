---
license: cc-by-sa-4.0
language:
  - hbo
  - arc
  - grc
pretty_name: Passage Facts
tags:
  - bible
  - hebrew
  - greek
  - speech
  - poetry
  - discourse
size_categories:
  - 10K<n<100K
---

# Passage Facts

Who is heard in a passage, what kind of speech it is, and how the text is set (song, poetic lines, prose), for the whole Bible. Each
fact is tied to exact words of the Hebrew or Greek text (MACULA word ids) and names its source and licence, so that it can be carried
through word alignments into any translation.

No fact is a model's reading of the text. A fact is a source's own value (`b.source`), read from the Hebrew or Greek grammar by a
fixed rule (`b.text`), inferred by a published rule from other facts (`b.rule`), or set by a review row (`b.review`).

| | |
|---|---|
| Built | @BUILT@ by `macula/build_passage_facts.py` (geza `@CODE@`, the commit of the whole repository) |
| Greek layout | @LAYOUT_PIN@; the same pin is in `build.json` (`layouts`). @GREEK_QUOTES@ |
| Size | 66 books, @FACTS@ facts (@SA_FACTS@ of them CC BY-SA 4.0); CC BY subset: @BY_FACTS@ facts |
| Schema | @SCHEMA@ (see *Versions*) |

## Files

| Path | What it holds |
|---|---|
| `data/<BOOK>.jsonl` | **all facts** of a book, one JSON object per line. Licence of the whole: CC BY-SA 4.0 |
| `data-cc-by/<BOOK>.jsonl` | **only the facts of sources that are not share-alike**. Licence: CC BY 4.0 |
| `codes.tsv` | the decoding table: every code in the data, with its English meaning, its source, and notes |
| `sources.tsv` | the sources: licence, share-alike or not, enabled or not, attribution wording, what each gives |
| `mood_families.tsv` | the mood families: Hebrew and Greek head words, the SDBH and Louw-Nida domains and lemmas that mark each |
| `build.json` | sources used, input hashes and pins, counts per book, and `checks`: how well each source landed on the words |
| `SHA256SUMS` | the sha256 of every file |

## A fact

```json
{"id": "EXO.00001", "kind": "quote", "value": "qt.normal", "first": "020010090041", "last": "020010100192", "ref": "EXO 1:9-10",
 "basis": "b.source", "precision": "p.word", "src": ["clear", "layer"], "lic": "CC BY 4.0",
 "level": 1, "quote": "q00503", "found": "qf.block", "speaker": "מֶלֶךְ", "speaker_ref": ["020010080021"], "speaker_by": "sb.inquit",
 "speaker_id": "c0073", "speaker_name": "פַּרְעֹה", "speaker_name_ref": ["020010220021"]}
```

@FIELDS@

The data holds no English. To show a fact in English, look its codes up in `codes.tsv`. Speakers are named by the Hebrew or Greek
words of the text; a `frame` fact gives the verb's lemma.

## What the facts are

@KINDS@

## Sources and licence

@SOURCES@

**Why two folders.** Facts from share-alike sources (unfoldingWord, MAM, the UBS dictionaries) can only be shared under CC BY-SA 4.0,
so `data/`, which holds all facts, is CC BY-SA 4.0 as a whole. Every other fact stays under its own licence (CC BY 4.0, MIT, public
domain), and `data-cc-by/` holds exactly those, under CC BY 4.0. Each fact also says its own licence in `lic`.

**Attribution.** Name this dataset ("Passage Facts, bcv-commons") and the sources of the facts you use, with the wording in the
`attribution` column of `sources.tsv`. For Glyssen's delivery notes keep its MIT copyright notice.

Not included: The Bible Translator's Assistant (All the Word) and OpenText.org. Both are in `sources.tsv` but disabled, because
neither states an open licence.

## How well the sources landed

@CHECKS@

## Versions

A new build gets a new revision; a revision is never changed. Pin the revision. `schema` in `build.json` is the version of the fact
shape. It goes up only when a field is renamed, dropped or changes meaning; a new field, kind or code leaves it unchanged. Codes are
never renumbered. Anchors (`first`, `last`, `pieces`, `lines`, `at`, `after`) are a first version and may follow a link-type
specification later; that would be a schema change, listed here.

- v0.3.7: the New Testament's speech facts on greek-nt-clause-layout v0.11 (the speech mends of 2026-12-10, reported by
  bible-song-builder: 25 speeches the speaker data anchored at one end only are filled in from the Greek, spans added, cut or
  ended where the Greek shows it, a one-particle answer a quotation of its own, inner speakers with a `speaker_id`). New
  Testament `quote` facts 2,104 (2,060). Against v0.3.6, 405 facts are gone and 609 new, all in the New Testament: `quote` 220
  and 264, `force` 100 and 80, `voice` 34 and 66, `addressee` 7 and 47, `frame` and `domain` 1 and 48 each (the newly found
  speeches' introducing verbs), `note` 40 and 40, `delivery` 2 and 15, `mood` 0 and 1. A speech spanned by hand
  (`resources/speaker_quotations/span_corrections.tsv`) has `found` `qf.review`. Three Louw-Nida domains new to the codes
  table (101, 102, 103). The Tanakh's facts are those of v0.3.6.
- v0.3.6: the Greek `quote` facts are the Greek layout's quotations, as the Tanakh's are the speaker layer's; the Tanakh's
  files are the same as in v0.3.5, byte for byte. Read from the published layout v0.10 (the pin above), whose speech layer
  has the mends of 2026-11-29 (speeches joined over a verse the speaker data leaves out, turns across ὁ δέ apart again, more
  speeches inside speeches found).
  - A speech inside a speech is a `quote` of its own with `level` 2 or 3 and `parent`, the quote around it, in the Tanakh's
    codes: `qt.nested`, found by `qf.inner` (an inquit inside the speech, the translations as second witness: 264),
    `qf.translations` (the translations alone: 71) or `qf.messenger` (Τάδε λέγει: the seven letters of Revelation 2-3).
    Its first word is the layout's id of the quotation, its last word the last word of its last line; the speaker is the
    layout's (`sb.outer`, new: a first person in the inquit, so the speaker of the speech around it). 1,766 -> 2,060 Greek
    `quote` facts: 1,718 of level 1, 334 of level 2, 8 of level 3.
  - Level 1: one `quote` for each quotation of the layout. Where the layout joins spans of the speaker data (into the
    quotation before them), they are one quote, with `pieces` where words stand between them (21 quotes: the
    narrator's καὶ πάλιν, ὁ δέ, or words the speaker data left out); the nine speeches a review row joins are one quote each with
    `b.review` (among them Acts 22:3-21 and Revelation 1:17-3:22). 6 quotations of the speaker data have no line of their own
    in the layout and are marked `no_line`, without a speaker: one-word answers (Ναί., Οὔ., Ἀμήν); Luke 4:12 has its line now.
  - Facts on a quote follow: a speech inside a speech has its own `frame` (320 of 342; the formula's verb for Τάδε λέγει; none
    where the nearest verb is not one of saying, writing or reading: 22, Matthew 27:63 among them, where a participle stands
    between the inquit and the speech), `domain` (320),
    `addressee` (286: the one spoken to in the inquit, and the number of its own second-person forms, which the speech
    around it no longer counts), and `force` (413) and `note` (267) facts name it in `of`. It has no `delivery`: the speaker
    data gives none. A question is read as before, within the level-1 speech.
  - `id`: in the Greek books it is the fact's kind and first word (`LUK.quote.42004012010`; `.2`, `.3` for further facts
    of the same kind on the same word), and no longer a running number, so a fact added elsewhere leaves it as it is. The
    Tanakh keeps its running numbers. Every Greek `id` is new in this version; `quote` (the quotation's id in its source)
    is as before.
  - 18,148 -> 19,306 facts in the New Testament. `build.json` names the layout's repo, version and revision (`layouts`), and
    `code` is the commit of the whole repository (to v0.3.5: the last commit that touched the builder's own files).
- v0.3.5: the Greek New Testament built on greek-nt-clause-layout v0.9 (before: v0.7.1); the Tanakh's facts are the same as in
  v0.3.4. The layout cuts 16 lines where a speech inside a speech begins in the middle of a line, and it joins two speeches
  the speaker data had cut in two. In the facts: 7 `force` facts that lay on a line now cut are 10 facts on the new lines
  (Matthew 7:4, 7:22, 24:26, John 19:21, Acts 22:7, 22:13, 26:14); the `quote` of Acts 22:14-21 has Paul as its speaker, whose
  speech of 22:3-21 it continues (v0.3.4: Ananias, whose words in 22:14-16 are a speech inside Paul's); the `quote` of
  Revelation 2:29-3:22 keeps its speaker and names him by the joined speech's word; the `quote` of Luke 4:12 has no speaker in
  this version (the layout gives the line with Εἴρηται to no speech; to be mended there); one more `fm.tx.refrain` (Luke
  16:6-30, a speaking formula that now ends its line three times). 18,144 -> 18,148 facts in the New Testament. A fact's `id`
  is its place in the book's file in one version: in Matthew, Luke, John and Acts the facts after a new one have another `id`
  than in v0.3.4. The speeches inside speeches that the layout finds (its `quotation_level` 2 and 3) are not `quote` facts
  here: the Greek `quote` facts are still the speaker data's spans.
- v0.3.4: `quote` facts add `speaker_number`, `speaker_gender`, `speaker_name_number`, `speaker_name_gender` (asked by
  bible-song-builder): MACULA's number (`s`, `p`, `d`) and gender (`m`, `f`, `n`, `c`) of the head word of `speaker_ref` /
  `speaker_name_ref`, null where MACULA gives none (Hebrew proper names). Grammar, not meaning: אֱלֹהִים is plural and names
  one God; a collective (עַם) is singular. Nothing else changed.
- v0.3.3: no English meaning words left in the values. The psalm types are named by Hebrew terms with `head`
  (`fm.gn.tefillah_tsarah` תְּפִלָּה בְּצָרָה, `tefillat_tsibbur` תְּפִלַּת צִבּוּר, `tehillah` תְּהִלָּה, `todah` תּוֹדָה, `mivtach` מִבְטָח, `chokhmah` חָכְמָה,
  `melekh` מֶלֶךְ, `viduy` וִדּוּי, `tsiyyon` צִיּוֹן, `malkhut` מַלְכוּת, `tefillah` תְּפִלָּה, `qelalah` קְלָלָה, `aliyah` עֲלִיָּה לָרֶגֶל;
  were lament, communal lament, praise, thanksgiving, trust, wisdom, royal, penitential, zion, kingship, prayer, imprecation,
  pilgrimage); same facts. A psalm of distress is named as the Hebrew commentators name it, a prayer in distress, not
  קִינָה (a dirge): so the purpose `fm.pu.qinah` of v0.3.2 is now `fm.pu.tefillah_tsarah` תְּפִלָּה בְּצָרָה too. A mood fact's `marks` give a UBS domain as its `sd.*` / `ln.*` code (v0.3.1-2 printed the domain's
  English name). The mood families gain a third, Public Domain kind of mark: the words Metzudat Zion explains with one of a
  family's feeling terms (`mz:כעס`, `mz:יללה` …; `mood_families.tsv` column `commentary_terms`; source `metzudat_zion`).
- v0.3.2: the psalm purposes are named by Hebrew terms with `head`: `fm.pu.qinah` קִינָה (was lament), `fm.pu.tefillah`
  תְּפִלָּה (petition), `fm.pu.tehillah` תְּהִלָּה (praise), `fm.pu.todah` תּוֹדָה (thanks), `fm.pu.mivtach` מִבְטָח (confidence),
  `fm.pu.musar` מוּסָר (instruct). Same facts, new codes.
- v0.3.1: moods by the text's own feeling words. The `md.*` values of v0.3 were the sources' English mood words (Scriptura's
  At-a-Glance, Glyssen's deliveries); from v0.3.1 a mood is one of 9 families named by its Hebrew head word (`md.samach` שָׂמַח,
  `md.bakah` בָּכָה, `md.yare` יָרֵא, `md.aph` אַף, `md.bosh` בּוֹשׁ, `md.batach` בָּטַח, `md.tsarah` צָרָה, `md.ahav` אָהֵב, `md.sane`
  שָׂנֵא), defined in `mood_families.tsv` by UBS domains (SDBH, Louw-Nida) and lemmas, and a mood fact is kept only where Hebrew
  or Greek words in its span mark that family (`marked_by`, `marks`). Mood facts so carry UBS evidence and are CC BY-SA. Scriptura's
  At-a-Glance is now read for all 65 psalms that have it (39 of them from a picture by OCR, `read` picture): sections `sc.part` on
  62 psalms. The Ps 91 purpose (fm.pu) is read.
- v0.3: passage-level facts from three new sources, and the whole Bible's moods by rule. Schema unchanged (new kinds and codes
  only). 70,072 facts (67,718 in v0.2). New: `cue` 285, `link` 604, `mood` 381 (119 from Scriptura, 262 from
  deliveries), `fm.gn.*` 104 on 88 psalms, `fm.pu.*` 46, `sc.part` 85, `sc.np` 722, `nt.key_term` 40, chapter register 22.
  - Psalm types `fm.gn.*` (lament, praise, thanksgiving, trust, wisdom, royal …), read from the Tyndale Open Study Notes'
    introductions by fixed keyword rules, on the whole psalm or on the part the note gives. Every match was read against its
    note by Claude, not by a human. Purpose `fm.pu.*`, sections `sc.part`, moods `md.*`, background links `lk.background` (a psalm
    and a passage its Background Orientation cites) and key terms `nt.key_term` (a Hebrew word it explains) come from Scriptura's
    Psalms: Layer by Layer, a snapshot of 2026-11-18. The site has these pages for 65 psalms, so these facts cover 65 psalms. Only codes and places are stored, never the sources' English. Sources may
    disagree, and each fact stands on its own.
  - Moods beyond the Psalms: a speech whose Glyssen delivery names a feeling (angry, afraid, weeping …) gets that mood, by a
    fixed table (b.rule).
  - New kind `cue`: words that mark a register by their lemma, namely woe, a named lament, אֵיכָה opening Lamentations 1, 2
    and 4, blessing and hallelujah.
  - The chapter register: one delivery code that covers at least 40% of a chapter's words gives a chapter fact (Ezek 19, 27,
    32 lament; 1 Kgs 8, Neh 9 and Jonah 2 praying; Exod 15 and Judg 5 singing).
  - `fm.ms.song` carries `layout` song or list. List is Josh 12 and Esth 9, after b. Megillah 16b.
  - Greek NT paragraphs `sc.np`, from Nestle 1904.
  - MAM alignment corrected: a MAM word joined from two MACULA words, or a name inside a נוסח note, is now matched. Esther 9:7-10
    lists all ten sons. The poetic lines gain 495 words that v0.2 had left out, and none are lost. Verse halves with a gap between
    them fall from 69 to 6, and halves that divide at an oleh-weyored on a joined word now divide after it. Three paragraph
    marks are added: before Exod 34:1 and before Lev 7:22 and 7:28.
  - Left out: unfoldingWord's new psalm introductions with a Purpose line, because they credit Scriptura and would count it
    twice.
- v0.2: two new `form` codes read from the letters by rule: `fm.tx.acrostic` (13 acrostics: Ps 9, 25, 34, 37, 111, 112, 119, 145,
  Prov 31, Lam 1-4, each letter on its verse or poetic line; the broken acrostics of Ps 10 and Nah 1 are not found) and
  `fm.tx.refrain` (449 lines that come back in their chapter); `fm.tx.halves` (every poetic verse of Psalms, Proverbs and Job split
  at its main accent into half A and half B, the couplet, with the lines in each and the words that echo across them by lexeme or
  BDB root); `fm.ps.*` (the psalm headings' terms and סלה, הגיון, הללו יה on their words: 55 for the leader, 57 mizmor, 71 selah, 73
  ascribed to David). Built on the speaker layer v0.16 and the clause layouts v0.37.2 /
  v0.7.1; every other fact is the same as in v0.1 (62,663 facts; 67,718 with the new ones). Schema unchanged (new codes only).
- v0.1: first release.

## Feedback

Issues and requests: [bcv-commons/geza](https://github.com/bcv-commons/geza/issues).
