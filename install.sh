#!/usr/bin/env bash
# SMM agent — Linux/macOS uchun o'rnatish skripti
set -e
cd "$(dirname "$0")"

echo "============================================"
echo "  SMM agent — o'rnatish boshlandi"
echo "============================================"

PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "[XATO] python3 topilmadi. Python 3.11+ o'rnating."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || { echo "[XATO] Python versiyasi eski. 3.11+ kerak."; exit 1; }

echo "[1/4] Virtual muhit yaratilyapti..."
[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate

echo "[2/4] Kutubxonalar o'rnatilyapti (bir necha daqiqa olishi mumkin)..."
pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet

echo "[3/4] Rasm chizish uchun brauzer yuklab olinyapti..."
python -m playwright install chromium

echo "[4/4] Baza tayyorlanyapti..."
python main.py init

echo
echo "============================================"
echo "  Tayyor! Ishga tushirish:  ./start.sh"
echo "  Kalitlarni panel ichidagi 'Sozlamalar'"
echo "  bo'limida kiritasiz — .env shart emas."
echo "============================================"
