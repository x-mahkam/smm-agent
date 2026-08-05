"""Ilovaning web versiyasidan post uchun jonli skrinshot olish.

Dastur ilova sahifasini telefon o'lchamidagi brauzerda ochadi, login so'ralsa
demo akkaunt bilan o'zi kiradi va suratga oladi. Kirish sessiyasi saqlanadi —
har safar qaytadan login qilinmaydi.
"""

import logging
import uuid

import config

log = logging.getLogger(__name__)

# Telefon ko'rinishida, 4:5 nisbatda (432x540 * 2.5 = 1080x1350) —
# Instagram ham, Telegram ham shu o'lchamni yaxshi qabul qiladi
VIEWPORT = {"width": 432, "height": 540}
SCALE = 2.5


def capture(path: str | None = None) -> str:
    """Skrinshot oladi va PNG faylning lokal yo'lini qaytaradi."""
    from playwright.sync_api import sync_playwright

    import image_maker

    url = (config.APP_WEB_URL or "").strip()
    if not url:
        raise RuntimeError("Ilova manzili kiritilmagan. Sozlamalar -> Ilova skrinshoti")
    rel = (path if path is not None else (config.APP_SHOT_PATH or "")).strip()
    target = url.rstrip("/") + ("/" + rel.lstrip("/") if rel else "")
    wait_ms = int(float(config.APP_SHOT_WAIT or 6) * 1000)
    state_file = config.DATA_DIR / "appshot_state.json"
    out = config.MEDIA_DIR / f"appshot-{uuid.uuid4().hex[:10]}.png"

    with sync_playwright() as p:
        browser = image_maker._launch(p)
        ctx_args: dict = {
            "viewport": VIEWPORT,
            "device_scale_factor": SCALE,
            "is_mobile": True,
            "has_touch": True,
        }
        if state_file.exists():
            ctx_args["storage_state"] = str(state_file)
        context = browser.new_context(**ctx_args)
        try:
            page = context.new_page()
            page.goto(target, wait_until="load", timeout=60_000)
            page.wait_for_timeout(wait_ms)
            _maybe_login(page, wait_ms)
            context.storage_state(path=str(state_file))
            page.screenshot(path=str(out))
        finally:
            context.close()
            browser.close()
    return str(out)


def _maybe_login(page, wait_ms: int) -> None:
    """Sahifada parol maydoni ko'rinsa — demo akkaunt bilan kiradi."""
    pw_field = page.query_selector("input[type=password]")
    if not pw_field or not pw_field.is_visible():
        return

    login = config.APP_DEMO_LOGIN
    secret = config.APP_DEMO_PASSWORD
    if not (login and secret):
        raise RuntimeError(
            "Sahifa login so'rayapti, lekin demo akkaunt kiritilmagan. "
            "Sozlamalar -> Ilova skrinshoti bo'limida login/parolni yozing"
        )

    for sel in ("input[type=email]", "input[type=tel]", "input[type=text]"):
        field = page.query_selector(sel)
        if field and field.is_visible():
            field.fill(login)
            break
    pw_field.fill(secret)

    button = page.query_selector("button[type=submit]") or page.query_selector("form button")
    if button and button.is_visible():
        button.click()
    else:
        pw_field.press("Enter")
    page.wait_for_timeout(wait_ms)

    if (still := page.query_selector("input[type=password]")) and still.is_visible():
        raise RuntimeError("Login o'tmadi — demo login/parolni tekshiring")
