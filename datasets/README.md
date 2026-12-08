# datasets: the workshop

The code that builds, checks and packages the open datasets of [bcv-commons on Hugging Face](https://huggingface.co/bcv-commons) and the
word databases the services read. Nothing here runs on a server.

| Folder | What |
|---|---|
| `macula/` | The Python package. `build_*` make tables, `release_*` package a dataset with its card (`*_card.md`), `validate_*` and the `*_yardstick` files check. Named after its base, Clear Bible's MACULA trees |
| `macula/data/`, `macula/*.db`, `macula/.cache/` | Downloads, build output and databases; not in git |
| `publish_files.py` | Prepares the word databases for `files.qombi.com` and the [spine releases](https://github.com/bcv-commons/spine-releases) |
| `tests/` | Tests of the builders |

## Run

The scripts use the Python environment of [`../shoresh`](../shoresh) and some of its modules (`spine`, `vrsmap`, `trees_macula`, `macula_spine`).
Importing the package `macula` puts `../shoresh` on the module path.

```bash
cd shoresh && python -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-macula.txt
.venv/bin/python -m macula_spine.parse                          # MACULA's words -> datasets/macula/macula-spine.db
cd ../datasets && ../shoresh/.venv/bin/python -m macula.build_spine_words
../shoresh/.venv/bin/python -m pytest tests                     # pytest is not in the requirements files; install it first
```

## Before 2026-12-08

This folder was `shoresh/macula`, and the repository was called `bcv-query`. Dataset cards, build records and commit messages from before that
date use the old names. A build record keeps the paths of its time, so a validator that compares recorded paths (`validate_examples*`,
`validate_levels*`, `validate_ladder*`) has to run from the commit the build names.
