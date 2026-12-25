"""Paths and settings used across the app."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "buywise.db"
CHROMA_DIR = DATA_DIR / "chroma"
ENV_FILE = ROOT.parent / ".env"

PRICE_MAX_AGE_DAYS = 30
