"""Botning o'z matnlari uch tilda. Hodisa va hisobot matni saytdan menejer tilida tayyor keladi, bu yerda faqat tugmalar va bot javoblari.

Til tartibi: saytdagi hisob tili (chat_langs) → Telegram ilovasi tili → o'zbekcha.
"""
TILLAR = ("uz", "ru", "en")

M: dict[str, tuple[str, str, str]] = {
    # tugmalar
    "korildi": ("✅ Ko'rildi", "✅ Просмотрено", "✅ Seen"),
    "tasdiq": ("✅ Tasdiqlash", "✅ Подтвердить", "✅ Confirm"),
    "soxta": ("🚫 Soxta signal", "🚫 Ложный сигнал", "🚫 False alarm"),
    "normal": ("👌 Normal jarayon", "👌 Обычный процесс", "👌 Normal process"),
    "1c": ("🔄 1C qayta tekshirish", "🔄 Перепроверить 1С", "🔄 Recheck 1C"),
    "ochish": ("🌐 Saytda ochish", "🌐 Открыть на сайте", "🌐 Open on the site"),
    "klip": ("🎬 Hodisa videosi", "🎬 Видео события", "🎬 Event video"),
    "excel": ("📎 Hisobotning Excel nusxasi", "📎 Excel-версия отчёта", "📎 Excel copy of the report"),
    "saytda": ("Saytda", "На сайте", "On the site"),
    # buyruqlar
    "kirish": ("Kirish uchun: /start KOD", "Для входа: /start КОД", "To sign in: /start CODE"),
    "ulandi_sayt": ("Ulandingiz: {0}.\n/hisobot - bugungi hisobot\n/tekshiruvdagilar - ochiq hodisalar\n/oxirgi - oxirgi hodisa\n/stop - o'chirish",
                    "Вы подключены: {0}.\n/hisobot - отчёт за сегодня\n/tekshiruvdagilar - открытые события\n/oxirgi - последнее событие\n/stop - отключить",
                    "You are linked: {0}.\n/hisobot - today's report\n/tekshiruvdagilar - open events\n/oxirgi - latest event\n/stop - turn off"),
    "ulandi": ("Ulandingiz. Voqealar shu yerga keladi.\n/bugun - bugungi hisobot\n/stop - o'chirish", "Вы подключены. События будут приходить сюда.\n/bugun - отчёт за сегодня\n/stop - отключить",
               "You are linked. Events will arrive here.\n/bugun - today's report\n/stop - turn off"),
    "ochirildi": ("Xabarlar o'chirildi.", "Сообщения отключены.", "Messages are turned off."),
    "stop_xato": ("Sayt hozir javob bermayapti. Birozdan keyin /stop ni qayta yuboring.", "Сайт сейчас не отвечает. Отправьте /stop ещё раз немного позже.", "The site is not responding. Send /stop again shortly."),
    "voqea_yoq": ("Bugun voqea qayd etilmagan.", "Сегодня событий не было.", "No events were recorded today."),
    "bugun": ("{0}: jami {1} ta voqea\nOxirgilari:\n{2}", "{0}: событий всего {1}\nПоследние:\n{2}", "{0}: {1} events in total\nLatest:\n{2}"),
    # sayt ishlamay turgandagi zaxira xabar
    "voqea": ("Voqea: {0}\nKamera: {1}\nVaqt: {2}", "Событие: {0}\nКамера: {1}\nВремя: {2}", "Event: {0}\nCamera: {1}\nTime: {2}"),
    "rasmsiz": ("(rasm yuborilmadi)", "(снимок не отправлен)", "(the image was not sent)"),
}


def tanla(kod: str | None) -> str:
    """'ru-RU' → 'ru'; noma'lum til → o'zbekcha."""
    k = (kod or "")[:2].lower()
    return k if k in TILLAR else "uz"


def m(kalit: str, til: str = "uz", *a: object) -> str:
    s = M[kalit][TILLAR.index(tanla(til))]
    for i, x in enumerate(a):
        s = s.replace("{%d}" % i, str(x))
    return s
