---
license: cc-by-4.0
language:
  - he
pretty_name: Hebrew New Testament as an Alignment Source
tags:
  - bible
  - hebrew
  - new-testament
  - alignment
  - word-parts
---

# Hebrew New Testament as an alignment source ({VERSION})

Two Hebrew New Testaments, Salkinson–Ginsburg (`heb_scg`) and, from v0.4, Delitzsch (`heb_mod`), cut into words and parts
with stable ids, a lexeme on every part and the verse map to the Greek New Testament. It is the source side for aligning a
translation of the New Testament to a Hebrew New Testament instead of the Greek: lexeme-aligner's `--nt-source heb_scg`
(`heb_mod` likewise). A translation's links to these parts
can be composed with the published Greek → Hebrew-NT part links
([hebrew-nt-bridge](https://huggingface.co/datasets/bcv-commons/hebrew-nt-bridge)), and the result checked against a direct
link to the Greek.

Built {DATE} by `macula/release_hebrew_nt_source.py` (bcv-query `{CODE}`).

**The analysis is machine-made and has not been checked by hand.** Every word and part says where its analysis comes from
(`basis`): `macula` where the form occurs in the Tanakh with one analysis in MACULA Hebrew, `model` where a tagger trained on
MACULA chose it (`heb_scg`: {heb_scg:words_macula} of {heb_scg:words} words are `macula`; `heb_mod`: {heb_mod:words_macula} of
{heb_mod:words}). Delitzsch's text is unpointed, so its analysis is the weaker of the two.

## Files

One folder per edition, `heb_scg/` and `heb_mod/`, with the same files:

| File | `heb_scg` | `heb_mod` |
|---|---|---|
| `words.parquet` | {heb_scg:words} words in {heb_scg:verses} verses | {heb_mod:words} words in {heb_mod:verses} verses |
| `parts.parquet` | {heb_scg:level1_parts} level-1 parts, {heb_scg:level2_pieces} level-2 pieces | {heb_mod:level1_parts} level-1 parts, {heb_mod:level2_pieces} level-2 pieces |
| `verse_map.tsv` | {heb_scg:verse_map_rows} verses | {heb_mod:verse_map_rows} verses |
| `faults.tsv` | {heb_scg:faults} faults, {heb_scg:faults_to_drop} rows to drop | {heb_mod:faults} faults, {heb_mod:faults_to_drop} rows to drop |

| File | What |
|---|---|
| `words.parquet`, `parts.parquet` | the words and parts with their ids (below) |
| `split.parquet` | the word table in the bcv-split shape (`book`, `chapter`, `verse`, `i`, `part`, `token`, `text`, `class`, `lemma`, `source`, `p_split`), verse-number rows kept (`i` 0; Delitzsch writes none): `i` = `words.position`, `part` = the rank of the level-1 part in its word; `token` the written word, `source` where the cut comes from (`macula`, `model`, `rule` for Delitzsch's אתם fixes, empty on verse-number rows) (new in v0.2; `token`, `lemma`, `source` from v0.3) |
| `verse_map.tsv` | the verses whose number is not the Greek's, or that the Greek does not have |
| `new_lexemes.tsv` | the keys minted for parts with no Strong's number (one table for both editions, {NEW_KEYS_TOTAL} keys), with the count of parts each stands on in this edition |
| `fingerprints.tsv` | one row per book and per chapter: the fingerprint of the verse text the ids are built on |
| `faults.tsv` | the edition's known text faults; `drop` 1 marks a row to drop |
| `id_map.tsv`, `changed_words.tsv`, `churn.md` | the level-1 part ids of hebrew-nt-analysis (v0.14 for `heb_scg`, v0.17 for `heb_mod`) mapped to these |
| `id_map_v0.4.tsv` | the part ids of hebrew-nt-source v0.4, level 1 and level 2, mapped to these: `old_id`, `new_ids`, `change`, `old_text`, `new_text`, `level`, `old_id_now`. The level-1 ids of v0.5 are v0.4's |
| `level2_checks.md` | how each level-1 part got its level-2 cut |
| `build.json`, `validate.py`, `SHA256SUMS` | inputs with hashes, counts; the validator (`python -I validate.py .`: ALL PASS) |

**Changes in v0.6.** Lexemes, and the cut of 207 words; no word, word id or surface changes. The parts v0.5 left open (a Tanakh
lexeme that does not fit the part's letters) and the 455 lexemes v0.5 gave by rule were read in their verses by a model, Opus 5.5,
with no Greek in the prompt and no human check (macula/nt_misfit_check.py; text_faults/<edition>_misfit_fixes.tsv; `basis` `rule`).
An answer counts only if its lexeme fits the letters.
- Lexemes: 328 parts of `heb_scg` and 554 of `heb_mod` whose cut is the same have another; 248 of them are the suffix כם,
  which stood under מָה. 42 keys are new.
- Cuts: 29 words of `heb_scg` and 178 of `heb_mod`: a prefix not cut off (ש|בשמים, now ש|ב|שמים), the suffix כם cut as כ|ם
  (תורתכ|ם, now תורת|כם), a word cut too far. **In 17 and 91 of them the number of parts changes, so that the level-1 ids after
  the change name another part**; in the others the ids stay and the texts of the parts change.
- `id_map_v0.4.tsv` (new) maps every part id of v0.4. `change` is as in `id_map.tsv`; `old_id_now` says what the old id names in
  this release: `same` (the same letters), `other` (the id exists and names other letters) or `none` (no such id). Carry data by id
  alone only where it is `same`. A part without letters (an unwritten article) is never `same` when its place in the word changed.
- On 100 controls, the model found 41 of 50 parts with a known fault, shown as they were in v0.4, and left 47 of 50 sound ones as
  they were. Some of its misses were faults of the v0.5 fix, not of the answer.
- Still open: 48 parts.

**Changes in v0.5.** Lexemes only: no word, text, level-1 part or level-1 id changes. 620 parts of `heb_scg` and 666 of
`heb_mod` stood under a lexeme that cannot be the word, and get another (text_faults/<edition>_lexeme_fixes.tsv, made by
macula/nt_lexeme_fit.py; their `basis` is `rule`). Decided on the Hebrew alone:
- `reviewed` (372 and 459 parts): words read in their verses by a model, with no human check: ישוע under יְשׁוּעָה or
  יְהוֹשֻׁעַ, שד "demon" under שֹׁד, שַׁד or שִׂדִּים, כפר "village" under כֹּפֶר, גוף under גּוֹי, בשורה under בְּרִית, נצרי under יוֹצֵר,
  צלב, שליח, אברים, שאור and others;
- `tanakh` (183 and 118): the lexeme does not fit the part's letters, and the Tanakh has the form, in the same class, under
  one lexeme that does (3 times or more, 90% of them);
- `edition` (65 and 89): the same, by the two New Testaments' own use of the form (5 times or more, 90% of them).

In a sample of 90 of the rule-made fixes, read by a model, about 85 were right and every lexeme replaced was wrong; the
misses seen were then mended. A few level-2 pieces are cut differently where the new lexeme asks for it. One key is new,
`hbo:new-4695` נצרי. Still open: 283 and 378 parts whose lexeme does not fit their letters and that no rule decides.

**Changes in v0.4.**
- `heb_mod/`: Delitzsch's New Testament, built like `heb_scg` on its mended word table (the rule mends of 2026-11-28) with
  the level-1 fixes of its unpointed אתם, ids `del:…`.
- Lexemes: a part the tagger left without a Strong's number now gets a Tanakh lexeme where one of two rules reaches it
  (below, `lexeme_basis`); before, every such part had a minted key per written form, so that one word could stand under
  several keys (תלמידי, תלמידים and תלמיד). `heb_scg`: {heb_scg:parts_tanakh_lemma} parts by the Tanakh's lemma,
  {heb_scg:parts_nt_plural} by the plural rule; `heb_mod`: {heb_mod:parts_tanakh_lemma} and {heb_mod:parts_nt_plural}.
- `heb_mod` part fixes (text_faults/heb_mod_part_fixes.tsv), after the אתם fixes: 83 lexemes of the unpointed text read
  as another word of the same letters (היות as נָתַן, שערים as שְׂעֹרָה, the noun שעה "hour" as the verb שָׁעָה …) and parts
  under a minted key where a Tanakh lexeme exists get the Tanakh's Strong's number; the classes of the hidden article in
  לַצַּדִּיקִים (Romans 5:19); four words cut whole or cut again (אהבה, שמרים, צלם, האמיני), so three part ids go
  (del:620040160112, del:440120060222, del:660130150102). Found in lexeme-aligner's re-check of 563 links (2026-12-03)
  and the same word elsewhere in the edition. Then a full lexeme check (macula/nt_lexeme_check.py): lexeme-aligner's
  Greek links chose 5,372 parts whose lexeme the Septuagint seldom pairs with the linked Greek word; Opus 5.5 decided each
  on the Hebrew verse alone, among the Tanakh lexemes of the same letters (no Greek in the prompt): 2,427 parts get another
  Tanakh lexeme (reason `lexeme_check`). On controls it found 44 of 46 known errors and changed 1 of 120 well-supported
  parts. A fixed part's `basis` is `rule`.
- A new column, `lexeme_basis`, on words and parts.
- `heb_scg`: every file but `words.parquet`, `parts.parquet` (lexeme and strong of the parts the rules reach, the new
  column), `new_lexemes.tsv` (its counts) and `churn.md` (its title) is that of v0.3, byte for byte; ids, cuts and level-2
  pieces are unchanged.

**Changes in v0.3.** `heb_scg/split.parquet` has three more columns, `token`, `lemma` and `source`, as an aligner's
loader reads them; its rows and other columns are those of v0.2.

**Changes in v0.2.** One file added, `heb_scg/split.parquet` (the word table in the bcv-split shape, for an
aligner that reads that shape); every other data file is that of v0.1, byte for byte (`churn.md` differs only in its
title line, which names the version).

## Ids

- A word is `scg:BBCCCVVVWWW` (`heb_scg`) or `del:BBCCCVVVWWW` (`heb_mod`). BB is MACULA's book number (40 Matthew to
  66 Revelation), CCC the chapter and VVV the verse as the edition numbers them. WWW is the tokenizer's 0-based position + 1.
  In `heb_scg` position 0 of every verse is the edition's verse number (א, ב, …), which is left out, so a verse's first word
  ends in `002`; Delitzsch's text writes no verse number, so its first word ends in `001`. These are the ids frozen on
  2026-11-23 for the Hebrew New Testaments.
- A level-1 part is the word id + its number in the word (`scg:460010010032`). Level 1 is the tagger's cut in MACULA's
  manner: prefixed particles, stem, pronominal suffix.
- A level-2 piece is the level-1 id + one digit (`scg:4600100100321`). Level 2 is the Tanakh's inflection cut of
  [word-parts](https://huggingface.co/datasets/bcv-commons/word-parts) v1.1. The verb's person prefix, the person, number and
  gender endings are cut off the stem. `cut_basis` says how each part got its cut:
  - `tanakh`: the form occurs in the Tanakh and 90% of its occurrences are cut one way;
  - `jev`: TypeSafe's Jev model was asked for the gender, number and state (2026-11-23), and the Tanakh's tables cut it;
  - `jev_name`: a proper name, not cut;
  - `whole`, `jev_unasked`, `jev_no_parse`, `tanakh_unfit`: not cut.
  An uncut part has one piece of kind `whole`. {heb_scg:level1_parts_cut_at_level2} level-1 parts of `heb_scg` and {heb_mod:level1_parts_cut_at_level2} of `heb_mod` are cut at level 2.
- `start` and `end` count letters (a base letter with its marks) from 0, end not included. A level-1 part counts within
  its word, a level-2 piece within its level-1 part.

## Words

`id`, `book`, `chapter`, `verse`, `greek_verses`, `position`, `surface` (pointed, as written), `token` (as the bibles
tokenizer gives it), `lexeme`, `strong`, `lemma`, `class`, `form`, `person`, `carrier`, `is_content`, `basis`.

- **The carrying part** is the word's part whose lexeme stands for the word. It is the noun, verb or adjective part if there
  is one, else the first part that is not a conjunction or an article (לָכֶם: the preposition; וְהוּא: the pronoun). Its id
  is `carrier`, and its `lexeme`, `strong`, `lemma`, `class`, `form` and `person` are the word's.
- **`is_content`** is 1 where the carrier is a noun, verb or adjective: {heb_scg:content_words} words in `heb_scg`, {heb_mod:content_words} in `heb_mod`.
- **`greek_verses`** gives the Greek verse(s), in MACULA Greek's (Nestle 1904) numbering, that the verse renders. Two refs
  where the edition joins two Greek verses (Salkinson's John 8:1 holds the Greek 7:53 and 8:1). Empty for the Textus
  Receptus verses the Greek does not have (Matthew 17:21 and 14 more). `verse_map.tsv` lists every verse where this is not
  the same number, for example Galatians 4:27-32, where Salkinson gives the inquit of 4:27 a verse of its own. Delitzsch
  follows the Textus Receptus' numbering in the same places except Galatians 4 and John 7:53; in nine verses of its source
  text the boundary to the next verse is lost (Matthew 5:36 holds 5:36 and 5:37, and eight more), and the map says so.

## Parts

`part_id`, `level`, `parent_id`, `word_id`, `n`, `start`, `end`, `text`, `kind` (level 2: `prefix`, `stem`, `ending`,
`fused`, `whole`), `features` (level 2: MACULA's morph code of an ending), `class`, `lemma`, `lexeme`, `strong`, `carrier`,
`basis`, `cut_basis`, `lexeme_basis`. The carrying piece at level 2 is the stem of the carrying part.

## Lexemes

- `lexeme` is `hbo:<Strong's number>` as in MACULA Hebrew's augmented Strong's numbers (`hbo:0430`, `hbo:1886a`).
- `strong` decides the lexeme. 2,017 articles have no letters of their own (inside בַּ, לַ, כַּ, written by the vowel only; `start` = `end`); the tagger's table gave 1,363 of them the preposition's lexeme, here they are `hbo:1886a` like every article.
- `lexeme_basis` (from v0.4) says where the lexeme comes from:
  - `tagger`: the tagger's table gave the Strong's number (MACULA's analysis of the form, or the tagger's model);
  - `tanakh_lemma`: the tagger gave a lemma but no number, and the lemma's consonants, in the tagger's class, are a MACULA
    Hebrew lemma with one Strong's number on 90% or more of its Tanakh parts. Measured on the parts where the tagger's model
    did give a number, this rule names the same one on 95.5% (10,745 of 11,246, `heb_scg`);
  - `nt_plural`: a noun whose lemma the tagger left as a plural or construct form (ending ים or י, as תלמידי), where the
    lemma without the ending is one the same edition's table gives one Strong's number on 3 parts or more, and the whole
    lemma is not a Tanakh lemma itself. Read by hand on `heb_scg` (2026-12-03): right on about nine parts in ten (wrong:
    אדני read as אֶדֶן, רחמי as רֶחֶם). Wider rules (any ending, the stem piece, the written form) were measured at 58-87% and
    left out;
  - `new`: a minted key.
- A part with none of these gets a key minted once: `hbo:new-<n>`, `strong` 900000 + n. `heb_scg` has
  {heb_scg:parts_with_new_keys} such parts on {heb_scg:words_with_new_key} carriers, `heb_mod` {heb_mod:parts_with_new_keys} on
  {heb_mod:words_with_new_key}. They are names (פּוֹלוֹס), forms the tagger could not place, and words the Tanakh does not have.
- One key stands for one written form in one class: the same consonants (vowel points and cantillation left out) and the
  same tagger class give the same key in every verse and in both editions. Inflected forms of one word the rules above do
  not reach still get keys of their own. {heb_scg:groups_on_more_than_one_part} keys stand on more than one part in `heb_scg`.
- `new_lexemes.tsv` gives each key with its class, consonants, a lemma, the first word it stands on, the date it was minted
  and its count here. No key is renumbered or reused. A spelling fix in the lemma never changes a key.

## The word table this is built on

**`heb_scg`.** The tagger's table of hebrew-nt-analysis v0.14 (`heb_scg/words.parquet`, sha256 `bf6aebcc…`) with the rule mends of
2026-11-28 (sha256 `8a4b39ec…`):
- the lexeme changes on 4,831 parts and the class on 75;
- the cut changes on 3,293 parts (a vowel point put back with its letter, a suffix or ending cut where it was left on the stem);
- ten parts go, merged into their neighbours;
- one word gets back a lost letter (Hebrews 9:5, וּמִלְמַעְלָה, fault F0011); its parts keep their ids.

About a quarter of the tagger's verb lexemes failed a root check before this mend. Level-1 part ids that the cut moves are
mapped in `id_map.tsv` (old id, new ids, change, old and new text). The change is `same`, `same_letters` (the same letters, a vowel point moved across the boundary: the old cut sometimes put a point at the head of the next part, גְלוֹת|ָם, mended to גְלוֹתָ|ם), `renumbered`, `split`, `merged`, `moved` or `gone`. Data keyed to the old ids (the
Greek → Hebrew-NT part links of hebrew-nt-bridge v0.3 and the aligner's tables v0.4) can be carried over with it.

{heb_scg:CHURN}

**`heb_mod`.** The tagger's table of hebrew-nt-analysis v0.17 (`heb_mod/words.parquet`, sha256 `cb3744d1…`, the same as v0.2
to v0.16) with the rule mends of 2026-11-28 (sha256 `3390c60b…`: the lexeme changes on 4,751 parts, the cut on 543) and 19
level-1 fixes of the unpointed אתם (the pronoun אַתֶּם, or את + ם, decided by the linked Greek word; source `rule`).
Level-1 ids that move are mapped in `heb_mod/id_map.tsv` as above.

{heb_mod:CHURN}

## Text

- **Source:** the verse text is bcv-commons/bibles verse-text, through bible.helloao.org (`heb_scg`, `heb_mod`) from
  eBible.org.
- **Fingerprints:** `fingerprints.tsv` holds the text fingerprints of that text (version {FPV}, tokenizer version
  {TOKENIZER}; for this edition the tokens are those of tokenizer version 3, checked 2026-11-23). Every verse's tokens here
  are the tokenizer's.
- **Faults:** `faults.tsv` lists the edition's known faults. `heb_scg`: one is from bcv-query's text_faults.tsv; the rest,
  status `draft`, are shin/sin dots and missing points found by a model on 2026-11-28 and not read by a person; none is a
  row to drop. `heb_mod`: ten from text_faults.tsv, two stray Latin letters (replace) and eight book labels in the text
  (Romans, Philippians, …), which are rows to drop (`drop` 1).

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Salkinson–Ginsburg Hebrew New Testament | via bible.helloao.org (`heb_scg`), from eBible.org (`hebsg`) | public domain |
| Delitzsch Hebrew New Testament | via bible.helloao.org (`heb_mod`), from eBible.org | public domain |
| Verse text and tokenizer | bcv-commons/bibles | CC0 1.0 |
| Lexemes, parts, classes the tagger learned or looked up; the level-2 cut tables | MACULA Hebrew (Clear Bible / Biblica), through hebrew-nt-analysis and word-parts | CC BY 4.0 |
| Greek verse numbers | MACULA Greek (Clear Bible / Biblica), through word-parts v1.1 | CC BY 4.0 |
| Gender, number, state of 2026-11-23 for the level-2 cut | TypeSafe Jev (model output) | — |
| This dataset | bcv-commons | **CC BY 4.0** |
| `validate.py`, the code (bcv-query) | bcv-commons | MIT |

> Hebrew New Testament as an Alignment Source ({VERSION}), bcv-commons, CC BY 4.0. Analysis trained on MACULA Hebrew,
> Clear Bible / Biblica (CC BY 4.0). Texts: Salkinson–Ginsburg and Delitzsch Hebrew New Testaments (public domain).
