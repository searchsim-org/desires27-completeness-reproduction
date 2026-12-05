"""Keep existing python -m studies commands working after the archive move."""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[1] / "earlier" / "studies")]
