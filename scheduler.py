"""
APScheduler jobs: daily calendar delivery and 30-min-before Saharlik/Iftorlik reminders.
Uses Asia/Tashkent timezone.
"""
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from scraper import fetch_ramadan_calendar, get_today_times
from storage import get_users_with_delivery_time, get_all_users, reminders_enabled
from keyboards import main_inline_keyboard
import config

logger = logging.getLogger(__name__)

TZ = ZoneInfo("Asia/Tashkent")

# Duos (Uzbek/Latin)
SAHARLIK_DUO = (
    "Navaytu an asuvma sovma shahro ramazona minal fajri ilal mag'ribi, "
    "xolisan lillahi ta'aalaa, Allohu akbar."
)
IFTORLIK_DUO = (
    "Allohumma laka sumtu va bika amantu va a'alayka tavakkaltu va 'ala rizqika aftartu, "
    "fag'firli, ya G'offaru, ma qoddamtu vama axxortu."
)


def _format_daily_calendar(city_slug: str) -> str:
    """Format full month Ramadan calendar for one city."""
    rows = fetch_ramadan_calendar(city_slug)
    if not rows:
        return "⚠️ Taqvim hozircha yuklanmadi. Keyinroq urinib ko'ring."
    lines = ["📅 **Ramazon taqvimi**\n"]
    for r in rows:
        lines.append(f"Kun {r['day']}: Saharlik {r['saharlik']} | Iftorlik {r['iftorlik']}")
    return "\n".join(lines)


def _format_reminder(which: str, time_str: str) -> str:
    if which == "saharlik":
        return (
            "🌙 **Saharlik eslatmasi**\n\n"
            f"⏰ Saharlik: **{time_str}**\n\n"
            f"📿 Duo:\n_{SAHARLIK_DUO}_"
        )
    else:
        return (
            "🌅 **Iftorlik eslatmasi**\n\n"
            f"⏰ Iftorlik: **{time_str}**\n\n"
            f"📿 Duo:\n_{IFTORLIK_DUO}_"
        )


async def _send_message(bot, chat_id: int, text: str, parse_mode: str = "Markdown", reply_markup=None):
    try:
        kwargs = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode}
        if reply_markup is not None:
            kwargs["reply_markup"] = reply_markup
        await bot.send_message(**kwargs)
    except Exception as e:
        logger.warning("Failed to send to %s: %s", chat_id, e)


def add_scheduler_jobs(scheduler: AsyncIOScheduler, get_bot):
    """
    Register jobs. get_bot() must return the current Bot instance (e.g. from application.bot).
    """

    async def daily_delivery():
        now = datetime.now(TZ).strftime("%H:%M")
        for user_id, city_slug, delivery_time in get_users_with_delivery_time():
            if delivery_time != now:
                continue
            text = _format_daily_calendar(city_slug)
            bot = get_bot()
            if bot:
                await _send_message(
                    bot, user_id, text,
                    reply_markup=main_inline_keyboard(include_ai=bool(config.OPENAI_API_KEY)),
                )

    async def reminders():
        if not reminders_enabled():
            return
        now_dt = datetime.now(TZ)
        # Check 30 minutes from now
        target = (now_dt + timedelta(minutes=30)).strftime("%H:%M")
        for user in get_all_users():
            if not user.city_slug:
                continue
            times = get_today_times(user.city_slug)
            if not times:
                continue
            if times["saharlik"] == target:
                bot = get_bot()
                if bot:
                    await _send_message(
                        bot, user.user_id,
                        _format_reminder("saharlik", times["saharlik"]),
                    )
            if times["iftorlik"] == target:
                bot = get_bot()
                if bot:
                    await _send_message(
                        bot, user.user_id,
                        _format_reminder("iftorlik", times["iftorlik"]),
                    )

    # Run every minute to catch delivery_time and 30-min-before times
    scheduler.add_job(daily_delivery, CronTrigger(minute="*", timezone=TZ), id="daily_delivery")
    scheduler.add_job(reminders, CronTrigger(minute="*", timezone=TZ), id="reminders")
    logger.info("Scheduler jobs added: daily_delivery, reminders")
