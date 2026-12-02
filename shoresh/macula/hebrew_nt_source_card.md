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

The Salkinson–Ginsburg Hebrew New Testament (`heb_scg`) cut into words and parts with stable ids, a lexeme on every part
and the verse map to the Greek New Testament. It is the source side for aligning a translation of the New Testament to a
Hebrew New Testament instead of the Greek: lexeme-aligner's `--nt-source heb_scg`. A translation's links to these parts
can be composed with the published Greek → Hebrew-NT part links
([hebrew-nt-bridge](https://huggingface.co/datasets/bcv-commons/hebrew-nt-bridge)), and the result checked against a direct
link to the Greek.

Built {DATE} by `macula/release_hebrew_nt_source.py` (bcv-query `{CODE}`).

**The analysis is machine-made and has not been checked by hand.** Every word and part says where its analysis comes from
(`basis`): `macula` where the form occurs in the Tanakh with one analysis in MACULA Hebrew, `model` where a tagger trained on
MACULA chose it ({words_macula} of {words} words are `macula`).

## Files

| File | Rows |
|---|---|
| `heb_scg/words.parquet` | {words} words in {verses} verses, {books} books |
| `heb_scg/parts.parquet` | {level1_parts} level-1 parts, {level2_pieces} level-2 pieces |
| `heb_scg/split.parquet` | the word table in the bcv-split shape (`book`, `chapter`, `verse`, `i`, `part`, `token`, `text`, `class`, `lemma`, `source`, `p_split`), verse-number rows kept (`i` 0): `i` = `words.position`, `part` = the rank of the level-1 part in its word; `token` the written word, `source` where the cut comes from (`macula`, `model`, empty on verse-number rows) (new in v0.2; `token`, `lemma`, `source` from v0.3) |
| `heb_scg/verse_map.tsv` | {verse_map_rows} verses whose number is not the Greek's, or that the Greek does not have |
| `heb_scg/new_lexemes.tsv` | {new_keys_in_table} keys minted for parts with no Strong's number |
| `heb_scg/fingerprints.tsv` | one row per book and per chapter: the fingerprint of the verse text the ids are built on |
| `heb_scg/faults.tsv` | {faults} known text faults; {faults_to_drop} of them are rows to drop |
| `heb_scg/id_map.tsv`, `changed_words.tsv`, `churn.md` | the level-1 part ids of hebrew-nt-analysis v0.14 mapped to these |
| `heb_scg/level2_checks.md` | how each level-1 part got its level-2 cut |
| `build.json`, `validate.py`, `SHA256SUMS` | inputs with hashes, counts; the validator (`python -I validate.py .`: ALL PASS) |

**Changes in v0.3.** `heb_scg/split.parquet` has three more columns, `token`, `lemma` and `source`, as an aligner's
loader reads them; its rows and other columns are those of v0.2.

**Changes in v0.2.** One file added, `heb_scg/split.parquet` (the word table in the bcv-split shape, for an
aligner that reads that shape); every other data file is that of v0.1, byte for byte (`churn.md` differs only in its
title line, which names the version).

## Ids

- A word is `scg:BBCCCVVVWWW`. BB is MACULA's book number (40 Matthew to 66 Revelation), CCC the chapter and VVV the verse as
  the edition numbers them. WWW is the tokenizer's 0-based position + 1. Position 0 of every verse is the edition's verse
  number (א, ב, …), which is left out, so a verse's first word ends in `002`. These are the ids frozen on 2026-11-23 for
  the Hebrew New Testaments.
- A level-1 part is the word id + its number in the word (`scg:460010010032`). Level 1 is the tagger's cut in MACULA's
  manner: prefixed particles, stem, pronominal suffix.
- A level-2 piece is the level-1 id + one digit (`scg:4600100100321`). Level 2 is the Tanakh's inflection cut of
  [word-parts](https://huggingface.co/datasets/bcv-commons/word-parts) v1.1. The verb's person prefix, the person, number and
  gender endings are cut off the stem. `cut_basis` says how each part got its cut:
  - `tanakh`: the form occurs in the Tanakh and 90% of its occurrences are cut one way;
  - `jev`: TypeSafe's Jev model was asked for the gender, number and state (2026-11-23), and the Tanakh's tables cut it;
  - `jev_name`: a proper name, not cut;
  - `whole`, `jev_unasked`, `jev_no_parse`, `tanakh_unfit`: not cut.
  An uncut part has one piece of kind `whole`. {level1_parts_cut_at_level2} level-1 parts are cut at level 2.
- `start` and `end` count letters (a base letter with its marks) from 0, end not included. A level-1 part counts within
  its word, a level-2 piece within its level-1 part.

## Words

`id`, `book`, `chapter`, `verse`, `greek_verses`, `position`, `surface` (pointed, as written), `token` (as the bibles
tokenizer gives it), `lexeme`, `strong`, `lemma`, `class`, `form`, `person`, `carrier`, `is_content`, `basis`.

- **The carrying part** is the word's part whose lexeme stands for the word. It is the noun, verb or adjective part if there
  is one, else the first part that is not a conjunction or an article (לָכֶם: the preposition; וְהוּא: the pronoun). Its id
  is `carrier`, and its `lexeme`, `strong`, `lemma`, `class`, `form` and `person` are the word's.
- **`is_content`** is 1 where the carrier is a noun, verb or adjective: {content_words} words.
- **`greek_verses`** gives the Greek verse(s), in MACULA Greek's (Nestle 1904) numbering, that the verse renders. Two refs
  where the edition joins two Greek verses (John 8:1 holds the Greek 7:53 and 8:1). Empty for the Textus Receptus verses
  the Greek does not have (Matthew 17:21 and 14 more). `verse_map.tsv` lists every verse where this is not the same number,
  for example Galatians 4:27-32, where Salkinson gives the inquit of 4:27 a verse of its own.

## Parts

`part_id`, `level`, `parent_id`, `word_id`, `n`, `start`, `end`, `text`, `kind` (level 2: `prefix`, `stem`, `ending`,
`fused`, `whole`), `features` (level 2: MACULA's morph code of an ending), `class`, `lemma`, `lexeme`, `strong`, `carrier`,
`basis`, `cut_basis`. The carrying piece at level 2 is the stem of the carrying part.

## Lexemes

- `lexeme` is `hbo:<Strong's number>` as in MACULA Hebrew's augmented Strong's numbers (`hbo:0430`, `hbo:1886a`).
- `strong` decides the lexeme. 2,017 articles have no letters of their own (inside בַּ, לַ, כַּ, written by the vowel only; `start` = `end`); the tagger's table gave 1,363 of them the preposition's lexeme, here they are `hbo:1886a` like every article.
- A part with no Strong's number gets a key minted once: `hbo:new-<n>`, `strong` 900000 + n. There are
  {parts_with_new_keys} such parts on {words_with_new_key} carriers. They are names (פּוֹלוֹס), forms the tagger
  could not place, and words the Tanakh does not have.
- One key stands for one written form in one class: the same consonants (vowel points and cantillation left out) and the
  same tagger class give the same key in every verse. Inflected forms of one word (תלמיד, תלמידים) get keys of their own.
  The rule joins nothing it cannot see is the same. {groups_on_more_than_one_part} keys stand on more than one part.
- `new_lexemes.tsv` gives each key with its class, consonants, a lemma, the first word it stands on, the date it was minted
  and its count here. No key is renumbered or reused. A spelling fix in the lemma never changes a key.

## The word table this is built on

The tagger's table of hebrew-nt-analysis v0.14 (`heb_scg/words.parquet`, sha256 `bf6aebcc…`) with the rule mends of
2026-11-28 (sha256 `8a4b39ec…`):
- the lexeme changes on 4,831 parts and the class on 75;
- the cut changes on 3,293 parts (a vowel point put back with its letter, a suffix or ending cut where it was left on the stem);
- ten parts go, merged into their neighbours;
- one word gets back a lost letter (Hebrews 9:5, וּמִלְמַעְלָה, fault F0011); its parts keep their ids.

About a quarter of the tagger's verb lexemes failed a root check before this mend. Level-1 part ids that the cut moves are
mapped in `id_map.tsv` (old id, new ids, change, old and new text). The change is `same`, `same_letters` (the same letters, a vowel point moved across the boundary: the old cut sometimes put a point at the head of the next part, גְלוֹת|ָם, mended to גְלוֹתָ|ם), `renumbered`, `split`, `merged`, `moved` or `gone`. Data keyed to the old ids (the
Greek → Hebrew-NT part links of hebrew-nt-bridge v0.3 and the aligner's tables v0.4) can be carried over with it.

{CHURN}

## Text

- **Source:** the verse text is bcv-commons/bibles verse-text, through bible.helloao.org (`heb_scg`) from eBible.org
  (`hebsg`).
- **Fingerprints:** `fingerprints.tsv` holds the text fingerprints of that text (version {FPV}, tokenizer version
  {TOKENIZER}; for this edition the tokens are those of tokenizer version 3, checked 2026-11-23). Every verse's tokens here
  are the tokenizer's.
- **Faults:** `faults.tsv` lists the edition's known faults. One is from bcv-query's text_faults.tsv. The rest, status
  `draft`, are shin/sin dots and missing points found by a model on 2026-11-28 and not read by a person. None of them is a
  row to drop (`drop` 0): the word stays as written.

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Salkinson–Ginsburg Hebrew New Testament | via bible.helloao.org (`heb_scg`), from eBible.org (`hebsg`) | public domain |
| Verse text and tokenizer | bcv-commons/bibles | CC0 1.0 |
| Lexemes, parts, classes the tagger learned or looked up; the level-2 cut tables | MACULA Hebrew (Clear Bible / Biblica), through hebrew-nt-analysis and word-parts | CC BY 4.0 |
| Greek verse numbers | MACULA Greek (Clear Bible / Biblica), through word-parts v1.1 | CC BY 4.0 |
| Gender, number, state of 2026-11-23 for the level-2 cut | TypeSafe Jev (model output) | — |
| This dataset | bcv-commons | **CC BY 4.0** |
| `validate.py`, the code (bcv-query) | bcv-commons | MIT |

> Hebrew New Testament as an Alignment Source ({VERSION}), bcv-commons, CC BY 4.0. Analysis trained on MACULA Hebrew,
> Clear Bible / Biblica (CC BY 4.0). Text: Salkinson–Ginsburg Hebrew New Testament (public domain).
