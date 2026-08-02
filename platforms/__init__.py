"""Platforma adapterlari. Har biri publish(post) -> external_id funksiyasini beradi."""

from platforms import instagram_pub, telegram_pub, youtube_pub

PUBLISHERS = {
    "telegram": telegram_pub.publish,
    "instagram": instagram_pub.publish,
    "youtube": youtube_pub.publish,
}


def publish(post: dict) -> str:
    platform = post["platform"]
    if platform not in PUBLISHERS:
        raise ValueError(f"Noma'lum platforma: {platform}")
    return PUBLISHERS[platform](post)
