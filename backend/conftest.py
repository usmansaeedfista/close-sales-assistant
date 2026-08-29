"""Puts backend/ on sys.path so tests can `from app import api`.

pytest adds a conftest.py's own directory to sys.path, which is all this file
needs to do -- the `app` package sits beside it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
