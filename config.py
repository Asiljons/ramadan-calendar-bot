"""
Configuration for the Ramadan Calendar Telegram Bot.
Loads .env via python-dotenv. Required: BOT_TOKEN, ADMIN_IDS.
Optional: OPENAI_API_KEY (for AI features), REQUIRED_CHANNEL (override in admin).
"""
import os
from pathlib import Path

# Project root
PROJECT_ROOT = Path(__file__).resolve().parent
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

# Load .env
def _load_dotenv():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH)
    except ImportError as e:
        raise SystemExit(
            "python-dotenv is required. Install: pip install python-dotenv"
        ) from e

_load_dotenv()


def _read_token() -> str:
    value = os.getenv("BOT_TOKEN", "")
    return value.strip() if value else ""


def _read_admin_ids() -> list[int]:
    raw = os.getenv("ADMIN_IDS", "")
    ids = []
    for part in raw.replace(" ", "").split(","):
        if part.isdigit():
            ids.append(int(part))
    return ids


def _read_openai_key() -> str:
    value = os.getenv("OPENAI_API_KEY", "")
    return value.strip() if value else ""


# Public config
BOT_TOKEN = _read_token()
ADMIN_IDS = _read_admin_ids()
OPENAI_API_KEY = _read_openai_key()

# Database path
DB_PATH = PROJECT_ROOT / "ramadan_bot.db"

# Base URL for Ramadan calendar (city slug appended)
RAMADAN_BASE_URL = "https://namozvaqti.uz/ramazon"

# Uzbekistan cities: display name (normalized) -> slug for namozvaqti.uz
# Slugs verified / common for Uzbek prayer time sites
UZBEKISTAN_CITIES = {
    "andijon": "andijon",
    "andijan": "andijon",
    "buxoro": "buxoro",
    "bukhara": "buxoro",
    "farg'ona": "fargona",
    "fargona": "fargona",
    "fergana": "fargona",
    "guliston": "guliston",
    "gulistan": "guliston",
    "jizzax": "jizzax",
    "jizzakh": "jizzax",
    "namangan": "namangan",
    "navoiy": "navoiy",
    "navoi": "navoiy",
    "nukus": "nukus",
    "qarshi": "qarshi",
    "samarqand": "samarqand",
    "samarkand": "samarqand",
    "termez": "termez",
    "termiz": "termez",
    "toshkent": "toshkent",
    "tashkent": "toshkent",
    "urganch": "urganch",
    "urgench": "urganch",
    "xiva": "xiva",
    "khiva": "xiva",
}

# Display names for keyboards (Uzbek)
CITY_DISPLAY_NAMES = [
    "Andijon", "Buxoro", "Farg'ona", "Guliston", "Jizzax",
    "Namangan", "Navoiy", "Nukus", "Qarshi", "Samarqand",
    "Termez", "Toshkent", "Urganch", "Xiva",
]

if not BOT_TOKEN:
    raise SystemExit(
        "BOT_TOKEN is missing. Add it to .env (see .env.example). "
        "Get a token from @BotFather on Telegram."
    )
