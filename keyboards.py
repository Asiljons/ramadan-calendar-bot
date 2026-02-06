"""
Reusable inline keyboards for the Ramadan Calendar Bot (in-chat, not inline query).
"""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

DAYS_PER_PAGE = 10


def main_inline_keyboard(include_ai: bool = True) -> InlineKeyboardMarkup:
    """Main inline keyboard after calendar / day messages. Set include_ai=False when no OpenAI key."""
    row1 = [
        InlineKeyboardButton("📅 Bugun", callback_data="day_today"),
        InlineKeyboardButton("📅 Ertaga", callback_data="day_tomorrow"),
    ]
    row2 = [
        InlineKeyboardButton("📆 Boshqa kun", callback_data="pick_day"),
        InlineKeyboardButton("📍 Shaharni o'zgartirish", callback_data="change_city"),
    ]
    rows = [row1, row2]
    if include_ai:
        rows.append([InlineKeyboardButton("🤖 AI bilan savol berish", callback_data="ai_mode")])
    return InlineKeyboardMarkup(rows)


def day_picker_keyboard(page: int = 0) -> InlineKeyboardMarkup:
    """Inline keyboard with Ramadan days 1–30, 10 per page. Callback: day_1 .. day_30, day_page_N."""
    total_pages = (30 + DAYS_PER_PAGE - 1) // DAYS_PER_PAGE
    page = max(0, min(page, total_pages - 1))
    start = page * DAYS_PER_PAGE + 1
    end = min(start + DAYS_PER_PAGE, 31)
    buttons = []
    row = []
    for d in range(start, end):
        row.append(InlineKeyboardButton(str(d), callback_data=f"day_{d}"))
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Orqaga", callback_data=f"day_page_{page - 1}"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton("Keyingi ➡️", callback_data=f"day_page_{page + 1}"))
    if nav:
        buttons.append(nav)
    return InlineKeyboardMarkup(buttons)


def ai_exit_keyboard() -> InlineKeyboardMarkup:
    """Single button to exit AI mode."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ AI rejimidan chiqish", callback_data="ai_exit")],
    ])


def ai_topics_keyboard() -> InlineKeyboardMarkup:
    """Fixed-topic AI advice: 5 options + Back. No free-text; each button uses a predefined prompt."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🍽️ Ramazonda nima yeyish kerak?", callback_data="ai_topic_eat")],
        [InlineKeyboardButton("🚫 Qanday ovqatlardan saqlanish kerak?", callback_data="ai_topic_avoid")],
        [InlineKeyboardButton("💧 Suv rejimi maslahati", callback_data="ai_topic_water")],
        [InlineKeyboardButton("📋 Kun tartibi maslahatlari", callback_data="ai_topic_routine")],
        [InlineKeyboardButton("❤️ Umumiy sog'liq maslahati", callback_data="ai_topic_health")],
        [InlineKeyboardButton("⬅️ Ortga", callback_data="ai_back")],
    ])
