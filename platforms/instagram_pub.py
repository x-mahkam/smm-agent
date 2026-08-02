"""Instagram Graph API — container yaratish, kutish, publish qilish.

Talablar (bir marta sozlanadi):
  1. Instagram akkaunt Professional (Business yoki Creator) bo'lishi kerak
  2. Facebook Page'ga bog'langan bo'lishi kerak
  3. Meta developer app + instagram_business_content_publish ruxsati (App Review)
  4. Media ochiq URL orqali berilishi shart -> config.MEDIA_BASE_URL

Limit: 24 soatda 100 ta post. Karusel bitta post hisoblanadi.
"""

import logging
import time

import requests

import config
import image_maker

log = logging.getLogger(__name__)
POLL_INTERVAL = 5
POLL_MAX = 60  # 5 daqiqagacha kutamiz


def _base() -> str:
    return f"https://graph.facebook.com/{config.GRAPH_API_VERSION}"


def _post(path: str, **params) -> dict:
    if not config.IG_ACCESS_TOKEN:
        raise RuntimeError("IG_ACCESS_TOKEN sozlanmagan. Panel -> Sozlamalar -> Instagram bo'limida kiriting")
    params["access_token"] = config.IG_ACCESS_TOKEN
    resp = requests.post(f"{_base()}/{path}", params=params, timeout=120)
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"Instagram: {data['error'].get('message')}")
    return data


def _get(path: str, **params) -> dict:
    params["access_token"] = config.IG_ACCESS_TOKEN
    resp = requests.get(f"{_base()}/{path}", params=params, timeout=60)
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"Instagram: {data['error'].get('message')}")
    return data


def _wait_ready(container_id: str) -> None:
    """Video container qayta ishlanishini kutish."""
    for _ in range(POLL_MAX):
        status = _get(container_id, fields="status_code,status").get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"Instagram container xatosi: {container_id}")
        time.sleep(POLL_INTERVAL)
    raise TimeoutError(f"Container {container_id} vaqtida tayyor bo'lmadi")


def _publish_container(container_id: str) -> str:
    result = _post(f"{config.IG_USER_ID}/media_publish", creation_id=container_id)
    return result["id"]


def publish(post: dict) -> str:
    if not config.IG_USER_ID:
        raise RuntimeError("IG_USER_ID sozlanmagan. Panel -> Sozlamalar -> Instagram bo'limida kiriting")

    caption = post["caption"]
    if post.get("hashtags"):
        caption = f"{caption}\n\n{post['hashtags']}"

    media = post.get("media_paths") or []
    if not media:
        raise RuntimeError("Instagram uchun kamida bitta media kerak")

    if config.DRY_RUN:
        log.info("[DRY_RUN] Instagram %s: %s", post["kind"], caption[:80])
        return "dry-run"

    kind = post["kind"]

    if kind == "reel":
        container = _post(
            f"{config.IG_USER_ID}/media",
            media_type="REELS",
            video_url=image_maker.public_url(media[0]),
            caption=caption,
            share_to_feed="true",
        )
        _wait_ready(container["id"])
        return _publish_container(container["id"])

    if kind == "carousel" or len(media) > 1:
        children = []
        for path in media[:10]:
            child = _post(
                f"{config.IG_USER_ID}/media",
                image_url=image_maker.public_url(path),
                is_carousel_item="true",
            )
            children.append(child["id"])
        parent = _post(
            f"{config.IG_USER_ID}/media",
            media_type="CAROUSEL",
            children=",".join(children),
            caption=caption,
        )
        return _publish_container(parent["id"])

    # oddiy rasm
    container = _post(
        f"{config.IG_USER_ID}/media",
        image_url=image_maker.public_url(media[0]),
        caption=caption,
    )
    return _publish_container(container["id"])


def remaining_quota() -> int:
    """24 soat ichida yana nechta post joylash mumkin."""
    data = _get(f"{config.IG_USER_ID}/content_publishing_limit", fields="quota_usage,config")
    entry = data.get("data", [{}])[0]
    limit = entry.get("config", {}).get("quota_total", 100)
    return limit - entry.get("quota_usage", 0)
