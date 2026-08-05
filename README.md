# SMM agent — Oila Hisobchi

Telegram, Instagram va YouTube kanallarini bitta joydan boshqaradigan AI agent.

Ishlash tartibi: AI haftalik reja tuzadi → matn va rasmni tayyorlaydi →
sizga Telegramda tasdiqqa yuboradi → siz tugma bosasiz → belgilangan vaqtda o'zi joylaydi.

Sizdan kuniga 3-5 daqiqa ketadi.

---

## 0. GitHub'ga joylash

Repozitoriy tayyor — birinchi commit qilingan, `.env` va kalitlar `.gitignore` da.
GitHub'da bo'sh repo yarating (README qo'shmang), keyin:

```bash
git remote add origin git@github.com:FOYDALANUVCHI/smm-agent.git
git push -u origin main
```

Repo **private** bo'lgani ma'qul: `brand.py` da mahsulot strategiyangiz turadi.

## 1. O'rnatish (kompyuteringizda)

Talab: [Python 3.11+](https://www.python.org/downloads/) (Windows'da o'rnatishda
**"Add Python to PATH"** katagini belgilang).

**Windows:**
1. Loyihani yuklab oling (Code → Download ZIP) va ochib qo'ying
2. `install.bat` ni ikki marta bosing — hammasini o'zi o'rnatadi
3. `start.bat` ni bosing — panel brauzerda o'zi ochiladi

**Linux / macOS:**

```bash
git clone git@github.com:FOYDALANUVCHI/smm-agent.git && cd smm-agent
./install.sh
./start.sh
```

Panel **http://127.0.0.1:8000** da ochiladi. Faqat sizning kompyuteringizda
ishlaydi, tashqaridan kirib bo'lmaydi.

## 2. Platformalarni ulash — panel ichida

`.env` faylni to'ldirish **shart emas**. Paneldagi **⚙ Sozlamalar** tugmasini
bosing — barcha kalitlar shu yerda kiritiladi va bazada saqlanadi:

- **AI (Claude)** — API kalitni kiriting, "Tekshirish" bilan sinang
- **Telegram** — bot token va kanalni kiriting, "Tekshirish" bot va obunachilarni ko'rsatadi
- **Instagram** — user id va access token, "Tekshirish" akkauntni ko'rsatadi
- **YouTube** — `client_secret.json` ichini qo'yib, "Google orqali ulash" tugmasini
  bosasiz, brauzerda Google akkauntga ruxsat berasiz — tayyor
- **Ish rejimi** — sinov/jonli rejim, vaqt mintaqasi

Kiritilgan kalit darhol kuchga kiradi — qayta ishga tushirish kerak emas.
(.env fayli ham ishlashda davom etadi: bazada topilmagan kalit .env dan o'qiladi.)

## 2a. Kalitlarni qayerdan olish

### Telegram (10 daqiqa)
1. [@BotFather](https://t.me/BotFather) ga `/newbot` yozing → `TELEGRAM_BOT_TOKEN`
2. Botni kanalingizga **admin** qilib qo'shing, "Post joylash" huquqini bering
3. `TELEGRAM_CHANNEL_ID` — `@kanalnomi` yoki `-100...` ko'rinishida
4. [@userinfobot](https://t.me/userinfobot) ga yozing → `ADMIN_CHAT_ID`
5. Guruh uchun: botni guruhga qo'shing, Privacy Mode'ni BotFather orqali o'chiring

### Instagram (2-4 hafta, shuning uchun BUGUN boshlang)
1. Instagram akkauntni Professional (Business) ga o'tkazing
2. Uni Facebook Page'ga bog'lang
3. [developers.facebook.com](https://developers.facebook.com) da app yarating
4. `instagram_basic` va `instagram_business_content_publish` ruxsatlarini so'rang
5. App Review'dan o'ting (odatda 2-4 hafta)
6. Long-lived token oling → `IG_ACCESS_TOKEN`, `IG_USER_ID`

> **Muhim:** Instagram media'ni faqat ochiq URL orqali qabul qiladi. `media/` papkasini
> nginx yoki Caddy bilan internetga chiqaring va manzilini `MEDIA_BASE_URL` ga yozing.
> Bunisiz Instagram qismi ishlamaydi.

### YouTube (30 daqiqa)
1. Google Cloud Console → yangi loyiha → YouTube Data API v3 ni yoqing
2. OAuth client (Desktop app) yarating, `client_secret.json` ni yuklab oling
3. Panel → Sozlamalar → YouTube: fayl ichini qo'yib, "Google orqali ulash" bosing
   (yoki terminalda `python main.py youtube-auth`)

Kvota: kuniga 10 000 birlik, bitta yuklash 1600 → **kuniga taxminan 6 ta video**.

## 3. Brendni sozlash

`brand.py` — loyihadagi eng muhim fayl. Kontent sifati to'g'ridan-to'g'ri shu matnga bog'liq.
Ilova nomi, funksiyalar ro'yxati, ohang, taqiqlangan iboralar — hammasi shu yerda.
Boshqa kodga tegmasdan brendni butunlay o'zgartira olasiz.

`FEATURES` ro'yxatiga faqat **haqiqatan mavjud** funksiyalarni yozing — AI o'zidan
imkoniyat "o'ylab topmasligi" uchun.

## 4. Boshqaruv paneli

```bash
python main.py run
```

Brauzerda **http://127.0.0.1:8000** ni oching. Panel faqat sizning kompyuteringizda
ishlaydi, tashqaridan kirib bo'lmaydi.

Panelda nima bor:

- **Yuqorida statistika** — tasdiq kutayotgan postlar, rejadagi postlar soni,
  oxirgi 30 kunda joylanganlar, Telegram obunachilar soni
- **Kalendar** — keyingi 7 kunda qaysi kunga nechta post rejalashtirilgani
- **Chapda navbat** — uchta bo'lim: tasdiq kutyapti, navbatda, tarix
- **O'ngda tafsilot** — post matnini to'g'ridan-to'g'ri tahrirlaysiz, rasmni ko'rasiz,
  chop etish vaqtini o'zgartirasiz

Har bir post ustida qiladigan amallar:

| Tugma | Nima qiladi |
|---|---|
| Saqlash va tasdiqlash | Tahrirni saqlaydi va navbatga qo'yadi |
| Faqat saqlash | Tahrirni saqlaydi, tasdiqlamaydi |
| Hozir joylash | Vaqtini kutmasdan darrov joylaydi |
| Rad etish | Postni o'chiradi |
| Qayta yozdirish | AI ga izoh berasiz, u matnni va rasmni qayta yaratadi |

`Yangi reja tuzish` tugmasi AI ga haftalik reja tuzdiradi — 30-60 soniya oladi.

Telegram boti ham parallel ishlaydi: uydan uzoqda bo'lganingizda telefondan
tasdiqlashingiz mumkin. Ikkalasi bitta bazaga yozadi.

Faqat panelni ochish (rejalashtiruvchisiz, hech narsa joylanmaydi):

```bash
python main.py web
```

## 5. Ishga tushirish

Avval sinov rejimida (Sozlamalar → Ish rejimi → "Sinov" — standart shu):

```bash
python main.py plan       # haftalik reja tuzish
python main.py queue      # nima rejalashtirilganini ko'rish
python main.py preview 1  # 1-postning rasmini chizib ko'rish
```

Hammasi yoqsa Sozlamalarda "Jonli" rejimga o'tkazing va doimiy ishga tushiring:

```bash
python main.py run
```

Serverda uzluksiz ishlashi uchun systemd:

```ini
# /etc/systemd/system/smm-agent.service
[Unit]
Description=SMM agent
After=network.target

[Service]
WorkingDirectory=/opt/smm-agent
ExecStart=/opt/smm-agent/.venv/bin/python main.py run
Restart=always
RestartSec=10
User=www-data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now smm-agent
journalctl -u smm-agent -f
```

## 6. Kundalik ishlatish

Post vaqtidan 3 soat oldin bot sizga Telegramda draft yuboradi:

- **✅ Tasdiqlash** — navbatga qo'yiladi, vaqti kelganda o'zi joylanadi
- **✏️ Qayta yozish** — izohingizni yozasiz ("qisqaroq qil", "raqam qo'sh"), AI qayta yozadi
- **❌ Rad etish** — o'chiriladi

Botga yozadigan buyruqlar:
- `/navbat` — kutayotgan postlar
- `/reja` — yangi haftalik reja tuzish

## 7. Video qismi

Video eng ko'p qo'l mehnati talab qiladigan joy. Amaliy usul:

1. Ilovangiz ekranidan 5-6 ta qisqa yozuv oling (byudjet qo'shish, hisobot ko'rish)
2. AI ssenariy va ovoz matnini yozadi (`video_script` maydonida keladi)
3. `ffmpeg` bilan matn va musiqa qo'shasiz
4. Tayyor faylni biriktirasiz:

```bash
python main.py attach 12 media/reel_12.mp4
```

Bitta 20-30 soniyalik vertikal video (1080×1920) uchalasiga ham ketadi:
Instagram Reels, YouTube Shorts, Telegram.

## 8. Fayllar

| Fayl | Vazifasi |
|---|---|
| `brand.py` | Brend konteksti — eng ko'p tahrirlaydiganingiz |
| `planner.py` | Haftalik reja, platformalar bo'yicha kvota |
| `ai_writer.py` | Claude API bilan matn yaratish va qayta yozish |
| `image_maker.py` | HTML shablonni PNG rasmga aylantirish |
| `templates/post.html` | Rasm dizayni — ranglar va shriftlar shu yerda |
| `approval_bot.py` | Telegram tasdiqlash boti va guruh FAQ javoblari |
| `publisher.py` | Vaqti kelgan postlarni joylash |
| `platforms/` | Har bir tarmoq uchun alohida adapter |
| `webapp.py` | Boshqaruv paneli backendi (FastAPI) |
| `static/index.html` | Panel interfeysi |
| `db.py` | SQLite post navbati |

## 9. Cheklovlar

- **Facebook guruhlari** — Meta 2024-yil aprelida Groups API'ni butunlay o'chirgan.
  Guruhga avtomatik post joylash **texnik jihatdan imkonsiz**, faqat qo'lda.
- **Instagram** — 24 soatda 100 ta post. Karusel bitta hisoblanadi.
- **YouTube** — kuniga ~6 ta yuklash.
- **Telegram** — amalda cheklov yo'q, lekin kuniga 3 tadan ko'p post obunachini charchatadi.

## 10. Xavfsizlik

- Kalitlar `data/smm.db` bazasida saqlanadi — `data/`, `.env` va `client_secret.json`
  hech qachon git'ga tushmasin (`.gitignore` da bor)
- Instagram tokeni 60 kunda tugaydi — yangilashni eslatib qo'ying
- Sinov rejimida sinamasdan turib jonli rejimga o'tmang
