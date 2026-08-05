"""Windows .exe uchun kirish nuqtasi (PyInstaller shu faylni yig'adi).

Oddiy foydalanuvchi uchun: SMM-Agent.exe ni ikki marta bosadi —
birinchi safar rasm chizish brauzeri yuklab olinadi, keyin panel ochiladi.
"""

import sys
from multiprocessing import freeze_support

import config  # noqa: F401  # PLAYWRIGHT_BROWSERS_PATH shu yerda doimiy papkaga o'rnatiladi


def ensure_chromium() -> None:
    """Rasm chizish brauzerini tekshiradi/yuklaydi.

    Brauzer foydalanuvchi papkasida (~/.smm-agent/browsers) turadi — dasturning
    yangi versiyasi ochilganda qayta yuklab olish kerak bo'lmaydi. `playwright
    install` bor narsani qayta yuklamaydi, shuning uchun har safar chaqirish arzon.
    """
    print()
    print("Rasm chizish brauzeri tekshirilmoqda...")
    print("(birinchi safar ~150 MB yuklab olinadi — bir martalik jarayon)")
    try:
        import image_maker

        image_maker.install_chromium()
        print("Brauzer tayyor.")
    except Exception as exc:  # noqa: BLE001
        print(f"Brauzer o'rnatilmadi ({exc}).")
        print("Panel baribir ishlayveradi, faqat rasm chizish keyinroq sozlanadi.")


if __name__ == "__main__":
    freeze_support()
    ensure_chromium()

    from main import cmd_run

    try:
        cmd_run(*sys.argv[1:])
    except Exception:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        input("\nXato yuz berdi. Yopish uchun Enter bosing...")
