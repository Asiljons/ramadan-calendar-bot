# Ramadan Calendar Telegram Bot (Uzbekistan)

Production-ready Telegram bot for Ramadan calendar notifications in Uzbekistan. Fetches the calendar from [namozvaqti.uz](https://namozvaqti.uz/ramazon/toshkent), supports user registration, city detection (location, text, AI fallback), daily reminders (Saharlik/Iftorlik with duos), inline mode, and an admin panel.

## Features

- **User registration** — `/start`, collect phone (contact button), full name, city
- **Channel subscription** — Optional required channel; block usage until subscribed
- **City detection** (strict order):
  1. Telegram location → reverse geocode (Nominatim) → city
  2. Direct city name (e.g. "Namangan") → match against Uzbekistan cities
  3. AI fallback (ChatGPT) for ambiguous text (e.g. "Men Chilonzorda yashayman")
- **Ramadan calendar** — Full month view by city from namozvaqti.uz
- **Scheduling** — User chooses daily delivery time (HH:MM, Toshkent time)
- **Automatic reminders** — 30 minutes before Saharlik and Iftorlik, with duos
- **Inline mode** — Type bot username in any chat → select day → get times + duos
- **AI enhancements** — Free-text questions: "Bugun iftor qachon?", "Ertaga saharlik nechida?"
- **Admin panel** — Set channel, stats, user list, broadcast, reminders on/off, resend calendar

## Tech stack

- Python 3.11
- python-telegram-bot v20+
- Requests + BeautifulSoup (scraping)
- SQLite (persistent storage)
- APScheduler (background jobs, Asia/Tashkent)
- OpenAI API (optional, for AI features)
- python-dotenv (.env)

## Requirements

- Python 3.11+
- Telegram Bot Token ([@BotFather](https://t.me/BotFather))
- Admin Telegram user IDs (comma-separated in `.env`)
- Optional: OpenAI API key (for AI city extraction and free-text intent)

## Installation

1. **Clone or download the project**

2. **Create virtual environment (recommended):**
   ```bash
   python3.11 -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env and set:
   # BOT_TOKEN=your_bot_token
   # ADMIN_IDS=123456789,987654321
   # OPENAI_API_KEY=sk-...   (optional)
   ```

5. **Run the bot:**
   ```bash
   python bot.py
   ```

## .env variables

| Variable         | Required | Description                                      |
|------------------|----------|--------------------------------------------------|
| `BOT_TOKEN`      | Yes      | Telegram bot token from @BotFather               |
| `ADMIN_IDS`      | Yes      | Comma-separated Telegram user IDs (numeric)     |
| `OPENAI_API_KEY` | No       | OpenAI API key for AI city/intent (optional)     |

Admin can set the **required subscription channel** via `/setchannel @channel_username` (or leave empty to disable).

## Project structure

```
ramadan-calendar-bot/
├── bot.py          # Handlers: /start, registration, city, calendar, inline, admin
├── config.py       # .env loading, BOT_TOKEN, ADMIN_IDS, cities list
├── storage.py      # SQLite: users, settings (channel, reminders_enabled)
├── scraper.py      # Fetch & parse Ramadan calendar from namozvaqti.uz
├── ai.py           # ChatGPT: city extraction, Ramadan intent (today/iftor, etc.)
├── scheduler.py    # APScheduler: daily delivery, 30-min-before reminders
├── requirements.txt
├── .env.example
├── README.md
└── ramadan_bot.db  # Created automatically (SQLite)
```

## User flow

1. User sends `/start` → bot asks for phone (contact button).
2. After phone → bot asks for city (location or text).
3. City is resolved (location → geocode; text → direct match or AI).
4. Bot shows full-month Ramadan calendar and asks: *"Har kuni taqvimni qaysi vaqtda yuboray?"*
5. User sends time (e.g. `07:00`) → saved; daily calendar at that time + reminders 30 min before Saharlik/Iftorlik.

## Commands

- **Users:** `/start`, `/city`, `/time`
- **Admin:** `/admin`, `/setchannel`, `/stats`, `/users`, `/broadcast`, `/reminderson`, `/reminderoff`, `/resend <user_id> <kun>`

All messages are in **Uzbek**. Duos (Saharlik / Iftorlik) are included in reminders and inline results.

## Data source

Ramadan calendar is scraped from:

- `https://namozvaqti.uz/ramazon/<city_slug>`

Supported city slugs (see `config.UZBEKISTAN_CITIES`): toshkent, samarqand, buxoro, andijon, namangan, fargona, nukus, qarshi, jizzax, navoiy, guliston, urganch, xiva, termez.

## Inline mode

Enable Inline Mode in @BotFather (Bot Settings → Inline Mode → Turn on). Users can type `@YourBotName` in any chat, then choose a Ramadan day to send times and duos.

## Notes

- **Timezone:** All scheduled jobs use `Asia/Tashkent`.
- **AI:** Used only as fallback for city and for free-text questions; it does not modify stored data.
- **Religious disclaimer:** For informational use only; users should follow local Islamic authorities for official timings.

## License

Provided as-is for educational and informational use.
