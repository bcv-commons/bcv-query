"""Fetch a pinned snapshot of globalbibletools/data (CC0-1.0 — org-wide default license;
confirmed no per-repo override).

No dependency on any pre-baked externally-fetched .db beyond the strongs-code->root-word TEXT
files below (fetch_strongs_data — small, license-clean, and unrelated to the lexicon/translation
.db question). eng_bsb.db / sdbh.db / sdbg.db (study-app's bundled SQLite assets) were fetched here
at one point and are deliberately no longer used — see shoresh/interlinear/serve.py's module
docstring and internal-docs/gbt-alignment-handover.md for what replaced each.

Same discipline as shoresh/macula_spine/parse.py's MACULA fetch:
pinned to a commit SHA, re-pinned deliberately — NOT a live `git pull` to whatever HEAD happens to
be. A tarball fetch (not a full `git clone`) keeps this dependency-free (stdlib only) and avoids
pulling repo history we don't need.

  python -m interlinear.fetch            # downloads + extracts the pinned commit to data/
  GBT_DATA_COMMIT=<sha> python -m interlinear.fetch   # override the pin for a deliberate bump
"""
from __future__ import annotations

import os
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data" / "gbt"
STRONGS_DATA_DIR = HERE / "data" / "strongs-data"
BSB_DATA_DIR = HERE / "data" / "bsb"
BSB_USFM_DIR = HERE / "data" / "bsb2usfm"

# Pinned commit (matches the clone this was evaluated against — see the design conversation this
# module came from). Re-pin deliberately: bump this SHA, re-run fetch + build, re-verify coverage.
GBT_DATA_COMMIT = "f5af0eb89e4b845b2b30beb9f4360b50ddb08f6a"
GBT_DATA_URL = "https://github.com/globalbibletools/data/archive/{commit}.tar.gz"

# strongs-greek.txt / strongs-hebrew.txt (Strong's code -> root word) aren't part of the `data` repo
# above — they're a small static asset from the ORIGINAL Flutter app's own repo (also CC0-1.0). Fetch
# them from their true source instead of vendoring a static copy into shoresh, so this stays rebuilt-
# from-pin like everything else (no file committed here that isn't either code or a small derived
# resource genuinely owned by this repo).
STUDY_APP_COMMIT = "4e934948a5a6ebd17f5404191b05ab1f1c652efd"
STUDY_APP_STRONGS_BASE = (
    "https://raw.githubusercontent.com/globalbibletools/study-app/{commit}/"
    "database_builder/lib/src/hebrew_greek/strongs_data/{filename}"
)

# BSB-publishing/bsb-data-output — English (Berean Standard Bible) translation lines for
# /interlinear/chapter's translationLines. base/display/ (CC0) has per-chapter word spans with an
# explicit elided-word marker (fixed 2026-07-17, previously a literal "-" placeholder); base/
# headings.jsonl (unchanged path) has section/parallel-passage headings. Small repo (~15MB) — a full
# tarball fetch is simpler than the ~1,189 individual per-chapter raw-file requests this now takes,
# same reasoning as globalbibletools/data above.
#
# Re-pinned 2026-07-17 (a0bcfbb -> dcaf1b0 -> 90bab7c): dcaf1b0 fixed the systemic corruption
# ([bracket]/{brace} markup, "vvv" garbage, duplicated-Strong's ellipsis spans) but left a ~92-verse
# (0.3%) residual (a stray ". . ."/"-" from an incomplete elision), reported separately. 90bab7c is
# the publisher's follow-up fix — verified across the full Bible (1,189 chapters, 30,969 verses):
# zero flagged verses, including the residual set. See internal-docs/gbt-alignment-handover.md.
BSB_DATA_OUTPUT_COMMIT = "90bab7c30aff44693f059be5cfd5813d66bba8a7"
BSB_DATA_OUTPUT_URL = "https://github.com/BSB-publishing/bsb-data-output/archive/{commit}.tar.gz"

# BSB-publishing/bsb2usfm release files: the formatted BSB (paragraphs, poetry lines q1/q2, headings,
# footnotes, added words) as USJ and USFM, plus the USJ with Strong's numbers per word. Pinned to a
# release tag, its commit and each file's sha256. Re-pin deliberately: new tag, commit and hashes.
BSB_USFM_TAG = "v5.24"  # published 2026-11-19
BSB_USFM_COMMIT = "9fac8f3a0f4e6ac2a1ff9c4641fe761ab9bf3a86"
BSB_USFM_URL = "https://github.com/BSB-publishing/bsb2usfm/releases/download/{tag}/{name}"
BSB_USFM_FILES = {
    "BSB_usj.zip": "f7b2cb30d4cc527532252a2b527eb41de57487d37d4d00a737c9226879e2621f",
    "BSB_usfm.zip": "be31ef23eb38492de9e6e17983b7d46a1a4abe010bd1ff2ad3e338795d21233d",
    "BSB_full_strongs_usj.zip": "864cdd9c9fed91162d411790197ad705bf0918f304e0ae72680acfda84a62094",
}

# The BSB translation tables (bereanbible.com, public domain since 2023-04-30; CC0 as BSB-publishing distributes
# them): one tsv, every BSB span paired with at most one source word. The URL has no version, so the pin is the
# sha256 of the file fetched (Last-Modified 2026-10-27; one row differs from the 2026-09-25 copy: a stray "vvv").
BSB_TABLES_URL = "https://bereanbible.com/bsb_tables.tsv"
BSB_TABLES_SHA256 = "aa2a9a0f004d015738cd1839c7c56c3be2549e0d4f4537090c2017268c223c60"
BSB_TABLES_FILE = HERE / "data" / "bsb-tables" / "bsb_tables.tsv"


def _fetch_tarball(url: str, dest_dir: Path, commit: str, label: str) -> Path:
    """Download + extract a GitHub tarball at a pinned commit to dest_dir. Idempotent — a
    commit-stamped marker file skips re-download if already present at that exact pin."""
    marker = dest_dir / ".commit"
    if dest_dir.exists() and marker.exists() and marker.read_text().strip() == commit:
        print(f"[interlinear] {label} already fetched at {commit[:8]}, skipping", file=sys.stderr)
        return dest_dir

    print(f"[interlinear] downloading {label} @ {commit[:8]} …", file=sys.stderr)
    with tempfile.NamedTemporaryFile(suffix=".tar.gz") as tmp:
        urllib.request.urlretrieve(url, tmp.name)
        with tempfile.TemporaryDirectory() as extract_dir:
            with tarfile.open(tmp.name) as tf:
                tf.extractall(extract_dir)  # noqa: S202 (trusted, pinned source)
            # GitHub tarballs extract to a single top-level "<repo>-<sha>/" dir
            (extracted,) = Path(extract_dir).iterdir()
            if dest_dir.exists():
                import shutil
                shutil.rmtree(dest_dir)
            dest_dir.parent.mkdir(parents=True, exist_ok=True)
            extracted.rename(dest_dir)

    marker.write_text(commit)
    return dest_dir


def fetch(commit: str | None = None) -> Path:
    """Download + extract the pinned globalbibletools/data commit to DATA_DIR."""
    commit = commit or os.environ.get("GBT_DATA_COMMIT") or GBT_DATA_COMMIT
    out = _fetch_tarball(GBT_DATA_URL.format(commit=commit), DATA_DIR, commit, "globalbibletools/data")
    n_langs = sum(1 for d in DATA_DIR.iterdir() if d.is_dir() and not d.name.startswith("."))
    print(f"[interlinear] {n_langs} language dirs -> {DATA_DIR}", file=sys.stderr)
    return out


def fetch_strongs_data(commit: str | None = None) -> Path:
    """Download strongs-greek.txt / strongs-hebrew.txt from the pinned study-app commit. Same
    idempotent-marker pattern as fetch() above."""
    commit = commit or os.environ.get("STUDY_APP_COMMIT") or STUDY_APP_COMMIT
    marker = STRONGS_DATA_DIR / ".commit"
    if STRONGS_DATA_DIR.exists() and marker.exists() and marker.read_text().strip() == commit:
        print(f"[interlinear] strongs-data already fetched at {commit[:8]}, skipping", file=sys.stderr)
        return STRONGS_DATA_DIR

    STRONGS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for filename in ("strongs-greek.txt", "strongs-hebrew.txt"):
        url = STUDY_APP_STRONGS_BASE.format(commit=commit, filename=filename)
        urllib.request.urlretrieve(url, STRONGS_DATA_DIR / filename)
    marker.write_text(commit)
    print(f"[interlinear] fetched strongs-data @ {commit[:8]} -> {STRONGS_DATA_DIR}", file=sys.stderr)
    return STRONGS_DATA_DIR


def fetch_bsb(commit: str | None = None) -> Path:
    """Download + extract the pinned BSB-publishing/bsb-data-output commit to BSB_DATA_DIR."""
    commit = commit or os.environ.get("BSB_DATA_OUTPUT_COMMIT") or BSB_DATA_OUTPUT_COMMIT
    return _fetch_tarball(
        BSB_DATA_OUTPUT_URL.format(commit=commit), BSB_DATA_DIR, commit, "BSB-publishing/bsb-data-output"
    )


def fetch_bsb_usfm(tag: str = BSB_USFM_TAG) -> Path:
    """Download the pinned bsb2usfm release files to BSB_USFM_DIR/<tag>/, check each sha256 and
    unpack each zip to a folder of the same name. Idempotent per tag."""
    import hashlib
    import zipfile

    dest = BSB_USFM_DIR / tag
    marker = dest / ".pin"
    pin = f"{tag} {BSB_USFM_COMMIT}"
    if marker.exists() and marker.read_text().strip() == pin:
        print(f"[interlinear] bsb2usfm {tag} already fetched, skipping", file=sys.stderr)
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    for name, sha in BSB_USFM_FILES.items():
        target = dest / name
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            urllib.request.urlretrieve(BSB_USFM_URL.format(tag=tag, name=name), target)
        got = hashlib.sha256(target.read_bytes()).hexdigest()
        if got != sha:
            raise SystemExit(f"bsb2usfm {tag} {name}: sha256 {got} != pinned {sha}")
        with zipfile.ZipFile(target) as zf:
            zf.extractall(dest / name.removesuffix(".zip"))
    marker.write_text(pin)
    print(f"[interlinear] fetched bsb2usfm {tag} -> {dest}", file=sys.stderr)
    return dest


def fetch_bsb_tables() -> Path:
    """Download the BSB translation tables to BSB_TABLES_FILE and check the pinned sha256 (a new file upstream fails
    here: re-pin deliberately)."""
    import hashlib

    def digest():
        return hashlib.sha256(BSB_TABLES_FILE.read_bytes()).hexdigest()

    if BSB_TABLES_FILE.exists() and digest() == BSB_TABLES_SHA256:
        print("[interlinear] bsb tables already fetched at the pin, skipping", file=sys.stderr)
        return BSB_TABLES_FILE
    BSB_TABLES_FILE.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(BSB_TABLES_URL, BSB_TABLES_FILE)
    if digest() != BSB_TABLES_SHA256:
        raise SystemExit(f"bsb tables: sha256 {digest()} != pinned {BSB_TABLES_SHA256} (upstream changed: re-pin)")
    return BSB_TABLES_FILE


if __name__ == "__main__":
    fetch()
    fetch_strongs_data()
    fetch_bsb()
    fetch_bsb_usfm()
    fetch_bsb_tables()
