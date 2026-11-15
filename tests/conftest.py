from __future__ import annotations

import sys
from pathlib import Path

# Pre-load torch and faiss on Windows to avoid OpenMP runtime collision
import os

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

try:
    import torch  # noqa: F401
except Exception:
    pass

try:
    import faiss  # noqa: F401
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
