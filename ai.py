"""
AI module: OpenAI/ChatGPT for city extraction and free-text intent (Ramadan times).
Used only as fallback for city; intent for questions like "Bugun iftor qachon?".
Does NOT modify any stored data.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from config import OPENAI_API_KEY, UZBEKISTAN_CITIES

logger = logging.getLogger(__name__)

# Off-topic refusal (Uzbek) — sent when AI mode question is not about Ramadan
AI_MODE_REFUSAL = "❌ Men faqat Ramazon taqvimi bo'yicha savollarga javob beraman."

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
            model="gpt-4.1-mini",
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
            model="gpt-4.1-mini",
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


def parse_ramadan_ai_mode(user_text: str) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """
    AI Chat Mode: strict Ramadan-only. Returns JSON with intent/day/city only.
    Does NOT generate final answer text; caller uses scraper to respond.

    Returns:
        (result_dict, None) if Ramadan-related: result has intent ("today"|"tomorrow"|"day"),
        day (1-30 or None), city (slug or None). City is for validation only; do NOT update user city from it.
        (None, refusal_message) if off-topic; refusal_message is the exact Uzbek refusal to send.
    """
    if not OPENAI_API_KEY or not user_text or not user_text.strip():
        return None, AI_MODE_REFUSAL
    today = datetime.now().strftime("%Y-%m-%d")
    system = (
        "You are a Ramadan assistant for Uzbekistan. "
        "You may answer ONLY: Ramadan calendar times (saharlik / iftorlik), dates within Ramadan, cities in Uzbekistan. "
        "If the question is NOT related to Ramadan, fasting, saharlik, iftorlik, or dates, "
        'respond with exactly this JSON: {"intent": "off_topic"}. '
        "Otherwise respond with JSON ONLY, no other text. Today's date is " + today + ". "
        'Valid JSON format: {"intent": "today"|"tomorrow"|"day", "day": number 1-30 or null, "city": "toshkent" or null}. '
        "Use intent 'today' for today, 'tomorrow' for tomorrow, 'day' for a specific Ramadan day (put day number in 'day'). "
        "City must be a Uzbekistan city slug from: toshkent, samarqand, andijon, buxoro, fargona, namangan, nukus, qarshi, jizzax, navoiy, guliston, termez, urganch, xiva."
    )
    try:
        import openai
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_text.strip()},
            ],
            max_tokens=80,
        )
        raw = (response.choices[0].message.content or "").strip()
        # Strip markdown code block if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rstrip().removesuffix("```").strip()
        data = json.loads(raw)
        intent = (data.get("intent") or "").strip().lower()
        if intent == "off_topic":
            return None, AI_MODE_REFUSAL
        if intent not in ("today", "tomorrow", "day"):
            return None, AI_MODE_REFUSAL
        day = data.get("day")
        if day is not None and (not isinstance(day, int) or not 1 <= day <= 30):
            day = None
        city = data.get("city")
        if city and isinstance(city, str):
            city = city.strip().lower()
            if city not in VALID_CITY_NAMES and city not in UZBEKISTAN_CITIES.values():
                city = None
        return {"intent": intent, "day": day, "city": city}, None
    except json.JSONDecodeError as e:
        logger.warning("AI mode JSON parse failed: %s", e)
        return None, AI_MODE_REFUSAL
    except Exception as e:
        logger.exception("OpenAI AI mode failed: %s", e)
        return None, AI_MODE_REFUSAL


# Predefined prompts for strict AI advice (button-only; no free-text). Uzbek latin.
AI_ADVICE_TOPIC_PROMPTS = {
    "eat": "Ramazonda saharlik va iftorlikda nima yeyish ma'qul? Qisqa, oddiy maslahat bering.",
    "avoid": "Ro'za davrida qanday ovqatlardan va ichimliklardan saqlanish kerak? Qisqa ro'yxat.",
    "water": "Ramazonda suv rejimi qanday bo'lishi kerak? Saharlik va iftor orasida suv ichish bo'yicha maslahat.",
    "routine": "Ramazon oyida kun tartibi qanday bo'lishi kerak? Uyqu, ovqat vaqtlari bo'yicha qisqa maslahat.",
    "health": "Ro'za davrida umumiy sog'liqni saqlash bo'yicha asosiy maslahatlar nima? Qisqa va oddiy.",
}

AI_ADVICE_SYSTEM_PROMPT = (
    "Siz faqat Ramazon (ro'za) davridagi ovqatlanish va sog'liq bo'yicha maslahat berasiz. "
    "Javoblaringiz O'zbekcha (lotin) bo'lsin. "
    "Faqat ovqatlanish, suv rejimi, kun tartibi va umumiy sog'liq maslahatlari — boshqa mavzularga javob bermang. "
    "Tibbiy tashxis qilmaymiz; faqat umumiy, xavfsiz maslahat. "
    "Javob qisqa (2-4 band), neytral va yumshoq tonda bo'lsin. "
    "Oxirida qisqa ogohlik: 'Bu umumiy maslahat; sog'liqingiz bo'yicha shaxsiy maslahat uchun vrachga murojaat qiling.'"
)


def get_ramadan_advice(topic_key: str) -> str:
    """
    Return Ramadan health/nutrition advice for a fixed topic (button-only; no user free-text).
    Uses predefined prompts only. No DB writes. Reuses OpenAI client.
    """
    if not OPENAI_API_KEY:
        return "⚠️ AI maslahat hozircha mavjud emas."
    user_prompt = AI_ADVICE_TOPIC_PROMPTS.get(topic_key)
    if not user_prompt:
        return "⚠️ Ushbu mavzu topilmadi."
    try:
        import openai
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": AI_ADVICE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=400,
        )
        text = (response.choices[0].message.content or "").strip()
        return text if text else "⚠️ Javob olinmadi. Keyinroq urinib ko'ring."
    except Exception as e:
        logger.exception("OpenAI Ramadan advice failed: %s", e)
        return "⚠️ Maslahat yuklanmadi. Keyinroq urinib ko'ring."


FREE_CHAT_SYSTEM_PROMPT = (
    "You are a safe, polite assistant. Answer in Uzbek (Latin script) only. "
    "Be brief, clear, and helpful. Do not diagnose or give medical advice. "
    "Refuse to answer: politics, pornography, extremism, hate speech, violence. "
    "If the question is inappropriate, reply briefly in Uzbek that you cannot answer that."
)


def free_chatgpt_response(user_text: str) -> str:
    """
    Free ChatGPT mode: general Q&A in Uzbek. Safe, polite, no DB/user changes.
    Refuses politics, porn, extremism, hate, violence.
    """
    if not OPENAI_API_KEY or not user_text or not user_text.strip():
        return "⚠️ Savol yuboring yoki keyinroq urinib ko'ring."
    try:
        import openai
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": FREE_CHAT_SYSTEM_PROMPT},
                {"role": "user", "content": user_text.strip()},
            ],
            max_tokens=500,
        )
        text = (response.choices[0].message.content or "").strip()
        return text if text else "⚠️ Javob olinmadi. Keyinroq urinib ko'ring."
    except Exception as e:
        logger.exception("OpenAI free chat failed: %s", e)
        return "⚠️ Javob yuklanmadi. Keyinroq urinib ko'ring."
