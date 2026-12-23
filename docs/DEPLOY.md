# Serverga qo'yish, zaxira va yangilash

Docker kerak emas. Bitta server yetadi: PostgreSQL, sayt (8000-port, faqat ichkarida) va HTTPS uchun Caddy.
O'lchov (sinov serveri, 4 yadro): 100 000 hodisa va 60 000 davomat yozuvida asosiy sahifalar so'rovi 13–145 ms, 200 xodimlik ish haqi 0,2 s.

## Ubuntu / Debian

```bash
sudo apt install python3-venv postgresql caddy
```

```bash
sudo useradd --system --create-home --home-dir /var/lib/aqillik aqillik && sudo mkdir -p /opt/aqillik-hr /var/lib/aqillik/storage && sudo chown -R aqillik: /var/lib/aqillik
```

Arxivni `/opt/aqillik-hr` ichiga oching. README'dagi baza va backend qadamlarini bajaring. `backend/.env`:

```
DATABASE_URL=postgresql+psycopg://aqillik:PAROL@127.0.0.1:5432/aqillik
ENVIRONMENT=production
PUBLIC_URL=https://hr.kompaniya.uz
ALLOWED_HOSTS=hr.kompaniya.uz,127.0.0.1
STORAGE_DIR=/var/lib/aqillik/storage
BIOMETRIC_KEY=...
```

```bash
sudo chown root:aqillik /opt/aqillik-hr/backend/.env && sudo chmod 640 /opt/aqillik-hr/backend/.env
```

`deploy/Caddyfile`da domenni almashtirib, `/etc/caddy/Caddyfile`ga qo'ying. Keyin:

```bash
sudo cp /opt/aqillik-hr/deploy/aqillik.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now aqillik && sudo systemctl reload caddy
```

```bash
curl -fsS https://hr.kompaniya.uz/api/health
```

`{"status":"ok"}` chiqishi kerak. Jurnal: `journalctl -u aqillik -f`. Bot va kamera uchun `aqillik-bot.service`, `aqillik-kamera.service` (papka: `/opt/aqillik-bot`, egasi `aqillik`: `sudo chown -R aqillik: /opt/aqillik-bot`).

Faqat 80 va 443-portlar ochiq bo'lsin. 8000 va 5432 tashqariga ochilmasin.

## Windows

README qadamlari yetarli. Doimiy ishlashi uchun *Task Scheduler*da "At startup" vazifa yarating: dastur `C:\aqillik-hr\backend\.venv\Scripts\uvicorn.exe`, argument `app.main:app --port 8000`, *Start in* `C:\aqillik-hr\backend`, "Run whether user is logged on or not", xato bo'lsa qayta urinish. Bot va kamera uchun ham shunday. HTTPS uchun Caddy'ning Windows versiyasi ishlaydi.

## Ichki tarmoqda, domensiz

`http://192.168.x.x:8000` bilan ochsa ham bo'ladi (`--host 0.0.0.0`, `ENVIRONMENT=development`), lekin parol tarmoqda shifrlanmagan ketadi va brauzer Face ID kamerasini ochmaydi. Haqiqiy ishda HTTPS qo'ying.

## Zaxira

```bash
sudo -u postgres env BACKUP_DIR=/var/backups/aqillik /opt/aqillik-hr/deploy/zaxira.sh
```

Har kecha uchun `sudo crontab -u postgres -e`: `30 2 * * * /opt/aqillik-hr/deploy/zaxira.sh`. (`/var/backups/aqillik` egasi `postgres` bo'lsin va u `STORAGE_DIR`ni o'qiy olsin.) Standart 14 kun saqlanadi.

- Zaxirani **boshqa kompyuter yoki diskka** ham ko'chiring.
- `BIOMETRIC_KEY` zaxira ichida **yo'q**. Uni alohida, xavfsiz joyda saqlang. Yo'qolsa yuz shablonlari ochilmaydi va xodimlar qayta ro'yxatdan o'tadi.
- Bot kompyuterida `.env` va `*.db` faylini ham saqlang.

## Tiklash

Doim yangi, bo'sh bazaga:

```bash
sudo -u postgres createdb -O aqillik aqillik_yangi
```

```bash
PGHOST=127.0.0.1 PGUSER=aqillik PGPASSWORD=... PGDATABASE=aqillik_yangi STORAGE_DIR=/var/lib/aqillik/storage-yangi deploy/tiklash.sh baza-....dump fayllar-....tar.gz
```

Sonlarni tekshirib, `.env`dagi `DATABASE_URL` va `STORAGE_DIR`ni yangisiga o'tkazing. Yiliga kamida ikki marta mashq qilib ko'ring.

## Yangilash

1. Zaxira oling.
2. Yangi fayllarni ustidan yozing. `.env`, `storage` va `onec_mapping.json` tegilmaydi.
3. `pip install -r requirements.lock.txt`, keyin `sudo systemctl restart aqillik`. Migratsiya o'zi bajariladi.
4. Bot kompyuterida `bot.py`, `kamera.py`, `integratsiya.py`, `yuboruvchi.py`, `tillar.py`, `tahlil.py`, `detektor.py` va `modellar` papkasini almashtiring. 2.1 yoki undan eskidan o'tsangiz, eski `.venv` papkasini o'chirib, yangidan yarating va `pip install -r requirements.txt` qiling: AGPL litsenziyali `ultralytics` va u olib kelgan bir necha gigabayt kutubxona ketadi.
   Aniqlash chegarasi standart 0,50 da turgan kameralarda 0,70 ga o'tadi. Qo'lda o'zgartirganlaringizni *Kameralar → Tahrirlash*da ko'rib chiqing ([sababi](../bot/modellar/README.md)). Sayt va bot kompyuterini bir kunda yangilang.
5. 1.0 dan o'tsangiz va demo tashkilot bor bo'lsa, unga kirib **Demoni tiklash**ni bosing: demo videolar va moliya yozuvlari shunda paydo bo'ladi. Haqiqiy tashkilot yozuvlariga tegmaydi.
6. 2.1 ga o'tgach avtomatik hisobotlar yoqilgan bo'ladi: har kuni 20:00 da Telegrami ulangan ega, direktor va menejerga xulosa boradi. Kerak bo'lmasa, **AI hisobotlar → Jadval va ruxsatlar**da o'chiring. PDF ilova uchun botni ham yangilang (1.2).
7. 3.0 ga o'tgach **ish haqi kunbay**. Soatlik stavkalar avtomatik kunlikka aylanadi va *Xodimlar*da "Tekshiring" belgisi bilan turadi: davrni hisoblashdan oldin har birini shartnomaga solishtiring yoki yangi stavka kiriting. Yakunlangan davrlar o'zgarmaydi, qoralama davr "Qayta hisoblash"da kunbayga o'tadi. Telegram'da takror signal uchun 60 soniyalik pauza yoqiladi. Botni ham yangilang (1.3): eski bot klip va Excel yubormaydi, qolgani ishlayveradi.
8. Ixtiyoriy: serverda `ffmpeg` bo'lsa, arxivdagi WebM kliplar MP4 bo'lib yuklanadi va Telegram'da video sifatida ochiladi (`sudo apt install ffmpeg`).

Orqaga qaytish: eski fayllar va yangilashdan oldingi zaxira.

## Avtomatik hisobotlar

Alohida xizmat kerak emas: ishchi server jarayonining ichida ishlaydi. Bir nechta `--workers` bo'lsa ham hisobot bitta chiqadi. Server soati to'g'ri bo'lsin (`timedatectl`), jadval Toshkent vaqti bilan yuradi. Batafsil: [AI-HISOBOT.md](AI-HISOBOT.md).

## Avtomatik tozalash

Server har kuni muddati o'tgan rasm va kliplarni (standart 90 kun), yuz shablonlarini (365 kun) va eski sessiyalarni o'chiradi. Tekshiruvdagi va tasdiqlangan hodisa dalili o'chirilmaydi, yozuvlarning o'zi doim qoladi. Muddat *Sozlamalar*da o'zgaradi. Qo'lda: `python -m app.cli retention`.
