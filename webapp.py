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

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai_writer
import brand
import config
import db
import image_maker
import media_tools
import planner
import publisher

log = logging.getLogger(__name__)

STATIC_DIR = config.RESOURCE_DIR / "static"


def _tz() -> ZoneInfo:
    return ZoneInfo(config.TIMEZONE)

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


class SettingsBody(BaseModel):
    values: dict[str, str]


class SecretFileBody(BaseModel):
    content: str


# ---------------------------------------------------------------- sahifa

@app.get("/")
def index():
    # no-cache: yangi versiyada brauzer eski sahifani ko'rsatib qolmasligi uchun
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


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
        "setup": _setup_status(),
        "version": config.APP_VERSION,
    }


def _setup_status() -> dict:
    """Qaysi platformalar ulangani — panel banneri va sozlamalar sahifasi uchun."""
    return {
        "ai": bool(ai_writer.configured_providers()),
        "ai_providers": ai_writer.configured_providers(),
        "telegram": bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHANNEL_ID),
        "instagram": bool(config.IG_USER_ID and config.IG_ACCESS_TOKEN),
        "youtube": config.YOUTUBE_TOKEN_FILE.exists(),
    }


def _serialize(post: dict, status: str) -> dict:
    local = datetime.fromisoformat(post["scheduled_at"]).astimezone(_tz())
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
        "needs_media": post["kind"] in {"photo", "carousel", "reel", "short", "appshot"}
        and not post["media_paths"],
    }


def _stats(posts: list[dict]) -> dict:
    by_status = Counter(p["status"] for p in posts)
    now = datetime.now(_tz())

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


# ---------------------------------------------------------------- sozlamalar

# Qiymati yashirin ko'rsatiladigan kalitlar
SECRET_KEYS = {
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GROK_API_KEY",
    "TELEGRAM_BOT_TOKEN", "IG_ACCESS_TOKEN", "APP_DEMO_PASSWORD",
}
# Panel orqali o'zgartirish mumkin bo'lgan kalitlar
EDITABLE_KEYS = set(config.DEFAULTS) - {"YOUTUBE_CLIENT_SECRETS"}


def _mask(value: str) -> str:
    return "••••••" + value[-4:] if len(value) > 8 else "••••••••"


@app.get("/api/settings")
def get_settings():
    import os

    stored = db.all_settings()
    fields = {}
    for key in sorted(EDITABLE_KEYS):
        value = config.get(key)
        source = "db" if stored.get(key) else ("env" if os.getenv(key) else "default")
        if value and key in SECRET_KEYS:
            value = _mask(value)
        fields[key] = {"value": value or "", "set": bool(value), "source": source}

    return {
        "fields": fields,
        "setup": _setup_status(),
        "youtube": {
            "secret": config.YOUTUBE_CLIENT_SECRETS.exists(),
            "token": config.YOUTUBE_TOKEN_FILE.exists(),
            "auth_job": _jobs.get("youtube_auth", ""),
        },
    }


@app.post("/api/settings")
def save_settings(body: SettingsBody):
    saved = 0
    for key, value in body.values.items():
        if key not in EDITABLE_KEYS:
            continue
        value = value.strip()
        if "•" in value:  # yashirin ko'rinishdagi qiymat qaytib keldi — o'zgartirilmagan
            continue
        db.set_setting(key, value)
        saved += 1
    return {"ok": True, "saved": saved, "setup": _setup_status()}


@app.post("/api/settings/test/telegram")
def test_telegram():
    from platforms import telegram_pub as tg

    try:
        me = tg.call("getMe")
        info = f"Bot topildi: @{me['username']}"
        if config.TELEGRAM_CHANNEL_ID:
            count = tg.call("getChatMemberCount", chat_id=config.TELEGRAM_CHANNEL_ID)
            info += f" · kanalda {count} obunachi"
        return {"ok": True, "message": info}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": str(exc)}


@app.post("/api/settings/test/instagram")
def test_instagram():
    from platforms import instagram_pub as ig

    try:
        if not (config.IG_USER_ID and config.IG_ACCESS_TOKEN):
            return {"ok": False, "message": "IG_USER_ID va IG_ACCESS_TOKEN kiritilmagan"}
        data = ig._get(config.IG_USER_ID, fields="username")
        quota = ig.remaining_quota()
        return {"ok": True, "message": f"Akkaunt: @{data.get('username')} · 24 soatda yana {quota} ta post mumkin"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": str(exc)}


@app.post("/api/settings/test/ai")
def test_ai():
    """Kaliti kiritilgan har bir AI provayderni alohida tekshiradi."""
    providers = ai_writer.configured_providers()
    if not providers:
        return {"ok": False, "message": "Hech qanday AI kaliti kiritilmagan"}

    results = []
    any_ok = False
    for name in providers:
        try:
            ai_writer.ask_provider(name, "Faqat 'OK' deb javob ber.", max_tokens=4000)
            results.append(f"✓ {name} ishlayapti")
            any_ok = True
        except Exception as exc:  # noqa: BLE001
            results.append(f"✗ {name}: {str(exc)[:200]}")
    return {"ok": any_ok, "message": " · ".join(results)}


@app.post("/api/settings/youtube/secret")
def save_youtube_secret(body: SecretFileBody):
    import json as _json

    try:
        data = _json.loads(body.content)
    except _json.JSONDecodeError as exc:
        raise HTTPException(400, f"JSON xato: {exc}") from exc
    if not isinstance(data, dict) or not ({"installed", "web"} & set(data)):
        raise HTTPException(400, "Bu client_secret.json faylga o'xshamaydi ('installed' yoki 'web' kaliti yo'q)")

    config.YOUTUBE_CLIENT_SECRETS.write_text(body.content, encoding="utf-8")
    return {"ok": True, "message": f"Saqlandi: {config.YOUTUBE_CLIENT_SECRETS.name}"}


@app.post("/api/settings/youtube/auth")
def youtube_auth(tasks: BackgroundTasks):
    if not config.YOUTUBE_CLIENT_SECRETS.exists():
        raise HTTPException(400, "Avval client_secret.json faylini yuklang")
    with _lock:
        if _jobs.get("youtube_auth") == "running":
            return {"ok": False, "message": "Avtorizatsiya allaqachon ketyapti — brauzer oynasini tekshiring"}
        _jobs["youtube_auth"] = "running"
    tasks.add_task(_run_youtube_auth)
    return {"ok": True, "message": "Brauzerda Google oynasi ochiladi — akkauntingizga ruxsat bering"}


def _run_youtube_auth() -> None:
    try:
        from platforms import youtube_pub

        youtube_pub.authorize()
        _jobs["youtube_auth"] = "done"
    except Exception as exc:  # noqa: BLE001
        log.exception("YouTube avtorizatsiyasida xato")
        _jobs["youtube_auth"] = f"error:{exc}"


@app.post("/api/settings/youtube/logout")
def youtube_logout():
    config.YOUTUBE_TOKEN_FILE.unlink(missing_ok=True)
    _jobs.pop("youtube_auth", None)
    return {"ok": True, "message": "YouTube uzildi"}


class AppShotBody(BaseModel):
    screen: str | None = None  # bosh | qarz | maqsad | hisobot


@app.post("/api/appshot")
def appshot(body: AppShotBody | None = None):
    """Ilova web versiyasidan bitta ekran skrinshotini oladi."""
    import app_shot

    try:
        path = app_shot.capture(body.screen if body else None)
    except Exception as exc:  # noqa: BLE001
        log.exception("Ilova skrinshotida xato")
        raise HTTPException(500, f"Skrinshot olinmadi: {exc}") from exc
    name = Path(path).name
    return {"ok": True, "name": name, "url": f"/media/{name}"}


@app.post("/api/appshot/all")
def appshot_all():
    """Hamma ekranlarni bir kirishda suratga oladi — sinov va tanlash uchun."""
    import app_shot

    try:
        shots = app_shot.capture_many(list(app_shot.SCREENS))
    except Exception as exc:  # noqa: BLE001
        log.exception("Ilova skrinshotida xato")
        raise HTTPException(500, f"Skrinshot olinmadi: {exc}") from exc
    return {"ok": True, "shots": [
        {"screen": s, "label": app_shot.SCREENS[s]["label"],
         "name": Path(p).name, "url": f"/media/{Path(p).name}"}
        for s, p in shots
    ]}


@app.post("/api/appdemo/seed")
def appdemo_seed():
    """Demo akkauntni namunaviy ma'lumotlar bilan to'ldiradi."""
    import demo_seed

    try:
        message = demo_seed.seed()
    except Exception as exc:  # noqa: BLE001
        log.exception("Demo to'ldirishda xato")
        raise HTTPException(500, str(exc)) from exc
    return {"ok": True, "message": message}


# ---------------------------------------------------------------- o'z postim

class CustomPostBody(BaseModel):
    media: str                      # /api/upload qaytargan fayl nomi
    audio: str | None = None        # ixtiyoriy musiqa fayli
    platforms: list[str]            # ["telegram", "instagram", "youtube"]
    brief: str = ""                 # AI uchun: post nima haqida
    caption: str | None = None      # o'zim yozgan matn (bo'lsa AI chaqirilmaydi)
    scheduled_at: str | None = None # mahalliy vaqt "YYYY-MM-DDTHH:MM", bo'sh = hozir


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):  # noqa: B008  # FastAPI uslubi shunday
    content = await file.read()
    if len(content) > 512 * 1024 * 1024:
        raise HTTPException(400, "Fayl juda katta (512 MB dan oshmasin)")
    try:
        path = media_tools.save_upload(file.filename, content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "name": path.name, "url": f"/media/{path.name}",
            "is_video": media_tools.is_video(path)}


@app.post("/api/posts/custom")
def custom_post(body: CustomPostBody, tasks: BackgroundTasks):
    media_path = config.MEDIA_DIR / Path(body.media).name
    if not media_path.exists():
        raise HTTPException(400, "Media fayl topilmadi — avval yuklang")
    platforms = [p for p in body.platforms if p in ("telegram", "instagram", "youtube")]
    if not platforms:
        raise HTTPException(400, "Kamida bitta platforma tanlang")
    if not body.caption and not _setup_status()["ai"]:
        raise HTTPException(400, "Matn yozilmagan va AI ulanmagan — birini qiling")

    audio_path = None
    if body.audio:
        audio_path = config.MEDIA_DIR / Path(body.audio).name
        if not audio_path.exists():
            raise HTTPException(400, "Musiqa fayli topilmadi")

    if body.scheduled_at:
        local = datetime.fromisoformat(body.scheduled_at).replace(tzinfo=_tz())
        when = local.astimezone(ZoneInfo("UTC")).isoformat()
    else:
        when = db.now_iso()

    with _lock:
        if _jobs.get("custom") == "running":
            return {"ok": False, "message": "Oldingi post hali tayyorlanyapti"}
        _jobs["custom"] = "running"
    tasks.add_task(_run_custom_post, media_path, audio_path, platforms,
                   body.brief.strip(), (body.caption or "").strip(), when)
    return {"ok": True}


def _run_custom_post(media_path: Path, audio_path: Path | None,
                     platforms: list[str], brief: str, caption: str, when: str) -> None:
    try:
        is_video = media_tools.is_video(media_path)
        if is_video:
            media_path = media_tools.ensure_mp4(media_path)
        if audio_path and is_video:
            media_path = media_tools.add_music(media_path, audio_path)

        # video har platformada o'z turi bilan ketadi
        kinds = {"telegram": "video" if is_video else "photo",
                 "instagram": "reel" if is_video else "photo",
                 "youtube": "video"}
        ids = []
        for platform in platforms:
            if platform == "youtube" and not is_video:
                continue  # YouTube'ga rasm joylab bo'lmaydi
            if caption:
                text, hashtags, topic = caption, None, caption.split("\n")[0][:50]
            else:
                ai = ai_writer.caption_for_upload(brief, platform, is_video)
                text = (ai.get("caption") or brief or "").strip()
                hashtags = (ai.get("hashtags") or "").strip() or None
                topic = ai.get("topic") or brief[:50]
            post_id = db.add_post(
                platform=platform,
                kind=kinds[platform],
                caption=text,
                scheduled_at=when,
                topic=topic,
                hashtags=hashtags if platform == "instagram" else None,
                media_paths=[str(media_path)],
            )
            db.update(post_id, status="pending")
            ids.append(post_id)
        if not ids:
            _jobs["custom"] = "error:Tanlangan platformalarga bu fayl mos kelmadi"
        else:
            _jobs["custom"] = f"done:{len(ids)}"
    except Exception as exc:  # noqa: BLE001
        log.exception("O'z postini tayyorlashda xato")
        _jobs["custom"] = f"error:{exc}"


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
        local = datetime.fromisoformat(body.scheduled_at).replace(tzinfo=_tz())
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
    try:
        if post["kind"] == "appshot":
            import app_shot

            path = app_shot.capture((post.get("image_spec") or {}).get("screen"))
        elif post.get("image_spec"):
            path = image_maker.render(post["image_spec"])
        else:
            raise HTTPException(400, "Bu postda image_spec yo'q")
    except HTTPException:
        raise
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
