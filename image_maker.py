"""image_spec -> PNG. HTML shablonni brauzerda ochib skrinshot oladi.

Nega AI rasm generatori emas: shablon usuli har doim bir xil brend uslubini beradi,
matn xatosiz chiqadi va bepul.

Talab: pip install playwright && playwright install chromium
"""

import json
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import brand
import config

TEMPLATE = config.TEMPLATE_DIR / "post.html"
WIDTH, HEIGHT = 1080, 1350  # Instagram 4:5


def install_chromium() -> None:
    """Rasm chizish brauzerini yuklab oladi (bor bo'lsa tez o'tib ketadi)."""
    import sys

    from playwright.__main__ import main as pw_main

    old_argv = sys.argv
    sys.argv = ["playwright", "install", "chromium"]
    try:
        pw_main()
    except SystemExit:
        pass
    finally:
        sys.argv = old_argv


def _launch(p):
    """Brauzer topilmasa (masalan dastur yangi papkaga ko'chirilgan) o'zi o'rnatib oladi."""
    try:
        return p.chromium.launch()
    except Exception:  # noqa: BLE001
        install_chromium()
        return p.chromium.launch()


def render(image_spec: dict, filename: str | None = None) -> str:
    """PNG yaratadi va lokal yo'lini qaytaradi."""
    from playwright.sync_api import sync_playwright

    stamp = datetime.now(ZoneInfo(config.TIMEZONE)).strftime("%d.%m.%Y")
    data = {
        "brand": brand.PRODUCT["name"],
        "stamp": stamp,
        "headline": image_spec.get("headline", ""),
        "lines": image_spec.get("lines", []),
        "footnote": image_spec.get("footnote", "") or "",
        "cta": brand.PRODUCT["link"].replace("https://", "").replace("http://", ""),
    }

    out = config.MEDIA_DIR / (filename or f"post_{uuid.uuid4().hex[:10]}.png")

    with sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.add_init_script(f"window.__POST_DATA__ = {json.dumps(data, ensure_ascii=False)};")
        page.goto(TEMPLATE.as_uri())
        page.wait_for_timeout(1200)  # shriftlar yuklanishi uchun
        page.screenshot(path=str(out))
        browser.close()

    return str(out)


def render_carousel(specs: list[dict]) -> list[str]:
    """Instagram karusel uchun bir nechta rasm."""
    return [render(spec) for spec in specs]


def public_url(local_path: str) -> str:
    """Instagram media'ni faqat ochiq URL orqali oladi."""
    if not config.MEDIA_BASE_URL:
        raise RuntimeError(
            "Instagram uchun MEDIA_BASE_URL kerak. media/ papkasini internetga chiqaring."
        )
    return f"{config.MEDIA_BASE_URL}/{Path(local_path).name}"
