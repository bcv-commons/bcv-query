---
license: cc-by-4.0
language:
  - grc
pretty_name: Greek New Testament Clause Layout (MACULA Nestle 1904)
tags:
  - bible
  - greek
  - koine
  - syntax
  - clauses
  - new-testament
  - translation
size_categories:
  - 10K<n<100K
configs:
  - config_name: clauses
    default: true
    data_files:
      - split: train
        path: data/clauses.parquet
---

# Greek New Testament Clause Layout

The Greek New Testament (Nestle 1904) one clause segment per line, indented by level: subordinate clauses step in under the
clause they belong to, and speeches step in under the line that introduces them. It is built from the syntax trees of MACULA Greek
and the quotation data of Clear Bible, by rules written down below. It is meant for translators and readers who want to see the
structure of a sentence at a glance, and as a base for comparing the clause structure of translations.

| | |
|---|---|
| Release | **@TAG@**, built @BUILT@ from geza `@COMMIT@` |
| Text | Nestle 1904, as MACULA Greek has it (@WORDS@ words, @BOOKS@ books) |
| Size | @LINES@ lines (clause segments) of @CLAUSES@ clauses; @IN_QUOTE@ lines inside a speech |
| Characters | @CHARACTERS@ people and @GROUPS@ groups (`speaker_id`) over @WITH_ID@ speeches (@GROUP_QUOTES@ spoken by a group, @WITH_MEMBERS@ of them with members in `speaker_members`); @CHAR_NAMED@ people with a proper name (`speaker_name`, on @NAME_QUOTES@ speeches) |
| Changes | v0.11: the speeches the speaker data loses or cuts wrong (reported by bible-song-builder from the songs it builds, 2026-12-10). @LINES@ lines (29,698 in v0.10): 17 lines are gone and 25 are new where a quotation now starts or ends inside a line, so `seg` moves on 1,289 lines; `quotation` changes on 254 lines, `speaker_id` on 866, the other speaker columns on about 200, `text_depth` on 169 (with them `relation` on 48, `relation_basis` on 51, `you` on 48, `force` on 22). Quotations: @QUOTATIONS@ (2,054 in v0.10). (1) **25 speeches of the speaker data had a word id at one end only** (its `CLEAR START` or `CLEAR END` is `n` or `nNOCLEARID`); our import dropped them, so their words were the narrator's: Jesus in John 14:6-7 and 14:9-21, Matthew 9:4-6, 21:31-32, Mark 3:33, 8:2-3, Luke 17:17-18, John 7:21-24, 8:10, 8:39; Peter in Matthew 15:15; Thomas in John 14:5; the Jews in John 5:10; and twelve more. Each is filled in from the Greek by a row of `resources/speaker_quotations/span_corrections.tsv` (action `fill`, with the reason). (2) Rows of the same file add, cut or end speeches where the Greek shows it: John 1:21 (Ὁ προφήτης εἶ σύ; is the questioners' again, not John's: Clear's span ran on; John's answer Οὔ is his), 1:38 (ποῦ μένεις after the narrator's aside), 8:7, 13:8 and Luke 9:13 (the end of the sentence), Matthew 21:28-31 (the parable runs to 21:30; the hearers answer Ὁ ὕστερος), 22:42, 27:42-43 (the chief priests mock), John 9:9 (Ἐγώ εἰμι), 13:24, 19:15, 21:15-17 (Βόσκε / Ποίμαινε, Peter's third answer), Luke 19:30-31, Acts 25:5; eight speaker labels are mended in `corrections.tsv` (John 9:9 and 9:12 the neighbours, Matthew 17:25-26 Peter and Jesus, Luke 9:59 the man called, Matthew 21:31 Jesus, Jude 18 the apostles). (3) A quotation that is one particle and nothing else (καὶ ἀπεκρίθη || Οὔ, λέγει || Ναί, Ἀμήν) keeps a line of its own: seven verses. (4) Speeches inside speeches whose speaker the inquit names by a common noun get a `speaker_id` (see "Speech inside speech"): @WITH_ID@ speeches have one (1,813 in v0.10). v0.10: leftovers of the speech layer, and **no line is added, removed or renumbered**: the @LINES@ lines have the keys (`first`), `seg`, `last` and words of v0.9; only the quotation and speaker columns and `text_depth` change (`quotation` on 224 lines, `quotation_level` on 62, `quotation_basis` on 63, `quotation_parent` on 26, `speaker` on 116, `speaker_basis` on 141, `speaker_id` on 91, `speaker_name` on 68, `text_depth` on 132; with them `relation` on 55 lines and `you` on 1; `neg`, `person`, `number`, `gender`, `voice` and every other column are value for value those of v0.9). **A quotation's id is another word in 23 quotations** (see 5). (1) Seven more speeches that the speaker data cuts in two at a verse it leaves out are one again, each by a review row (field `continues`) that cites the Greek: Luke 21:29-36 (21:35 ἐπεισελεύσεται γὰρ … goes on from ἐπιστῇ ἐφ' ὑμᾶς), John 4:34-38 (4:36), Acts 3:12-26 (3:20), Acts 13:16-41 (13:39), Hebrews 3:7-11 (3:10 διὸ προσώχθισα … is the psalm's own first person; Ἀεὶ πλανῶνται τῇ καρδίᾳ is now a quotation inside it), Revelation 17:7-18 (17:10), Revelation 22:12-16 (22:14-15). Every gap of a verse or less between two speeches of one speaker was read against the Greek (34 without a narrator's verb of saying between); the others are the narrator's glosses and asides or the writer's own words between citations and stay as they are. (2) The other way: two turns the speaker data has under one label were one speech where only X δέ stood between them, without a verb. A gap whose second word is δέ is the other one's turn and is not joined: Acts 9:5 (ὁ δέ· Ἐγώ εἰμι Ἰησοῦς was Saul's), 9:10-11 (ὁ δὲ Κύριος πρὸς αὐτόν), 19:2 (οἱ δὲ πρὸς αὐτόν), 25:22 (Ἀγρίππας δὲ πρὸς τὸν Φῆστον), Luke 7:40 (ὁ δέ· Διδάσκαλε, εἰπέ), and two citations with the writer's πρὸς δὲ τὸν Υἱόν between them (Hebrews 1:7-8). Such an inquit names its speaker by its noun (Κύριος, Ἀγρίππας; also Acts 26:28-29) and by no one where it is the article alone, so οἱ δέ in Acts 17:18 is no longer σπερμολόγος; three turns the data labels with the other speaker have a review row (Luke 7:40 Simon, Acts 19:2 the disciples, Acts 25:22 Agrippa). (3) A line that opens a quotation after a word that only leads into it (ὅτι Εἴρηται, Luke 4:12) belongs to that quotation: the conjunctions and particles a line carries from before a quotation's first word have no vote on where the line belongs. 24 lines move into the quotation they open, and five quotations that had no line of their own have one (Luke 4:12, Matthew 27:21, Mark 3:21, 9:26, 1 Corinthians 15:27). (4) Speech inside speech: a verb of saying whose direct object changes person (a third-person verb, a first person inside: λέγει Ὁ καιρός μου ἐγγύς ἐστιν) is a speech also where the translations do not nest it (`quotation_basis` `text`): Matthew 26:18, a third level; after ὅτι with such a change a third of the translations are enough (Καλῶς εἶπες ὅτι Ἄνδρα οὐκ ἔχω, John 4:17; λέγετε ὅτι Βλέπομεν, 9:41); past what is said, an end the translations give inside a clause goes back to before that clause (Luke 17:23: μὴ ἀπέλθητε μηδὲ διώξητε is the speaker's own command, the one place); what is written has no speaker in its clause (after a passive of γράφω: John 10:34 was Ἰησοῦς, Acts 1:20 ἔρημος, John 6:31 πατήρ, 15:25 λόγος, Luke 22:37 Ἰησοῦς). (5) The ὅτι that leads into quoted words is the inquit's everywhere, as the speaker data has it before the first word of 111 quotations: 23 quotations inside others had their id and first word at ὅτι and now start with the word after it (`quotation` 43010034012 is 43010034013; the line is the same line). Eleven quotations still open with Ὅτι, where it is the speech's own word or the speaker data's start: the question "why" (Mark 2:16, 9:11, 9:28), "because" (John 1:50, 20:29, Matthew 20:7, 1 Corinthians 12:15-16, Revelation 18:17), and Matthew 16:7 and John 16:17, which can be read either way. (6) By review rows: the answer of the voice from heaven in John 12:28 is no longer Jesus's own (Καὶ ἐδόξασα καὶ πάλιν δοξάσω: `speaker` God, named φωνή); λέγεις in Revelation 3:17 names the angel the letter is written to (it named ἐκκλησία); Matthew 21:5 has no named speaker (MACULA's subject link went to πατήρ). Quotations: @QUOTATIONS@ (2,058 in v0.9: seven joined, six pairs apart again, four new). v0.9: four mends of the speech layer, and one of the columns read from the line's words: `neg`, `person`, `number`, `gender` and `voice` were wrong in v0.8 on 11 lines that a speech inside a speech had cut in two (empty on 8 new lines, the moved verb's values still on 3 shortened lines); they are read from each line's own words again. (1) The seven letters of Revelation 2-3 are quotations of their own, level 2 inside the speech of 1:17-3:22: Τάδε λέγει with its subject opens the words of the one it names, to the letter's end (`quotation_basis` `formula`, a new value; the translations split four to four there and the tree hangs nothing on the formula). Their speaker is the speaker who dictates and their hearer the angel named in the command to write, both by review rows with the Greek that shows it; the words a church is quoted with in 3:17 are now level 3. (2) Two speeches the speaker data had cut in two are one again, by a review row each (field `continues`): Paul's defence, Acts 22:3-21 (the data leaves 22:13 out, and a review row of v0.6 had given 22:14-21 to Ananias, so κἀγὼ εἶπον in 22:19 was his; Ananias's words in 22:13 and 22:14-16 are now quotations inside Paul's speech), and Revelation 1:17-3:22 (the data leaves 2:28 out). (3) A quotation inside another that the translations end on the first or second word of the next sentence (their alignment a word or two on: … αὐτοῦ. Ἐγένετο δέ | μοι …) ends with the sentence before: @TRIMMED@ quotations. Against v0.8: @LINES@ lines (29,702 before); 1 line has a new first word (Acts 22:13), 5 lines are gone and 6 have another last word, where a cut inside a line moved or fell away; `seg` moves on 354 lines of five chapters (Matthew 20, John 1, Acts 2, 13, 22); `quotation`, the speaker columns or `text_depth` change on 274 lines (with them `relation` on 9, `kind` on 2 and `force` on 1). v0.8: speech inside speech. The speaker data has no quotation inside another, so until v0.7.1 a parable's people, a cited psalm and an angel whose words Paul reports were all the outer speaker's words. 331 such quotations became quotations of their own (325 at level 2, 6 deeper; 1,028 lines), found from the Greek text with the translations' quotation depth as the second witness (see "Speech inside speech"): `quotation` is the innermost one, and three columns are new, `quotation_level`, `quotation_parent`, `quotation_basis`. On those lines `quotation`, `speaker` and the other speaker columns change; their first main clause has the `relation` `speech`, and the clauses after it are read inside a speech (`relation` or `relation_basis` changes on 440 lines); 277 lines stand at another level (`text_depth`); 20 lines are cut in two where such a quotation starts inside a line (so `seg` moves in those chapters, and 20 lines have a new first word). Nothing else changes. v0.7.1: `alt_eng` (the speaker data's English label where no Greek name is found) is dropped: the dataset carries no English; a speech with no Greek name has an empty `speaker`, and its `speaker_id` still tells who speaks where the data names someone. Five columns from MACULA alone, nothing else changed: `neg`, `person`, `number`, `gender`, `voice` (the clause's negator and its main verb's person, number, gender and voice, as in bcv-commons/clause-columns). v0.7: nine columns, nothing else changed: `shape`, `relation` and `relation_basis` (a relation per clause in the Hebrew layout's vocabulary); `connective` and `connective_of` (the sentence connective printed on an indented line, and the clause it belongs to); `force` (read from MACULA Greek's grammar, on every line) and `you` (inside speech), `printed` and `printed_line` (where Nestle 1904 prints poetic lines, quoted lines or a hymn block). v0.6: `speaker_id` agrees with the inquit: a review of @REVIEWED@ speeches (by Claude, an AI model, from the Greek text; each row gives its reason) where the speaker data's label or the inquit found was wrong (Pilate's questions labelled as Jesus', "Ναί" of Matt 17:25 as Jesus', Rom 10:19 "Μωϋσῆς λέγει" as David's); a speech that two or more speak (Ἰάκωβος καὶ Ἰωάνης, οἱ ἀρχιερεῖς καὶ οἱ πρεσβύτεροι) is a group's, with its own id and the ids of its members in the new column `speaker_members`. v0.5: who the speaker is across speeches, as keys: `speaker_id` (one person, one id) and `speaker_name` / `speaker_name_ref` (that person's proper name in the text: Κλεοπᾶς where the inquit says εἷς, Luke 24:18); `speaker` unchanged. v0.4: a speech whose inquit names no one takes its speaker's Greek name from the same speaker's other speeches (`speaker_basis`); `alt_eng` keeps the speaker data's English label only where no Greek name is found. v0.3: speakers named in Greek from the text itself, no English labels. v0.2: the cross-check below, and its one fix (no line ends in a conjunction or question particle) |
| Companion | [Hebrew Bible Clause Layout](https://huggingface.co/datasets/bcv-commons/hebrew-clause-layout), the same idea for the Hebrew Bible |
| Clause columns | [bcv-commons/clause-columns](https://huggingface.co/datasets/bcv-commons/clause-columns) (make-tanakh-grammar, CC BY-SA 4.0): force, negation, voice, juncture, speech, actor and undergoer, subject switch and more for each clause, keyed by this dataset's clause keys (pinned to v0.5); its card gives each column's source and checks |

Matthew 5:1–4 in `layout/MAT.txt`:

```
5:1	    Ἰδὼν δὲ τοὺς ὄχλους
5:1	ἀνέβη εἰς τὸ ὄρος·
5:1	καὶ καθίσαντος αὐτοῦ
5:1	προσῆλθαν αὐτῷ οἱ μαθηταὶ αὐτοῦ·
5:2	    καὶ ἀνοίξας τὸ στόμα αὐτοῦ
5:2	ἐδίδασκεν αὐτοὺς λέγων
5:3	    Μακάριοι οἱ πτωχοὶ τῷ πνεύματι,
5:3	        ὅτι αὐτῶν ἐστιν ἡ βασιλεία τῶν οὐρανῶν.
5:4	    μακάριοι οἱ πενθοῦντες,
5:4	        ὅτι αὐτοὶ παρακληθήσονται.
```

## Files

| File | |
|---|---|
| `data/clauses.parquet` | one row per line, in text order |
| `layout/<BOOK>.txt` | the indented text, one line per row: `chapter:verse`, a tab, four spaces per level, the text |
| `build.json` | the build record: counts, the SHA-256 of the MACULA trees, the MACULA Greek files read for the speakers, and the speaker data |
| `crosscheck/crosscheck.json` | the cross-check against a Hebrew translation (see *Cross-check*), overall and per book |
| `crosscheck/crosscheck-disagreements.tsv` | every pair of words where the two readings disagree, with the Hebrew segments and Greek lines side by side |
| `SHA256SUMS` | SHA-256 of every file |

## The rows

| Column | |
|---|---|
| `book`, `chapter`, `verse` | USFM book code; Nestle 1904's chapter and verse |
| `seg` | the line's number in the chapter (1-based) |
| `text` | the line's Greek text, with MACULA's punctuation |
| `text_depth` | the line's level: what the layout indents by (0 = the margin) |
| `depth` | the clause's depth in MACULA's sentence tree, wrappers and coordinations not counted (see *How a line is made*) |
| `clause` | the clause's id: the MACULA word id of its first word. A clause interrupted by another, or running over a verse break, has several lines |
| `parent` | the id of the clause it belongs to in the tree (empty at the top of a sentence) |
| `kind` | `VC` (with a verb of its own) or `NC` |
| `rule` | MACULA's clause rule, the order of its constituents (`V-O`, `S-V-ADV`, …) |
| `role` | the clause's role in its parent (`adv`, `o`, `s`, …), from the clause or the wrapper around it |
| `via` | the rules of the wrapper and coordination nodes between the clause and its parent (`Conj-CL`, `sub-CL`, `CLaCL`, …) |
| `junction` | MACULA's junction of the clause, where given |
| `sentence` | the MACULA sentence: the word id of its first word. A sentence can run over several verses |
| `quotation` | the innermost speech the line stands in: the word id where it starts (in the speaker data, or, for a speech inside a speech, where it was found to start); empty in narrative |
| `quotation_level` | (v0.8) 1 for a speech of the speaker data, 2 for a speech inside it, 3 for one inside that; empty in narrative |
| `quotation_parent` | (v0.8) for a speech inside a speech, the `quotation` of the speech around it; else empty |
| `quotation_basis` | (v0.8) how the speech was found: `speaker data`; `text+translations` (a verb of saying inside a speech with the clause MACULA hangs on it, and the translations nest it); `text` (the same, where the translations do not have its words); `translations` (most translations nest it and a verb of saying stands just before it, or it opens where a clause opens); `formula` (v0.9: the words that Τάδε λέγει with its subject opens) |
| `speaker` | who speaks it, named from the Greek text: the subject of the verb that introduces the speech (Ἰησοῦς, Πέτρος, Στέφανος, μαθητής, ἡγεμών, φωνή), as a lemma; several subjects separated by commas. Empty where the text names no one (a passive γέγραπται, an unnamed "they", a participle) |
| `speaker_ref` | the word ids of the words that name the speaker; a pronoun or an article used as one (ὁ δὲ ἔφη) is followed to the word it refers to |
| `speaker_basis` | where `speaker` comes from: `inquit` (the speech's own inquit), `review` (the review gives the words, where the inquit found is wrong), `same speaker in book` / `same speaker in NT` (the same speaker's usual name from their other speeches, see below; `speaker_ref` then points there); empty where there is no name |
| `speaker_id` | who speaks it across speeches: a stable id (`n0009`) for one person or group, the same in every speech they make and in later releases (`speaker` names each speech by its own inquit, so one person can be Πέτρος in one and Σίμων or μαθητής in the next). A person with a proper name has one id across the New Testament; a group or person without one ("crowd", "someone") one per book. Empty for a speaker the speaker data names no one by |
| `speaker_name` | that person's proper name as the text gives it (MACULA lemma; θεός for God): Ἰησοῦς, Πέτρος, Κλεοπᾶς; empty where the text of that book gives none (the blind men of Matt 20:30) |
| `speaker_members` | for a group's speech: the `speaker_id`s of its members who speak on their own in the same book (Ἰάκωβος, Ἰωάννης); empty for one person's speech and for members who never speak alone |
| `speaker_name_ref` | the word id of a word that gives that name: the speech's own inquit where it does, else the nearest speech's that does (in the same book first), else a word a hand table gives (Luke 24:18 ὀνόματι Κλεοπᾶς) |
| `inline` | clauses written on this line though they are clauses of their own (participles, see the rules) |
| `split_at_quotation` | the line was broken off its clause where a speech starts or ends (see the rules) |
| `first`, `last`, `words` | MACULA word ids (`BBCCCVVVWWW`, as `n…` ids in MACULA's files) |
| `force` | (v0.7) what the clause does by its grammar, on every line, in speech or not (a letter's command counts as a speech's does; `quotation` tells where the line stands): `fc.imp` imperative; `fc.proh` prohibition (μή with an imperative, or with a second-person aorist subjunctive in a main clause: Matt 1:20 μὴ φοβηθῇς); `fc.hort` exhortation (a first-person plural subjunctive in a main clause: John 14:31 ἄγωμεν); `fc.q` question (every line from the stop before to the question mark); `fc.voc` vocative. A main clause has no subordinator (ἵνα, ἐάν, ὅταν, ὡς, ὅς, τίς ...) before the verb in its tree node or in any node above; μή ποτε ("lest") and οὐ μή give no force. ἰδού, ἴδε and ἄγε are imperative in form but particles in use and are not counted. οὐ with a future as a command is not given (whether it commands is a reading). The prohibition and exhortation rules and the whole question were proposed by make-tanakh-research |
| `you` | (v0.7) the number of the line's second-person forms inside speech: `ad.sg`, `ad.pl`, `ad.both`; empty if none |
| `printed` | (v0.7) where Nestle 1904 prints the line set apart: `fm.ed.lines` poetic lines, `fm.ed.qlines` lines quoted from the Scriptures, `fm.ed.block` a hymn printed as a narrower block (from the page images of the 1904 edition) |
| `printed_line` | (v0.7) true where a printed line of Nestle 1904 starts at this line's first word |
| `shape` | (v0.7) the roles of the clause's constituents in order, in one vocabulary for both layouts: `S` subject, `O` object, `V` verb (the Greek copula too), `P` predicate, `A` adjunct (PP, ADV, IO; a run is one A), `N` a lone noun phrase, `I` interjection, `+` a coordination of clauses, `~` another clause complex; joined by `-` (`V-S-A`). Read from MACULA's rule string, else from the tree. The two layouts' `rule` strings name the same shapes differently (only 36% of Hebrew clauses have a rule that occurs in the Greek); 95% of Hebrew clauses have a `shape` found in the Greek. Vocabulary by make-tanakh-research |
| `relation`, `relation_basis` | (v0.7) how the clause relates to what it hangs on, in the Hebrew layout's vocabulary (`coordination`, `asyndetic`, `speech`, `complement`, `relative`, `causal`, `purpose`, `temporal`, `conditional`, `consequence`, `adversative`, `circumstantial`, `embedded`, `vocative`; and `comparison`, `subject`, `place`, `concession`, which the Hebrew does not use), by rule, the same for every line of a clause. `relation_basis` names the rule that decided: `speech` (a quotation's first main clause), `subordinator` (ἵνα purpose, εἰ conditional, ὅτε temporal ...; ὅτι and ὡς settled by MACULA Greek's adjunct types), `relative pronoun`, `connective` (γάρ causal, οὖν consequence, ἀλλά adversative, καί / δέ coordination; also when printed on a dependent before the clause, see `connective`), `role` (object clause complement, adverbial participle circumstantial ...), `no connective` (asyndetic), and others. Rules by make-tanakh-research; checked by them against two independent labellings by a model (Claude Opus 5.5) on 190 clauses the rules had not seen: 0.911 agree where the two labellings agree. The bases `connective`, `speech`, `subordinator`, `relative pronoun` and `subordinator + adjunct type` held in 115 of 118; the others are weaker (13 to 16 of 18) |
| `connective`, `connective_of` | (v0.7) where a dependent clause stands before its parent and opens with the sentence's connective (καί, ἀλλά first; δέ, γάρ, οὖν, μέν, τέ among the first four words), and MACULA's tree hangs that connective above the clause: the connective's word id, and the `clause` it belongs to. Matt 2:8 `καὶ πέμψας αὐτοὺς εἰς Βηθλέεμ` / `εἶπεν·`: the καί joins εἶπεν to what went before, not πέμψας. 1,591 lines; the line breaks are unchanged, so a renderer can print the connective at the owner's depth, hang it in the margin, or leave it. Found and first listed by make-tanakh-research |
| `neg` | (v0.7.1) the clause's negator class: `ou` (οὐ, οὐκ, οὐχί, οὐδέ …) or `me` (μή, μηδέ …); empty when none. The same value on every line of a clause, as in [bcv-commons/clause-columns](https://huggingface.co/datasets/bcv-commons/clause-columns) for the line's first word |
| `person`, `number`, `gender`, `voice` | (v0.7.1) the main verb's (its first finite verb, else participle or infinitive) person (`1`, `2`, `3`), number (`s`, `p`), gender (`m`, `f`, `n`; participles) and voice (`active`, `middle`, `passive`, `middlepassive`), from MACULA Greek's morphology; empty with no verb |

The codes in `force`, `you` and `printed` are those of [bcv-commons/passage-facts](https://huggingface.co/datasets/bcv-commons/passage-facts)
(`codes.tsv`), which holds these facts and more (the verb that introduces each speech, poetic lines of translations, notes), each tied
to its words and source. The lines agree with independent line breaks: 94% of Nestle 1904's 358 printed lines and 88% of the 703
poetic lines of the unfoldingWord Literal Text end where a line here ends. Neither was used to make the lines; they are a check only.

## How a line is made

A line is a run of words, inside one verse, that belongs to one clause of MACULA's tree. A clause interrupted by an embedded
clause gives two lines; a clause that runs over a verse break gives one line per verse.

**Wrappers and coordinations.** MACULA Greek wraps many clauses in a clause node that holds only the word introducing them (a
conjunction: Conj-CL; a subordinator: sub-CL; ὅτι: that-VP; the article of an articular infinitive: DetCL; a particle: PtclCL; an
adverb such as ὁμοίως: AdvpCL). Such a wrapper is not a level: its words go with the clause they introduce (a postpositive δέ, γάρ,
οὖν stays after that clause's first word). A coordination of clauses (CLaCL, Conj3CL, …) is not a level either: its clauses are
siblings; a short member that MACULA puts straight into the coordination (ἀλλὰ ὁ ἀνήρ) is a line of its own at their level. A clause
of a vocative alone (Κύριε,) keeps its line and adds no level.

**Rules.** Each is anchored on a kind of expression, never on a place:
- A bare articular participle (the article and the participle, μή at most: οἱ πενθοῦντες) is a noun phrase in the line, not a line;
  so is a participle modifying a noun when the noun's line is nothing but that noun phrase (φωνὴ βοῶντος ἐν τῇ ἐρήμῳ). A participle
  with words of its own after a longer line keeps its line (τοῖς ἁγίοις / τοῖς οὖσιν ἐν Ἐφέσῳ). (@INLINE@ participles.)
- A preposition, conjunction, negation or ascensive καί that ends a line goes with the clause below it that follows, which it
  governs or introduces (εἰς τὸ φαγεῖν). Such a word, and the question particles οὐχί and μήτι, never ends a line inside a verse
  (ἵνα ἀγαπῶμεν ἀλλήλους; Κύριε, / οὐχὶ καλὸν σπέρμα…).
- No line is function words alone (ἀλλὰ, οὐ γὰρ, καὶ ἰδοὺ, a relative pronoun): such words go with the line they introduce. A short
  question (τί γάρ;) stays a line.
- A line breaks where a speech starts or ends inside it (ὁ δὲ ἔφη / Ἄνδρες ἀδελφοί…, Acts 7:2), at the start of the phrase the break
  falls in (@SPLIT@ lines).

**Levels (`text_depth`).** Inside a sentence the levels are the tree's. Every speech of the speaker data is a level too: its lines
stand at least one level in from the line that introduces it, and none goes further out while it lasts, also over the many
sentences of a long speech (Matthew 5:3–7:27 stay in from 5:2 "λέγων"). A speech inside a speech is one further in; a speech that
follows another directly (no introducing line) stands where that one stands. Two speeches of one speaker with only a few verbless
words between them are one (@JOINED@ joins; the speaker data leaves Luke 1:74 out of Zechariah's song). Not where the second of
those words is δέ (ὁ δέ, οἱ δὲ πρὸς αὐτόν, Ἀγρίππας δὲ πρὸς τὸν Φῆστον: the other one's turn, v0.10). Where the words
between hold a finite verb the rule does not join; nine such speeches are joined by a review row each (field `continues`: Acts
22:3-21 and Revelation 1:17-3:22 in v0.9, seven more in v0.10, see Changes), where the Greek shows that the verse left out is
the speaker's own; what stands between two speeches as the narrator's gloss or the writer's own word stays outside (Mark 5:41
ὅ ἐστιν μεθερμηνευόμενον, Romans 10:6-8 between the citations). @GREEK_SPEAKERS@ of the @QUOTATIONS@ speeches have a speaker named from the text (@BY_INQUIT@ by their own inquit). A speech
whose inquit names no one (a quotation of scripture, a speech that goes on after a narrator's aside) takes the name of the same
speaker from their other speeches: the speaker data's label decides only who it is, the name comes from the Greek there. The name is
the speaker's usual one in the book (most of that speaker's named speeches there, at least two), else in the New Testament, and must
be a proper name or θεός, and mostly this speaker's. The speaker data's own labels for who speaks are in
English; they decide only who a speaker is and are not in the data. **Characters:** each label gets a stable
id, kept in a table in the repository (`resources/speaker_quotations/nt_characters.tsv`, not released: its labels are English);
two labels of one person share an id (Jesus, Jesus (child)), and God, Moses, David and Solomon, who speak in quotations of scripture
across many books, have one id each. The name (`speaker_name`) is the proper name or θεός that more than half of the person's
speeches named by a proper name, and at least a third of those named at all, are named by in their own inquit, and that no other
person is named by more than three times as often; where no inquit names a person the text names elsewhere in the book, the table
gives the word that does (@HAND@ people: Κλεοπᾶς, Γαβριήλ, Στέφανος, θεός for God, whose inquits are mostly φωνή or γραφή).
Narrators get no name. **Speech inside speech (v0.8):** the speaker data has no quotation inside another. They are found in two
steps, the Greek text first. (1) Inside a speech, a verb of saying (not a first person of the present, future or perfect: λέγω
ὑμῖν is the speaker's own word to the same hearers; a first person of a past tense is kept, since κἀγὼ εἶπον reports an
earlier speech) and the clause, or group of clauses,
that MACULA's tree hangs on it after it: its object, or a clause with another role or none. (2) The quotation depth that
@VOTERS@ translations give each Greek word in Clear's alignments (macula-greek `alignment-quotations`, commit `@VOTES_COMMIT@`;
only the word id and the depth are read, no word of English): a translation nests a word when it stands deeper there than the
three words before the stretch. An object that is direct in form (a finite verb or no verb, no ὅτι, ἵνα, relative or question
word in front) is a speech when at least a third of the translations nest its opening words; an object opened by ὅτι or a
question word, or a clause that only hangs on the verb, when most do (at least 0.6: ὅτι before direct speech, a direct
question; a reported one they leave unmarked); an object direct in form that the translations do not nest is a speech all
the same where the person changes, a third-person verb of saying with a first person in what is said (v0.10; Matthew 26:18).
It ends where the translations stop nesting, so a speech of several sentences
runs on past its verb's sentence. Outside these, a stretch of three words or more that most translations nest is a speech too
(`translations`) when a verb of saying stands in the eight words before it (the tree gives what is said as a phrase: ὁ δὲ εἶπεν
· Ἑκατὸν κόρους σίτου; a citation after γέγραπται) or when it opens where a clause opens (a citation after καὶ πάλιν, a cry).
An end the translations give on the first or second word of a sentence the speech did not start in is their alignment's slip:
the speech ends with the sentence before (v0.9; @TRIMMED@ speeches). The messenger formula (v0.9, `formula`): Τάδε λέγει with
its subject (Τάδε λέγει ὁ κρατῶν τοὺς ἑπτὰ ἀστέρας …) opens the words of the one it names, as כֹּה אָמַר does in the Hebrew
layout: from the first word after the subject to the end of the speech around it, or, where the formula comes again there, to
the last word before the sentence that leads to the next one (Καὶ τῷ ἀγγέλῳ τῆς ἐν Σμύρνῃ ἐκκλησίας γράψον). The formula line
itself stays with the speech around it. It needs no vote: the formula stands eight times in the New Testament, seven in the
letters of Revelation 2-3 and once in Acts 21:11, where the tree and the translations had nested the words already (kept as it
was). Of the @INNER@, @INNER_TEXT@ rest on the text and the translations together, @INNER_TRANS@ on the translations alone and
@INNER_FORMULA@ on the formula. How the two
witnesses agree, over all speeches of the speaker data: of 237 objects direct in form, at least a third of the translations nest
the opening of 220 (most translations: 217) and 17 they leave unmarked. Those 17 were read by the builder's author, a language
model, not by a person: one is speech (Matt 26:18, the Teacher's message inside the message the disciples carry), the others
are not speech of their own (the speaker's own next words after "tell me", "you answered" or "why do you call me", a reported
command, two citations that are the quotation already). The Lord's Prayer after λέγετε (Luke 11:2) is
nested by three of the eight, the others setting it as a block without marks: hence a third, not a half. Of 60 objects opened
by ὅτι most translations nest 23, some 12 and hardly any 25; of 38 opened by a question word, 23 and 15: the text alone cannot
tell these apart. The translations alone nest 316 stretches of three words or more, 216 of them where the text has a candidate,
52 inside one and 48 where it has none. The speaker of such a speech is the subject of
its own verb of saying (of the verb above it for λέγων with no subject of its own), basis `inquit`; a first person there is the
speaker of the speech around it (`outer speaker`); a word of the speech itself is no speaker (the cited words after a passive
γέγραπται). Its `speaker_id` (v0.11): where that name is a proper name or θεός, the character of that name who speaks nearest
(in the same book first, else anywhere in the New Testament: David and Moses quoted in Hebrews); where it is a common noun (a
parable's ἄνθρωπος, δεύτερος, οἰκοδεσπότης), a character of its own for that noun within the outermost speech that tells it, so
the father and the two sons of Matthew 21:28-30 keep a voice each there and the same noun in another parable is another person.
A speech whose speaker the text does not name has none. Κύριος as such a speaker is a master in a parable and the Lord in a cited
prophet alike: it is a character of the telling speech, not God's.
@INNER_NAMED@ of the @INNER@ have a speaker named. **Review and groups:** where the label or the inquit found is wrong, a row in
`resources/speaker_quotations/nt_review.tsv` sets the speech's label or the words that name its speaker, with the reason in the
Greek text (@REVIEWED@ speeches). The inquit decides who speaks: a quotation of scripture is the speaker its inquit names (Ἠσαΐας
λέγει; τὸ ῥηθὲν ὑπὸ Κυρίου διὰ τοῦ προφήτου is God's), and a speech whose inquit names two or more is a group's: its id stands for
that set of names (one id across the New Testament where all are proper names, else one per book), it has no `speaker_name`, and
`speaker_members` lists its members' own ids. Last, a line steps in one
level at a time: where the tree has a level with no line of its own, deeper lines move out to one in from the line above, keeping
the order of the levels.

Lines per level: @DEPTHS@.

## What it does not do (yet)

- No text-level hierarchy between sentences beyond the speeches: a paragraph's sentences all start at the margin of their speech.
- Where MACULA's tree or the speaker data differs from a reading you'd expect, the layout follows them: Rev 4:8 "ὁ ἦν" stands one
  level deeper than "καὶ ὁ ὢν καὶ ὁ ἐρχόμενος"; John 4:9 "οὐ γὰρ συνχρῶνται Ἰουδαῖοι Σαμαρείταις" is inside the woman's words; Acts
  7:7 "ὁ Θεὸς εἶπεν" is inside Stephen's quotation of God. @NO_CLAUSE@ lines have no clause in MACULA (titles such as Matt 1:1).
- Speech inside speech is found by rule and not checked by a person. Known gaps: a question in the first person after a verb
  of saying is not found where the translations do not nest it (Mark 14:14 Ποῦ ἐστιν τὸ κατάλυμά μου: the change of person
  decides for a statement only, a question word may open a reported question); the speaker of a quotation inside another whose
  verb of saying is in the second person is the one MACULA's subject link names (37 quotations; three were read as wrong, two
  of them are mended by review rows, Matthew 7:4 is left); a citation the speaker data ends a word early keeps that end
  (Galatians 3:10 without αὐτά; a review row can join two speeches, not move an end); Luke 7:29-30 stays outside Jesus's speech
  as the speaker data has it, the Greek does not decide; a few stretches found on the translations alone start a word late or
  end a word late, as the alignments do.
- Not checked by hand beyond reading passages from each kind of book; the cross-check below compares it with an independent
  reading.

## Cross-check

The layout was compared with an independent reading of the same text: the clause segments of Salkinson–Ginsburg's Hebrew New
Testament as given by a tagger trained on the Tanakh alone ([@CC_ANALYSIS@](https://huggingface.co/datasets/bcv-commons/hebrew-nt-analysis)),
joined to the Greek words through the alignment
[@CC_ALIGNMENTS@](https://huggingface.co/datasets/bcv-commons/alignments-by-id) (links of class `kept`, 25 of 25 right in its hand
check). Neither reading uses the alignment, nor the other. The unit is a pair of neighbouring Hebrew words whose Greek words are
known: are they in one clause segment in Hebrew, and on one line here? @CC_PAIRS@ pairs.

| | |
|---|---|
| Pairs where both readings agree | **@CC_AGREE@** |
| Hebrew segment boundaries that are also line breaks here | @CC_P@ |
| Line breaks here that are also Hebrew boundaries | @CC_R@ |
| Boundary F1 | @CC_F1@ |

This is agreement between two readings, not accuracy. Most of the @CC_DISAGREE@ disagreeing pairs are the translation: Salkinson
often makes a clause where the Greek has a phrase (Rev 9:11 adds "הוּא מַלְאַךְ"; Eph 2:8 renders διὰ πίστεως "עֵקֶב אֱמוּנַתְכֶם") or
renders a participle as a finite clause, so the letters with the densest participle and noun style agree least. Reading the
disagreements found one fault of the layout, fixed in v0.2: a conjunction or question particle ending a line (Matt 13:27 "Κύριε,
οὐχὶ / καλὸν σπέρμα"). The full list is in `crosscheck/`.

| Book | Pairs | Agree | Boundary F1 |
|---|---|---|---|
@CC_BOOKS@

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Greek text, clauses, sentence trees | MACULA Greek (Clear Bible / Biblica), `Nestle1904/lowfat`, through trees-macula.db (SHA-256 `@TREES_SHA@…`) | CC BY 4.0 |
| Where speeches run | MACULA Quotation and Speaker Data (Clear Bible), as `resources/speaker_quotations` in geza (SHA-256 `@SPEAKERS_SHA@…`); used for its word spans, and to tell whether two speeches next to each other have one speaker (to join them over a gap); its names are not used | CC BY 4.0 |
| Who speaks | MACULA Greek's subject and referent links (`Nestle1904/lowfat`, SHA-256 `@LOWFAT_SHA@…`) | CC BY 4.0 |
| Speech inside speech | MACULA Greek's trees (above), and as a second witness the quotation depth per Greek word in Clear's `alignment-quotations` of @VOTERS@ translations (macula-greek, commit `@VOTES_COMMIT@`): the word id and the depth only, no text of a translation | CC BY 4.0 (the depths are used as a vote; none is in the data) |
| `force`, `you`, `shape`, `relation` | bcv-commons, read from MACULA Greek's grammar and trees, and from MACULA Greek's adjunct types (`sources/Clear/adjunct-types`, commit 27bf6257) | CC BY 4.0 |
| `neg`, `person`, `number`, `gender`, `voice` | bcv-commons (`clause-columns`), read from MACULA Greek's morphology and negators | CC BY 4.0 |
| `printed`, `printed_line` | E. Nestle, Η ΚΑΙΝΗ ΔΙΑΘΗΚΗ, BFBS 1904: passages from the page images (archive.org/details/biblentgreektext00nestuoft), lines from github.com/biblicalhumanities/Nestle1904 | Public Domain |
| The layout | bcv-commons | **CC BY 4.0** |
| The code (`macula/build_nt_clause_layout.py`, geza) | bcv-commons | MIT |

The segmentation (`clause`, `seg`, `first`, `last`, `words`) is MACULA's clauses cut at word and verse boundaries and is
licensed CC BY 4.0, like MACULA. The rest of the dataset is CC BY 4.0 as well: no part of it is share-alike.

**Attribution** when you use this dataset:

> Greek New Testament Clause Layout (@TAG@), bcv-commons, CC BY 4.0. Text and syntax: MACULA Greek, Clear Bible / Biblica (CC BY 4.0).
> Speeches: MACULA Quotation and Speaker Data, Clear Bible (CC BY 4.0).

## Feedback

Issues and requests: [bcv-commons/geza](https://github.com/bcv-commons/geza/issues). Please name the chapter and verse, the
line, and what you expected.
