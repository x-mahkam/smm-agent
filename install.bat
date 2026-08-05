@echo off
chcp 65001 >nul
title SMM agent - o'rnatish
cd /d "%~dp0"

echo ============================================
echo   SMM agent - o'rnatish boshlandi
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [XATO] Python topilmadi.
    echo Python 3.11 yoki yangirog'ini o'rnating: https://www.python.org/downloads/
    echo O'rnatishda "Add Python to PATH" katagini belgilashni unutmang!
    pause
    exit /b 1
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo [XATO] Python versiyasi eski. 3.11 yoki yangirog'i kerak.
    pause
    exit /b 1
)

echo [1/4] Virtual muhit yaratilyapti...
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat

echo [2/4] Kutubxonalar o'rnatilyapti (bir necha daqiqa olishi mumkin)...
python -m pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [XATO] Kutubxonalar o'rnatilmadi. Internetni tekshirib qayta urinib ko'ring.
    pause
    exit /b 1
)

echo [3/4] Rasm chizish uchun brauzer yuklab olinyapti...
python -m playwright install chromium

echo [4/4] Baza tayyorlanyapti...
python main.py init

echo.
echo ============================================
echo   Tayyor! Endi start.bat ni ishga tushiring.
echo   Kalitlarni panel ichidagi "Sozlamalar"
echo   bo'limida kiritasiz - .env shart emas.
echo ============================================
pause
