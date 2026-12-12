---
license: cc-by-4.0
language:
  - grc
pretty_name: Greek NT Clauses
tags:
  - bible
  - greek
  - new-testament
  - clauses
size_categories:
  - n<1K
---

# Greek NT Clauses

The Greek words of every clause segment of the New Testament, one JSON file per chapter, so that a reader or editor can show the
Greek beside each clause of a chapter by fetching one file. It is the New Testament counterpart of
[tanakh-hebrew-clauses](https://huggingface.co/datasets/bcv-commons/tanakh-hebrew-clauses). Built from two pinned bcv-commons
releases and nothing else: the segmentation of the [Greek NT Clause Layout](https://huggingface.co/datasets/bcv-commons/greek-nt-clause-layout)
and the words of the lexeme spine.

| | |
|---|---|
| Built | @BUILT@ by `macula/release_greek_nt_clauses.py` (geza `@CODE@`) |
| Size | @CHAPTERS@ chapters, @SEGMENTS@ segments, @WORDS@ words |
| Clause layout | `bcv-commons/greek-nt-clause-layout` @LAYOUT_TAG@, revision `@LAYOUT_REV@`; columns `book`, `chapter`, `verse`, `seg`, `clause`, `first`, `kind`, `rule`, `words` only |
| Words | `@SPINE_TAG@` from [bcv-commons/spine-releases](https://github.com/bcv-commons/spine-releases) (sha256 `@SPINE_SHA@`), table `spine_words`: @SPINE_COLUMNS@ |

## Files

- `data/<BOOK>/<CCC>.json`: one chapter (USFM book code, chapter zero-padded to three digits), in the verse numbering of Nestle 1904.
- `build.json`: the schema (see *Versions*), build date, layout revision, spine release and its sha256, and the counts.
- `SHA256SUMS`: the sha256 of every file.

Fetch a chapter at a pinned revision:
`https://huggingface.co/datasets/bcv-commons/greek-nt-clauses/resolve/<revision>/data/MAT/001.json`

```json
@EXAMPLE@
```

| Field | Meaning |
|---|---|
| `verses` | verse number (string) → the verse's segments in the layout's order (`seg`). A clause that another clause interrupts appears again for its later piece, with the same `key` |
| `key` | the layout's `clause`: the word key of the clause, shared by all its segments. Where a segment belongs to no clause (@NO_CLAUSE@ segments: headings and the like), its first word's key |
| `kind`, `rule` | the layout's MACULA clause kind (`VC`, `NC`, …) and constituent rule; empty where the segment belongs to no clause |
| `words[].id` | the word: its MACULA Greek key (`BBCCCVVVWWW`, Nestle 1904) |
| `words[].surface` | the word as Nestle 1904 writes it, as MACULA Greek has it |
@GLOSS_ROW@| `words[].content` | true if the word is a content word (noun, verb or adjective) in the spine |

@GLOSS_TEXT@

## Sources and licence

| Part | Source | Licence |
|---|---|---|
| Segmentation (`key`, segment order, which words) | Greek NT Clause Layout @LAYOUT_TAG@, bcv-commons: MACULA Greek's clauses cut at word and verse boundaries | CC BY 4.0 |
| Clause kinds and rules, words, surfaces@GLOSS_SOURCE@, content flags | MACULA Greek (Clear Bible / Biblica), Nestle 1904, through the lexeme spine | CC BY 4.0 |
| This compilation | bcv-commons | **CC BY 4.0** |

**Attribution** when you use this dataset:

> Greek NT Clauses, bcv-commons, CC BY 4.0. Segmentation: Greek NT Clause Layout (@LAYOUT_TAG@), bcv-commons, CC BY 4.0. Syntax,
> words (Nestle 1904)@GLOSS_SOURCE@ and content flags: MACULA Greek, Clear Bible / Biblica (CC BY 4.0).

## Versions

A new layout or spine release gets a new revision of this dataset; a revision is never changed. Pin the revision.

`schema` in `build.json` is the version of the file shape. It is 1 now and goes up only when a field is renamed, dropped or
changes meaning; a new field or new data leaves it unchanged. Such a change is listed here.

## Feedback

Issues and requests: [bcv-commons/geza](https://github.com/bcv-commons/geza/issues).
