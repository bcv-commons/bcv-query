---
license: other
license_name: cc-by-4.0-and-cc-by-sa-4.0
license_link: https://huggingface.co/datasets/bcv-commons/tanakh-analysis/blob/main/README.md#sources-and-licence
language:
  - he
  - arc
pretty_name: Tanakh Analysis
tags:
  - hebrew
  - aramaic
  - tanakh
  - morphology
  - syntax
---

# Tanakh Analysis (@VERSION@)

The Tanakh word part by word part, in the tables and columns of
[hebrew-nt-analysis](https://huggingface.co/datasets/bcv-commons/hebrew-nt-analysis) (`words`, `features`, `pieces`), so
that a rule written against the two Hebrew New Testaments reads the Tanakh unchanged.

These are not a model's values. Each value is one of these:
- MACULA Hebrew's own;
- a rule over MACULA (`definite`);
- one of our layers on MACULA (the `pieces` table).

They are the values the New Testament taggers were trained on.

Built by bcv-query `@CODE@` (`macula/release_tanakh_analysis.py`). `build.json` names every input with its SHA-256.

| | |
|---|---|
| Parts (rows of each table) | @PARTS@ (MACULA Hebrew's parts, Hebrew and Aramaic; @ARAMAIC@ Aramaic) |
| Words, verses | @WORDS@, @VERSES@ |
| Verbs with a `form` / with a `person` | @FORM@ / @PERSON@ |
| Pieces heading a constituent with `sem_role` / `ref_status` | @SEM@ / @REF@ |
| Pieces with `who_kind` | @WHO@ |
| Roots (pieces with no head) | @ROOTS@ |

## The key

One row per MACULA Hebrew part.

- **`macula_id`** is MACULA's own part id: the word's 11 digits `BBCCCVVVWWW` plus MACULA's part digit (`010010010012`
  רֵאשִׁית). It is the id of word-parts level 1, of every bcv-commons dataset keyed to Hebrew words, and of lexeme-aligner's
  Hebrew part links. Join on it.
- **`i`** is MACULA's word number in the verse (`WWW`). **`part`** is MACULA's part digit minus 1, so the key `book`,
  `chapter`, `verse`, `i`, `part` is unique, as in hebrew-nt-analysis.
  - A Hebrew NT `i` counts the edition's tokens instead: Salkinson's verse number is its token 0.
- **The letterless article.** MACULA's letterless article, hidden in בַּ / לַ / כַּ, has no id of its own: it shares the
  preposition's. So it is not a row here. The part that hides it has `hidden_article` true (@HIDDEN@ parts), and the
  `definite` rule counts it.
  - hebrew-nt-analysis does give that article a row of its own (class `art`, `text` empty), and numbers the parts after it
    one higher.
  - This is the one place where the two tables' `part` numbers are built differently.

## `hbo/words.parquet`

The columns of hebrew-nt-analysis, then five of the Tanakh's own.

| Column | Value |
|---|---|
| `book`, `chapter`, `verse`, `i`, `part` | the key (above) |
| `token` | the whole word without points or accents |
| `word` | the whole word with its vowel points, without accents (as hebrew-nt-analysis writes Salkinson's) |
| `text` | the part with its vowel points, without accents |
| `class`, `lemma`, `lexeme`, `strong`, `role` | MACULA trees: the part's class, lemma (NFC), lexeme (`hbo:<strong>`), Strong's number, and its role where it heads one |
| `source` | `macula` on every row |
| `p_split` | empty (no model cut the word) |
| `form` | MACULA lowfat's verb `type`, on the verb part, in the New Testament set: qatal, yiqtol, wayyiqtol, weqatal, imperative, jussive, cohortative, participle active, participle passive, infinitive construct, infinitive absolute. The @NOTFORM@ verb parts whose lowfat type is another (common, adjective, relative, proper) or missing have none, as in the taggers' training. |
| `person` | the person of that verb (MACULA's spine: first, second, third), on the parts with a `form` |
| `seg` | the clause segment of the verse the word stands in, 1-based, from the cut of [tanakh-clause-scheme](https://huggingface.co/datasets/bcv-commons/tanakh-clause-scheme) v0.4, the segments of a verse numbered in their order (a word the cut left out would take the segment before it, as in the taggers' training: @NOSEG@ words) |
| `macula_id` | the key (above) |
| `lang` | `hbo` or `arc` (MACULA's `H` / `A`) |
| `surface` | the part as MACULA writes it, with accents |
| `hidden_article` | true where MACULA's letterless article follows this part (above) |
| `clause` | the tanakh-clause-scheme clause id of `seg` (`cl:hbo:<BOOK>.<chapter>.<verse>.<seg>` there) |

## `hbo/features.parquet`

The columns and values of hebrew-nt-analysis.

- **`person`, `number`, `gender`, `state`, `stem`:** MACULA's morphology of the part (the spine's `macula_words`).
  - These are the values hebrew-nt-analysis looks up for a known Tanakh form; there the basis is `form`. Here it is `macula`.
  - An empty value has an empty basis.
- **`definite`:** the rule of hebrew-nt-analysis (`hebrew_nt_features.py`), basis `rule`. It applies to a noun,
  adjective or number part:
  - `article` where an article part, written or letterless, stands before it in the word;
  - else `suffix` where the next part is a pronoun suffix;
  - else `name` where it is a noun whose Strong's number MACULA types `proper`.
- **`state_both`:** empty. It belongs to the New Testament tables' context step, which has nothing to decide here.
- **`rule_key`:** empty.
- **`macula_id`:** the key.

Aramaic stems keep MACULA's names (peal, haphel, pael …): they are among the values listed below.

## `hbo/pieces.parquet`

One row per part. The letterless article is no piece, as in hebrew-nt-analysis.

The values come from the source-examples tables `k1` (format 1.9, bcv-query `9a08db3`), the tables the New Testament
layer tagger was trained on (`hebrew_nt_layers.py prep`). They are mapped the same way as in that training.

| Column | Value |
|---|---|
| `head_i`, `head_part` | the piece this piece depends on, in the same verse (no head is in another verse); empty for a root. From MACULA's tree (k1's rule D2p): basis in `head_basis` (`index`, `sentence`, `compound`, `root`) |
| `rel` | the label of that edge (MACULA's rule and slot, such as `PrepNp:0`, `NPofNP:1`, or the clause role `s`, `o`, `pp`), in the New Testament tagger's set: its 80 commonest labels, else `other` (@RELOTHER@ pieces); the label itself in `rel_full`; `rel_set.tsv` lists the set |
| `sem_role` | on the piece that heads a constituent (the piece of its head word whose head lies outside the word, a stem first): the constituent's semantic role from [argument-roles](https://huggingface.co/datasets/bcv-commons/argument-roles), as its Hebrew term; else `-`. `sem_role_basis`: `derived` (a role of the Hebrew itself) or `linked` (placed through the Septuagint) |
| `ref_status` | on the same piece: the constituent's reference status from [reference-status](https://huggingface.co/datasets/bcv-commons/reference-status), as its Hebrew term; else `-` |
| `who_kind` | the kind of the referent: `person`, `deity`, `group`, `place`, `realia`, `fauna`, `flora`, else `-`. It is the first entity's kind where the piece names several. From our entities on ACAI (Clear Bible) and MACULA's references; `who_basis` (`explicit`, `pronominal`, `subject`, `chain`, `reference`) |
| `head_p`, `rel_p`, `sem_role_p`, `ref_status_p`, `who_kind_p` | empty: no model chose these values |
| `*_carried`, `*_agree` | empty: nothing is carried from the Greek |
| `macula_id`, `head_macula_id` | the key, and the head's `macula_id` |

## Values the New Testament tables do not have

Every compared value is counted in `value_sets.tsv`, against both editions of hebrew-nt-analysis v0.14 and, for the
pieces, against the New Testament tagger's label set:
- the Tanakh's own values: the Aramaic stems, the basis `macula`, the roles and labels a Tanakh verse has and no New
  Testament verse;
- values the tagger knows but did not write.

@NOTNT@

## What it is for, and what it is not

- **What it is for:** reading on the Tanakh, with the same code, a rule found on the Hebrew New Testaments. Every value
  here is the one the New Testament taggers learned to give. Where the two disagree on a Tanakh verse, the tagger's NT
  value is the uncertain one, not this.
- **Not checked by hand:** the `pieces` values beyond MACULA's tree (`sem_role`, `ref_status`, `who_kind`) are our
  layers' values, with those layers' own measures on their cards.
- **Known fault, carried as it is:** 300 verb pieces have a `who_kind` with `who_basis` `explicit`: the entity data names
  the verb word itself (fauna 139, realia 104, flora 35, place 11, group 6, deity 3, person 2). An example is Genesis 22:3
  וַיַּחֲבֹשׁ, `realia`. A verb's referent is otherwise its subject's (`who_basis` `subject` or `chain`). The New Testament
  tagger learned from these same rows.

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Parts, classes, lemmas, lexemes, Strong's numbers, roles, verb types, morphology, the tree behind `head` and `rel` | [MACULA Hebrew](https://github.com/Clear-Bible/macula-hebrew) (Clear Bible / Biblica), WLC | CC BY 4.0 |
| The clause cut behind `seg`, `clause` | bcv-commons/tanakh-clause-scheme v0.4 (its `segments`, from bcv-commons/hebrew-clause-layout, rules on MACULA) | CC BY 4.0 for these fields |
| `sem_role`, `ref_status`, `who_kind` | bcv-commons argument-roles, reference-status, our entities on [ACAI](https://github.com/Clear-Bible/ACAI), through the source-examples tables | CC BY-SA 4.0 |
| This dataset: `words`, `features` | bcv-commons | **CC BY 4.0** |
| This dataset: `pieces` | bcv-commons | **CC BY-SA 4.0** (ShareAlike, from the layers above) |
| `validate.py`, the code (bcv-query) | bcv-commons | MIT |

Not read, here or in any layer beneath (the source-examples tables record it as `not_read`):
- the ETCBC's BHSA and everything derived from it;
- TBTA;
- English glosses or translations as values.

**Attribution** when you use this dataset:

> Tanakh Analysis (@VERSION@), bcv-commons, CC BY 4.0 (`pieces`: CC BY-SA 4.0). From MACULA Hebrew, Clear Bible / Biblica (CC BY 4.0).

## Checking it

`python validate.py` checks:
- every file against `SHA256SUMS`;
- that the three tables hold the same parts once each, with a key that agrees with `macula_id`;
- that every head is a part of its own verse;
- the bases;
- that each compared column holds only the values `value_sets.tsv` lists.

## Feedback

Issues and requests: [bcv-commons/bcv-query](https://github.com/bcv-commons/bcv-query/issues). Please name the verse and
the word, and what you expected.
