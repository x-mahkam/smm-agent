#!/usr/bin/env bash
# SMM agent — ishga tushirish
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
    echo "Avval ./install.sh ni ishga tushiring."
    exit 1
fi

source .venv/bin/activate
echo "SMM agent ishga tushyapti... Panel brauzerda o'zi ochiladi."
echo "To'xtatish: Ctrl+C"
python main.py run
