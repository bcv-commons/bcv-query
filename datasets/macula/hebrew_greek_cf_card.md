---
license: cc-by-sa-4.0
language:
  - hbo
  - arc
  - grc
  - he
pretty_name: Hebrew–Greek Bible (Context Fabric)
tags:
  - bible
  - hebrew
  - greek
  - septuagint
  - new-testament
  - context-fabric
  - text-fabric
  - corpus
---

# Hebrew–Greek Bible (Context Fabric)

The Bible in Hebrew and Greek as one searchable [Context Fabric](https://context-fabric.ai) dataset: the Tanakh, the Greek New
Testament, the Septuagint and two Hebrew translations of the New Testament, on shared keys and linked word to word, with the
bcv-commons analysis layers on the words. The links make it a bridge between Hebrew and Greek in both directions: from the Hebrew
Bible to Greek through the Septuagint, and from the Greek New Testament to Hebrew through the Hebrew New Testaments.

| | |
|---|---|
| Version | @VERSION@ (dataset version `@DATAVERSION@`: the release and a hash of its pins) |
| Built | @BUILT@ by `macula/build_bridge_corpus.py` and `macula/release_hebrew_greek_cf.py` (geza `@CODE@`) |
| Words | @WORDS@ in five texts |
| Licence | CC BY-SA 4.0 as a whole; every feature states its own source and licence |
| Checked | @QUERIES@ fixed queries with known counts (`queries.json`) |

## The texts

@TEXTS@

The base unit is `word`: a word part in Hebrew (as MACULA cuts it), a word in Greek. `token` is a written Hebrew word.

## The links between the texts

@BRIDGES@

Lexemes, concepts and persons are units shared by all five texts: a lexeme unit holds every occurrence of one Hebrew or Aramaic
lexeme (by Strong's number with MACULA's letter) or one Greek lemma, in any text; the `tier_*` edges link Hebrew and Greek lexemes
with their counts.

## Units

@UNITS@

Sections: `sec` on books (`GEN`, `MAT`; `LXX.GEN`, `LXX.DAN-TH` for Theodotion's Daniel; `SCG.MAT`, `DEL.MAT` for the Hebrew New
Testaments), then chapter and verse. `book` is the plain book name in every text.

### Quotations

A quotation unit holds its own lines and the lines of every quotation inside it, so a speech is one unit whatever is said
inside it. (Until v0.3 a unit held only the lines that name it, and a speech lost the words of the speeches inside it.)

| | |
|---|---|
| `around` | edge from a quotation to the quotation it stands in |
| `lay_quote_level`, `hna_quote_level` | the level: 1 for a speech in the narrative, 2 for a speech inside it, and so on (`lay_` in the Tanakh and the Greek New Testament, `hna_` in the Hebrew New Testaments) |
| `own_lines` | the lines (in a Hebrew New Testament: the clause segments) that name this quotation itself; 0 for a quotation the layers know only as the one around others: such a unit has their lines, a level one above theirs, and no speaker |
| `speaker`, `addressee` | edges from a quotation to its persons, in the Tanakh, the Greek New Testament and both Hebrew New Testaments |
| `carried` | edge from a Hebrew New Testament quotation to the Greek New Testament quotation it comes from (the same id: `hna_quote` is `q:` and the Greek unit's `mid`) |

@QUOTATIONS@

Where the nesting comes from. Greek New Testament: the layout names the quotation around (`lay_quotation_parent` on the lines,
with `lay_quotation_level` and `lay_quotation_basis`). Tanakh: the layout gives the level only (`lay_quote_level`), and addressees
names the quotation around (`ad_around`). Hebrew New Testaments: the speech table of hebrew-nt-analysis (`hna_quote`,
`hna_quote_level`, `hna_quote_around`, `hna_speaker`, `hna_addressee` on the clause), which is the Greek speech carried through the
word links (`hna_speech_basis` `linked`). A line or a segment names its innermost quotation. The Septuagint has no quotation units.

## The layers

Each layer is a published bcv-commons dataset at a pinned revision (`pins.json`), fetched from Hugging Face at its tag. A layer's
columns are features named `<prefix>_<column>`.

@LAYERS@

**Model-made layers** (`model_made=yes` in the feature's metadata): @MODEL@. A language model made these labels; no person has
checked them.

**The Hebrew New Testaments' analysis** (hebrew-nt-analysis) is the work of a tagger trained on MACULA Hebrew, of rules, and of
values carried through the word links to the Greek; no generative language model made what is here, and no person has checked
the tagger's values. Each of its features says so in its metadata (`note`); `hna_source` and the `_basis` features say where a
value comes from, the `_p` features give the tagger's share for it (0 to 100). From v0.4 the dataset carries, of that analysis:

| On | Features and edges |
|---|---|
| word part | `number`, `gender`, `state`, `stem` (the Tanakh's names and values, so one query runs over the Tanakh and both translations), `hna_person` with `hna_person_basis`, `hna_number_basis`, `hna_gender_basis`, `hna_state_basis`, `hna_stem_basis`, `hna_definite`, `hna_state_both`; `hna_rel`, `hna_sem_role`, `hna_ref_status`, `hna_who_kind` each with its `_p`, edge `hna_head` to the head word part with `hna_head_p`; `hna_target`, `hna_referent`, `hna_referent_basis`, `hna_referent_p`, `hna_referent_p_calibrated`, edge `hna_antecedent` to the word part that last named the referent |
| clause | the clause marks `hna_force`, `hna_polarity`, `hna_mood`, `hna_time`, `hna_time_abs`, `hna_aspect`, `hna_relation`, `hna_voice`, `hna_negator`, `hna_connective`, each with its `_p`; the speech columns `hna_quote`, `hna_quote_level`, `hna_quote_around`, `hna_speaker`, `hna_addressee`, `hna_speech_basis`, `hna_speech_share`, `hna_addressee_basis`, `hna_addressee_member` and the `hna_addressee_number` columns |
| quotation | `hna_quote`, `hna_quote_level`, `hna_speaker`, `hna_addressee`, `hna_addressee_number`, `hna_addressee_basis`, `hna_speech_basis` (of its first own segment) |

The analysis writes `-` for "no value"; that value and its share are not stored. `person` on a Hebrew New Testament word part is
still the word table's, as in v0.3; `hna_person` is the features table's, which has it for more parts. Of hebrew-nt-analysis this
dataset leaves to the release: the values carried from the Greek beside the tagger's own and whether they agree (`_carried`,
`_agree`), the three speech columns a language model chose (`quote_model`, `speaker_model`, `addressee_model`), the ranker's own
choices beside the referent, the entity table, the rule keys, and the clause scheme's tables (`scheme/`).

What is not in it: English content (glosses, English text columns), BHSA data, and anything from TBTA.

## Loading

```python
pip install context-fabric
from huggingface_hub import snapshot_download
import cfabric

path = snapshot_download("bcv-commons/hebrew-greek-cf", repo_type="dataset", revision="@VERSION@")
CF = cfabric.Fabric(locations=f"{path}/tf")
api = CF.loadAll()
```

The first load builds Context Fabric's cache beside the files (several minutes; 0.6: about 0.9 GB, 0.5: about 3.8 GB); later loads
take seconds. With Context Fabric 0.5.x, a reused cache forgets which edges carry values
([issue #15](https://github.com/Context-Fabric/context-fabric/issues/15)), so search refuses conditions like `-lxx=sure>`; set
the flag again after loading:

```python
for name, feat in CF.features.items():
    if getattr(getattr(api.E, name, None), "doValues", False):
        feat.edgeValues = True
```

Context Fabric 0.6.0rc1 needs no such step (tested on this dataset).

A query, Hebrew word parts with a Septuagint word placed for sure:

```
word lang=hbo
-lxx=sure> word
```

Readers without Context Fabric: the links between the texts are also flat tables in `bridges/` (Parquet), keyed by the words'
own ids (`mid` = the MACULA key, `lkey` = Septuagint word, `hkey` = Hebrew New Testament word part). In `hebrew_nt`, `tanakh` names
the Tanakh verse when the Hebrew word part lies in a stretch that follows that verse (a quotation the translator may have
taken from the Hebrew Bible rather than translated from the Greek); in the dataset this is the feature `hnb_tanakh`. Leave
these links out when counting the Hebrew NTs as evidence for a Greek-Hebrew pair.

## Files

| Path | What it holds |
|---|---|
| `tf/` | the dataset: one `.tf` file per feature |
| `bridges/*.parquet` | the links between texts as flat tables |
| `pins.json` | every input with its revision and licence |
| `report.json` | the build's counts |
| `queries.json` | the fixed queries and their counts |
| `build.json` | version, code, inputs |

## Sources and licence

@SOURCES@

The whole is CC BY-SA 4.0. Each feature's metadata names its source and licence, so that an output can state which features it read.

## Versions

- v0.1: the first release (2026-11-17).
- v0.2: `hnb_tanakh` on the Hebrew NT word parts and `tanakh` in `bridges/hebrew_nt`; the Septuagint tiers count both numbers
  of a compound Greek link (`1722|1698`, `1909|848`).
- v0.3: MACULA Hebrew's Septuagint-form attribute swaps ξ and χ in every form (ἤρχατο for ἤρξατο, ἐχ for ἐξ; text fault F0016
  of geza). The `lxx` edges now place the form with the two letters swapped back: `sure` 227,628 -> 243,800, `number`
  20,916 -> 9,627, not placed 19,758 -> 13,528; 255 more carried lines. The layers clause-columns (v1.3, up from v1.1, so
  also v1.2's Greek `subj` fix) and argument-roles (v0.4) carry the same fix in their Septuagint columns (cc_lxx_*, ar_prep_lxx,
  ar_lxx_case).
- v0.4: every layer at its newest published version of 2026-11-29, and the speech inside speech.
  Word numbers are those of v0.3 in all five texts (the texts are the same); the units whose count moved:

| Unit | v0.3 | v0.4 |
|---|---|---|
| `phrase` | 203,505 | 203,502 |
| `line` | 200,102 | 200,118 |
| `clause` | 187,486 | 187,502 |
| `quotation` | 6,782 | 11,148 |
| `concept` | 6,759 | 8,331 |
| `person` | 536 | 532 |
| `fact` | 62,663 | 71,113 |

  - **Quotations.** A quotation unit now holds the lines of the quotations inside it, with the `around` edge (2,284), the
    level and `own_lines`; the Greek New Testament's speech inside speech comes in with its layout, and each Hebrew New
    Testament has quotation units, which it had none of (section Quotations, with the counts per text). 5 quotations
    above the first level have no `around` edge: no layer names the quotation around them.
  - **The Hebrew New Testaments** (hebrew-nt-analysis; its word and clause tables are those v0.3 read, so no word part moved):
    number, gender, state and stem on the word parts under the Tanakh's names; the features, pieces and referents tables on
    the word parts, the clause marks and the speech table on the clauses (section The layers); quotation units with `speaker`
    and `addressee` edges to the persons and a `carried` edge to the Greek quotation; the person units now hold their
    quotations in the Hebrew New Testaments too.
  - **The clause layouts' new columns** on the lines: `lay_quotation_level`, `lay_quotation_parent`, `lay_quotation_basis`
    (Greek); `lay_neg`, `lay_person`, `lay_number`, `lay_gender`, `lay_voice` (both), `lay_stem` (Hebrew). The layers keyed on
    the Greek lines follow the Greek layout's lines.
  - **addressees**: the columns `ad_number`, `ad_number_basis`, `ad_member_of_plural`, `ad_level`, `ad_around`.
  - **word-parts** (v1) cuts the Tanakh's word parts further, so a Hebrew word part now has `wp_cut`, `wp_kinds` and
    `wp_part_features` as a Greek word has; `wp_kind` and `wp_features` (one kind for a Hebrew word part) and `wp_group`
    (a Greek word's inflection group) are gone, as they are from the release; `wp_basis` is new on Greek words.
  - **passage-facts**: the new kinds `mood`, `cue` and `link`, more `form` and `section` facts, and 14 more plain values
    under `pf_`.
  - The inputs are fetched from Hugging Face at their tags; a card with two licences is read by its `license_name`
    (hebrew-nt-analysis: CC BY 4.0 and CC BY-SA 4.0 by table, stated on each feature).
- v0.6: the speech round of 2026-12-10 (reported by bible-song-builder: Greek NT speeches the speaker data had lost are
  filled in from the Greek, spans added, cut or ended where the Greek shows it, inner speakers get ids). New pins:
  greek-nt-clause-layout v0.11 (29,706 lines, 29,698), clause-columns v1.7, clause-connectives v0.4, clause-extras v0.3,
  time-aspect v0.5, argument-roles v0.6, reference-status v0.5, addressees v0.8, passage-facts v0.3.7; the others as in
  v0.5 (hebrew-nt-analysis stays v0.14). Quotations 11,197 (11,148), speaker edges 9,632 (9,523), addressee edges 4,490
  (4,470), persons 535 (532), passage facts 71,317 (71,113); `lay_speaker_id` on 62,096 lines (60,981). addressees v0.8
  empties `ad_addressee_id` where the hearer has no entity (5,910 values -> 2,831). The Hebrew side carries the Septuagint
  verse map mended on 2026-12-08: placed Septuagint words `sure` 244,078 (243,800), `not placed` 13,279 (13,528), verses
  with a parallel Tanakh verse 23,252 (23,221); argument-roles' Hebrew `voice` follows clause-columns v1.6.
- v0.5: the fix round of 2026-12-02. clause-columns v1.6 (Hebrew `voice` active on 878 niphal clauses whose subject the
  verb frames settle as the one acting, with `subj_role` and `undergoer_basis` following; Greek `force` declarative on 736
  clauses embedded in a question), reference-status v0.4 (11 Hebrew phrases, an ACAI link moved off a prefix part) and
  addressees v0.7 (character joins break ties the same way every run: `speaker` on 20 quotations, hearers on 3,607). Every
  other layer is that of v0.4 (the layers table names the version v0.4 had); word numbers are those of v0.4. The units whose
  count moved:

@MOVED@
