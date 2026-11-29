import os
import sys
import tempfile
from pathlib import Path

import pytest


PART_A_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PART_A_DIR))

OFFCHAIN_TEMP = tempfile.TemporaryDirectory(prefix="corda-part-a-offchain-")
os.environ["PSEUDO_SECRET"] = "pytest-only-fictitious-secret"
os.environ["OFFCHAIN_BASE_DIR"] = OFFCHAIN_TEMP.name
os.environ["CORDA_GATEWAY"] = "http://127.0.0.1:10050"
