"""Oila Hisobchi web ilovasidan post uchun jonli skrinshot olish.

Ilova sahifalari URL orqali ochilmaydi (hammasi bitta manzilda) — dastur
telefon raqam bilan kiradi va pastki menyu tugmalarini bosib kerakli
ekranga o'tadi, keyin suratga oladi.
"""

import logging
import re
import uuid

import config

log = logging.getLogger(__name__)

# Telefon ko'rinishida, 4:5 nisbatda (432x540 * 2.5 = 1080x1350) —
# Instagram ham, Telegram ham shu o'lchamni yaxshi qabul qiladi
VIEWPORT = {"width": 432, "height": 540}
SCALE = 2.5

# Ekran nomi -> pastki menyudagi tugma (None = kirgandan keyingi bosh sahifa)
SCREENS = {
    "bosh": {"label": "Bosh sahifa", "nav": None},
    "qarz": {"label": "Qarzlar", "nav": "#tour-nav-qarz"},
    "maqsad": {"label": "Maqsadlar", "nav": "#tour-nav-maqsad"},
    "hisobot": {"label": "Hisobot", "nav": "#tour-nav-hisobot"},
}

# Onboarding, tur va til — skrinshotga xalaqit bermasligi uchun oldindan o'chiramiz
INIT_SCRIPT = """
localStorage.setItem('oilaV7Onb', '1');
localStorage.setItem('oilaV7Tour', '1');
localStorage.setItem('oilaV7_returning', '1');
localStorage.setItem('i18nextLng', 'uz');
localStorage.setItem('oilaV7L', 'uz');
localStorage.setItem('oilaV7_lg', 'uz');
"""


def capture(screen: str | None = None) -> str:
    """Bitta ekranni suratga oladi, PNG yo'lini qaytaradi."""
    screen = screen or config.APP_SHOT_SCREEN or "bosh"
    if screen not in SCREENS:
        screen = "bosh"
    return capture_many([screen])[0][1]


def capture_many(screens: list[str]) -> list[tuple[str, str]]:
    """Bir kirishda bir nechta ekranni suratga oladi. [(ekran, png_yo'li), ...]"""
    from playwright.sync_api import sync_playwright

    import image_maker

    url = (config.APP_WEB_URL or "").strip()
    if not url:
        raise RuntimeError("Ilova manzili kiritilmagan. Sozlamalar -> Ilova skrinshoti")
    settle_ms = int(float(config.APP_SHOT_WAIT or 3) * 1000)

    results: list[tuple[str, str]] = []
    with sync_playwright() as p:
        browser = image_maker._launch(p)
        context = browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=SCALE,
            is_mobile=True,
            has_touch=True,
            locale="uz-UZ",
            reduced_motion="reduce",
        )
        try:
            context.add_init_script(INIT_SCRIPT)
            page = context.new_page()
            page.goto(url, wait_until="load", timeout=60_000)
            page.wait_for_timeout(2_500)  # boot splash

            if not page.locator("#tour-nav-bosh").count():
                _login(page)
            _dismiss_overlays(page)

            for screen in screens:
                nav = SCREENS.get(screen, SCREENS["bosh"])["nav"] or "#tour-nav-bosh"
                if not _click_nav(page, nav):
                    _explain_missing_nav(page, screen)
                page.wait_for_timeout(settle_ms)
                _dismiss_overlays(page)
                out = config.MEDIA_DIR / f"appshot-{screen}-{uuid.uuid4().hex[:8]}.png"
                page.screenshot(path=str(out))
                results.append((screen, str(out)))
        finally:
            context.close()
            browser.close()
    return results


def _login(page) -> None:
    login = (config.APP_DEMO_LOGIN or "").strip()
    secret = config.APP_DEMO_PASSWORD
    if not (login and secret):
        raise RuntimeError(
            "Demo akkaunt kiritilmagan. Sozlamalar -> Ilova skrinshoti bo'limida "
            "telefon raqam va parolni yozing"
        )

    # Ilova telefonning oxirgi 9 raqami bilan kiradi
    digits = re.sub(r"\D", "", login)[-9:]
    if len(digits) < 9:
        raise RuntimeError("Demo login telefon raqam bo'lishi kerak, masalan: 901234567")

    phone = page.wait_for_selector('input[placeholder="90 123 45 67"]', timeout=30_000)
    phone.fill(digits)
    page.fill('input[type="password"]', secret)

    # Diqqat: sahifada "kirish" so'zli BIR NECHTA tugma bor — bo'lim (tab) tugmasi,
    # asosiy yuborish tugmasi va "Google bilan kirish". exact=True bo'lmasa
    # "Google bilan kirish" ham mos keladi va noto'g'ri tugma bosiladi!
    for name in ("Kirish", "Login", "Войти"):
        btn = page.get_by_role("button", name=name, exact=True)
        if btn.count():
            btn.last.click()  # tab emas, pastdagi asosiy tugma (DOM'da keyin turadi)
            break
    else:
        raise RuntimeError("Kirish tugmasi topilmadi — ilova interfeysi o'zgargan bo'lishi mumkin")

    # Bosish o'tdimi? Tugma "Kuting..." holatiga o'tishi kerak. O'tmagan bo'lsa
    # (ba'zan birinchi bosish animatsiya ustiga tushadi) yana bir marta bosamiz.
    page.wait_for_timeout(1_500)
    body_now = _page_text(page)
    if "Kuting" not in body_now and "wait" not in body_now.lower() and not page.locator("#tour-nav-bosh").count():
        import contextlib

        with contextlib.suppress(Exception):
            page.get_by_role("button", name="Kirish", exact=True).last.click(timeout=2_000)

    # Kirishni kutamiz. Birinchi kirishda PIN o'rnatish oynasi butun ekranni
    # egallab, pastki menyu umuman chizilmaydi — shuning uchun kutish davomida
    # chiqqan oynalarni yopib boramiz.
    for _ in range(60):
        if page.locator("#tour-nav-bosh").count():
            return
        _dismiss_overlays(page)
        page.wait_for_timeout(1_000)

    # Muvaffaqiyatsiz — tashxis uchun ekranni saqlab, nima ko'rinayotganini aytamiz
    snippet = ""
    try:
        page.screenshot(path=str(config.MEDIA_DIR / "appshot-xato.png"))
        snippet = _page_text(page)[:200]
    except Exception:  # noqa: BLE001
        pass
    raise RuntimeError(
        "Login o'tmadi. O'sha paytda ekranda: «" + snippet + "». "
        "Ekran rasmi: brauzerda http://127.0.0.1:8000/media/appshot-xato.png deb oching "
        "va shu rasmni yuboring"
    )


def _click_nav(page, selector: str) -> bool:
    """Pastki menyu tugmasini JS orqali bosadi (sig'magan/yopilgan bo'lsa ham).

    Tugma darrov chiqmasa 15 soniyagacha kutadi, orada ustki oynalarni yopadi.
    """
    for _ in range(15):
        clicked = page.evaluate(
            "(s) => { const el = document.querySelector(s); if (el) { el.click(); return true; } return false; }",
            selector,
        )
        if clicked:
            return True
        _dismiss_overlays(page)
        page.wait_for_timeout(1_000)
    return False


def _explain_missing_nav(page, screen: str) -> None:
    """Tugma topilmasa — sababi ko'rinadigan aniq xato."""
    import contextlib

    ids = []
    with contextlib.suppress(Exception):
        ids = page.evaluate(
            "() => [...document.querySelectorAll('[id^=tour-nav-]')].map(e => e.id.replace('tour-nav-',''))"
        )
    with contextlib.suppress(Exception):
        page.screenshot(path=str(config.MEDIA_DIR / "appshot-xato.png"))

    label = SCREENS.get(screen, {}).get("label", screen)
    if "vazifa" in ids or "bilim" in ids:
        raise RuntimeError(
            f"'{label}' bo'limi topilmadi — kiritilgan demo akkaunt BOLA (kid) akkaunti "
            "ko'rinadi (bola menyusida Hisobot/Qarz bo'lmaydi). Sozlamalarga kattalar "
            "akkauntining telefon raqamini kiriting"
        )
    raise RuntimeError(
        f"'{label}' bo'limi menyudan topilmadi. Menyuda borlari: {', '.join(ids) or 'hech narsa'}. "
        "Ekran rasmi: http://127.0.0.1:8000/media/appshot-xato.png"
    )


def _page_text(page) -> str:
    try:
        return " | ".join(s.strip() for s in page.inner_text("body").split("\n") if s.strip())
    except Exception:  # noqa: BLE001
        return ""


# Tugma ekranga sig'magan bo'lsa ham bosiladi (PIN oynasining "O'tkazib yuborish"
# tugmasi 4:5 oynada pastga sig'may qoladi — oddiy bosish unga yetmaydi)
_DISMISS_JS = """(texts) => {
  for (const t of texts) {
    const btn = [...document.querySelectorAll('button')]
      .find(b => b.textContent.trim() === t && !b.disabled);
    if (btn) { btn.click(); return t; }
  }
  return null;
}"""


def _dismiss_overlays(page) -> None:
    """PIN taklifi, trial oynasi kabi ustki oynalarni yopadi."""
    import contextlib

    with contextlib.suppress(Exception):
        clicked = page.evaluate(_DISMISS_JS, ["O'tkazib yuborish", "Keyinroq", "Yopish", "Skip", "Пропустить"])
        if clicked:
            log.info("Ustki oyna yopildi: %s", clicked)
            page.wait_for_timeout(500)
