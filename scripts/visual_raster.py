"""Use the application image reader in offline packaging and browser checks."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
from app.utils import raster

__all__ = ["raster"]
