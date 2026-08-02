"""Haftalik kontent rejasini yaratadi va navbatga qo'yadi."""

import logging

import ai_writer
import db

log = logging.getLogger(__name__)

# Haftada qaysi platformaga nechta post. Shu yerdan boshqaring.
WEEKLY_QUOTA = {
    "telegram": 5,
    "instagram": 3,
    "youtube": 1,
}


def generate_and_store(days: int = 7) -> int:
    items = ai_writer.generate_plan(days=days, per_week=WEEKLY_QUOTA)
    added = 0

    for item in items:
        platform = item.get("platform")
        if platform not in WEEKLY_QUOTA:
            log.warning("Noma'lum platforma tashlab yuborildi: %s", platform)
            continue

        day = item["scheduled_at"][:10]
        if db.count_scheduled(platform, day) >= 2:
            log.info("%s uchun %s kuni limit to'ldi, o'tkazib yuborildi", platform, day)
            continue

        db.add_post(
            platform=platform,
            kind=item.get("kind", "text"),
            caption=item["caption"].strip(),
            scheduled_at=item["scheduled_at"],
            topic=item.get("topic"),
            hashtags=item.get("hashtags") or None,
            image_spec=item.get("image_spec"),
        )
        added += 1

    log.info("Rejaga %d ta post qo'shildi", added)
    return added
