"""Where the service finds the databases that the workshop (datasets/macula) builds.

First match wins: the environment variable, the data volume (/data, /data/public: where the published spines lie on the server),
the image's own build (macula/ beside this file, written by `python -m macula_spine.parse` in Dockerfile.base), and in a checkout the
workshop's build output.
"""
from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = HERE / "macula"                            # in the image; a checkout may have a link to the workshop here
WORKSHOP = HERE.parent / "datasets" / "macula"


def find(name: str, env: str | None = None, volume: bool = True) -> Path | None:
    places = [os.environ.get(env) if env else None]
    if volume:
        places += [f"/data/{name}", f"/data/public/{name}"]
    for p in (*places, IMAGE / name, WORKSHOP / name):
        if p and Path(p).exists():
            return Path(p)
    return None
