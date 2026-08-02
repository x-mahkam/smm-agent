"""YouTube Data API v3 — video yuklash.

Kvota: kuniga 10 000 birlik, bitta yuklash 1600 birlik => taxminan 6 ta video/kun.

Birinchi ishga tushirishda brauzer ochilib, Google akkauntga kirishni so'raydi.
Serverda brauzer bo'lmasa, avval kompyuteringizda `python main.py youtube-auth`
buyrug'ini bajarib, hosil bo'lgan data/youtube_token.json faylini serverga ko'chiring.
"""

import logging

import config

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if config.YOUTUBE_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(config.YOUTUBE_TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not config.YOUTUBE_CLIENT_SECRETS.exists():
                raise RuntimeError(
                    f"{config.YOUTUBE_CLIENT_SECRETS} topilmadi. "
                    "Google Cloud Console'dan OAuth client secret yuklab oling."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(config.YOUTUBE_CLIENT_SECRETS), SCOPES
            )
            creds = flow.run_local_server(port=0)
        config.YOUTUBE_TOKEN_FILE.write_text(creds.to_json())

    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def authorize() -> None:
    """Faqat avtorizatsiyani o'tkazish uchun."""
    _service()
    print(f"Tayyor. Token saqlandi: {config.YOUTUBE_TOKEN_FILE}")


def publish(post: dict) -> str:
    from googleapiclient.http import MediaFileUpload

    media = post.get("media_paths") or []
    if not media:
        raise RuntimeError("YouTube uchun video fayl kerak")

    caption = post["caption"]
    title = (post.get("topic") or caption.split("\n")[0])[:95]
    if post["kind"] == "short" and "#Shorts" not in title:
        title = f"{title} #Shorts"

    if config.DRY_RUN:
        log.info("[DRY_RUN] YouTube: %s", title)
        return "dry-run"

    body = {
        "snippet": {
            "title": title,
            "description": caption[:4900],
            "categoryId": config.YOUTUBE_CATEGORY_ID,
            "defaultLanguage": "uz",
        },
        "status": {
            "privacyStatus": config.YOUTUBE_PRIVACY,
            "selfDeclaredMadeForKids": False,
        },
    }

    upload = MediaFileUpload(media[0], chunksize=-1, resumable=True)
    request = _service().videos().insert(part="snippet,status", body=body, media_body=upload)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log.info("YouTube yuklanmoqda: %d%%", int(status.progress() * 100))

    return response["id"]
