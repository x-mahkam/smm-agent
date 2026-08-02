"""Claude API bilan kontent yaratish."""

import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from anthropic import Anthropic

import brand
import config

_client: Anthropic | None = None
_client_key: str | None = None


def client() -> Anthropic:
    global _client, _client_key
    key = config.ANTHROPIC_API_KEY
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY sozlanmagan. Panel -> Sozlamalar -> AI bo'limida kiriting")
    if _client is None or _client_key != key:
        _client = Anthropic(api_key=key)
        _client_key = key
    return _client


def _ask(prompt: str, max_tokens: int = 4000) -> str:
    resp = client().messages.create(
        model=config.AI_MODEL,
        max_tokens=max_tokens,
        system=brand.system_prompt(),
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def _parse_json(raw: str):
    """Model ba'zan ```json bilan o'raydi — tozalaymiz."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"[\[{].*[\]}]", cleaned, re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


PLAN_SCHEMA = """
Javobni FAQAT JSON massiv sifatida qaytaring. Hech qanday kirish so'zi, izoh yoki markdown belgisi yo'q.

Har bir element:
{
  "platform": "telegram" | "instagram" | "youtube",
  "kind": "text" | "photo" | "carousel" | "reel" | "short",
  "topic": "ichki nom, 3-5 so'z",
  "caption": "postning to'liq matni",
  "hashtags": "#tag1 #tag2 (instagram uchun 5-8 ta, telegram uchun bo'sh qoldiring)",
  "day_offset": 0..6 (bugundan necha kun keyin),
  "time": "HH:MM" (24 soatlik, mahalliy vaqt),
  "image_spec": {
    "headline": "rasm ustidagi katta sarlavha, 40 belgidan oshmasin",
    "lines": ["ichki matn qatorlari, har biri 70 belgigacha, 3-5 ta"],
    "footnote": "pastdagi kichik matn, ixtiyoriy"
  },
  "video_script": "faqat reel/short uchun: 20-30 soniyalik ovoz matni, aks holda null"
}

Qoidalar:
- "text" va "photo" turlari image_spec talab qiladi (text uchun null bo'lishi mumkin).
- Telegram postlari 400-900 belgi, Instagram caption 150-500 belgi.
- Bir kunda bitta platformaga bittadan ortiq post qo'ymang.
- Postlar orasida mavzu takrorlanmasin.
"""


def generate_plan(days: int = 7, per_week: dict | None = None) -> list[dict]:
    """Haftalik kontent rejasi. per_week — platforma: postlar soni."""
    per_week = per_week or {"telegram": 5, "instagram": 3, "youtube": 1}
    tz = ZoneInfo(config.TIMEZONE)
    today = datetime.now(tz)

    counts = "\n".join(f"- {p}: {n} ta post" for p, n in per_week.items() if n)
    prompt = f"""Keyingi {days} kun uchun kontent rejasi tuzing.
Bugun: {today.strftime('%Y-%m-%d, %A')}.

Kerakli hajm:
{counts}

Mavzular bir-birini takrorlamasin va turli xil bo'lsin: hayotiy misol, sodda hisob,
xatolar ustida ish, oilada pul haqida suhbat, mavsumiy mavzu (masalan maktabga tayyorgarlik,
to'y xarajatlari, qish kommunali). Faqat 1 ta post to'g'ridan-to'g'ri ilova haqida bo'lsin.

Chop etish vaqtlarini auditoriya faol paytga qo'ying: ish kunlari 08:00-09:30 yoki 20:00-22:00.

{PLAN_SCHEMA}"""

    items = _parse_json(_ask(prompt, max_tokens=8000))

    # day_offset + time -> UTC ISO
    for item in items:
        offset = int(item.get("day_offset", 0))
        hh, mm = (item.get("time") or "09:00").split(":")
        local = (today + timedelta(days=offset)).replace(
            hour=int(hh), minute=int(mm), second=0, microsecond=0
        )
        item["scheduled_at"] = local.astimezone(ZoneInfo("UTC")).isoformat()
    return items


def rewrite(post: dict, instruction: str) -> dict:
    """Postni sizning izohingiz asosida qayta yozish."""
    prompt = f"""Quyidagi postni qayta yozing.

Platforma: {post['platform']}, tur: {post['kind']}
Joriy matn:
---
{post['caption']}
---

Mening izohim: {instruction}

Javobni FAQAT JSON obyekt sifatida qaytaring:
{{"caption": "...", "hashtags": "...", "image_spec": {{"headline": "...", "lines": [...], "footnote": "..."}}}}"""
    return _parse_json(_ask(prompt, max_tokens=2000))


def answer_faq(question: str) -> str:
    """Guruhdagi savolga javob. Ishonchsiz bo'lsa — odamga yo'naltiradi."""
    prompt = f"""Telegram guruhida foydalanuvchi shunday yozdi:
"{question}"

Qisqa (2-4 gap), samimiy javob bering. Agar savol ilovaning texnik nosozligi,
to'lov, shaxsiy ma'lumot yoki siz aniq bilmagan narsa haqida bo'lsa — javob o'rniga
faqat "ESKALATSIYA" so'zini qaytaring, boshqa hech narsa yozmang."""
    return _ask(prompt, max_tokens=600).strip()
