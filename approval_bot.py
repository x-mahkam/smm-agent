"""Tasdiqlash boti.

Sizning kuniga 3-5 daqiqangiz shu yerda ketadi: AI tayyorlagan postni ko'rasiz va
bitta tugma bosasiz. Tasdiqlanmagan post hech qachon joylanmaydi.
"""

import html
import logging
import threading
import time
from datetime import UTC, datetime, timedelta

import ai_writer
import config
import db
import image_maker
from platforms import telegram_pub as tg

log = logging.getLogger(__name__)

PLATFORM_LABEL = {"telegram": "Telegram", "instagram": "Instagram", "youtube": "YouTube"}

# {admin_chat_id: post_id} — qayta yozish izohini kutayotgan postlar
_awaiting_rewrite: dict[str, int] = {}
_offset = 0


# --------------------------------------------------------------------------
# Draftlarni tayyorlash va tasdiqqa yuborish
# --------------------------------------------------------------------------

def prepare_due_drafts() -> None:
    """Vaqti yaqinlashgan draftlarga media yaratib, adminga yuboradi."""
    horizon = (
        datetime.now(UTC) + timedelta(minutes=config.APPROVAL_LEAD_MINUTES)
    ).isoformat()

    for post in db.list_by_status("draft"):
        if post["scheduled_at"] > horizon:
            continue
        try:
            _build_media(post)
            _send_for_approval(db.get_post(post["id"]))
            db.update(post["id"], status="pending")
        except Exception as exc:  # noqa: BLE001
            log.exception("Draft tayyorlashda xato: %s", post["id"])
            db.update(post["id"], status="failed", error=str(exc)[:500])
            _notify_admin(f"⚠️ #{post['id']} tayyorlanmadi: {html.escape(str(exc)[:300])}")


def _build_media(post: dict) -> None:
    """Rasm kerak bo'lsa yaratadi. Video qo'lda qo'yiladi."""
    if post["media_paths"]:
        return

    if post["kind"] == "appshot":
        import app_shot

        screen = (post.get("image_spec") or {}).get("screen")
        path = app_shot.capture(screen)
        db.update(post["id"], media_paths=[path])
        return

    if post["kind"] in {"photo", "carousel"} and post.get("image_spec"):
        path = image_maker.render(post["image_spec"])
        db.update(post["id"], media_paths=[path])
        return

    if post["kind"] in {"reel", "short"}:
        raise RuntimeError(
            "Video fayl topilmadi. media/ papkasiga qo'ying va "
            f"`python main.py attach {post['id']} media/fayl.mp4` bajaring."
        )


def _send_for_approval(post: dict) -> None:
    when = _local_time(post["scheduled_at"])
    header = (
        f"<b>#{post['id']} · {PLATFORM_LABEL.get(post['platform'], post['platform'])}</b>"
        f" · {post['kind']}\n"
        f"🕘 {when}\n"
        f"📌 {html.escape(post.get('topic') or '—')}"
    )
    body = html.escape(post["caption"])
    if post.get("hashtags"):
        body += "\n\n" + html.escape(post["hashtags"])

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Tasdiqlash", "callback_data": f"ok:{post['id']}"},
                {"text": "✏️ Qayta yozish", "callback_data": f"re:{post['id']}"},
            ],
            [{"text": "❌ Rad etish", "callback_data": f"no:{post['id']}"}],
        ]
    }

    media = post["media_paths"]
    if media:
        tg.send_photo(config.ADMIN_CHAT_ID, media[0], caption=header)
        tg.send_message(config.ADMIN_CHAT_ID, body, reply_markup=keyboard, preview=False)
    else:
        tg.send_message(
            config.ADMIN_CHAT_ID, f"{header}\n\n{body}", reply_markup=keyboard, preview=False
        )


# --------------------------------------------------------------------------
# Telegram yangiliklarini kuzatish
# --------------------------------------------------------------------------

def poll_forever() -> None:
    global _offset
    log.info("Tasdiqlash boti ishga tushdi")
    while True:
        if not config.TELEGRAM_BOT_TOKEN:
            # Token hali kiritilmagan — panelda saqlangach o'zi ishlay boshlaydi
            time.sleep(10)
            continue
        try:
            updates = tg.call("getUpdates", offset=_offset, timeout=30)
            for update in updates:
                _offset = update["update_id"] + 1
                _handle(update)
        except Exception:  # noqa: BLE001
            log.exception("Bot pollingda xato")
            time.sleep(5)


def start_in_background() -> threading.Thread:
    thread = threading.Thread(target=poll_forever, daemon=True, name="approval-bot")
    thread.start()
    return thread


def _handle(update: dict) -> None:
    if "callback_query" in update:
        _handle_callback(update["callback_query"])
    elif "message" in update:
        _handle_message(update["message"])


def _handle_callback(query: dict) -> None:
    action, _, raw_id = query["data"].partition(":")
    post_id = int(raw_id)
    chat_id = str(query["message"]["chat"]["id"])
    post = db.get_post(post_id)

    if not post:
        tg.call("answerCallbackQuery", callback_query_id=query["id"], text="Post topilmadi")
        return

    if action == "ok":
        db.update(post_id, status="approved")
        answer, note = "Tasdiqlandi", f"✅ #{post_id} navbatga qo'yildi — {_local_time(post['scheduled_at'])}"
    elif action == "no":
        db.update(post_id, status="rejected")
        answer, note = "Rad etildi", f"❌ #{post_id} o'chirildi"
    elif action == "re":
        _awaiting_rewrite[chat_id] = post_id
        answer = "Izohingizni yozing"
        note = f"✏️ #{post_id} nimani o'zgartiray? Shu xabarga javob yozing."
    else:
        return

    tg.call("answerCallbackQuery", callback_query_id=query["id"], text=answer)
    tg.call(
        "editMessageReplyMarkup",
        chat_id=chat_id,
        message_id=query["message"]["message_id"],
        reply_markup="{}",
    )
    tg.send_message(chat_id, note)


def _handle_message(message: dict) -> None:
    chat_id = str(message["chat"]["id"])
    text = (message.get("text") or "").strip()
    if not text:
        return

    # 1. Qayta yozish izohi
    if chat_id in _awaiting_rewrite:
        post_id = _awaiting_rewrite.pop(chat_id)
        _rewrite(post_id, text, chat_id)
        return

    # 2. Admin buyruqlari
    if chat_id == str(config.ADMIN_CHAT_ID):
        _admin_command(text, chat_id)
        return

    # 3. Guruhdagi savol -> AI javobi
    if config.TELEGRAM_GROUP_ID and chat_id == str(config.TELEGRAM_GROUP_ID):
        _group_reply(message, text)


def _rewrite(post_id: int, instruction: str, chat_id: str) -> None:
    post = db.get_post(post_id)
    if not post:
        return
    tg.send_message(chat_id, "⏳ Qayta yozyapman...")
    try:
        new = ai_writer.rewrite(post, instruction)
        db.update(
            post_id,
            caption=new.get("caption", post["caption"]),
            hashtags=new.get("hashtags", post["hashtags"]),
            media_paths=[],  # rasm yangi matn bilan qayta chizilsin
            status="draft",
        )
        if new.get("image_spec"):
            import json as _json

            db.update(post_id, image_spec=_json.dumps(new["image_spec"]))
        refreshed = db.get_post(post_id)
        _build_media(refreshed)
        _send_for_approval(db.get_post(post_id))
        db.update(post_id, status="pending")
    except Exception as exc:  # noqa: BLE001
        log.exception("Qayta yozishda xato")
        tg.send_message(chat_id, f"⚠️ Xato: {html.escape(str(exc)[:300])}")


def _group_reply(message: dict, text: str) -> None:
    """Guruhdagi savolga AI javob beradi. Ishonchsiz bo'lsa sizga eskalatsiya qiladi."""
    if "?" not in text and len(text) < 25:
        return
    try:
        answer = ai_writer.answer_faq(text)
    except Exception:  # noqa: BLE001
        log.exception("FAQ javobida xato")
        return

    if answer.strip().upper().startswith("ESKALATSIYA"):
        link = f"https://t.me/c/{str(config.TELEGRAM_GROUP_ID).replace('-100', '')}/{message['message_id']}"
        _notify_admin(f"🙋 Guruhda javob kerak:\n{html.escape(text[:400])}\n{link}")
        return

    tg.send_message(
        config.TELEGRAM_GROUP_ID, html.escape(answer), reply_to=message["message_id"]
    )


def _admin_command(text: str, chat_id: str) -> None:
    if text.startswith("/navbat") or text.startswith("/queue"):
        lines = []
        for status in ("pending", "approved"):
            for post in db.list_by_status(status, limit=15):
                lines.append(
                    f"#{post['id']} {post['platform']} · {status} · {_local_time(post['scheduled_at'])}"
                )
        tg.send_message(chat_id, "\n".join(lines) or "Navbat bo'sh")

    elif text.startswith("/reja") or text.startswith("/plan"):
        tg.send_message(chat_id, "⏳ Haftalik reja tuzyapman...")
        import planner

        count = planner.generate_and_store()
        tg.send_message(chat_id, f"✅ {count} ta post rejaga qo'shildi")

    elif text.startswith("/help") or text.startswith("/start"):
        tg.send_message(
            chat_id,
            "Buyruqlar:\n"
            "/navbat — kutayotgan postlar\n"
            "/reja — yangi haftalik reja tuzish\n"
            "Postlar tayyor bo'lganda o'zim yuboraman.",
        )


def _notify_admin(text: str) -> None:
    if config.ADMIN_CHAT_ID:
        try:
            tg.send_message(config.ADMIN_CHAT_ID, text)
        except Exception:  # noqa: BLE001
            log.exception("Adminga xabar yuborilmadi")


def _local_time(iso: str) -> str:
    from zoneinfo import ZoneInfo

    return (
        datetime.fromisoformat(iso)
        .astimezone(ZoneInfo(config.TIMEZONE))
        .strftime("%d.%m %H:%M")
    )
