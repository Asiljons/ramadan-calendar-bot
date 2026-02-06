"""
Reusable inline keyboards for the Ramadan Calendar Bot (in-chat, not inline query).
"""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

DAYS_PER_PAGE = 10


def main_inline_keyboard(include_ai: bool = True) -> InlineKeyboardMarkup:
    """Main inline keyboard. Set include_ai=False when no OpenAI key. Always includes Back."""
    row1 = [
        InlineKeyboardButton("📅 Today", callback_data="day_today"),
        InlineKeyboardButton("📆 Tomorrow", callback_data="day_tomorrow"),
    ]
    row2 = [InlineKeyboardButton("🗓 Choose another day", callback_data="pick_day")]
    rows = [row1, row2]
    if include_ai:
        rows.append([InlineKeyboardButton("🧠 Ask AI (Ramadan)", callback_data="ai_mode")])
        rows.append([InlineKeyboardButton("💬 Chat with ChatGPT", callback_data="free_ai_enter")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="main_back")])
    return InlineKeyboardMarkup(rows)


def day_picker_keyboard(page: int = 0) -> InlineKeyboardMarkup:
    """Ramadan days 1–30, 10 per page, pagination, always ⬅️ Back."""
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
    buttons.append([InlineKeyboardButton("⬅️ Back", callback_data="main_back")])
    return InlineKeyboardMarkup(buttons)


def ai_exit_keyboard() -> InlineKeyboardMarkup:
    """Single button to exit AI mode."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ AI rejimidan chiqish", callback_data="ai_exit")],
    ])


def ai_topics_keyboard() -> InlineKeyboardMarkup:
    """Fixed-topic Ramadan AI advice: 5 options + Back."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🍽️ Ramazonda nima yeyish kerak?", callback_data="ai_topic_eat")],
        [InlineKeyboardButton("🚫 Qanday ovqatlardan saqlanish kerak?", callback_data="ai_topic_avoid")],
        [InlineKeyboardButton("💧 Suv rejimi maslahati", callback_data="ai_topic_water")],
        [InlineKeyboardButton("📋 Kun tartibi maslahatlari", callback_data="ai_topic_routine")],
        [InlineKeyboardButton("❤️ Umumiy sog'liq maslahati", callback_data="ai_topic_health")],
        [InlineKeyboardButton("⬅️ Back", callback_data="main_back")],
    ])


def free_chat_keyboard() -> InlineKeyboardMarkup:
    """Single Back button for free ChatGPT mode."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ Back", callback_data="main_back")],
    ])
