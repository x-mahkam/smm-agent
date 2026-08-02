"""Lokal boshqaruv paneli.

Brauzerda http://127.0.0.1:8000 manzilida ochiladi. Faqat sizning kompyuteringizda
ishlaydi, tashqaridan kirib bo'lmaydi.
"""

import logging
import threading
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai_writer
import brand
import config
import db
import image_maker
import planner
import publisher

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
TZ = ZoneInfo(config.TIMEZONE)

app = FastAPI(title="SMM agent paneli", docs_url=None, redoc_url=None)
app.mount("/media", StaticFiles(directory=config.MEDIA_DIR), name="media")

# Uzoq davom etadigan ishlar holati (reja tuzish 30-60 soniya oladi)
_jobs: dict[str, str] = {}
_lock = threading.Lock()


# ---------------------------------------------------------------- modellar

class RewriteBody(BaseModel):
    instruction: str


class EditBody(BaseModel):
    caption: str | None = None
    hashtags: str | None = None
    scheduled_at: str | None = None  # mahalliy vaqt: "2026-08-05T21:00"


# ---------------------------------------------------------------- sahifa

@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


# ---------------------------------------------------------------- holat

@app.get("/api/state")
def state():
    posts = []
    for status in ("draft", "pending", "approved", "failed", "published", "rejected"):
        limit = 30 if status in ("published", "rejected") else 200
        for post in db.list_by_status(status, limit=limit):
            posts.append(_serialize(post, status))

    posts.sort(key=lambda p: p["scheduled_at"])
    return {
        "posts": posts,
        "stats": _stats(posts),
        "brand": {
            "name": brand.PRODUCT["name"],
            "link": brand.PRODUCT["link"],
            "quota": planner.WEEKLY_QUOTA,
        },
        "dry_run": config.DRY_RUN,
        "jobs": _jobs,
    }


def _serialize(post: dict, status: str) -> dict:
    local = datetime.fromisoformat(post["scheduled_at"]).astimezone(TZ)
    media = [f"/media/{Path(p).name}" for p in post["media_paths"]]
    return {
        "id": post["id"],
        "platform": post["platform"],
        "kind": post["kind"],
        "topic": post["topic"],
        "caption": post["caption"],
        "hashtags": post["hashtags"],
        "status": status,
        "media": media,
        "error": post.get("error"),
        "external_id": post.get("external_id"),
        "scheduled_at": post["scheduled_at"],
        "local_time": local.strftime("%d.%m %H:%M"),
        "local_input": local.strftime("%Y-%m-%dT%H:%M"),
        "day": local.strftime("%Y-%m-%d"),
        "needs_media": post["kind"] in {"photo", "carousel", "reel", "short"}
        and not post["media_paths"],
    }


def _stats(posts: list[dict]) -> dict:
    by_status = Counter(p["status"] for p in posts)
    now = datetime.now(TZ)

    upcoming = defaultdict(int)
    for p in posts:
        if p["status"] in ("draft", "pending", "approved"):
            upcoming[p["platform"]] += 1

    # oxirgi 30 kunda joylanganlar
    since = (now - timedelta(days=30)).isoformat()
    published = defaultdict(int)
    for p in posts:
        if p["status"] == "published" and p["scheduled_at"] >= since:
            published[p["platform"]] += 1

    # keyingi 7 kun kalendari
    calendar = []
    for offset in range(7):
        day = (now + timedelta(days=offset)).strftime("%Y-%m-%d")
        items = [
            p for p in posts
            if p["day"] == day and p["status"] in ("draft", "pending", "approved")
        ]
        calendar.append({
            "date": day,
            "label": (now + timedelta(days=offset)).strftime("%a %d.%m"),
            "count": len(items),
            "platforms": sorted({i["platform"] for i in items}),
        })

    return {
        "by_status": dict(by_status),
        "upcoming": dict(upcoming),
        "published_30d": dict(published),
        "calendar": calendar,
        "waiting": by_status.get("pending", 0) + by_status.get("draft", 0),
        "channel": _channel_stats(),
    }


def _channel_stats() -> dict:
    """Telegram kanal obunachilari. Xato bo'lsa jim o'tadi."""
    try:
        from platforms import telegram_pub as tg

        if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHANNEL_ID):
            return {}
        count = tg.call("getChatMemberCount", chat_id=config.TELEGRAM_CHANNEL_ID)
        return {"telegram_members": count}
    except Exception:  # noqa: BLE001
        return {}


# ---------------------------------------------------------------- amallar

@app.post("/api/posts/{post_id}/approve")
def approve(post_id: int):
    _require(post_id)
    db.update(post_id, status="approved", error=None)
    return {"ok": True}


@app.post("/api/posts/{post_id}/reject")
def reject(post_id: int):
    _require(post_id)
    db.update(post_id, status="rejected")
    return {"ok": True}


@app.patch("/api/posts/{post_id}")
def edit(post_id: int, body: EditBody):
    post = _require(post_id)
    fields: dict = {}
    if body.caption is not None:
        fields["caption"] = body.caption.strip()
    if body.hashtags is not None:
        fields["hashtags"] = body.hashtags.strip() or None
    if body.scheduled_at:
        local = datetime.fromisoformat(body.scheduled_at).replace(tzinfo=TZ)
        fields["scheduled_at"] = local.astimezone(ZoneInfo("UTC")).isoformat()
    if fields:
        db.update(post_id, **fields)
    return {"ok": True, "id": post["id"]}


@app.post("/api/posts/{post_id}/rewrite")
def rewrite(post_id: int, body: RewriteBody):
    post = _require(post_id)
    try:
        new = ai_writer.rewrite(post, body.instruction)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"AI xatosi: {exc}") from exc

    import json as _json

    fields = {
        "caption": new.get("caption", post["caption"]),
        "hashtags": new.get("hashtags", post["hashtags"]),
        "status": "pending",
    }
    if new.get("image_spec"):
        fields["image_spec"] = _json.dumps(new["image_spec"])
        fields["media_paths"] = []  # rasm yangi matn bilan qayta chizilsin
    db.update(post_id, **fields)
    return {"ok": True}


@app.post("/api/posts/{post_id}/render")
def render_image(post_id: int):
    post = _require(post_id)
    if not post.get("image_spec"):
        raise HTTPException(400, "Bu postda image_spec yo'q")
    try:
        path = image_maker.render(post["image_spec"])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Rasm chizilmadi: {exc}") from exc
    db.update(post_id, media_paths=[path])
    return {"ok": True, "media": f"/media/{Path(path).name}"}


@app.post("/api/posts/{post_id}/publish-now")
def publish_now(post_id: int, tasks: BackgroundTasks):
    post = _require(post_id)
    db.update(post_id, status="approved", scheduled_at=db.now_iso(), error=None)
    tasks.add_task(publisher.publish_due)
    return {"ok": True, "id": post["id"]}


@app.post("/api/plan")
def make_plan(tasks: BackgroundTasks):
    with _lock:
        if _jobs.get("plan") == "running":
            return {"ok": False, "message": "Reja allaqachon tuzilyapti"}
        _jobs["plan"] = "running"
    tasks.add_task(_run_plan)
    return {"ok": True}


def _run_plan() -> None:
    try:
        count = planner.generate_and_store()
        _jobs["plan"] = f"done:{count}"
    except Exception as exc:  # noqa: BLE001
        log.exception("Reja tuzishda xato")
        _jobs["plan"] = f"error:{exc}"


@app.post("/api/jobs/clear")
def clear_jobs():
    _jobs.clear()
    return {"ok": True}


def _require(post_id: int) -> dict:
    post = db.get_post(post_id)
    if not post:
        raise HTTPException(404, "Post topilmadi")
    return post


# ---------------------------------------------------------------- ishga tushirish

def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    import uvicorn

    db.init()
    uvicorn.run(app, host=host, port=port, log_level="warning")
