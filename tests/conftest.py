import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os
import tempfile

# tests must never see (or depend on) the user's own approved AI models
os.environ["RECIPE_DIR"] = tempfile.mkdtemp(prefix="realitysim-test-recipes-")
