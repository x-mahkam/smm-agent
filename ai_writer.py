"""AI bilan kontent yaratish.

Bir nechta provayder qo'llab-quvvatlanadi: Claude, ChatGPT, Gemini, Grok.
Kaliti kiritilgan har qandayi ishlaydi; AI_PROVIDER="auto" bo'lsa birinchisi
ishlatiladi, xato bersa keyingisiga o'tiladi.
"""

import json
import logging
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests as _requests

import brand
import config

log = logging.getLogger(__name__)

_client = None
_client_key: str | None = None


def client():
    """Anthropic mijozi (eski kod va test uchun)."""
    from anthropic import Anthropic

    global _client, _client_key
    key = config.ANTHROPIC_API_KEY
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY sozlanmagan. Panel -> Sozlamalar -> AI bo'limida kiriting")
    if _client is None or _client_key != key:
        _client = Anthropic(api_key=key)
        _client_key = key
    return _client


def _ask_claude(prompt: str, max_tokens: int) -> str:
    resp = client().messages.create(
        model=config.AI_MODEL,
        max_tokens=max_tokens,
        system=brand.system_prompt(),
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def _ask_openai_compat(
    base_url: str, api_key: str, model: str, prompt: str, max_tokens: int,
    token_param: str = "max_tokens", _retried: bool = False,
) -> str:
    """ChatGPT, Gemini va Grok bir xil (OpenAI-uslub) API bilan ishlaydi.

    Token limiti parametrining nomi provayderga qarab farq qiladi
    (max_tokens / max_completion_tokens) — xato bersa ikkinchisi bilan qayta uriniladi.
    """
    resp = _requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            token_param: max_tokens,
            "messages": [
                {"role": "system", "content": brand.system_prompt()},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=180,
    )
    data = resp.json()
    if "error" in data:
        err = data["error"]
        msg = err.get("message", "") if isinstance(err, dict) else str(err)
        if not _retried and ("max_tokens" in msg or "max_completion_tokens" in msg):
            other = "max_tokens" if token_param == "max_completion_tokens" else "max_completion_tokens"
            return _ask_openai_compat(base_url, api_key, model, prompt, max_tokens,
                                      token_param=other, _retried=True)
        raise RuntimeError(msg or str(err))
    resp.raise_for_status()
    content = data["choices"][0]["message"].get("content") or ""
    if not content.strip():
        raise RuntimeError(
            f"{model} bo'sh javob qaytardi (javob uzunligi limiti yetmagan bo'lishi mumkin)"
        )
    return content


# nom -> (kalit nomi, so'rovchi funksiya)
PROVIDERS = {
    "claude": ("ANTHROPIC_API_KEY", _ask_claude),
    "chatgpt": (
        "OPENAI_API_KEY",
        lambda p, m: _ask_openai_compat(
            "https://api.openai.com/v1", config.OPENAI_API_KEY, config.OPENAI_MODEL, p, m,
            token_param="max_completion_tokens",
        ),
    ),
    "gemini": (
        "GEMINI_API_KEY",
        lambda p, m: _ask_openai_compat(
            "https://generativelanguage.googleapis.com/v1beta/openai",
            config.GEMINI_API_KEY, config.GEMINI_MODEL, p, m,
        ),
    ),
    "grok": (
        "GROK_API_KEY",
        lambda p, m: _ask_openai_compat(
            "https://api.x.ai/v1", config.GROK_API_KEY, config.GROK_MODEL, p, m
        ),
    ),
}


def configured_providers() -> list[str]:
    """Kaliti kiritilgan provayderlar, ustunlik tartibida."""
    return [name for name, (key, _) in PROVIDERS.items() if config.get(key)]


def _provider_order() -> list[str]:
    chosen = (config.AI_PROVIDER or "auto").strip().lower()
    available = configured_providers()
    if chosen != "auto" and chosen in PROVIDERS:
        if not config.get(PROVIDERS[chosen][0]):
            raise RuntimeError(
                f"{chosen} tanlangan, lekin API kaliti kiritilmagan. "
                "Panel -> Sozlamalar -> AI bo'limida kiriting"
            )
        # tanlangani birinchi, qolganlari zaxira sifatida
        return [chosen] + [n for n in available if n != chosen]
    if not available:
        raise RuntimeError(
            "Hech qanday AI kaliti kiritilmagan. "
            "Panel -> Sozlamalar -> AI bo'limida kamida bittasini kiriting"
        )
    return available


def _ask(prompt: str, max_tokens: int = 4000) -> str:
    errors = []
    for name in _provider_order():
        try:
            return PROVIDERS[name][1](prompt, max_tokens)
        except Exception as exc:  # noqa: BLE001
            log.warning("AI provayder %s ishlamadi: %s", name, exc)
            errors.append(f"{name}: {exc}")
    raise RuntimeError("Hech qaysi AI javob bermadi. " + " | ".join(errors))


def ask_provider(name: str, prompt: str, max_tokens: int = 4000) -> str:
    """Bitta aniq provayderdan so'rash (sozlamalarda tekshirish uchun)."""
    return PROVIDERS[name][1](prompt, max_tokens)


def _json_loads(text: str):
    # strict=False — matn ichidagi oddiy enter belgilari xato hisoblanmaydi
    return json.loads(text, strict=False)


def _salvage_truncated_array(text: str):
    """Javob oxiri kesilib qolgan bo'lsa, to'liq kelgan elementlarni qutqaradi."""
    start = text.find("[")
    if start == -1:
        return None
    depth = 0
    in_str = False
    esc = False
    last_complete = None
    for i in range(start, len(text)):
        ch = text[i]
        if esc:
            esc = False
            continue
        if in_str:
            if ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 1 and ch == "}":
                last_complete = i
            elif depth == 0:
                return None  # massiv to'liq yopilgan — muammo boshqa joyda
    if last_complete is None:
        return None
    try:
        return _json_loads(text[start : last_complete + 1] + "]")
    except json.JSONDecodeError:
        return None


def _parse_json(raw: str):
    """Model ba'zan ```json bilan o'raydi, matn qo'shadi yoki javobi kesiladi — hammasiga chidaymiz."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        return _json_loads(cleaned)
    except json.JSONDecodeError:
        pass
    match = re.search(r"[\[{].*[\]}]", cleaned, re.DOTALL)
    if match:
        try:
            return _json_loads(match.group(0))
        except json.JSONDecodeError:
            pass
    salvaged = _salvage_truncated_array(cleaned)
    if salvaged is not None:
        log.warning("AI javobi kesilgan edi — %d ta to'liq element qutqarildi", len(salvaged))
        return salvaged
    raise RuntimeError(
        "AI javobi tushunarsiz formatda keldi. Yana bir bor urinib ko'ring. "
        f"Javob boshlanishi: {cleaned[:150]!r}"
    )


PLAN_SCHEMA = """
Javobni FAQAT JSON massiv sifatida qaytaring. Hech qanday kirish so'zi, izoh yoki markdown belgisi yo'q.

Har bir element:
{
  "platform": "telegram" | "instagram" | "youtube",
  "kind": "text" | "photo" | "carousel" | "reel" | "short" | "appshot",
  "screen": "bosh" | "qarz" | "maqsad" | "hisobot" (faqat appshot uchun, aks holda null),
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
- "appshot" — ilovaning jonli skrinshoti bilan post: image_spec null, "screen" majburiy.
  Ekranni mavzuga moslang: bosh = umumiy balans/kunlik xarajat yozish, qarz = qarz mavzusi,
  maqsad = jamg'arma/orzular, hisobot = oy yakuni/tahlil. Caption'da skrinshotga ishora qiling
  ("mana shunday ko'rinadi" kabi).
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

    # Demo akkaunt ulangan bo'lsa, AI jonli skrinshotli postlarni ham rejalashtiradi
    appshot_note = ""
    if config.APP_DEMO_LOGIN and config.APP_DEMO_PASSWORD:
        appshot_note = (
            "\nHaftada 1-2 ta telegram yoki instagram posti \"appshot\" turida bo'lsin — "
            "ilova ichidan jonli skrinshot bilan. Mavzuga mos ekranni tanlang."
        )

    prompt = f"""Keyingi {days} kun uchun kontent rejasi tuzing.
Bugun: {today.strftime('%Y-%m-%d, %A')}.

Kerakli hajm:
{counts}

Mavzular bir-birini takrorlamasin va turli xil bo'lsin: hayotiy misol, sodda hisob,
xatolar ustida ish, oilada pul haqida suhbat, mavsumiy mavzu (masalan maktabga tayyorgarlik,
to'y xarajatlari, qish kommunali). Faqat 1 ta post to'g'ridan-to'g'ri ilova haqida bo'lsin.{appshot_note}

Chop etish vaqtlarini auditoriya faol paytga qo'ying: ish kunlari 08:00-09:30 yoki 20:00-22:00.

{PLAN_SCHEMA}"""

    items = _parse_json(_ask(prompt, max_tokens=16000))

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
    return _parse_json(_ask(prompt, max_tokens=6000))


def caption_for_upload(brief: str, platform: str, is_video: bool) -> dict:
    """Foydalanuvchi yuklagan rasm/video uchun post matni yozish."""
    media_word = "video" if is_video else "rasm"
    prompt = f"""Men ijtimoiy tarmoqqa o'zimning {media_word}imni joylamoqchiman.

{media_word.capitalize()} nima haqida: {brief or "aytilmagan — brendga mos umumiy matn yozing"}
Platforma: {platform}

Javobni FAQAT JSON obyekt sifatida qaytaring, boshqa hech narsa yozmang:
{{"topic": "3-5 so'zli ichki sarlavha", "caption": "postning to'liq matni", "hashtags": "#tag1 #tag2 (faqat instagram uchun 5-8 ta, boshqa platformalar uchun bo'sh qator)"}}

Qoidalar:
- telegram: 300-700 belgi, samimiy ohang
- instagram: 100-400 belgi + hashtaglar
- youtube: sarlavha sifatida topic ishlatiladi, caption video tavsifi bo'ladi (200-600 belgi)"""
    return _parse_json(_ask(prompt, max_tokens=6000))


def answer_faq(question: str) -> str:
    """Guruhdagi savolga javob. Ishonchsiz bo'lsa — odamga yo'naltiradi."""
    prompt = f"""Telegram guruhida foydalanuvchi shunday yozdi:
"{question}"

Qisqa (2-4 gap), samimiy javob bering. Agar savol ilovaning texnik nosozligi,
to'lov, shaxsiy ma'lumot yoki siz aniq bilmagan narsa haqida bo'lsa — javob o'rniga
faqat "ESKALATSIYA" so'zini qaytaring, boshqa hech narsa yozmang."""
    return _ask(prompt, max_tokens=2000).strip()
