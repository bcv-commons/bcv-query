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

The values of these three tables are not a model's. Each is one of these:
- MACULA Hebrew's own;
- a rule over MACULA (`definite`);
- one of our layers on MACULA (the `pieces` table).

They are the values the New Testament taggers were trained on.

From v0.2 two more tables carry **grammar from the Septuagint** onto the Tanakh's parts, as hebrew-nt-analysis carries it
from the Greek New Testament: `greek_carried` and `noun_relations` (below). No Greek word is in them. Their Greek values
are GLAUx's, a corpus analysed automatically for the most part, reached through an aligner's links; they are not checked
by hand.

v0.3 reads tanakh-clause-scheme v0.5 and its source-examples tables. Only `pieces` changes: `sem_role` on 4,756 pieces
(the argument roles as they now stand, as in the scheme's v0.5; `sem_role_basis` on 1,598 of them) and `who_kind` on 38
(the entity cleanup). Rows, keys, `macula_id`, `clause`, `seg` and every other table are those of v0.2.

v0.4 reads tanakh-lxx-part-links v0.2, where 658 Hebrew verses have a corrected Greek verse, or none where the Greek lacks the text. Only `greek_carried`
(631 verses) and the carried columns of `noun_relations` (379 verses) change, with `lxx_share.tsv`. In v0.2 and v0.3 many of these verses carried the grammar of a
neighbouring verse. Every other table is that of v0.3.

Built by bcv-query `@CODE@` (`macula/release_tanakh_analysis.py`). `build.json` names every input with its SHA-256.

| | |
|---|---|
| Parts (rows of each table) | @PARTS@ (MACULA Hebrew's parts, Hebrew and Aramaic; @ARAMAIC@ Aramaic) |
| Words, verses | @WORDS@, @VERSES@ |
| Verbs with a `form` / with a `person` | @FORM@ / @PERSON@ |
| Pieces heading a constituent with `sem_role` / `ref_status` | @SEM@ / @REF@ |
| Pieces with `who_kind` | @WHO@ |
| Roots (pieces with no head) | @ROOTS@ |
| Parts linked to a Septuagint word | @GC_LINKED@ (@GC_LINKED_PC@) |
| Verb parts with a Greek verb's tense, mood and voice | @GC_VERB@ (@GC_VERB_PC@ of the verb parts) |
| Noun, pronoun and adjective parts with a Greek case | @GC_NOM@ (@GC_NOM_PC@) |
| Noun pairs / with a Septuagint genitive pair behind them | @GC_PAIRS@ / @GC_BY_PAIR@ (@GC_BY_PAIR_PC@) by pair, @GC_BY_DEP@ by dependent |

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
| `seg` | the clause segment of the verse the word stands in, 1-based, from the cut of [tanakh-clause-scheme](https://huggingface.co/datasets/bcv-commons/tanakh-clause-scheme) @SCHEME_VERSION@, the segments of a verse numbered in their order (a word the cut left out would take the segment before it, as in the taggers' training: @NOSEG@ words) |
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

The values come from the source-examples tables `k1` (format @K1_FORMAT@, bcv-query `@K1_CODE@`), the tables the New Testament
layer tagger was trained on (`hebrew_nt_layers.py prep`). They are mapped the same way as in that training.

| Column | Value |
|---|---|
| `head_i`, `head_part` | the piece this piece depends on, in the same verse (no head is in another verse); empty for a root. From MACULA's tree (k1's rule D2p): basis in `head_basis` (`index`, `sentence`, `compound`, `root`) |
| `rel` | the label of that edge (MACULA's rule and slot, such as `PrepNp:0`, `NPofNP:1`, or the clause role `s`, `o`, `pp`), in the New Testament tagger's set: its 80 commonest labels, else `other` (@RELOTHER@ pieces); the label itself in `rel_full`; `rel_set.tsv` lists the set |
| `sem_role` | on the piece that heads a constituent (the piece of its head word whose head lies outside the word, a stem first): the constituent's semantic role from [argument-roles](https://huggingface.co/datasets/bcv-commons/argument-roles), as its Hebrew term; else `-`. `sem_role_basis`: `derived` (a role of the Hebrew itself) or `linked` (placed through the Septuagint) |
| `ref_status` | on the same piece: the constituent's reference status from [reference-status](https://huggingface.co/datasets/bcv-commons/reference-status), as its Hebrew term; else `-` |
| `who_kind` | the kind of the referent: `person`, `deity`, `group`, `place`, `realia`, `fauna`, `flora`, else `-`. It is the first entity's kind where the piece names several. From our entities on ACAI (Clear Bible) and MACULA's references; `who_basis` (`explicit`, `pronominal`, `subject`, `chain`, `reference`) |
| `head_p`, `rel_p`, `sem_role_p`, `ref_status_p`, `who_kind_p` | empty: no model chose these values |
| `*_carried`, `*_agree` | empty: nothing is carried onto the pieces (the Septuagint's grammar is in `greek_carried`, below) |
| `macula_id`, `head_macula_id` | the key, and the head's `macula_id` |

## `hbo/greek_carried.parquet`

Grammar of the Septuagint word a part is linked to, in the columns of hebrew-nt-analysis' `greek_carried` (its sense and
"we" columns are left out). One row per part with a value: @GC_ROWS@ rows. No Greek word, lemma or form is given.

| Column | Value |
|---|---|
| `book`, `chapter`, `verse`, `i`, `part`, `macula_id` | the key |
| `grc_tense`, `grc_mood`, `grc_voice` | on a Hebrew verb part: the linked Greek verb's tense (present, imperfect, future, aorist, perfect, pluperfect), mood (indicative, subjunctive, optative, imperative, infinitive, participle) and voice (active, middle, passive) |
| `verb_p` | the score of the link used |
| `grc_case`, `grc_article` | on a Hebrew noun, pronoun or adjective part: the linked Greek noun's, pronoun's or adjective's case, and whether an article depends on it |
| `nominal_p` | the score of the link used |

- **The link** is [tanakh-lxx-part-links](https://huggingface.co/datasets/bcv-commons/tanakh-lxx-part-links) v0.1: Hebrew
  part to Brenton's word to the Septuagint word of GLAUx, read where Brenton's word is GLAUx's word. Of the Greek words
  linked to a part, the first in Greek order of a fitting class gives the value.
- **`_p` is 0.9 on every row.** A link of that layer has one score, where the New Testament's `_p` is the share of five
  aligner runs. So `_p` does not rank the rows here; `lxx_share.tsv` says per book how much is linked.
- **Voice.** GLAUx tells middle from passive in every form. MACULA Greek's `middlepassive`, a value of the New Testament
  table, does not occur here.
- **Esther and Daniel** have no row: the link layer does not hold them.
- **A check of the chain:** the commonest Greek tense and mood behind a Hebrew verb form: wayyiqtol @GC_WAYYIQTOL@,
  weqatal @GC_WEQATAL@, qatal @GC_QATAL@, yiqtol @GC_YIQTOL@ (`build.json` has every form).
- **The article** is one that GLAUx's tree hangs under the word; @GC_ART_AGREE@ of those articles have their head's case.
  @GC_ART@ parts have `grc_article` true.

## `hbo/noun_relations.parquet`

The Tanakh's pairs of [noun-relations](https://huggingface.co/datasets/bcv-commons/noun-relations) v0.2 in the columns of
hebrew-nt-analysis' `noun_relations`, one row per pair (@GC_PAIRS@), keyed by the dependent part.

| Column | Value |
|---|---|
| `book`, `chapter`, `verse`, `i`, `part`, `macula_id` | the dependent part |
| `head_i`, `head_part`, `head_macula_id` | the head part, in the same verse |
| `form` | `construct` (a construct noun and the next noun) or `suffix` (a pronoun suffix and its noun) |
| `relation`, `relation_basis`, `animacy` | noun-relations' own, row for row; basis `rule` |
| `carried_by` | `pair`: a Septuagint genitive pair's head and dependent are linked to this pair's head and dependent; `dependent`: only the dependent is linked to a genitive pair's dependent; empty: neither |
| `carried_p` | the smaller score of the links used |
| `relation_carried`, `carried_agree` | empty: no relation is worked out for the Septuagint's pairs |

A Septuagint genitive pair is a noun or pronoun in the genitive that GLAUx's tree hangs as an attribute under a noun or
pronoun, a coordination passed through (@GC_LXX_PAIRS@ pairs). GLAUx's trees are analysed automatically in @GC_AUTO@ of the
Septuagint's sentences and by hand in the rest; they are not checked here.

## `lxx_share.tsv`

Per book: parts, parts linked, verb parts and those with a Greek verb, nominal parts and those with a Greek case, noun
pairs and those carried by pair and by dependent, and the four shares. It tells where the Septuagint follows the Hebrew
closely enough for these columns to be relied on.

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
| The clause cut behind `seg`, `clause` | bcv-commons/tanakh-clause-scheme @SCHEME_VERSION@ (its `segments`, from bcv-commons/hebrew-clause-layout, rules on MACULA) | CC BY 4.0 for these fields |
| `sem_role`, `ref_status`, `who_kind` | bcv-commons argument-roles, reference-status, our entities on [ACAI](https://github.com/Clear-Bible/ACAI), through the source-examples tables | CC BY-SA 4.0 |
| `greek_carried`, `carried_by`: the Septuagint's morphology and trees | [GLAUx](https://github.com/alekkeersmaekers/glaux) (KU Leuven), through bcv-commons/spine-releases `lxx-glaux-2026-10-10` | CC BY-SA 4.0 |
| The links to the Septuagint | bcv-commons/tanakh-lxx-part-links v0.1 (lexeme-aligner's part alignments; Brenton's Septuagint) | CC BY-SA 4.0 |
| `noun_relations`: pairs, relation, animacy | bcv-commons/noun-relations v0.2 | CC BY-SA 4.0 |
| This dataset: `words`, `features` | bcv-commons | **CC BY 4.0** |
| This dataset: `pieces`, `greek_carried`, `noun_relations`, `lxx_share.tsv` | bcv-commons | **CC BY-SA 4.0** (ShareAlike, from the layers above) |
| `validate.py`, the code (bcv-query) | bcv-commons | MIT |

Not read, here or in any layer beneath (the source-examples tables record it as `not_read`):
- the ETCBC's BHSA and everything derived from it;
- TBTA;
- English glosses or translations as values (GLAUx's English sense and animacy attributes among them).

**Attribution** when you use this dataset:

> Tanakh Analysis (@VERSION@), bcv-commons, CC BY 4.0 (`pieces`, `greek_carried`, `noun_relations`: CC BY-SA 4.0). From MACULA Hebrew, Clear Bible / Biblica (CC BY 4.0); Septuagint grammar from GLAUx, KU Leuven (CC BY-SA 4.0).

## Checking it

`python validate.py` checks:
- every file against `SHA256SUMS`;
- that the three tables hold the same parts once each, with a key that agrees with `macula_id`;
- that every head is a part of its own verse;
- the bases;
- that each compared column holds only the values `value_sets.tsv` lists;
- that the two Septuagint-carried tables hold only parts of the words table, with their values on the fitting classes.

## Feedback

Issues and requests: [bcv-commons/bcv-query](https://github.com/bcv-commons/bcv-query/issues). Please name the verse and
the word, and what you expected.
