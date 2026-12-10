---
license: cc-by-sa-4.0
language:
- hbo
- arc
- grc
pretty_name: Entity mentions
tags:
- bible
- hebrew
- greek
- named-entities
- coreference
---

# entity-mentions @TAG@

Who or what each word of the Tanakh and the Greek NT refers to: a person, place, group, deity, object (realia), plant or animal.
It covers names and nouns, pronouns and pronoun suffixes, and the implied subject a verb carries. Each row is a MACULA word
key and an entity. The dataset also has the entities themselves and their kinship.

**Two routes, kept side by side.** `acai`: ACAI's own word links. `chain`: MACULA's reference from the word (subject reference,
participant reference, referent), followed up to 4 steps to a word ACAI links. Where both routes reach a word and name the
same entity, it gets one row. Where they name different entities, it gets a row for each, both marked `differs`, and neither is
preferred.

**No English.** Entities have neutral codes (`e` + 10 hex digits: the same codes as bcv-commons/reference-status and
addressees). ACAI's ids are English names, so they are not carried, and neither are its labels, descriptions, subtypes or
roles. Lemmas are Hebrew, Aramaic and Greek.

## Tables (`data/`)

`mentions.parquet` (@ROWS@ rows):

| column | |
|---|---|
| `key` | MACULA word key (Tanakh 12 digits, Greek NT Nestle 1904 11 digits) |
| `lang` | `hbo` (Hebrew and Aramaic) or `grc` |
| `entity` | the entity code |
| `kind` | `explicit` (a name or noun), `pronominal` (a pronoun or suffix), `subject` (a verb's implied subject), `other` (a chain from another word class) |
| `route` | `acai`, `chain`, or `acai+chain` (both, same entity) |
| `agree` | `same`, `differs`, `acai_only`, `chain_only` |

`entities.parquet` (@ENTS@: @TYPES@): `entity`, `type`, `gender` (`m`, `f` or empty), `lemmas` (`he:` / `arc:` / `el:` + the
lemma: ACAI's, after a check (v0.2) that drops a lemma ACAI files under a neighbouring record or a particle in a lemma list; where all of a name's Hebrew lemmas are dropped, the MACULA lemmas of its mentions), `characters` (the speaker layers' character ids joined to it), `apocrypha_only`, `non_biblical`, `mentions`
(rows here).

`kinship.parquet` (@KIN@ rows): `entity`, `relation` (father, mother, partner, offspring, sibling, tribe, group_origin,
birth_place, death_place, possibly_same_as: ACAI's relation codes), `other`.

## How the routes agree

| | Hebrew and Aramaic | Greek NT |
|---|---|---|
| words with an entity | @H_WORDS@ | @G_WORDS@ |
| both routes | @H_BOTH@ | @G_BOTH@ |
| same entity | @H_SAME@ (@H_SHARE@) | @G_SAME@ (@G_SHARE@) |
| different entities (two rows each) | @H_DIFF@ | @G_DIFF@ |
| ACAI only | @H_AONLY@ | @G_AONLY@ |
| chain only | @H_CONLY@ | @G_CONLY@ |

The chain can only reach entities that ACAI links somewhere nearby. Where it reaches none, the word has no chain row.
Pronouns that neither route resolves are not here. bcv-commons/reference-status lists them as `unresolved`.

## Changes in v0.3 (2026-12-10)

- The Greek speaker layer is that of greek-nt-clause-layout v0.11, where a speech inside a speech whose speaker the inquit
  names by a common noun has a character of its own (142 new characters). Such a character is joined to an entity only by
  its inquit or its name: the words of a speech inside a speech carry ACAI's speech link of the outer speaker, so they are
  no vote for it (without this a parable's people were all joined to Jesus). 42 of the 142 are joined (κύριος of Psalm 110
  to the Lord, ἄγγελος to the angels, Ἀβραάμ to Abraham), 100 to none.
- The `characters` list changes on 25 entities; every other value, and mentions.parquet and kinship.parquet, are those of v0.2.

## Changes in v0.2 (2026-12-02)

- Lemma check: ACAI's Hebrew and Aramaic lemma lists are in places shifted to a neighbouring record (Eglon carried
  Eglath-shelishiyah's lemma, Thebez Taberah's) and the Lord's list held particles (בְּ, וְ, לְ ...). Such lemmas are dropped;
  where a name's Hebrew lemmas are all dropped, its mentions' MACULA lemmas stand in. 270 entities' lemmas change.
- An ACAI link on a prefix part moves to the word's next part.
- Joins of the speaker layers' characters break ties the same way every run: 29 `characters` lists change.
- mentions.parquet: 138,428 -> 138,433 rows (17 gone, 22 new).

## Sources and licence

ACAI Biblical Entity Data, © Mission Mutual / BiblioNexus, CC BY-SA 4.0, github.com/BibleAquifer/ACAI tag @ACAI_TAG@
(commit @ACAI_COMMIT@). Its Greek links (SBLGNT) are carried to Nestle 1904 ids by aligning the two MACULA Greek editions on
their lemmas. MACULA Hebrew and Greek (CC BY 4.0): word keys and the reference attributes. Nothing comes from BHSA or TBTA.
This dataset: CC BY-SA 4.0.

## Provenance

Code @CODE@: `datasets/macula/build_entities.py` (ACAI to MACULA keys), `datasets/macula/release_entity_mentions.py`.
