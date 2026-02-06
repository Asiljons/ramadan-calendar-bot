"""
AI module: OpenAI/ChatGPT for city extraction and free-text intent (Ramadan times).
Used only as fallback for city; intent for questions like "Bugun iftor qachon?".
Does NOT modify any stored data.
"""
import logging
from typing import Optional

from config import OPENAI_API_KEY, UZBEKISTAN_CITIES

logger = logging.getLogger(__name__)

# Valid city names (keys from UZBEKISTAN_CITIES) for validation
VALID_CITY_NAMES = set(k.lower() for k in UZBEKISTAN_CITIES.keys())


def extract_city_from_text(user_text: str) -> Optional[str]:
    """
    Use ChatGPT to extract Uzbekistan city name from free text.
    Returns normalized city key (e.g. 'toshkent') or None/UNKNOWN.

    Only call when direct match and location have failed.
    """
    if not OPENAI_API_KEY or not user_text or not user_text.strip():
        return None
    try:
        import openai
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a helper that extracts a single city name in Uzbekistan from the user's message. "
                        "Reply with ONLY the city name in Latin script, as one word, lowercase (e.g. toshkent, samarqand, andijon). "
                        "If no city can be determined, reply with exactly: UNKNOWN"
                    ),
                },
                {"role": "user", "content": user_text.strip()},
            ],
            max_tokens=30,
        )
        text = (response.choices[0].message.content or "").strip().lower()
        if not text or text == "unknown":
            return None
        # Normalize: remove spaces, take first word
        city = text.split()[0] if text else text
        # Validate against our list
        if city in VALID_CITY_NAMES:
            return city
        slug = UZBEKISTAN_CITIES.get(city)
        if slug:
            return city
        # Try to find by slug
        for name, s in UZBEKISTAN_CITIES.items():
            if s == city:
                return name
        return None
    except Exception as e:
        logger.exception("OpenAI city extraction failed: %s", e)
        return None


# Intent types for free-text Ramadan questions
INTENT_TODAY_IFTOR = "today_iftor"
INTENT_TODAY_SAHARLIK = "today_saharlik"
INTENT_TOMORROW_IFTOR = "tomorrow_iftor"
INTENT_TOMORROW_SAHARLIK = "tomorrow_saharlik"
INTENT_OTHER = "other"


def parse_ramadan_intent(user_text: str) -> tuple[str, Optional[str]]:
    """
    Use ChatGPT to interpret user question about Ramadan times.
    Returns (intent, date_str or None).
    intent: one of today_iftor, today_saharlik, tomorrow_iftor, tomorrow_saharlik, other.
    date_str: YYYY-MM-DD for that day, or None.
    """
    if not OPENAI_API_KEY or not user_text or not user_text.strip():
        return INTENT_OTHER, None
    try:
        from datetime import datetime, timedelta
        import openai
        today = datetime.now().strftime("%Y-%m-%d")
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "The user asks about Ramadan prayer times (Saharlik = pre-dawn, Iftorlik = evening break fast). "
                        "Today's date is " + today + ". "
                        "Reply with exactly one of these, nothing else:\n"
                        "today_iftor\n"
                        "today_saharlik\n"
                        "tomorrow_iftor\n"
                        "tomorrow_saharlik\n"
                        "other\n"
                        "Choose based on: 'bugun iftor/saharlik', 'ertaga iftor/saharlik', 'today/tomorrow iftar/suhoor', etc."
                    ),
                },
                {"role": "user", "content": user_text.strip()},
            ],
            max_tokens=20,
        )
        intent = (response.choices[0].message.content or "").strip().lower()
        if "today_iftor" in intent or intent == "today_iftor":
            return INTENT_TODAY_IFTOR, today
        if "today_saharlik" in intent or intent == "today_saharlik":
            return INTENT_TODAY_SAHARLIK, today
        if "tomorrow_iftor" in intent or intent == "tomorrow_iftor":
            return INTENT_TOMORROW_IFTOR, tomorrow
        if "tomorrow_saharlik" in intent or intent == "tomorrow_saharlik":
            return INTENT_TOMORROW_SAHARLIK, tomorrow
        return INTENT_OTHER, None
    except Exception as e:
        logger.exception("OpenAI intent parse failed: %s", e)
        return INTENT_OTHER, None
