"""The workshop: builders, checks and release scripts of the datasets (run as `cd datasets && ../shoresh/.venv/bin/python -m macula.X`).

The builders also use modules of the service (spine, references, vrsmap, trees_macula, lexeme_macula, macula_spine, data), so importing this
package puts shoresh/ on the module path. Downloads, databases and build output lie beside the code and are not in git.
"""
import sys
from pathlib import Path

_SHORESH = str(Path(__file__).resolve().parents[2] / "shoresh")
if _SHORESH not in sys.path:
    sys.path.append(_SHORESH)
