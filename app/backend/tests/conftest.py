"""Put the repo root on sys.path so ``import app.backend...`` works regardless
of pytest's rootdir / import mode (keeps the adapter sys.path-free itself)."""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
