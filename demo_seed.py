"""Demo akkauntni chiroyli namunaviy ma'lumotlar bilan to'ldirish.

Ilovaning Firestore bazasiga demo foydalanuvchi nomidan to'g'ridan-to'g'ri
yozadi: joriy oy uchun daromadlar, xarajatlar, oylik limit, jamg'arma maqsadi
va bitta qarz. Skrinshotlar to'liq, jonli ko'rinadi.

Belgi sifatida har bir yozuvga demo=True qo'yiladi — qayta ishga tushirilsa
eski demo yozuvlar yangilanadi, foydalanuvchi qo'lda kiritganlari tegilmaydi.
"""

import logging
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

import config

log = logging.getLogger(__name__)

PROJECT = "oila-hisobchi"
API_KEY = "AIzaSyBGXVfk0W24o9Y_Q5hntQzxhg2fz8y-IxA"  # ochiq web kaliti (ilova kodida bor)
FS = f"https://firestore.googleapis.com/v1/projects/{PROJECT}/databases/(default)/documents"
PREFIX = "oilaV7_"


# ------------------------------------------------------------ Firestore REST

def _fs_encode(v):
    if v is None:
        return {"nullValue": None}
    if isinstance(v, bool):
        return {"booleanValue": v}
    if isinstance(v, int):
        return {"integerValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, str):
        return {"stringValue": v}
    if isinstance(v, list):
        return {"arrayValue": {"values": [_fs_encode(x) for x in v]}}
    if isinstance(v, dict):
        return {"mapValue": {"fields": {k: _fs_encode(x) for k, x in v.items()}}}
    raise TypeError(f"Firestore uchun noma'lum tur: {type(v)}")


def _fs_decode(f):
    if "nullValue" in f:
        return None
    if "booleanValue" in f:
        return f["booleanValue"]
    if "integerValue" in f:
        return int(f["integerValue"])
    if "doubleValue" in f:
        return f["doubleValue"]
    if "stringValue" in f:
        return f["stringValue"]
    if "arrayValue" in f:
        return [_fs_decode(x) for x in f["arrayValue"].get("values", [])]
    if "mapValue" in f:
        return {k: _fs_decode(v) for k, v in f["mapValue"].get("fields", {}).items()}
    return f.get("timestampValue")


def _get(key: str, token: str | None = None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    resp = requests.get(f"{FS}/appdata/{PREFIX}{key}", headers=headers, timeout=30)
    if resp.status_code == 404:
        return None
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"Firestore o'qish ({key}): {data['error'].get('message')}")
    fields = data.get("fields", {})
    doc = _fs_decode({"mapValue": {"fields": fields}})
    # Hujjat konverti {v, t, _u, _o} — bizga faqat v (asl qiymat) kerak
    return doc.get("v") if isinstance(doc, dict) else doc


def _set(key: str, value, token: str, uid: str, oila_id: str | None) -> None:
    """Ilova yozadigan konvert bilan yozish: {v, t, _u, _o}."""
    doc = {"v": value, "t": int(datetime.now().timestamp() * 1000), "_u": uid}
    if oila_id:
        doc["_o"] = oila_id
    body = {"fields": {k: _fs_encode(v) for k, v in doc.items()}}
    resp = requests.patch(
        f"{FS}/appdata/{PREFIX}{key}",
        headers={"Authorization": f"Bearer {token}"},
        json=body,
        timeout=30,
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"Firestore yozish ({key}): {data['error'].get('message')}")


def _sign_in(email: str, password: str) -> tuple[str, str]:
    resp = requests.post(
        f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}",
        json={"email": email, "password": password, "returnSecureToken": True},
        timeout=30,
    )
    data = resp.json()
    if "error" in data:
        msg = data["error"].get("message", "")
        if "INVALID" in msg or "PASSWORD" in msg or "EMAIL_NOT_FOUND" in msg:
            raise RuntimeError("Demo login yoki parol noto'g'ri")
        raise RuntimeError(f"Kirish xatosi: {msg}")
    return data["idToken"], data["localId"]


def _resolve_email(login: str) -> str:
    if "@" in login:
        return login.lower()
    digits = re.sub(r"\D", "", login)[-9:]
    if len(digits) < 9:
        raise RuntimeError("Demo login telefon raqam (901234567) yoki email bo'lishi kerak")
    email = _get(f"tphone_{digits}")
    if not email:
        raise RuntimeError(
            "Bu telefon raqam ilovada topilmadi. Demo akkauntni avval ilovada "
            "ro'yxatdan o'tkazing yoki login maydoniga emailni yozing"
        )
    return str(email).lower()


# ------------------------------------------------------------ namunaviy ma'lumot

def _month_days(now: datetime) -> list[str]:
    """Oy boshidan bugungacha sanalar."""
    return [
        (now.replace(day=1) + timedelta(days=i)).strftime("%Y-%m-%d")
        for i in range((now - now.replace(day=1)).days + 1)
    ]


def _sample_data(now: datetime, uid: str):
    days = _month_days(now)
    d = lambda i: days[min(i, len(days) - 1)]  # noqa: E731
    base = int(now.timestamp() * 1000)
    n = iter(range(1, 100))

    def item(day_i, kategoriya, summa, izoh, vaqt):
        return {
            "id": base + next(n), "kategoriya": kategoriya, "summa": summa,
            "izoh": izoh, "sana": d(day_i), "vaqt": vaqt,
            "repeat": False, "uid": uid, "demo": True,
        }

    expenses = [
        item(0, "oziq", 285000, "Haftalik bozorlik", "10:15"),
        item(1, "kommunal", 320000, "Svet va gaz", "09:40"),
        item(2, "transport", 40000, "Yo'l kira", "08:05"),
        item(3, "oziq", 165000, "Supermarket", "19:20"),
        item(4, "konil", 120000, "Oilaviy kino", "18:45"),
        item(5, "sog", 95000, "Dorixona", "11:30"),
        item(6, "oziq", 240000, "Bozorlik", "10:00"),
        item(7, "kiyim", 350000, "Bolaga kiyim", "16:10"),
        item(8, "transport", 45000, "Taksi", "13:25"),
        item(9, "talim", 400000, "O'quv kursi", "09:00"),
        item(10, "oziq", 190000, "Supermarket", "18:30"),
        item(11, "hadya", 150000, "To'yga sovg'a", "17:00"),
        item(12, "kommunal", 85000, "Internet", "12:15"),
        item(13, "oziq", 260000, "Haftalik bozorlik", "10:45"),
        item(14, "konil", 80000, "Muzqaymoq va park", "16:50"),
        item(15, "transport", 38000, "Yo'l kira", "08:15"),
        item(16, "oziq", 175000, "Non va sut", "19:05"),
        item(17, "boshqa", 60000, "Uy-ro'zg'or", "14:30"),
    ]

    incomes = [
        {"id": base - 2, "tur": "oylik", "summa": 6500000, "izoh": "Oylik maosh",
         "sana": d(0), "vaqt": "09:00", "uid": uid, "demo": True},
        {"id": base - 1, "tur": "qoshimcha", "summa": 1400000, "izoh": "Qo'shimcha ish",
         "sana": d(9), "vaqt": "20:00", "uid": uid, "demo": True},
    ]

    goal = {
        "id": base, "ism": "Oilaviy safar", "maqsad": 15000000, "jamg": 6200000,
        "rang": "#10b981", "createdAt": d(0), "uid": uid, "status": "active",
        "shared": True, "type": "family", "contribs": [], "lastContrib": None,
        "demo": True,
    }

    debt = {
        "id": base + 500, "uid": uid, "tur": "bergan", "kim": "Hamkasb",
        "summa": 1000000, "izoh": "Oy oxirigacha", "sana": d(2),
        "qaytSana": (now + timedelta(days=20)).strftime("%Y-%m-%d"),
        "paid": False, "paidSana": "", "demo": True,
    }

    limits = {"oziq": 2500000, "transport": 600000, "kommunal": 900000,
              "konil": 500000, "kiyim": 800000}

    return expenses, incomes, goal, debt, limits


def _merge_demo(existing: list | None, fresh: list) -> list:
    """Eski demo yozuvlarni yangilari bilan almashtiradi, qo'lda kiritilganlarga tegmaydi."""
    kept = [x for x in (existing or []) if not (isinstance(x, dict) and x.get("demo"))]
    return fresh + kept


def seed() -> str:
    login = (config.APP_DEMO_LOGIN or "").strip()
    password = config.APP_DEMO_PASSWORD
    if not (login and password):
        raise RuntimeError("Avval demo akkaunt login va parolini kiriting")

    email = _resolve_email(login)
    token, uid = _sign_in(email, password)

    user = _get(f"user_{uid}", token)
    if not user:
        raise RuntimeError("Foydalanuvchi profili topilmadi — akkaunt ilovada ro'yxatdan o'tganmi?")
    oila_id = user.get("oilaId")
    if not oila_id:
        raise RuntimeError("Akkauntda oila topilmadi")

    now = datetime.now(ZoneInfo(config.TIMEZONE))
    expenses, incomes, goal, debt, limits = _sample_data(now, uid)

    _set(f"x_{oila_id}_{uid}", _merge_demo(_get(f"x_{oila_id}_{uid}", token), expenses),
         token, uid, oila_id)
    _set(f"d_{oila_id}_{uid}", _merge_demo(_get(f"d_{oila_id}_{uid}", token), incomes),
         token, uid, oila_id)
    _set(f"maq_{oila_id}", _merge_demo(_get(f"maq_{oila_id}", token), [goal]),
         token, uid, oila_id)
    _set(f"qarz_{oila_id}", _merge_demo(_get(f"qarz_{oila_id}", token), [debt]),
         token, uid, oila_id)

    # Oylik byudjet va kategoriya limitlari — oila hujjatida turadi.
    # Mavjud maydonlarni saqlab, faqat keraklilarini yangilaymiz.
    for key in (f"oila_{oila_id}", f"fam_{oila_id}"):
        doc = _get(key, token)
        if doc:
            doc["budjet"] = 6000000
            doc["katLimits"] = limits
            doc["budjetTuned"] = True
            doc["trialWelcomeSeen"] = True
            _set(key, doc, token, uid, oila_id)

    return (
        f"{len(expenses)} ta xarajat, {len(incomes)} ta daromad, "
        "1 jamg'arma maqsadi, 1 qarz va oylik limitlar kiritildi"
    )
