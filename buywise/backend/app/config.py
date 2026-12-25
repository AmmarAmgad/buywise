"""Paths and settings used across the app."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "buywise.db"
CHROMA_DIR = DATA_DIR / "chroma"
FRONTEND_DIR = ROOT / "frontend" / "dist"
ENV_FILE = ROOT.parent / ".env"

PRICE_MAX_AGE_DAYS = 30

# Gemini models. The critic falls back to the main model when its limit is reached.
MAIN_MODEL = "gemini-3.5-flash-lite"
CRITIC_MODEL = "gemini-3.8-flash"
MODELS = {
    "orchestrator": [MAIN_MODEL],
    "research": [MAIN_MODEL],
    "comparison": [MAIN_MODEL],
    "critic": [CRITIC_MODEL, MAIN_MODEL],
}
LLM_CACHE_PATH = DATA_DIR / "llm_cache.db"
LLM_TIMEOUT_SECONDS = 60
# A model that has a fallback gets less time, so a busy one does not stall the answer.
FALLBACK_AFTER_SECONDS = 25
# After it fails, skip it for this long and use the fallback at once.
SKIP_BUSY_MODEL_SECONDS = 600
MAX_RETRY_WAIT_SECONDS = 30

MAX_REVISIONS = 2
MAX_CANDIDATES = 4
