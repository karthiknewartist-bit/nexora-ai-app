"""NEXORA CORE: Configuration & Validation Module (Python 3.10+ / Cloud Ready).

Loads API keys and settings safely from Streamlit Cloud Secrets first,
falling back to environment variables for local development.
"""
import os
from pathlib import Path
from typing import List, Optional, Tuple

try:
    import streamlit as st
except ImportError:
    st = None


def _get_secret(key: str, default: Optional[str] = None) -> Optional[str]:
    """Read a setting from Streamlit secrets or environment variables."""
    if st is not None:
        try:
            if key in st.secrets:
                val = st.secrets[key]
                return str(val).strip() if val is not None else default
        except Exception:
            # st.secrets raises if secrets.toml doesn't exist locally
            pass

    env_val = os.getenv(key)
    if env_val is not None:
        return env_val.strip()
    return default


# ---------------------------------------------------------------------------
# Core Paths & App Settings
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(_get_secret("NEXORA_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(_get_secret("NEXORA_DB_PATH", str(DATA_DIR / "nexora.db")))
OUTPUT_DIR = Path(_get_secret("NEXORA_OUTPUT_DIR", str(BASE_DIR / "outputs")))
LOG_DIR = Path(_get_secret("NEXORA_LOG_DIR", str(BASE_DIR / "logs")))

# Ensure runtime directories exist
for _dir in (DATA_DIR, OUTPUT_DIR, LOG_DIR):
    _dir.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# AI Provider API Keys (Set these in Streamlit Cloud -> Settings -> Secrets)
# ---------------------------------------------------------------------------
GEMINI_API_KEY = _get_secret("GEMINI_API_KEY") or _get_secret("GOOGLE_API_KEY")
OPENAI_API_KEY = _get_secret("OPENAI_API_KEY")

DEFAULT_TEXT_PROVIDER = _get_secret("TEXT_PROVIDER", "gemini")
DEFAULT_IMAGE_PROVIDER = _get_secret("IMAGE_PROVIDER", "gemini")


# ---------------------------------------------------------------------------
# Configuration Validation (Called by app.py)
# ---------------------------------------------------------------------------
def validate_config() -> List[Tuple[str, str]]:
    """Validate runtime configuration and return categorized (level, message) notices."""
    notices: List[Tuple[str, str]] = []

    if not GEMINI_API_KEY and not OPENAI_API_KEY:
        notices.append((
            "error",
            "No AI API key found. Add `GEMINI_API_KEY` (or `OPENAI_API_KEY`) in Streamlit Cloud Secrets."
        ))
    else:
        if GEMINI_API_KEY:
            notices.append(("info", "Gemini API key detected."))
        if OPENAI_API_KEY:
            notices.append(("info", "OpenAI API key detected."))

    if not DB_PATH.parent.exists():
        notices.append(("warning", f"Database directory does not exist: {DB_PATH.parent}"))

    return notices
