"""The workshop's package (datasets/macula) and the service's modules (shoresh) on the module path, wherever pytest is started."""
import sys
from pathlib import Path

for _d in ("shoresh", "datasets"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / _d))
