"""
Scraper for Ramadan calendar from namozvaqti.uz.
Fetches HTML and parses the monthly timetable (Saharlik / Iftorlik) by city.
"""
import logging
import re
from datetime import datetime
from typing import Optional

import requests
from bs4 import BeautifulSoup

from config import RAMADAN_BASE_URL

logger = logging.getLogger(__name__)

# Uzbek month names -> number
MONTH_MAP = {
    "yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6,
    "iyul": 7, "avgust": 8, "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12,
}


def _parse_date_cell(text: str) -> Optional[str]:
    """Parse '18 Fevral 2026' -> '2026-02-18'."""
    text = text.strip()
    # Match: day month year (e.g. 18 Fevral 2026, 1 Mart 2026)
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", text, re.I)
    if not m:
        return None
    day = int(m.group(1))
    month_name = m.group(2).lower()
    year = int(m.group(3))
    month = MONTH_MAP.get(month_name)
    if not month or not (1 <= day <= 31):
        return None
    return f"{year}-{month:02d}-{day:02d}"


def _parse_time(t: str) -> str:
    """Normalize time to HH:MM."""
    t = t.strip()
    if re.match(r"^\d{1,2}:\d{2}$", t):
        parts = t.split(":")
        return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    return t


def fetch_ramadan_calendar(city_slug: str) -> list[dict]:
    """
    Fetch and parse Ramadan calendar for a city from namozvaqti.uz.

    Args:
        city_slug: e.g. toshkent, samarqand

    Returns:
        List of dicts: [{"date": "2026-02-18", "day": 1, "saharlik": "05:56", "iftorlik": "18:02"}, ...]
    """
    url = f"{RAMADAN_BASE_URL}/{city_slug}"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
    except requests.RequestException as e:
        logger.exception("Failed to fetch %s: %s", url, e)
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    rows = []

    # Find table: columns Kun, Xafta kuni, Sana, Saharlik, Iftorlik
    table = soup.find("table")
    if not table:
        logger.warning("No table found at %s", url)
        return []

    tbody = table.find("tbody") or table
    for tr in tbody.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 5:
            continue
        kun_cell = cells[0].get_text(strip=True)
        try:
            day_num = int(kun_cell)
        except ValueError:
            continue
        sana = cells[2].get_text(strip=True)  # Sana column
        saharlik = _parse_time(cells[3].get_text(strip=True))
        iftorlik = _parse_time(cells[4].get_text(strip=True))
        date_str = _parse_date_cell(sana)
        if date_str:
            rows.append({
                "date": date_str,
                "day": day_num,
                "saharlik": saharlik,
                "iftorlik": iftorlik,
            })
    return rows


def get_today_times(city_slug: str) -> Optional[dict]:
    """Get today's Saharlik and Iftorlik for a city."""
    calendar = fetch_ramadan_calendar(city_slug)
    today = datetime.now().strftime("%Y-%m-%d")
    for row in calendar:
        if row["date"] == today:
            return {"saharlik": row["saharlik"], "iftorlik": row["iftorlik"]}
    return None


def get_day_times(city_slug: str, date_str: str) -> Optional[dict]:
    """Get Saharlik and Iftorlik for a specific date (YYYY-MM-DD)."""
    calendar = fetch_ramadan_calendar(city_slug)
    for row in calendar:
        if row["date"] == date_str:
            return {"saharlik": row["saharlik"], "iftorlik": row["iftorlik"], "day": row["day"]}
    return None


def get_times_by_ramadan_day(city_slug: str, day_num: int) -> Optional[dict]:
    """Get Saharlik and Iftorlik for a Ramadan day number (1–30)."""
    if not 1 <= day_num <= 30:
        return None
    calendar = fetch_ramadan_calendar(city_slug)
    for row in calendar:
        if row["day"] == day_num:
            return {
                "saharlik": row["saharlik"],
                "iftorlik": row["iftorlik"],
                "day": row["day"],
                "date": row["date"],
            }
    return None
