"""Configuration and secrets loading. Keys come from .env (gitignored) and are never logged."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / "data" / "cache"

load_dotenv(PROJECT_ROOT / ".env")


def openfda_api_key() -> str | None:
    """Return the openFDA key, or None (the API still works, at 1,000 requests/day)."""
    key = os.getenv("OPENFDA_API_KEY", "").strip()
    if not key or key.startswith("your_"):
        return None
    return key
