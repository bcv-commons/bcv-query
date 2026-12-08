"""Run a build or release module against a staging copy of macula/data, so that a rebuild writes nothing into the working folders
that other builds are reading at the same time.

    cd datasets && ../shoresh/.venv/bin/python3 -m macula.staged STAGE --own arg-roles -- build_arg_roles [the module's own arguments]

STAGE has the shape of macula/data. The names given with --own (comma separated) are real folders in it, made if missing: the layers
this run writes. Every other entry of macula/data is linked into STAGE, so a module reads the working copy of what is not rebuilt
and the staged copy of what is: a chain of builds run one after the other on one STAGE reads its own earlier outputs. A folder that
is already real in STAGE stays the stage's own.

How: the module is imported, and in every macula module (also one imported later, inside a function) each path constant that lies
in macula/data is moved to STAGE; a constant that lies above it (HERE, ROOT) is replaced by a path that moves what is joined onto it.
Then the module's main() runs with the arguments after `--`. A path a module builds in another way is not moved; the run refuses a
module whose OUT is not the stage's own, and it fails at the end if a file in the working copy of one of the stage's own layers
changed during the run (--no-check-untouched leaves that check out).

A release script run this way rebuilds its layer in STAGE and packages from there. Run in place, without this module, it gives the
same files once nothing else is reading the working folders.
"""
from __future__ import annotations

import argparse
import builtins
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REAL = HERE / "data"


def stage_paths(stage: Path):
    """the function that moves a path into the stage, and the path class that moves what is joined onto it"""

    def move(p: Path) -> Path:
        q = Path(str(p))
        if q == stage or stage in q.parents:
            return q
        if q == REAL:
            return stage
        if REAL in q.parents:
            return stage / q.relative_to(REAL)
        return q

    class Above(type(Path())):
        """a folder above macula/data: joining onto it gives the staged path when the result lies in macula/data"""

        def __truediv__(self, key):
            return move(Path(str(self)) / key)

        def joinpath(self, *keys):
            return move(Path(str(self)).joinpath(*keys))

    def moved(v):
        if isinstance(v, Above):
            return v
        if isinstance(v, Path):
            if not v.is_absolute():
                return v
            if v == stage or stage in v.parents:
                return v
            if v == REAL or REAL in v.parents:
                return move(v)
            if v in REAL.parents:
                return Above(str(v))
            return v
        if isinstance(v, dict) and any(isinstance(x, Path) for x in v.values()):
            return {k: moved(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)) and v and all(isinstance(x, Path) for x in v):
            return type(v)(moved(x) for x in v)
        return v

    return move, moved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stage", type=Path)
    ap.add_argument("--own", default="", help="comma separated folder names of macula/data this run writes")
    ap.add_argument("--no-check-untouched", action="store_true")
    ap.add_argument("module", help="a module of macula with a main(): build_arg_roles, release_small ...")
    ap.add_argument("args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    stage = a.stage.resolve()
    if stage == REAL or (REAL in stage.parents and stage.parent != REAL):
        raise SystemExit(f"{stage}: the stage is a folder of its own, beside the layers or elsewhere, not inside one")
    stage.mkdir(parents=True, exist_ok=True)
    own = [n for n in a.own.split(",") if n]
    for n in own:
        p = stage / n
        if p.is_symlink():
            if p.resolve() != (REAL / n).resolve():
                raise SystemExit(f"{p} is a link to {p.resolve()}, not to the working copy of {n}")
            p.unlink()                  # the stage's own link to the working copy (made below by an earlier run), nothing else
        p.mkdir(exist_ok=True)
    for child in sorted(REAL.iterdir()):
        p = stage / child.name
        if child == stage or p.exists() or p.is_symlink():
            continue
        try:
            p.symlink_to(child, target_is_directory=child.is_dir())
        except FileExistsError:         # another run on the same stage made it in the meantime
            pass
    owned = sorted(p.name for p in stage.iterdir() if p.is_dir() and not p.is_symlink() and (REAL / p.name).is_dir())
    before = {n: {f: f.stat().st_mtime_ns for f in (REAL / n).rglob("*") if f.is_file()} for n in owned}

    move, moved = stage_paths(stage)

    def sweep() -> None:
        # every time: a module that imports another is swept while it is still half made, and again when it is whole
        for name, mod in list(sys.modules.items()):
            if not name.startswith("macula.") or mod is None or name == "macula.staged":
                continue
            for k, v in list(vars(mod).items()):
                w = moved(v)
                if w is not v:
                    setattr(mod, k, w)

    plain_import = builtins.__import__

    def staged_import(*args, **kw):
        n = len(sys.modules)
        m = plain_import(*args, **kw)
        if len(sys.modules) != n:
            sweep()
        return m

    builtins.__import__ = staged_import
    mod = importlib.import_module(f"macula.{a.module}")
    sweep()
    out = getattr(mod, "OUT", None)
    if isinstance(out, Path):
        top = stage / out.relative_to(stage).parts[0] if stage in out.parents else None
        if top is None or top.is_symlink():
            raise SystemExit(f"macula.{a.module} writes {out}, which is not the stage's own: name its folder with --own")
    args = a.args[1:] if a.args[:1] == ["--"] else a.args
    sys.argv = [f"macula.{a.module}", *args]
    rc = mod.main()
    if not a.no_check_untouched:
        for n, was in before.items():
            now = {f: f.stat().st_mtime_ns for f in (REAL / n).rglob("*") if f.is_file()}
            if now != was:
                raise SystemExit(f"the working copy of {n} changed during the run: a path of macula.{a.module} was not moved to the stage")
    return rc or 0


if __name__ == "__main__":
    raise SystemExit(main())
