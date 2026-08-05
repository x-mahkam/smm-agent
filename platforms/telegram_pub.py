"""Telegram Bot API. Eng oson platforma — bot kanalga admin bo'lsa kifoya."""

import logging

import requests

import config
import media_tools

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"


def call(method: str, files: dict | None = None, **params):
    if not config.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN sozlanmagan. Panel -> Sozlamalar -> Telegram bo'limida kiriting")
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, method=method)
    resp = requests.post(url, data=params, files=files, timeout=120)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method}: {data.get('description')}")
    return data["result"]


def send_message(chat_id, text: str, reply_markup=None, reply_to=None, preview=True):
    import json as _json

    return call(
        "sendMessage",
        chat_id=chat_id,
        text=text,
        parse_mode="HTML",
        disable_web_page_preview=not preview,
        reply_to_message_id=reply_to,
        reply_markup=_json.dumps(reply_markup) if reply_markup else None,
    )


def send_photo(chat_id, photo_path: str, caption: str = ""):
    with open(photo_path, "rb") as f:
        return call(
            "sendPhoto",
            files={"photo": f},
            chat_id=chat_id,
            caption=caption[:1024],
            parse_mode="HTML",
        )


def send_video(chat_id, video_path: str, caption: str = ""):
    with open(video_path, "rb") as f:
        return call(
            "sendVideo",
            files={"video": f},
            chat_id=chat_id,
            caption=caption[:1024],
            parse_mode="HTML",
            supports_streaming=True,
        )


def _channel_footer() -> str:
    """Post oxiriga kanal havolasi. Kanal @nom ko'rinishida bo'lsa ishlaydi."""
    cid = str(config.TELEGRAM_CHANNEL_ID or "").strip()
    if cid.startswith("@"):
        return f"\n\n📢 {cid}"
    return ""


def _send_to(chat_id, caption: str, media: list) -> dict:
    if media and media_tools.is_video(media[0]):
        # Telegram faqat mp4 ni to'g'ri qabul qiladi — boshqa format bo'lsa aylantiramiz
        return send_video(chat_id, str(media_tools.ensure_mp4(media[0])), caption)
    if media:
        return send_photo(chat_id, media[0], caption)
    return send_message(chat_id, caption)


def publish(post: dict) -> str:
    """Kanalga (va sozlansa guruhga ham) joylash. Kanal post id'sini qaytaradi."""
    chat_id = config.TELEGRAM_CHANNEL_ID
    if not chat_id:
        raise RuntimeError("TELEGRAM_CHANNEL_ID sozlanmagan. Panel -> Sozlamalar -> Telegram bo'limida kiriting")

    caption = post["caption"] + _channel_footer()
    media = post.get("media_paths") or []

    if config.DRY_RUN:
        log.info("[DRY_RUN] Telegram: %s", caption[:80])
        return "dry-run"

    result = _send_to(chat_id, caption, media)

    # Guruh ulangan bo'lsa, o'sha postni guruhga ham tashlaymiz.
    # Guruhdagi xato kanal postini bekor qilmasligi kerak — faqat log yozamiz.
    group_id = config.TELEGRAM_GROUP_ID
    crosspost = (config.TELEGRAM_CROSSPOST_GROUP or "").strip().lower() != "false"
    if group_id and crosspost:
        try:
            _send_to(group_id, caption, media)
        except Exception:  # noqa: BLE001
            log.exception("Guruhga joylashda xato (kanalga joylandi)")

    return str(result["message_id"])
