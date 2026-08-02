"""Barcha sozlamalar shu yerda. Qiymatlar .env faylidan o'qiladi."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = BASE_DIR / "media"
TEMPLATE_DIR = BASE_DIR / "templates"
for _d in (DATA_DIR, MEDIA_DIR):
    _d.mkdir(exist_ok=True)

DB_PATH = DATA_DIR / "smm.db"


def get(name: str, default=None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise RuntimeError(f".env faylida {name} to'ldirilmagan")
    return value


# --- AI ---
ANTHROPIC_API_KEY = get("ANTHROPIC_API_KEY")
AI_MODEL = get("AI_MODEL", "claude-sonnet-5")

# --- Telegram ---
TELEGRAM_BOT_TOKEN = get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL_ID = get("TELEGRAM_CHANNEL_ID")      # @kanal yoki -100...
TELEGRAM_GROUP_ID = get("TELEGRAM_GROUP_ID")          # ixtiyoriy
ADMIN_CHAT_ID = get("ADMIN_CHAT_ID")                  # sizning shaxsiy chat id'ingiz

# --- Instagram (Meta Graph API) ---
IG_USER_ID = get("IG_USER_ID")
IG_ACCESS_TOKEN = get("IG_ACCESS_TOKEN")
GRAPH_API_VERSION = get("GRAPH_API_VERSION", "v21.0")

# Instagram media'ni faqat ochiq URL orqali qabul qiladi.
# Shu papkani nginx/caddy bilan tashqariga chiqarib, manzilini shu yerga yozing.
MEDIA_BASE_URL = get("MEDIA_BASE_URL", "").rstrip("/")

# --- YouTube ---
YOUTUBE_CLIENT_SECRETS = BASE_DIR / get("YOUTUBE_CLIENT_SECRETS", "client_secret.json")
YOUTUBE_TOKEN_FILE = DATA_DIR / "youtube_token.json"
YOUTUBE_CATEGORY_ID = get("YOUTUBE_CATEGORY_ID", "22")  # 22 = People & Blogs
YOUTUBE_PRIVACY = get("YOUTUBE_PRIVACY", "public")

# --- Ish rejimi ---
TIMEZONE = get("TIMEZONE", "Asia/Tashkent")
# True bo'lsa hech narsa joylanmaydi, faqat log yoziladi. Sinov uchun.
DRY_RUN = get("DRY_RUN", "false").lower() == "true"
# Tasdiqdan necha daqiqa oldin draft yuborilsin
APPROVAL_LEAD_MINUTES = int(get("APPROVAL_LEAD_MINUTES", "180"))
