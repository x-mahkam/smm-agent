"""Barcha sozlamalar shu yerda.

Qiymatlar avval bazadagi `settings` jadvalidan o'qiladi (panelning Sozlamalar
bo'limida kiritiladi), topilmasa .env faylidan olinadi. Ya'ni .env to'ldirish
majburiy emas — hamma kalitni panel ichida kiritish mumkin.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Panel sarlavhasida ko'rinadi — foydalanuvchi qaysi versiya ishlayotganini bilishi uchun
APP_VERSION = "1.6"

# Rasm chizish brauzeri dastur papkasidan TASHQARIDA, doimiy joyda tursin:
# yangi versiya yuklab olinganda qayta o'rnatish kerak bo'lmaydi.
# Bu qator playwright ishlatilishidan OLDIN bajarilishi shart.
if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
    _browsers_dir = Path.home() / ".smm-agent" / "browsers"
    _browsers_dir.mkdir(parents=True, exist_ok=True)
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_browsers_dir)

# PyInstaller bilan yig'ilgan .exe ichida ishlaganda:
#   - baza, media, kalitlar .exe yonidagi papkada turadi (BASE_DIR)
#   - static/templates fayllar dastur ichidan o'qiladi (RESOURCE_DIR)
FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent
    RESOURCE_DIR = BASE_DIR

load_dotenv(BASE_DIR / ".env")

# .exe rejimida ma'lumotlar (baza, kalitlar, media) foydalanuvchining doimiy
# papkasida turadi — yangi versiya yuklab olinganda hech narsa yo'qolmaydi
# va data papkasini qo'lda ko'chirish kerak emas.
if FROZEN:
    _APP_HOME = Path.home() / ".smm-agent"
    DATA_DIR = _APP_HOME / "data"
    MEDIA_DIR = _APP_HOME / "media"
else:
    DATA_DIR = BASE_DIR / "data"
    MEDIA_DIR = BASE_DIR / "media"
TEMPLATE_DIR = RESOURCE_DIR / "templates"


def _migrate_old_data() -> None:
    """Eski versiyalarda ma'lumotlar .exe yonida turardi — bir marta ko'chirib olamiz."""
    import shutil

    old_data = BASE_DIR / "data"
    if (old_data / "smm.db").exists() and not (DATA_DIR / "smm.db").exists():
        shutil.copytree(old_data, DATA_DIR, dirs_exist_ok=True)
        old_media = BASE_DIR / "media"
        if old_media.exists():
            shutil.copytree(old_media, MEDIA_DIR, dirs_exist_ok=True)
    old_secret = BASE_DIR / "client_secret.json"
    if old_secret.exists() and not (DATA_DIR / "client_secret.json").exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy(old_secret, DATA_DIR / "client_secret.json")


if FROZEN:
    _migrate_old_data()
for _d in (DATA_DIR, MEDIA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "smm.db"
YOUTUBE_TOKEN_FILE = DATA_DIR / "youtube_token.json"

# Panel orqali boshqariladigan kalitlar va ularning standart qiymatlari
DEFAULTS = {
    # --- AI ---
    # Bir nechta AI ulash mumkin: kaliti kiritilganlari ishlaydi.
    # AI_PROVIDER: "auto" — birinchi ishlagani (claude -> chatgpt -> gemini -> grok),
    # yoki aniq bittasi: "claude" | "chatgpt" | "gemini" | "grok".
    "AI_PROVIDER": "auto",
    "ANTHROPIC_API_KEY": None,
    "AI_MODEL": "claude-sonnet-5",
    "OPENAI_API_KEY": None,
    "OPENAI_MODEL": "gpt-5",
    "GEMINI_API_KEY": None,
    "GEMINI_MODEL": "gemini-2.5-flash",
    "GROK_API_KEY": None,
    "GROK_MODEL": "grok-4",
    # --- Telegram ---
    "TELEGRAM_BOT_TOKEN": None,
    "TELEGRAM_CHANNEL_ID": None,   # @kanal yoki -100...
    "TELEGRAM_GROUP_ID": None,     # ixtiyoriy
    # true bo'lsa kanalga chiqqan post guruhga ham tashlanadi
    "TELEGRAM_CROSSPOST_GROUP": "true",
    "ADMIN_CHAT_ID": None,         # sizning shaxsiy chat id'ingiz
    # --- Instagram (Meta Graph API) ---
    "IG_USER_ID": None,
    "IG_ACCESS_TOKEN": None,
    "GRAPH_API_VERSION": "v21.0",
    # media/ papkasining internetdagi manzili. Instagram uchun majburiy.
    "MEDIA_BASE_URL": "",
    # --- Ilova skrinshoti (postlar uchun ilovaning web versiyasidan jonli surat) ---
    "APP_WEB_URL": "https://oila-hisobchi.web.app",
    "APP_DEMO_LOGIN": None,
    "APP_DEMO_PASSWORD": None,
    "APP_SHOT_PATH": "",   # qaysi sahifa suratga olinsin, masalan /stats. Bo'sh = bosh sahifa
    "APP_SHOT_WAIT": "6",  # sahifa yuklanishini necha soniya kutish
    # --- YouTube ---
    "YOUTUBE_CLIENT_SECRETS": "client_secret.json",
    "YOUTUBE_CATEGORY_ID": "22",   # 22 = People & Blogs
    "YOUTUBE_PRIVACY": "public",
    # --- Ish rejimi ---
    "TIMEZONE": "Asia/Tashkent",
    # true bo'lsa hech narsa joylanmaydi, faqat log yoziladi. Sinov uchun.
    "DRY_RUN": "true",
    # Tasdiqdan necha daqiqa oldin draft yuborilsin
    "APPROVAL_LEAD_MINUTES": "180",
}


def _db_setting(name: str) -> str | None:
    try:
        import db

        return db.get_setting(name)
    except Exception:  # noqa: BLE001  # baza hali tayyor bo'lmasa .env ga qaytamiz
        return None


def get(name: str, default=None, required: bool = False) -> str:
    """Baza -> .env -> default tartibida o'qiydi."""
    value = _db_setting(name)
    if not value:
        value = os.getenv(name) or None
    if not value:
        value = default if default is not None else DEFAULTS.get(name)
    if required and not value:
        raise RuntimeError(f"{name} sozlanmagan. Panel -> Sozlamalar bo'limida kiriting")
    return value


def __getattr__(name: str):
    """config.TELEGRAM_BOT_TOKEN kabi murojaatlar har safar yangi qiymat qaytaradi,
    shuning uchun panelda saqlangan kalit qayta ishga tushirishsiz darhol ishlaydi."""
    if name == "YOUTUBE_CLIENT_SECRETS":
        # data/ ichida turadi — yangilanishda yo'qolmasligi uchun
        return DATA_DIR / (get("YOUTUBE_CLIENT_SECRETS") or "client_secret.json")
    if name == "DRY_RUN":
        return (get("DRY_RUN") or "").strip().lower() == "true"
    if name == "APPROVAL_LEAD_MINUTES":
        return int(get("APPROVAL_LEAD_MINUTES"))
    if name == "MEDIA_BASE_URL":
        return (get("MEDIA_BASE_URL") or "").rstrip("/")
    if name in DEFAULTS:
        return get(name)
    raise AttributeError(f"module 'config' has no attribute '{name}'")
