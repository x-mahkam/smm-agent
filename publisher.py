"""Tasdiqlangan va vaqti kelgan postlarni joylaydi."""

import logging

import db
import platforms

log = logging.getLogger(__name__)


def publish_due() -> None:
    for post in db.due_posts("approved"):
        try:
            external_id = platforms.publish(post)
            db.update(post["id"], status="published", external_id=external_id, error=None)
            log.info("Joylandi #%s -> %s (%s)", post["id"], post["platform"], external_id)
            _notify(f"📤 #{post['id']} {post['platform']}ga joylandi")
        except Exception as exc:  # noqa: BLE001
            log.exception("Joylashda xato #%s", post["id"])
            db.update(post["id"], status="failed", error=str(exc)[:500])
            _notify(f"⚠️ #{post['id']} joylanmadi ({post['platform']}): {str(exc)[:300]}")


def retry(post_id: int) -> None:
    """Xato bergan postni qayta urinish uchun navbatga qaytaradi."""
    db.update(post_id, status="approved", error=None)


def _notify(text: str) -> None:
    import config

    if not config.ADMIN_CHAT_ID:
        return
    try:
        from platforms import telegram_pub as tg

        tg.send_message(config.ADMIN_CHAT_ID, text)
    except Exception:  # noqa: BLE001
        log.exception("Bildirishnoma yuborilmadi")
