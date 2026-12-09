import sys
from pathlib import Path

# The integration is not installed with Trace; make it importable for its tests.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
