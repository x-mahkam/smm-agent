"""Windows .exe uchun kirish nuqtasi (PyInstaller shu faylni yig'adi).

Oddiy foydalanuvchi uchun: SMM-Agent.exe ni ikki marta bosadi —
birinchi safar rasm chizish brauzeri yuklab olinadi, keyin panel ochiladi.
"""

import sys
from multiprocessing import freeze_support
from pathlib import Path


def ensure_chromium() -> None:
    """Rasm chizish uchun Chromium borligini tekshiradi, yo'q bo'lsa yuklab oladi."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            if Path(p.chromium.executable_path).exists():
                return
    except Exception:  # noqa: BLE001
        pass

    print()
    print("Birinchi ishga tushirish: rasm chizish uchun brauzer yuklab olinmoqda (~150 MB).")
    print("Bu bir martalik jarayon, bir necha daqiqa sabr qiling...")
    try:
        from playwright.__main__ import main as pw_main

        old_argv = sys.argv
        sys.argv = ["playwright", "install", "chromium"]
        try:
            pw_main()
        except SystemExit:
            pass
        finally:
            sys.argv = old_argv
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
