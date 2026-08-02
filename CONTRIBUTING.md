# Ishtirok etish

## Lokal muhit

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt ruff
playwright install chromium
cp .env.example .env
python main.py init
```

`.env` da `DRY_RUN=true` qo'ying — hech narsa jonli joylanmaydi.

## Kodni tekshirish

```bash
ruff check .
python -m compileall -q .
```

## Qaerga nima yoziladi

- Yangi platforma qo'shish → `platforms/` ga adapter yozing, `platforms/__init__.py` dagi
  `PUBLISHERS` lug'atiga qo'shing. Adapter `publish(post) -> str` qaytarsin.
- Kontent ohangi va brend → faqat `brand.py`
- Rasm dizayni → faqat `templates/post.html`
- Haftalik kvota → `planner.py` dagi `WEEKLY_QUOTA`

## Muhim

Hech qachon `.env`, `client_secret.json`, `data/youtube_token.json` fayllarini
commit qilmang. Pull request'da real token bo'lsa, CI dagi secret-scan uni ushlaydi.
