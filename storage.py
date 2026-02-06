"""
SQLite storage for Ramadan bot: users, settings, subscription channel.
"""
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import DB_PATH

logger = logging.getLogger(__name__)


@dataclass
class User:
    user_id: int
    full_name: str
    phone_number: str
    city: str
    city_slug: str
    delivery_time: Optional[str]  # HH:MM
    created_at: str
    updated_at: str


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables if they do not exist."""
    conn = get_connection()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                phone_number TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL DEFAULT '',
                city_slug TEXT NOT NULL DEFAULT '',
                delivery_time TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            INSERT OR IGNORE INTO settings (key, value) VALUES ('required_channel', '');
            INSERT OR IGNORE INTO settings (key, value) VALUES ('reminders_enabled', '1');
        """)
        conn.commit()
        logger.info("Database initialized")
    finally:
        conn.close()


def upsert_user(
    user_id: int,
    full_name: str,
    phone_number: str = "",
    city: str = "",
    city_slug: str = "",
    delivery_time: Optional[str] = None,
) -> None:
    now = datetime.utcnow().isoformat()
    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO users (user_id, full_name, phone_number, city, city_slug, delivery_time, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                full_name = excluded.full_name,
                phone_number = COALESCE(NULLIF(excluded.phone_number, ''), phone_number),
                city = COALESCE(NULLIF(excluded.city, ''), city),
                city_slug = COALESCE(NULLIF(excluded.city_slug, ''), city_slug),
                delivery_time = COALESCE(excluded.delivery_time, delivery_time),
                updated_at = excluded.updated_at
            """,
            (user_id, full_name, phone_number, city, city_slug, delivery_time or "", now, now),
        )
        conn.commit()
    finally:
        conn.close()


def update_user_city(user_id: int, city: str, city_slug: str) -> None:
    now = datetime.utcnow().isoformat()
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET city = ?, city_slug = ?, updated_at = ? WHERE user_id = ?",
            (city, city_slug, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()


def set_user_delivery_time(user_id: int, time_str: str) -> None:
    now = datetime.utcnow().isoformat()
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET delivery_time = ?, updated_at = ? WHERE user_id = ?",
            (time_str, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_user(user_id: int) -> Optional[User]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return None
        return User(
            user_id=row["user_id"],
            full_name=row["full_name"],
            phone_number=row["phone_number"] or "",
            city=row["city"] or "",
            city_slug=row["city_slug"] or "",
            delivery_time=row["delivery_time"] or None,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
    finally:
        conn.close()


def get_users_with_delivery_time() -> list[tuple[int, str, str]]:
    """Returns list of (user_id, city_slug, delivery_time) for users who have city and delivery_time set."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT user_id, city_slug, delivery_time FROM users WHERE city_slug != '' AND delivery_time != '' AND delivery_time IS NOT NULL"
        ).fetchall()
        return [(r["user_id"], r["city_slug"], r["delivery_time"]) for r in rows]
    finally:
        conn.close()


def get_all_users() -> list[User]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        return [
            User(
                user_id=r["user_id"],
                full_name=r["full_name"],
                phone_number=r["phone_number"] or "",
                city=r["city"] or "",
                city_slug=r["city_slug"] or "",
                delivery_time=r["delivery_time"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]
    finally:
        conn.close()


def get_user_count() -> int:
    conn = get_connection()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


# Settings
def get_setting(key: str) -> Optional[str]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def set_setting(key: str, value: str) -> None:
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, value, value),
        )
        conn.commit()
    finally:
        conn.close()


def get_required_channel() -> Optional[str]:
    """Channel username (without @) or None if not set."""
    v = get_setting("required_channel")
    return (v or "").strip() or None


def set_required_channel(username: str) -> None:
    set_setting("required_channel", (username or "").strip())


def reminders_enabled() -> bool:
    return get_setting("reminders_enabled") != "0"


def set_reminders_enabled(enabled: bool) -> None:
    set_setting("reminders_enabled", "1" if enabled else "0")
