# Passage facts

Who is heard in a passage, what kind of speech it is, and how the text is set (song, poetic lines, prose), as facts tied to exact
words of the Hebrew and Greek text, each with its source. Built by `datasets/macula/build_passage_facts.py`:

    python -m macula.build_passage_facts --books EXO LUK --out DIR [--licence by-sa|by] [--update-codes] [--greek-layout PACKAGE]

No fact is a model's reading of the text. A fact is either a source's own value (`b.source`), read from the Hebrew or Greek grammar
by a fixed rule (`b.text`), inferred by a published rule from other facts (`b.rule`), or set by a review row whose reason is in this
repository (`b.review`).

## Files

| File | What it holds |
|---|---|
| `<BOOK>.jsonl` | the facts of one book, one JSON object per line |
| `codes.tsv` | **the decoding table**: every code in the data, with its English meaning, the source it comes from, and notes |
| `sources.tsv` | the sources: name, licence, share-alike or not, enabled or not, attribution wording, what each gives |
| `build.json` | the export's licence, the sources used, the input hashes and pins, counts per book, the facts left out (see *Licence*), and `checks` per book: how well each source landed on the words (notes placed, partial and not found; ULT alignment words placed and not found; speeches with an introducing verb; Leningrad and MAM paragraph marks at the same word; Nestle passages with printed lines) |
| `nestle1904_layout.tsv` | (input) the passages the Nestle 1904 edition prints set apart, read from the page images |

## A fact

```json
{"id": "EXO.00001", "kind": "quote", "value": "qt.normal", "first": "020010090041", "last": "020010100192", "ref": "EXO 1:9-10",
 "basis": "b.source", "precision": "p.word", "src": ["clear", "layer"], "lic": "CC BY 4.0",
 "level": 1, "quote": "q00503", "found": "qf.block", "speaker": "מֶלֶךְ", "speaker_ref": ["020010080021"], "speaker_by": "sb.inquit",
 "speaker_id": "c0073", "speaker_name": "פַּרְעֹה", "speaker_name_ref": ["020010220021"]}
```

| Field | Meaning |
|---|---|
| `id` | the fact's name in this build, the same in `of`, `parent`, `verb` and `from_facts`. A Hebrew book: a running number in the book's file (`EXO.00001`); it moves when a fact is added before it. A Greek book (from v0.3.6): the fact's kind and first word (`LUK.quote.42004012010`, for a quote the layout's own id of the quotation), with `.2`, `.3` for further facts of the same kind on the same word; it stays when facts elsewhere come or go |
| `kind` | what the fact is about: `voice`, `quote`, `frame`, `domain`, `delivery`, `force`, `addressee`, `section`, `form`, `note` (and, once enabled, TBTA's `listener`, `attitude`, `age_relation`, `tb_force`, `rhetorical`) |
| `value` | a code from `codes.tsv`. For `frame` it is the verb's lemma in Hebrew or Greek |
| `first`, `last` | the anchor: the first and last word of the stretch, as MACULA word keys (Hebrew 12 digits `BBCCCVVVWWWP`, a morpheme; Greek 11 digits `BBCCCVVVWWW`) |
| `pieces` | where words of another voice interrupt the stretch: its parts as `[first, last]` pairs. Greek: the speaker data's own spans, where the layout joins spans of one speaker into one quotation; the words between them are the narrator's (ὁ δέ, καὶ πάλιν) or words the speaker data left out |
| `lines` | for a printed layout: each printed line as `[first, last]` |
| `at` | the words a grammar rule read (the imperative, the vocative, the second-person forms) |
| `after` | for `section`: the word after which the break stands |
| `ref` | the verses, for reading; the anchor is `first`..`last` |
| `basis`, `precision` | how the fact was found (`b.*`) and how exact its anchor is: `p.word` exact words, `p.verse` the source speaks of whole verses |
| `src`, `lic` | the sources (keys of `sources.tsv`) and the licence of the fact (CC BY-SA 4.0 if any of its sources is share-alike) |
| `of` | the fact (a `quote`) this one describes |
| `level`, `parent` | for `quote`: 1 = spoken in the narrative or text, 2 = a speech inside a speech, …; `parent` the enclosing quote |
| `quote` | for `quote`: the quotation's id in its source: the speaker layer's (Hebrew), or `n` and the Greek layout's `quotation`, the quotation's first word |
| `no_line` | for a Greek `quote`: true where no line of the Greek layout has this quotation as its `quotation` (a one-word answer that stands in the line of its inquit; a quotation whose lines all belong to a speech inside it). The quote has its words from the speaker data and no speaker, since the layout names none |
| `speaker`, `speaker_ref` | for `quote`: who speaks, as the Hebrew or Greek lemmas of the words that name them, and those words' keys |
| `speaker_by` | how the speaker was named (`sb.*`) |
| `speaker_id`, `speaker_name`, `speaker_name_ref`, `members` | one person across speeches; that person's proper name in the text; for a group, its members' ids |
| `speaker_number`, `speaker_gender`, `speaker_name_number`, `speaker_name_gender` | for `quote` (from v0.3.4): MACULA's number (`s`, `p`, `d`) and gender (`m`, `f`, `n`, `c`) of the head word of `speaker_ref` / `speaker_name_ref`; null where MACULA gives none (Hebrew proper names). Grammar, not meaning: אֱלֹהִים is plural, עַם singular |
| `divine` | the source marks the speaker as God (Jesus, the Spirit) |
| `fit` | for a `note`: `partial` where the note quotes a text (UGNT, UHB) that differs a little from ours and at least 80% of its words were found in order; otherwise the match is exact |
| `tn_id` | for a `note`: the note's ID in unfoldingWord's Translation Notes, to look the note up there |
| `markers` | for the ULT's `form`: its paragraph marker per line (`q1`, `q2`: indent levels) |
| `start`, `end` | for a verse-precision `form`: whether the first and last verse are set that way in full (`cv.all`) or in part (`cv.part`) |

The data holds no English. To show a fact in English, look its codes up in `codes.tsv`. Delivery codes (`dl.*`), domain codes (`sd.*` SDBH, `ln.*` Louw-Nida, its code in the note column) and TBTA codes
carry the source's own wording; new values are appended with the next free number and never renumbered, so a code keeps its meaning across
builds.

## What each kind gives

| Kind | Rule | Sources |
|---|---|---|
| `voice` | `vc.narrator`: the words outside every speech (Hebrew books and Gospels, Acts). `vc.frame`: a text that is one speaker's from its start (a psalm's psalmist), with `speaker` | speaker layer; Clear |
| `quote` | each speech with its speaker, nesting, quote type (`qt.*`) and how it was found (`qf.*`). Hebrew: the speaker layer's quotations. Greek (from v0.3.6): the Greek layout's quotations. Level 1 is a quotation of the speaker data, with that source's words, quote type and basis; where the layout joins two of its spans, they are one quote (`pieces`; `b.review` where a review row joins them). Level 2 and deeper is a speech inside a speech that the layout found (`qt.nested`; `qf.inner` an inquit inside the speech, with the translations as a second witness; `qf.translations` the translations alone; `qf.messenger` the formula Τάδε λέγει): from the layout's id of the quotation, its first word, to the last word of its last line | Clear (CC BY), speaker layer / Greek layout |
| `frame` | the verb that introduces a speech: the nearest verb in the 15 words before it, not inside another speech of the same level, with no Greek sentence end between; a Hebrew לֵאמֹר gives way to the verb before it in its clause. About 2% of speeches have no introducing verb, and the nearest verb is then not one of speaking. A Greek speech inside a speech: found by the formula Τάδε λέγει, the formula's verb; otherwise the nearest verb only where it is one of saying, writing or reading (else no `frame`) | MACULA, clause layout |
| `domain` | the meaning domain of that verb in its place (Speak, Sing, Shout; Louw-Nida Speak/Talk, Inform/Announce, Question/Answer) | UBS dictionaries (CC BY-SA) |
| `delivery` | the speaker data's note on how a speech is delivered (praying, rebuking, singing). From v0.3 also the chapter's register: where one delivery covers at least 40% of a chapter's words, a fact on the whole chapter with `scope` chapter, `share` and `from_facts` (b.rule; Ezek 19, 1 Kgs 8, Neh 9, Jonah 2, Exod 15, Judg 5, Matt 5-7, 23) | Glyssen, carried in Clear's data |
| `force` | per clause segment, by the grammar alone, inside speech and outside it (a psalm's plea, a letter's command; `of` names the quote where there is one): imperative; Hebrew jussive and cohortative; prohibition (Hebrew אַל with a jussive, cohortative or yiqtol; Greek μή with an imperative, or with a second-person aorist subjunctive in a main clause); Greek exhortation (a first-person plural subjunctive in a main clause); question (a Hebrew interrogative word; in Greek every clause from the stop before to the question mark, inside the level-1 speech the mark stands in: a mark after a speech inside a speech often closes the outer speaker's question, so the words of both are in it); Greek vocative. A Greek main clause has no subordinator (ἵνα, ἐάν, ὅταν, ὡς, ὅς, τίς ...) in its tree node before the verb or in any node above it; μή ποτε / μή πως / μή που ("lest") and οὐ μή give no force. ἰδού, ἴδε and ἄγε are imperative in form but particles in use; they count neither here nor for `addressee`. Not given, as they need a reading: οὐ with a future as a command, לֹא with a yiqtol. The prohibition and exhortation rules and the whole-question extent were proposed by make-tanakh-research (2026-11-12) | MACULA, clause layout |
| `addressee` | `ad.sg`, `ad.pl`, `ad.both`: the number of the speech's own second-person forms. `ad.named`: the one spoken to in the inquit (Greek: the verb's A2 argument; Hebrew: the object of אֶל in the inquit's clause) | MACULA |
| `section` | petuchah and setumah, word-exact (a mark inside a verse stands after its word): the Leningrad Codex, and MAM's Aleppo Codex tradition, each as its own fact. From v0.3 `sc.part`: a psalm's sections as Scriptura's At-a-Glance divides them; `sc.np`: the Greek NT's paragraphs in Nestle 1904 (the digital edition's paragraphs that start a verse; printed lines of a set-apart passage are not breaks) | OSHB; MAM (CC BY-SA); Scriptura; Nestle 1904 |
| `form` | `fm.ms.song`: the Masoretic song layout, line by line (Exod 15, Deut 32, Judg 5, 2 Sam 22, some lists). `fm.ed.*`: Nestle 1904 prints the words as poetic lines, a hymn block, or lines quoted from the Scriptures (from the page images; printed lines from the digital edition). `fm.tr.poetry`: a translation sets the words in indented lines: the ULT line by line through its word alignment, the BSB by verse. `fm.tx.acrostic`: the first letters of verses or poetic lines follow the alphabet, each letter on its unit (from v0.2). `fm.tx.refrain`: a whole line that comes back in its chapter, each occurrence (from v0.2). `fm.tx.halves`: a poetic verse of Psalms, Proverbs or Job split at its main accent (oleh-weyored, else atnach) into half A and half B, with the MAM lines in each and the words that echo across them, the same lexeme or BDB root (from v0.2). `fm.ps.*`: the psalm headings' own terms on their words (kind of song, for the leader, instruments and tunes, occasion, ascription) and סלה, הגיון, הללו יה (Psalms, Habakkuk 3; from v0.2). `fm.gn.*` (from v0.3; Hebrew terms from v0.3.3): a psalm's type as Tyndale's study notes name it, by fixed keyword rules, on the whole psalm or on the part the note gives, named by a Hebrew term with `head` (`fm.gn.tefillah_tsarah` תְּפִלָּה בְּצָרָה, `tefillat_tsibbur` תְּפִלַּת צִבּוּר, `tehillah` תְּהִלָּה, `todah` תּוֹדָה, `mivtach` מִבְטָח, `chokhmah` חָכְמָה, `melekh` מֶלֶךְ, `viduy` וִדּוּי, `tsiyyon` צִיּוֹן, `malkhut` מַלְכוּת, `tefillah` תְּפִלָּה, `qelalah` קְלָלָה, `aliyah` עֲלִיָּה לָרֶגֶל). `fm.pu.*` (from v0.3; Hebrew terms from v0.3.2, `tefillah_tsarah` from v0.3.3): the psalm's purpose as Scriptura states it, named by a Hebrew term with `head` (`fm.pu.tefillah_tsarah` תְּפִלָּה בְּצָרָה, `fm.pu.tefillah` תְּפִלָּה, `fm.pu.tehillah` תְּהִלָּה, `fm.pu.todah` תּוֹדָה, `fm.pu.mivtach` מִבְטָח, `fm.pu.musar` מוּסָר). `fm.ms.song` carries `layout` song or list (from v0.3; list: Josh 12, Esth 9, b. Megillah 16b). Sources may disagree; each fact stands | MAM (CC BY-SA); Nestle 1904; ULT (CC BY-SA); BSB; MACULA and the layout (the `fm.tx.*` and `fm.ps.*` rules); BDB root groups (the echoes); Tyndale Open Study Notes (CC BY-SA); Scriptura (CC BY); the Talmud (the list layout) |
| `mood` | (from v0.3; families from v0.3.1) a feeling the Hebrew or Greek text marks on a stretch of text. The value is a family named by its Hebrew head word (`md.samach` = שָׂמַח, `md.bakah` = בָּכָה, `md.yare` = יָרֵא …; 9 families, defined in `mood_families.tsv` by SDBH and Louw-Nida domains and lemmas); `head` is the head word in the fact's language, `marked_by` the words that mark it and `marks` why. A fact is made where a source names a feeling (Scriptura's At-a-Glance for a psalm section, a Glyssen delivery for a speech) and the text's own words mark that feeling's family (b.rule); the source's mood word itself is not stored. A model reading of the rest is a separate dataset | UBS (CC BY-SA); MACULA; Scriptura; Glyssen / Clear |
| `link` | (from v0.3) `lk.background`: a psalm and a passage its Scriptura Background Orientation cites (`to`, `to_first`/`to_last`); no text | Scriptura (CC BY) |
| `cue` | (from v0.3) a word that marks a register by its lemma (b.text): `rg.woe` (הוֹי, אוֹי, οὐαί …), `rg.lament_named` (קִינָה, קין), `rg.lament_open` (אֵיכָה opening Lam 1, 2, 4), `rg.blessing` (אַשְׁרֵי, μακάριος), `rg.hallelujah` (ἁλληλουϊά). Cues, not moods | MACULA |
| `note` | an unfoldingWord Translation Note of one of 27 articles on speech, address and poetry (rhetorical question, quotation in a quotation, apostrophe, parallelism, singular/plural 'you', inclusive/exclusive 'we', ...), on the Hebrew or Greek words it quotes. Only the article and the place are carried, not the note's English. From v0.3 also `nt.key_term`: a Hebrew word of a psalm that Scriptura's Background Orientation explains (the explanation is not stored) | unfoldingWord Translation Notes (CC BY-SA); Scriptura (CC BY) |

## Licence

**The export is CC BY-SA 4.0 unless a CC BY 4.0 export is asked for.**

- Each fact keeps its own licence in `lic`, and each source's licence and attribution are in `sources.tsv` and `build.json`.
- The default export (`--licence by-sa`) holds every fact and is published under CC BY-SA 4.0 as a whole. Facts from share-alike
  sources (unfoldingWord, MAM, the UBS dictionaries) can only be shared under CC BY-SA, so the export as a
  whole carries that licence. The facts from CC BY 4.0, MIT and public-domain sources stay under their own terms. You may take them
  out and use them under those terms, with the attribution in `sources.tsv`.
- A CC BY 4.0 export (`--licence by`) leaves out every fact with a share-alike source. `build.json` says how many facts were left out
  per book (`dropped_share_alike`).
- The share-alike sources are unfoldingWord (ULT lines, Translation Notes), MAM (song layout, its paragraph marks) and the UBS
  dictionaries (domains). Their facts are `lic` CC BY-SA 4.0 and are the ones a CC BY export leaves out. Everything else is CC BY 4.0,
  MIT (Glyssen's delivery notes) or public domain (Nestle 1904, the BSB).
- A source can only be enabled with an open licence: CC BY 4.0, CC BY-SA 4.0, MIT or public domain. `share_alike` must match its
  licence; the build stops otherwise.

Attribution: name this export ("Passage facts, bcv-commons") and the sources of the facts you use, with the wording in the
`attribution` column of `sources.tsv`. For Glyssen's delivery notes, keep its MIT copyright notice.

## TBTA

The Bible Translator's Assistant (All the Word) records the listener, the speaker's attitude, the speaker–listener age relation and
the illocutionary force of each clause. Its export states no licence, so the source is **disabled** (`enabled` 0) and none of its
values are written. The reader is in place: when All the Word grants a licence, set `licence` and `share_alike` in `sources.tsv` and
`enabled` to 1, point `$TBTA_EXPORT_DIR` at the export's `json/` folder, and build with `--update-codes`, which gives TBTA's values codes
(`tl.*`, `ta.*`, `tg.*`, `tf.*`, `tr.*`). Its facts are verse-precision (`p.verse`) until its clauses are matched to the clause layout's.

## Not yet

- Anchors are a draft; they will follow the link-type specification when it arrives.
- OpenText.org's Greek discourse annotation: listed in `sources.tsv` but disabled and not read, since no open licence from its authors is known.
- Voice in the letters and Revelation (the author's voice) is not yet given.
- A Greek speech inside a speech has no `delivery` (the speaker data has none for it) and no `divine` mark.
- Hebrew poetic form beyond the verse halves (the lower accents inside a half; poetry outside Psalms, Proverbs and Job, which MAM
  does not set in lines); parallel words that differ (synonyms: a meaning match, which belongs in a `-similar` or `-model` dataset);
  refrains with varied wording (Ps 42-43, Ps 80) and the broken acrostics (Ps 9-10 across the two psalms, Nah 1); Greek speech that
  Clear's spans do not mark.
