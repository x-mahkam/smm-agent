@echo off
chcp 65001 >nul
title SMM agent
cd /d "%~dp0"

if not exist .venv (
    echo Avval install.bat ni ishga tushiring.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
echo SMM agent ishga tushyapti... Panel brauzerda o'zi ochiladi.
echo To'xtatish uchun shu oynada Ctrl+C bosing yoki oynani yoping.
python main.py run
pause
