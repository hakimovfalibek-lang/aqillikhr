"""PDF va Excel uchun nomlar (saytdagi nomlar bilan bir xil)."""
SEVERITY = {"critical": "Yuqori ustuvorlik", "warning": "Tekshiruv kerak", "info": "Ma’lumot"}
STATUS = {"new": "Yangi", "under_review": "Tekshiruvda", "confirmed": "Tasdiqlangan", "false_positive": "Noto‘g‘ri signal", "resolved": "Yopilgan"}
CATEGORY = {"person_appeared": "Odam aniqlandi", "person_left": "Odam chiqdi", "vehicle_detected": "Transport aniqlandi", "zone_breach": "Zona buzildi", "goods_movement": "Tovar harakati", "camera_error": "Kamera uzildi",
            "ppe_violation": "Himoya vositasi (demo)", "fall_detected": "Yiqilish (demo)", "other": "Boshqa"}
RECON = {"matched": "Hujjatga mos", "mismatch": "Hujjatdan farq", "no_document": "Hujjat topilmadi", "manual_review": "Qo‘lda tekshirish", "not_applicable": "—"}
CAMERA = {"online": "Onlayn", "offline": "Aloqa yo‘q", "error": "Xato", "disabled": "O‘chirilgan", "never": "Hali ulanmagan", "demo": "Demo yozuv"}
UNIT = {"workshop": "Sex", "warehouse": "Ombor"}
