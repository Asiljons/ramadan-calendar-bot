"""
Ramadan Calendar Telegram Bot — production-ready.
Handlers: /start, registration, city (location / text / AI), calendar, scheduling,
reminders, inline mode, admin panel. All messages in Uzbek.
"""
import logging
import re
import sys
from datetime import datetime, timedelta
from typing import Optional

import requests
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    InlineQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

import config
from config import UZBEKISTAN_CITIES, CITY_DISPLAY_NAMES
from storage import (
    init_db,
    get_user,
    upsert_user,
    update_user_city,
    set_user_delivery_time,
    get_required_channel,
    set_required_channel,
    reminders_enabled,
    set_reminders_enabled,
    get_user_count,
    get_all_users,
    get_setting,
    set_setting,
)
from scraper import fetch_ramadan_calendar, get_today_times, get_day_times, get_times_by_ramadan_day
from ai import extract_city_from_text, parse_ramadan_intent, get_ramadan_advice, free_chatgpt_response
from ai import (
    INTENT_TODAY_IFTOR,
    INTENT_TODAY_SAHARLIK,
    INTENT_TOMORROW_IFTOR,
    INTENT_TOMORROW_SAHARLIK,
)
from scheduler import SAHARLIK_DUO, IFTORLIK_DUO
from keyboards import main_inline_keyboard, day_picker_keyboard, ai_topics_keyboard, free_chat_keyboard

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    stream=sys.stderr,
    force=True,
)
logger = logging.getLogger(__name__)

# Conversation states
PHONE, CITY, DELIVERY_TIME = range(3)

# In-memory: Ramadan AI (topic) questions per user per day (max 5).
_ai_questions_today: dict[int, dict] = {}
AI_DAILY_LIMIT = 5
# Free ChatGPT: max 10 per user per day.
_free_ai_today: dict[int, dict] = {}
FREE_AI_DAILY_LIMIT = 10

# Default main menu text when showing only keyboard (Back pressed).
MAIN_MENU_TEXT = "📅 Ramazon taqvimi\n\nQuyidagi tugmalardan foydalaning 👇"


async def _edit_or_replace(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: Optional[str] = "Markdown",
) -> None:
    """Edit the message; if that fails, delete it and send a new one. Keeps chat clean."""
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )
    except Exception:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception:
            pass
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )


def _format_single_day_message(data: dict) -> str:
    """Format Saharlik + Iftorlik with duos for one day."""
    day = data.get("day", "")
    return (
        f"📅 Ramazon kun {day}\n"
        f"🌙 Saharlik: **{data['saharlik']}**\n\n"
        f"📿 _{SAHARLIK_DUO}_\n\n"
        f"🌅 Iftorlik: **{data['iftorlik']}**\n\n"
        f"📿 _{IFTORLIK_DUO}_"
    )


def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


async def check_channel_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """True if user is subscribed to required channel (or no channel set)."""
    channel = get_required_channel()
    if not channel:
        return True
    user_id = update.effective_user.id if update.effective_user else 0
    try:
        member = await context.bot.get_chat_member(f"@{channel}", user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


async def require_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """If channel is set and user not subscribed, send message and return False."""
    if await check_channel_subscription(update, context):
        return True
    channel = get_required_channel()
    await update.effective_message.reply_text(
        f"⚠️ Botdan foydalanish uchun quyidagi kanalga obuna bo'ling:\n\n"
        f"👉 @{channel}\n\n"
        f"Obuna bo'lgach /start bosing.",
    )
    return False


# ----- Reverse geocode (OpenStreetMap Nominatim) -----
def reverse_geocode_city(lat: float, lon: float) -> Optional[str]:
    """Return Uzbekistan city name (normalized key) or None."""
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "json", "accept-language": "en"},
            headers={"User-Agent": "RamadanUzBot/1.0"},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        address = data.get("address") or {}
        # Prefer city, then town, then state (for Uzbekistan regions)
        for key in ("city", "town", "village", "state", "county"):
            name = (address.get(key) or "").strip()
            if not name:
                continue
            name_lower = name.lower().replace(" ", "").replace("'", "'")
            for uz_key, slug in UZBEKISTAN_CITIES.items():
                if uz_key in name_lower or name_lower in uz_key or slug in name_lower:
                    return uz_key
            # Direct match by display-like name
            if name_lower in ("toshkent", "tashkent", "samarqand", "samarkand", "buxoro", "andijon", "namangan", "fargona", "nukus", "qarshi", "jizzax", "navoiy", "guliston", "termez", "urganch", "xiva"):
                for uz_key in UZBEKISTAN_CITIES:
                    if UZBEKISTAN_CITIES[uz_key] == name_lower or uz_key == name_lower:
                        return uz_key
        return None
    except Exception as e:
        logger.warning("Reverse geocode failed: %s", e)
        return None


# ----- Normalize city input -----
def normalize_city_input(text: str) -> Optional[str]:
    """Match user text to city key (e.g. 'Namangan' -> 'namangan'). Returns key or None."""
    t = text.strip().lower().replace("'", "'")
    if not t:
        return None
    return UZBEKISTAN_CITIES.get(t) and t or next(
        (k for k, v in UZBEKISTAN_CITIES.items() if v == t or k == t),
        None,
    )


# ----- /start -----
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await require_subscription(update, context):
        return ConversationHandler.END
    user = update.effective_user
    if not user:
        return ConversationHandler.END
    user_id = user.id
    full_name = (user.first_name or "") + " " + (user.last_name or "").strip()
    existing = get_user(user_id)
    if existing and existing.phone_number and existing.city_slug:
        # Already registered with city
        if existing.delivery_time:
            await update.message.reply_text(
                "✅ Siz allaqachon ro'yxatdan o'tgansiz. Har kuni taqvim va eslatmalar yuboriladi.\n\n"
                "🔄 Shaharni o'zgartirish: /city\n"
                "⏰ Vaqtni o'zgartirish: /time",
            )
            return ConversationHandler.END
        # Has city but no delivery time
        context.user_data["user_id"] = user_id
        context.user_data["full_name"] = full_name
        context.user_data["phone_number"] = existing.phone_number
        context.user_data["city"] = existing.city
        context.user_data["city_slug"] = existing.city_slug
        return await ask_delivery_time(update, context)
    # Ask phone
    upsert_user(user_id, full_name=full_name)
    keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton("📱 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        "🕌 **Ramazon taqvim botiga xush kelibsiz!**\n\n"
        "Ro'yxatdan o'tish uchun telefon raqamingizni yuboring (pastdagi tugma orqali).",
        reply_markup=keyboard,
        parse_mode="Markdown",
    )
    return PHONE


async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await require_subscription(update, context):
        return ConversationHandler.END
    contact = update.message.contact
    user = update.effective_user
    if not user or not contact:
        return PHONE
    phone = contact.phone_number or ""
    if contact.user_id != user.id:
        await update.message.reply_text("⚠️ Iltimos, o'z telefon raqamingizni yuboring.")
        return PHONE
    full_name = (user.first_name or "") + " " + (user.last_name or "").strip()
    upsert_user(user.id, full_name=full_name, phone_number=phone)
    context.user_data["user_id"] = user.id
    context.user_data["full_name"] = full_name
    context.user_data["phone_number"] = phone
    await update.message.reply_text(
        "✅ Raqam qabul qilindi.\n\n"
        "📍 **Shahringizni** yuboring:\n"
        "• Joylashuv (location) yuboring — yoki\n"
        "• Shahar nomini yozing (masalan: Toshkent, Samarqand)",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="Markdown",
    )
    return CITY


async def ask_delivery_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Ask at what time to send daily calendar."""
    await update.message.reply_text(
        "⏰ **Har kuni Ramazon taqvimini qaysi vaqtda yuboray?**\n\n"
        "Vaqtni quyidagi ko'rinishda yozing: **HH:MM** (masalan: 07:00 yoki 18:30)\n"
        "Toshkent vaqti bo'yicha.",
        parse_mode="Markdown",
    )
    return DELIVERY_TIME


def _format_calendar_message(city_slug: str) -> str:
    rows = fetch_ramadan_calendar(city_slug)
    if not rows:
        return "⚠️ Taqvim yuklanmadi. Keyinroq urinib ko'ring."
    lines = ["📅 **Ramazon taqvimi (oylik)**\n"]
    for r in rows:
        lines.append(f"Kun {r['day']}: Saharlik {r['saharlik']} | Iftorlik {r['iftorlik']}")
    return "\n".join(lines)


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await require_subscription(update, context):
        return ConversationHandler.END
    loc = update.message.location
    user = update.effective_user
    if not loc or not user:
        return CITY
    city_key = reverse_geocode_city(loc.latitude, loc.longitude)
    if not city_key:
        await update.message.reply_text(
            "⚠️ Joylashuvdan shahar aniqlanmadi. Iltimos, shahar nomini yozing (masalan: Toshkent).",
        )
        return CITY
    slug = UZBEKISTAN_CITIES.get(city_key, city_key)
    city_display = city_key.capitalize()
    update_user_city(user.id, city_display, slug)
    context.user_data["city"] = city_display
    context.user_data["city_slug"] = slug
    await update.message.reply_text(f"✅ Shahar: **{city_display}**", parse_mode="Markdown")
    text = _format_calendar_message(slug)
    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY)),
    )
    return await ask_delivery_time(update, context)


async def handle_city_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await require_subscription(update, context):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    user = update.effective_user
    if not user:
        return CITY
    # 1) Direct match
    city_key = normalize_city_input(text)
    if not city_key:
        # 2) AI fallback
        if config.OPENAI_API_KEY:
            city_key = extract_city_from_text(text)
        if not city_key:
            # 3) Offer manual choice
            buttons = [
                [InlineKeyboardButton(name, callback_data=f"city:{name.lower()}")]
                for name in CITY_DISPLAY_NAMES
            ]
            await update.message.reply_text(
                "⚠️ Shahar aniqlanmadi. Quyidagilardan birini tanlang:",
                reply_markup=InlineKeyboardMarkup(buttons),
            )
            return CITY
    slug = UZBEKISTAN_CITIES.get(city_key, city_key)
    city_display = city_key.capitalize()
    update_user_city(user.id, city_display, slug)
    context.user_data["city"] = city_display
    context.user_data["city_slug"] = slug
    await update.message.reply_text(f"✅ Shahar: **{city_display}**", parse_mode="Markdown")
    msg = _format_calendar_message(slug)
    await update.message.reply_text(
        msg,
        parse_mode="Markdown",
        reply_markup=main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY)),
    )
    return await ask_delivery_time(update, context)


async def city_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if not query.data or not query.data.startswith("city:"):
        return CITY
    city_key = query.data.replace("city:", "").strip()
    if city_key not in UZBEKISTAN_CITIES and city_key not in [k for k in UZBEKISTAN_CITIES]:
        return CITY
    slug = UZBEKISTAN_CITIES.get(city_key, city_key)
    user = query.from_user
    if not user:
        return CITY
    city_display = city_key.capitalize()
    update_user_city(user.id, city_display, slug)
    context.user_data["city"] = city_display
    context.user_data["city_slug"] = slug
    await query.edit_message_text(f"✅ Shahar: **{city_display}**", parse_mode="Markdown")
    await context.bot.send_message(
        query.message.chat_id,
        _format_calendar_message(slug),
        parse_mode="Markdown",
        reply_markup=main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY)),
    )
    return await ask_delivery_time_by_query(context, query.message.chat_id)


async def ask_delivery_time_by_query(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> int:
    await context.bot.send_message(
        chat_id,
        "⏰ **Har kuni taqvimni qaysi vaqtda yuboray?** (HH:MM, masalan 07:00)",
        parse_mode="Markdown",
    )
    return DELIVERY_TIME


async def handle_delivery_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await require_subscription(update, context):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", text)
    if not m:
        await update.message.reply_text("⚠️ Vaqtni **HH:MM** ko'rinishida yozing (masalan: 07:00)")
        return DELIVERY_TIME
    h, mi = int(m.group(1)), int(m.group(2))
    if h < 0 or h > 23 or mi < 0 or mi > 59:
        await update.message.reply_text("⚠️ Noto'g'ri vaqt. Masalan: 07:00 yoki 18:30")
        return DELIVERY_TIME
    time_str = f"{h:02d}:{mi:02d}"
    user_id = context.user_data.get("user_id") or update.effective_user.id
    set_user_delivery_time(user_id, time_str)
    await update.message.reply_text(
        f"✅ Har kuni taqvim **{time_str}** da yuboriladi. Ramazon muborak! 🕌",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Bekor qilindi. /start bilan qaytadan boshlang.")
    return ConversationHandler.END


# ----- Inline button callbacks (day_today, day_tomorrow, pick_day, change_city, ai_mode, ai_exit, day_N, day_page_N) -----
async def handle_inline_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not query.data or not query.from_user:
        return
    user = get_user(query.from_user.id)
    city_slug = user.city_slug if user else None
    chat_id = query.message.chat_id if query.message else None
    if not chat_id:
        return

    include_ai = bool(config.OPENAI_API_KEY)

    msg = query.message
    mid = msg.message_id if msg else None

    if query.data == "main_back":
        context.user_data.pop("free_ai", None)
        context.user_data.pop("ai_mode", None)
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, MAIN_MENU_TEXT, main_inline_keyboard(include_ai=include_ai))
        else:
            await context.bot.send_message(chat_id, MAIN_MENU_TEXT, reply_markup=main_inline_keyboard(include_ai=include_ai))
        return

    if query.data == "day_today":
        if not city_slug:
            err = "📍 Avval shahringizni tanlang: /start yoki /city"
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err)
            else:
                await context.bot.send_message(chat_id, err)
            return
        data = get_today_times(city_slug)
        if not data:
            err = "⚠️ Bugun uchun ma'lumot topilmadi."
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err, main_inline_keyboard(include_ai=include_ai))
            else:
                await context.bot.send_message(chat_id, err, reply_markup=main_inline_keyboard(include_ai=include_ai))
            return
        calendar = fetch_ramadan_calendar(city_slug)
        today = datetime.now().strftime("%Y-%m-%d")
        row = next((r for r in calendar if r["date"] == today), None)
        if row:
            data["day"] = row["day"]
        text = _format_single_day_message(data)
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, main_inline_keyboard(include_ai=include_ai))
        else:
            await context.bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_inline_keyboard(include_ai=include_ai))
        return

    if query.data == "day_tomorrow":
        if not city_slug:
            err = "📍 Avval shahringizni tanlang: /start yoki /city"
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err)
            else:
                await context.bot.send_message(chat_id, err)
            return
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        data = get_day_times(city_slug, tomorrow)
        if not data:
            err = "⚠️ Ertaga uchun ma'lumot topilmadi."
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err, main_inline_keyboard(include_ai=include_ai))
            else:
                await context.bot.send_message(chat_id, err, reply_markup=main_inline_keyboard(include_ai=include_ai))
            return
        text = _format_single_day_message(data)
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, main_inline_keyboard(include_ai=include_ai))
        else:
            await context.bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_inline_keyboard(include_ai=include_ai))
        return

    if query.data == "pick_day":
        if not city_slug:
            err = "📍 Avval shahringizni tanlang: /start yoki /city"
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err)
            else:
                await context.bot.send_message(chat_id, err)
            return
        text = "📆 Ramazon kunini tanlang:"
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, day_picker_keyboard(0))
        else:
            await context.bot.send_message(chat_id, text, reply_markup=day_picker_keyboard(0))
        return

    if query.data == "change_city":
        context.user_data["awaiting_city"] = True
        text = "📍 Shahar nomini yozing yoki joylashuv yuboring."
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, free_chat_keyboard())
        else:
            await context.bot.send_message(chat_id, text, reply_markup=free_chat_keyboard())
        return

    if query.data == "ai_mode":
        context.user_data["ai_mode"] = True
        text = "🤖 **Ramazon bo'yicha maslahat**\n\nQuyidagi mavzulardan birini tanlang:"
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, ai_topics_keyboard())
        else:
            await context.bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=ai_topics_keyboard())
        return

    if query.data == "free_ai_enter":
        context.user_data["free_ai"] = True
        text = (
            "💬 Endi ChatGPT bilan erkin suhbat qilasiz. Istalgan savol bering.\n\n"
            "⬅️ Back tugmasi orqali chiqishingiz mumkin."
        )
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, free_chat_keyboard())
        else:
            await context.bot.send_message(chat_id, text, reply_markup=free_chat_keyboard())
        return

    if query.data.startswith("ai_topic_"):
        topic_key = query.data.replace("ai_topic_", "")
        if topic_key not in ("eat", "avoid", "water", "routine", "health"):
            return
        user_id = query.from_user.id
        today_str = datetime.now().strftime("%Y-%m-%d")
        rec = _ai_questions_today.get(user_id)
        if rec and rec.get("date") != today_str:
            rec = None
        if not rec:
            rec = {"date": today_str, "count": 0}
            _ai_questions_today[user_id] = rec
        if rec["count"] >= AI_DAILY_LIMIT:
            err = "⛔ Bugun uchun AI savollar limiti tugadi.\nIltimos, ertaga qaytadan urinib ko'ring."
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err, ai_topics_keyboard())
            else:
                await context.bot.send_message(chat_id, err, reply_markup=ai_topics_keyboard())
            return
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, "⏳ Maslahat tayyorlanmoqda...", ai_topics_keyboard())
        advice = get_ramadan_advice(topic_key)
        rec["count"] += 1
        text = f"🤖 Maslahat\n\n{advice}"
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, ai_topics_keyboard(), parse_mode=None)
        else:
            await context.bot.send_message(chat_id, text, reply_markup=ai_topics_keyboard())
        return

    if query.data.startswith("day_page_"):
        try:
            page = int(query.data.replace("day_page_", ""))
        except ValueError:
            return
        text = "📆 Ramazon kunini tanlang:"
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, day_picker_keyboard(page))
        else:
            await context.bot.send_message(chat_id, text, reply_markup=day_picker_keyboard(page))
        return

    if query.data.startswith("day_"):
        day_part = query.data[4:]
        if not day_part.isdigit():
            return
        day_num = int(day_part)
        if not 1 <= day_num <= 30:
            return
        if not city_slug:
            err = "📍 Avval shahringizni tanlang: /start yoki /city"
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err)
            else:
                await context.bot.send_message(chat_id, err)
            return
        data = get_times_by_ramadan_day(city_slug, day_num)
        if not data:
            err = "⚠️ Ushbu kun uchun ma'lumot topilmadi."
            if mid is not None:
                await _edit_or_replace(context, chat_id, mid, err, main_inline_keyboard(include_ai=include_ai))
            else:
                await context.bot.send_message(chat_id, err, reply_markup=main_inline_keyboard(include_ai=include_ai))
            return
        text = _format_single_day_message(data)
        if mid is not None:
            await _edit_or_replace(context, chat_id, mid, text, main_inline_keyboard(include_ai=include_ai))
        else:
            await context.bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_inline_keyboard(include_ai=include_ai))
        return


# ----- Free-text: free ChatGPT mode vs normal (Ramadan times) -----
async def handle_free_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    if context.user_data.get("awaiting_city") or context.user_data.get("awaiting_delivery_time"):
        return
    if not await require_subscription(update, context):
        return

    # Route: free_ai -> free ChatGPT; else normal (Ramadan times intent).
    if context.user_data.get("free_ai"):
        if not config.OPENAI_API_KEY:
            await update.message.reply_text("⚠️ AI hozircha mavjud emas.", reply_markup=free_chat_keyboard())
            return
        user_id = update.effective_user.id
        today_str = datetime.now().strftime("%Y-%m-%d")
        rec = _free_ai_today.get(user_id)
        if rec and rec.get("date") != today_str:
            rec = None
        if not rec:
            rec = {"date": today_str, "count": 0}
            _free_ai_today[user_id] = rec
        if rec["count"] >= FREE_AI_DAILY_LIMIT:
            await update.message.reply_text(
                "⛔ Bugun uchun ChatGPT savollar limiti tugadi (10 ta). Ertaga qaytadan urinib ko'ring.",
                reply_markup=free_chat_keyboard(),
            )
            return
        rec["count"] += 1
        reply = free_chatgpt_response(update.message.text)
        await update.message.reply_text(reply, reply_markup=free_chat_keyboard())
        return

    user = get_user(update.effective_user.id)
    if not user or not user.city_slug:
        await update.message.reply_text("📍 Avval shahringizni tanlang: /start yoki /city")
        return

    # Normal: Ramadan times intent (e.g. "Bugun iftor qachon?")
    intent, date_str = parse_ramadan_intent(update.message.text)
    if not date_str:
        return
    data = get_day_times(user.city_slug, date_str)
    if not data:
        await update.message.reply_text("⚠️ Ushbu kun uchun ma'lumot topilmadi.")
        return
    kb = main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY))
    if intent in (INTENT_TODAY_IFTOR, INTENT_TOMORROW_IFTOR):
        await update.message.reply_text(
            f"🌅 Iftorlik: **{data['iftorlik']}**\n\n📿 _{IFTORLIK_DUO}_",
            parse_mode="Markdown",
            reply_markup=kb,
        )
    elif intent in (INTENT_TODAY_SAHARLIK, INTENT_TOMORROW_SAHARLIK):
        await update.message.reply_text(
            f"🌙 Saharlik: **{data['saharlik']}**\n\n📿 _{SAHARLIK_DUO}_",
            parse_mode="Markdown",
            reply_markup=kb,
        )


# ----- Inline mode -----
async def inline_query_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.inline_query.query.strip() if update.inline_query else ""
    # Default city for inline: toshkent if no user context
    city_slug = "toshkent"
    if update.inline_query and update.inline_query.from_user:
        user = get_user(update.inline_query.from_user.id)
        if user and user.city_slug:
            city_slug = user.city_slug
    calendar = fetch_ramadan_calendar(city_slug)
    results = []
    for i, row in enumerate(calendar[:30]):
        title = f"Kun {row['day']} — Saharlik {row['saharlik']} | Iftorlik {row['iftorlik']}"
        content = (
            f"📅 Ramazon kun {row['day']}\n"
            f"🌙 Saharlik: {row['saharlik']}\n"
            f"🌅 Iftorlik: {row['iftorlik']}\n\n"
            f"📿 Saharlik duo: {SAHARLIK_DUO}\n\n"
            f"📿 Iftorlik duo: {IFTORLIK_DUO}"
        )
        results.append(
            InlineQueryResultArticle(
                id=str(i),
                title=title,
                description=row["date"],
                input_message_content=InputTextMessageContent(message_text=content),
            )
        )
    await update.inline_query.answer(results, cache_time=3600)


# ----- /city and /time -----
async def cmd_city(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_subscription(update, context):
        return
    user = get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Avval /start bosing.")
        return
    context.user_data["user_id"] = user.user_id
    context.user_data["full_name"] = user.full_name
    context.user_data["phone_number"] = user.phone_number
    await update.message.reply_text(
        "📍 Shahar nomini yozing yoki joylashuv yuboring.",
    )
    # We're not in ConversationHandler here; ask for city and handle in message handler
    context.user_data["awaiting_city"] = True


async def cmd_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_subscription(update, context):
        return
    user = get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Avval /start bosing.")
        return
    context.user_data["awaiting_delivery_time"] = True
    await update.message.reply_text(
        "⏰ Yangi vaqtni **HH:MM** ko'rinishida yuboring (masalan: 07:00):",
        parse_mode="Markdown",
    )


# ----- Admin -----
async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    channel = get_required_channel()
    rem = "yoqilgan" if reminders_enabled() else "o'chirilgan"
    await update.message.reply_text(
        "👑 **Admin panel**\n\n"
        f"Kanal: @{channel or '—'}\n"
        f"Eslatmalar: {rem}\n\n"
        "/setchannel — kanal username\n"
        "/stats — foydalanuvchilar soni\n"
        "/users — ro'yxat\n"
        "/broadcast <xabar>\n"
        "/reminderson — eslatmalar yoqish\n"
        "/reminderoff — eslatmalar o'chirish\n"
        "/resend <user_id> <kun> — tanlangan kunga taqvim qayta yuborish",
        parse_mode="Markdown",
    )


async def cmd_setchannel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    text = (update.message.text or "").replace("/setchannel", "").strip()
    if not text:
        set_required_channel("")
        await update.message.reply_text("✅ Majburiy kanal o'chirildi.")
        return
    username = text.lstrip("@")
    set_required_channel(username)
    await update.message.reply_text(f"✅ Majburiy kanal: @{username}")


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    n = get_user_count()
    await update.message.reply_text(f"📊 Jami foydalanuvchilar: **{n}**", parse_mode="Markdown")


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    users = get_all_users()
    if not users:
        await update.message.reply_text("Hali foydalanuvchi yo'q.")
        return
    lines = []
    for u in users[:100]:
        lines.append(f"{u.user_id} | {u.full_name} | {u.city or '-'} | {u.delivery_time or '-'}")
    await update.message.reply_text("```\n" + "\n".join(lines) + "\n```", parse_mode="Markdown")


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    text = (update.message.text or "").replace("/broadcast", "").strip()
    if not text:
        await update.message.reply_text("Iltimos: /broadcast <xabar matni>")
        return
    users = get_all_users()
    sent, fail = 0, 0
    for u in users:
        try:
            await context.bot.send_message(u.user_id, text)
            sent += 1
        except Exception:
            fail += 1
    await update.message.reply_text(f"✅ Yuborildi: {sent}, xato: {fail}")


async def cmd_reminderson(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    set_reminders_enabled(True)
    await update.message.reply_text("✅ Eslatmalar yoqildi.")


async def cmd_reminderoff(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    set_reminders_enabled(False)
    await update.message.reply_text("✅ Eslatmalar o'chirildi.")


async def cmd_resend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    parts = (update.message.text or "").split()
    if len(parts) < 3:
        await update.message.reply_text("Iltimos: /resend <user_id> <kun> (kun 1–30)")
        return
    try:
        uid = int(parts[1])
        day = int(parts[2])
    except ValueError:
        await update.message.reply_text("user_id va kun raqam bo'lishi kerak.")
        return
    user = get_user(uid)
    if not user or not user.city_slug:
        await update.message.reply_text("Foydalanuvchi yoki shahar topilmadi.")
        return
    cal = fetch_ramadan_calendar(user.city_slug)
    row = next((r for r in cal if r["day"] == day), None)
    if not row:
        await update.message.reply_text("Ushbu kun taqvimda yo'q.")
        return
    text = (
        f"📅 Ramazon kun {row['day']} ({row['date']})\n"
        f"🌙 Saharlik: {row['saharlik']}\n"
        f"🌅 Iftorlik: {row['iftorlik']}"
    )
    try:
        await context.bot.send_message(uid, text)
        await update.message.reply_text("✅ Yuborildi.")
    except Exception as e:
        await update.message.reply_text(f"Xato: {e}")


# ----- Message handler for city/time when not in ConversationHandler -----
async def handle_standalone_city_or_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    if not context.user_data.get("awaiting_city") and not context.user_data.get("awaiting_delivery_time"):
        return
    uid = update.effective_user.id
    if context.user_data.get("awaiting_city"):
        context.user_data.pop("awaiting_city", None)
        if update.message.location:
            city_key = reverse_geocode_city(update.message.location.latitude, update.message.location.longitude)
        else:
            text = (update.message.text or "").strip()
            city_key = normalize_city_input(text)
            if not city_key and config.OPENAI_API_KEY:
                city_key = extract_city_from_text(text)
            if not city_key:
                city_key = next(
                    (k for k in UZBEKISTAN_CITIES if k == text.lower() or UZBEKISTAN_CITIES.get(k) == text.lower()),
                    None,
                )
        if city_key:
            slug = UZBEKISTAN_CITIES.get(city_key, city_key)
            city_display = city_key.capitalize()
            update_user_city(uid, city_display, slug)
            await update.message.reply_text(f"✅ Shahar: **{city_display}**", parse_mode="Markdown")
            text = _format_calendar_message(slug)
            await update.message.reply_text(
                text,
                parse_mode="Markdown",
                reply_markup=main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY)),
            )
        else:
            await update.message.reply_text("Shahar aniqlanmadi. Qayta urinib ko'ring yoki /city.")
        return
    if context.user_data.get("awaiting_delivery_time"):
        context.user_data.pop("awaiting_delivery_time", None)
        text = (update.message.text or "").strip()
        m = re.match(r"^(\d{1,2}):(\d{2})$", text)
        if m:
            h, mi = int(m.group(1)), int(m.group(2))
            if 0 <= h <= 23 and 0 <= mi <= 59:
                time_str = f"{h:02d}:{mi:02d}"
                set_user_delivery_time(uid, time_str)
                await update.message.reply_text(f"✅ Vaqt saqlandi: {time_str}")
                return
        await update.message.reply_text("Vaqt **HH:MM** ko'rinishida bo'lishi kerak.")
        return


def build_application() -> Application:
    init_db()
    app = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(_post_init)
        .build()
    )

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", cmd_start)],
        states={
            PHONE: [
                MessageHandler(filters.CONTACT, handle_contact),
                MessageHandler(filters.TEXT & ~filters.COMMAND, lambda u, c: cmd_start(u, c)),  # re-ask
            ],
            CITY: [
                MessageHandler(filters.LOCATION, handle_location),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_city_text),
                CallbackQueryHandler(city_callback, pattern="^city:"),
            ],
            DELIVERY_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_delivery_time),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv)
    app.add_handler(
        CallbackQueryHandler(
            handle_inline_callback,
            pattern=r"^main_back$|^day_today$|^day_tomorrow$|^pick_day$|^change_city$|^ai_mode$|^free_ai_enter$|^ai_topic_(eat|avoid|water|routine|health)$|^day_\d+$|^day_page_\d+$",
        )
    )
    app.add_handler(CommandHandler("city", cmd_city))
    app.add_handler(CommandHandler("time", cmd_time))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("setchannel", cmd_setchannel))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("users", cmd_users))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
    app.add_handler(CommandHandler("reminderson", cmd_reminderson))
    app.add_handler(CommandHandler("reminderoff", cmd_reminderoff))
    app.add_handler(CommandHandler("resend", cmd_resend))
    app.add_handler(InlineQueryHandler(inline_query_handler))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_free_text,
        )
    )
    app.add_handler(
        MessageHandler(
            (filters.TEXT | filters.LOCATION) & ~filters.COMMAND,
            handle_standalone_city_or_time,
        )
    )
    return app


async def _post_init(app: Application) -> None:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from scheduler import add_scheduler_jobs
    scheduler = AsyncIOScheduler()
    add_scheduler_jobs(scheduler, lambda: app.bot)
    scheduler.start()
    logger.info("Scheduler started")


def main() -> None:
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
