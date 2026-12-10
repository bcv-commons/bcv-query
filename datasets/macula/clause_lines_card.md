---
license: cc-by-sa-4.0
language:
  - @LANG_CODE@
pretty_name: "@LANG_NAME@ Clause Lines"
tags:
  - bible
  - poetry
  - clauses
  - speech
---

# @LANG_NAME@ Clause Lines (@TAG@)

The clause segments of [@LAYOUT@](https://huggingface.co/datasets/@LAYOUT@), cut where a poetic line starts inside a segment, with
facts from share-alike sources on each line. It is the share-alike companion of the clause layout. Use the layout itself where you need
CC BY 4.0.

| | |
|---|---|
| Built | @BUILT@ by `macula/build_clause_lines.py` (geza `@CODE@`, the commit of the whole repository) |
| Layout | @LAYOUT_PIN@; the same pin is in `build.json` (`layouts`) |
| Rows | @ROWS@ lines from @SEGMENTS@ segments; @CUT@ segments are cut into two or more lines |
| Line starts | @MAM@ from Miqra according to the Masorah, @ULT@ from the unfoldingWord Literal Text |
| Licence | CC BY-SA 4.0 |

## Files

| Path | What it holds |
|---|---|
| `data/lines-<BOOK>.parquet` | one row per line, in text order |
| `codes.tsv`, `sources.tsv` | the decoding table of every code, and the sources with their licences (from bcv-commons/passage-facts) |
| `build.json` | inputs, counts, `schema` |
| `SHA256SUMS` | the sha256 of every file |

## A row

Every field of the layout row it is cut from, the fields its release adds (speaker, `force`, `you`, ...), with `words`, `first`,
`last` and `text` of the line itself. Then:

| Field | Meaning |
|---|---|
| `line` | 1, 2, ... for the lines of one segment; 1 where the segment is not cut |
| `line_source` | `mam` or `ult` where a poetic line starts at this row's first word; null where it does not |
| `line_marker` | that line's marker: MAM `v` (starts the verse), `r0`–`r4` (MAM's line templates ר0–ר4: the level of the line), `s` (a line of a song); ULT `q1`, `q2`, ... (its indent level) |
| `notes` | unfoldingWord Translation Notes on these words, as codes `tn.<article>`: the translation issue each note names (rhetorical question, metaphor, parallelism, ...). Not the note's English text |
| `domain` | the meaning domain of a speech's introducing verb, where it stands in this line: `sd.*` (SDBH) or `ln.*` (Louw-Nida) |
| `para_end_mam` | Hebrew: `sc.pe` / `sc.sa` where a MAM paragraph (Aleppo Codex tradition) ends in this line; `para_end` is the Leningrad Codex mark |

Line starts come from MAM where MAM sets the verse in lines (the songs; Psalms, Proverbs, Job). In other verses they come from the ULT,
placed on the Hebrew or Greek words by the ULT's own word alignment. A segment that no line starts inside stays one row. The segments,
their keys and the text-level hierarchy are those of the layout; only the cut is new. The data holds no English: look codes up in
`codes.tsv`.

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Segments, hierarchy, speaker, `force`, `you`, `para_end`, `printed` | @LAYOUT@ (its card lists its own sources) | CC BY 4.0 / CC BY-SA 4.0 |
| Poetic lines (Hebrew) | Miqra according to the Masorah (MAM), MAM-parsed plus, MAM-basics commit cfdbb64e | CC BY-SA 4.0 |
| Poetic lines elsewhere, `notes` | unfoldingWord Literal Text and Translation Notes, release v91 | CC BY-SA 4.0 |
| `domain` | UBS Dictionary of Biblical Hebrew (SDBH), UBS Dictionary of the Greek NT (Louw-Nida), ubs-open-license commit 33dcc8c6 | CC BY-SA 4.0 |
| The cut and the code | bcv-commons | CC BY-SA 4.0 / MIT |

**Attribution:**

> @LANG_NAME@ Clause Lines (@TAG@), bcv-commons, CC BY-SA 4.0. Clause layout: @LAYOUT@, bcv-commons. Lines: Miqra according to the
> Masorah (CC BY-SA 4.0) and unfoldingWord Literal Text (CC BY-SA 4.0). Notes: unfoldingWord Translation Notes (CC BY-SA 4.0). Domains:
> UBS Dictionaries (CC BY-SA 4.0). Syntax: MACULA, Clear Bible / Biblica (CC BY 4.0).

## Versions

Pin a tag. `schema` in `build.json` goes up only when a field is renamed, dropped or changes meaning or type. A new layout release, or new
releases of MAM or unfoldingWord, give a new tag.

- v0.6 (Greek only; the Hebrew lines stay at v0.3): built on greek-nt-clause-layout v0.11, the speech mends of 2026-12-10
  (reported by bible-song-builder): 25 speeches the speaker data anchored at one end only were missing and are filled in from
  the Greek (John 14:6-21, Matthew 9:4-6, Mark 8:2-3, John 7:21-24 and more), and spans are added, cut or ended where the
  Greek shows it (John 1:21, 21:15-17, Matthew 22:42, 27:42-43, Luke 19:30-31, ...); a quotation of one particle (Οὔ, Ναί)
  has a line of its own; a speech inside a speech named by a common noun has a `speaker_id` (the father and the sons of
  Matthew 21:28-30). 29,822 rows (29,815): 16 lines are gone and 23 new where a quotation now starts or ends inside a line,
  so `seg` moves on 1,294 lines; `speaker_id` changes on 874 lines, `quotation` on 255, the other speaker fields on up to
  212, `text_depth` on 170, `relation` on 50, `you` on 48, `domain` on 45 (passage-facts v0.3.7), `force` on 22. `schema`
  stays 3. The layout's card lists every mend.
- v0.5 (Greek only; the Hebrew lines stay at v0.3): built on greek-nt-clause-layout v0.10 (v0.4: v0.9), read from its
  published release (the pin above), so every layout field is the release's own value. The layout has the same lines as v0.9
  (29,815 rows, the same keys); its speech layer has the mends of 2026-11-29 (speeches joined over a verse the speaker data
  leaves out, turns across ὁ δέ apart again, a line opened by function words now inside the quotation it opens, written words
  without a speaker, more speeches inside speeches): `quotation` changes on 229 lines, the speaker fields on up to 145,
  `text_depth` on 134, `relation` on 55, `quotation_level` and `quotation_basis` on 63 and 64, `quotation_parent` on 26, `you`
  on 1. `sentence` is the layout's, the key of the sentence's first word (a string); to v0.4 it was a number of our own tree
  store, which is not in the layout and changes between builds. `schema` is 3. `domain` follows bcv-commons/passage-facts
  v0.3.6, where a speech inside a speech has its own introducing verb: 319 lines gain the domain of such a verb, and 4 lose a
  domain that was no speech verb's. `quotation`, `quotation_level` and `quotation_parent` name the same quotations as the
  `quote` facts of passage-facts v0.3.6 (its `quote` is `n` and this `quotation`), line by line. `code` in `build.json` is the
  commit of the whole repository (to v0.4: the last commit that touched this builder's own files).
- v0.4 (Greek only; the Hebrew lines stay at v0.3): built on greek-nt-clause-layout v0.9 (v0.2 and v0.3: v0.7.1). Three new
  fields from the layout, `quotation_level`, `quotation_parent` and `quotation_basis`: a speech inside a speech is a quotation
  of its own (level 2 or 3, with the `quotation` of the speech around it), and a line inside one carries that inner speech in
  `quotation` and its own speaker, where v0.3 gave the outer speech and its speaker. 16 inner speeches began in the middle of
  a line: each is a line of its own now (29,799 -> 29,815 rows; no line's first word changed, the 16 lines they were cut from
  end earlier). Against v0.3: `quotation` changes on 1,275 lines, the speaker fields on up to 1,222, `seg` on 1,064 (the
  segment numbers after a new line, in 13 chapters), `relation` on 386, `force` on 7, and the clause columns (`person`,
  `number`, `voice`, `neg`) on the shortened lines whose verb is now in the new line. The lines' cuts and domains are as in
  v0.3, and the notes too, except on 2 shortened lines. `schema` stays 2 (fields added, none renamed or dropped).
- v0.3: adds `speaker_number`, `speaker_gender`, `speaker_name_number`, `speaker_name_gender` (asked by bible-song-builder):
  MACULA's grammatical number (`s`, `p`, `d`) and gender (`m`, `f`, `n`, `c`) of the head word of `speaker_ref` /
  `speaker_name_ref`, the first noun, adjective or pronoun of the reference that MACULA gives a number; null where it gives
  none (Hebrew proper names). Grammar, not meaning: אֱלֹהִים is plural and names one God, a collective (עַם) is singular.
  The Hebrew `notes` keep unfoldingWord's notes only, as before. Every other value is built as in v0.2.
- v0.2: built on hebrew-clause-layout v0.37.2 / greek-nt-clause-layout v0.7.1 and speaker layer v0.16. Adds the MACULA clause
  columns of those layouts (`neg`, `person`, `number`, `gender`, `voice`, and Hebrew `stem`); the Greek lines drop `alt_eng`, the
  speaker data's English label (331 lines in v0.1), so the Greek `schema` is 2. Every other value is the same as v0.1, row for row.
- v0.1: first release.

## Feedback

Issues and requests: [bcv-commons/geza](https://github.com/bcv-commons/geza/issues).
