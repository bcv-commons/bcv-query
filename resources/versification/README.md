---
license: cc-by-4.0
tags: [bible, versification, kjv, hebrew, septuagint]
---

> **Superseded in serving (2026-10-08).** `/verse?versification=` and bcv-RAG now convert only through the files bcv-commons/bibles publishes (`cdn.bibel.wiki/_vrs`: `.vrs` shapes + `<scheme>-to-eng.json` crosswalks, English as the hub), read by `shoresh/vrsmap.py`. This KJV registry is the original design and an internal build input for the LXX table; `/versify` is removed 2026-11-05. For numbering questions start from `shoresh/vrsmap.py`.

# Versification (V1) — KJV-standard scheme registry

Maps any Bible tradition's verse references to **one standard: KJV**. Versification is a per-version
property — a Bible not numbered like KJV carries a `versification` scheme, and its refs normalize to
KJV via that scheme's diffs. Built by `shoresh/versification/build.py` from STEPBible **TVTMS**
(CC-BY, the "Expanded Version": `SourceType | SourceRef | StandardRef(=KJV) | Action`).

## Files
- **`schemes.tsv`** — the registry: `scheme, tvtms_sourcetype, n_diffs, standard`. `kjv` is the
  standard (0 diffs).
- **`schemes/<scheme>.tsv`** — one file per non-standard scheme: `source_ref, standard_ref, action`.
  **Diffs only** — a ref not listed maps to KJV by identity. Refs are `BOOK ch:v` (USFM codes); a
  Psalm superscription is the verse token `title` (Hebrew `PSA 3:1 → PSA 3:title`).

Schemes built now (the ones our corpora + consumers need):
| scheme | tradition | our corpus | diffs |
|---|---|---|---|
| `hebrew` | Masoretic / WLC | BHSA spine | 2,031 |
| `lxx` | Septuagint / Rahlfs | `lxx.db` | 4,432 (136 by hand) |

The `lxx` scheme carries 76 rows written by hand (2026-11-22, action `Renumber verse (manual)`, `_manual_lxx` in
`shoresh/versification/build.py`), checked against Brenton (helloAO `grc_bre`) and GLAUx's Old Greek Daniel:
- Daniel 3:91-97 -> 3:24-30 (3:24-90, the Prayer of Azariah and the Song of the Three, have no KJV verse);
- Daniel 6:1 -> 5:31 and 6:n -> 6:n-1 (chapter 6 numbered as the Hebrew; chapters 4 and 5 as KJV);
- Nehemiah 10:1 -> 9:38 and 10:n -> 10:n-1. The Septuagint's 2 Esdras 11-23 is read as NEH 1-13 through a book map,
  which is the caller's.
Esther is left out: the Greek additions are numbered inside Hebrew verses.

Mended on 2026-12-08 (`_reconcile_lxx` in the same file), after a test of every verse on its words (the Hebrew lexemes and their
Greek equivalents), on a text with the standard numbering and on our own:
- Genesis 32, Exodus 7-8, 21-22, 25, 28, 35 and 40, Leviticus 5-7, Numbers 6, 13 and 17, Deuteronomy 13-14, 23-24, 28-29, Job 40-41, Hosea 6, Haggai 2 and Zechariah 3 are
  numbered as the Hebrew (262 rows, action `Renumber verse (as the Hebrew)`; a chapter without rows is numbered as KJV). Before, the rows were missing
  or came from another Greek tradition;
- 115 verses had two targets (Exodus 35, 36, 39, Job 40-41, Psalm 9, Jeremiah 29, 30, 32, 34, 38); each has one now;
- Psalm 12:6, 1 Kings 5:1, 14, 30-32, Jeremiah 29-30 (the oracles on the nations) and Malachi 3:22-24 (also as 4:4-6) by hand.
- Rows for verses the standard edition does not have are left out (Genesis 36:44, Job 39:31-35, 1 Kings 3:1, Jeremiah 25:34-39, 32:1-12 and 14): from KJV back to the Septuagint they
  gave the wrong verse. Jeremiah 32:13 = KJV 25:13 and 25:20 = KJV 49:34 by hand; 25:13 has a row onto itself, since KJV 25:13 stands in both verses.
- Exodus 21:16 and 17 stand the other way round than in KJV.
- Deuteronomy 23:25 (standing corn) and 23:26 (vineyard) stand the other way round than in KJV 23:24-25. 1 Samuel 21:1 is the end of KJV 20:42. Zephaniah 3:1 is KJV 3:1.

The bibles project's `lxx` scheme is another one since 2026-12-08: the numbering of Brenton's text. It differs from this table where Brenton differs from
Rahlfs (Deuteronomy 28-29, Leviticus 8, Numbers 27, Psalm 12 and others). Use that one for Brenton, this one for texts in Rahlfs' numbering.

Not checked to the single verse: Exodus 36-39 and lists of names.

The scheme describes the standard (Rahlfs) numbering. Our own Septuagint store (GLAUx) is another edition and differs from it in some
chapters (2 Samuel 19, Ezekiel 21, Jeremiah 9 and others): `shoresh/lxx/glaux_numbering.py`.

## Resolver (shoresh `data.py`)
`to_standard(scheme, ref)` / `from_standard(scheme, ref)` — identity for `kjv`/unlisted; endpoint
`/versify/{scheme}/{book}/{chapter}/{verse}`.

## Consumers
- **X1 quotations** — Tanakh refs normalized to KJV (e.g. LXX `PSA 15:8 → PSA 16:8`, `JOL 3:1 → JOL 2:28`);
  retired the old hardcoded Psalm map + the `vrs=lxx?` flag (0 remaining).
- **Aligner** — tag each target Bible with its scheme; Psalm superscription offset (`hebrew`) lets
  Psalm verses align.

## For the aligner (build_corpus): target → Hebrew-source composition
The aligner's source is Hebrew (WLC); KJV is the pivot standard. To bring a **target Bible verse
(scheme X)** onto the **Hebrew source numbering** so verse-by-verse matching lines up:
1. `kjv_ref = to_standard(X, target_ref)` — apply scheme X's forward map (`source_ref→standard_ref`;
   identity if the target is KJV-numbered, or use `lxx.tsv` if it follows LXX numbering).
2. `hebrew_ref = from_standard(hebrew, kjv_ref)` — apply `hebrew.tsv` **in reverse**
   (`standard_ref → source_ref`).

So `target_ref → kjv → hebrew_ref`. Concretely for Psalms: a titled Psalm's superscription is Hebrew
v1, so KJV `PSA 3:1` ↔ Hebrew `PSA 3:2` (the `hebrew.tsv` row `PSA 3:2 → PSA 3:1`, read in reverse).
Identity for any ref not listed. This unblocks Psalm alignment for **all** methods (eflomal/gloss/neural),
not just neural. Tables are UTF-8 TSV, `BOOK ch:v` (USFM); `title` = a superscription verse token.

## Scope (v1)
Single-verse remaps only (identity elsewhere). **Out of scope, flagged for a later pass:** ranges /
LXX sub-verses / concatenations (`;` `-` `!` in TVTMS — long verses, merges/splits like the LXX 9|10
Psalm merge), the Latin/other traditions, and the NT sub-verse micro-differences. The single-verse
map covers the Psalm superscriptions + Tanakh chapter/verse offsets, which is what X1 + the aligner need.

## Per-version metadata (external — the design point)
Each Bible **version** declares its `versification` scheme; this is external metadata, not derivable
from content. Our own corpora auto-tag (`hebrew`, `lxx`, else `kjv`); externally-sourced Bibles
(the aligner's targets, helloAO/PKF) must supply it (default `kjv`, flag unknowns). Lives in the
bibles recipe layer — see `internal-docs/bibles-recipe-layer.md`.

## Rebuild
```bash
python -m versification.build     # downloads pinned TVTMS -> resources/versification/
```
