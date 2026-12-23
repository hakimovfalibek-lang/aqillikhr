"""Test uchun mahalliy Telegram Bot API o'rnini bosuvchi server. Haqiqiy Telegram EMAS."""
import asyncio
import json
import threading
import time

from aiohttp import web


# getMe javobidagi majburiy bayroqlar (Bot API hujjatidagi User turi)
BAYROQLAR = ("can_join_groups", "can_read_all_group_messages", "supports_guest_queries", "supports_inline_queries", "needs_inline_query_location", "can_connect_to_business",
             "has_main_web_app", "has_topics_enabled", "allows_users_to_create_topics", "has_topic_sidebar", "can_manage_bots", "supports_join_request_queries")


class SoxtaTelegram:
    def __init__(self, port: int):
        self.port, self.xabarlar, self.chaqiruvlar, self.yangiliklar = port, [], [], []
        self.xatolar: list[tuple[int, dict]] = []   # navbatdagi send* so'rovlari uchun
        self.nosoz: str | None = None               # "aloqa" — ulanish uziladi, "token" — hamma so'rovga 401
        self._id, self._upd = 100, 1
        self._loop = asyncio.new_event_loop()
        self._ok = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        assert self._ok.wait(5)

    def _run(self) -> None:
        async def start() -> None:
            app = web.Application(client_max_size=20 * 1024 * 1024)
            app.router.add_route("*", "/bot{token}/{method}", self._h)
            r = web.AppRunner(app)
            await r.setup()
            await web.TCPSite(r, "127.0.0.1", self.port).start()
            self._ok.set()
        self._loop.run_until_complete(start())
        self._loop.run_forever()

    async def _h(self, req: web.Request) -> web.Response:
        met = req.match_info["method"]
        if self.nosoz == "aloqa":
            req.transport.abort()
        if self.nosoz:
            return web.json_response({"ok": False, "error_code": 401, "description": "Unauthorized"}, status=401)
        d = {k: v for k, v in (await req.post()).items()} if req.can_read_body else {}
        ok = lambda r: web.json_response({"ok": True, "result": r})  # noqa: E731
        if met == "getMe":
            return ok({"id": 1, "is_bot": True, "first_name": "Aqillik", "username": "aqillik_sinov_bot", **dict.fromkeys(BAYROQLAR, False)})
        if met == "getUpdates":
            off = int(d.get("offset", 0) or 0)
            self.yangiliklar[:] = [x for x in self.yangiliklar if x["update_id"] >= off]  # tasdiqlangan update qayta berilmaydi
            for _ in range(20):
                u = [x for x in self.yangiliklar if x["update_id"] >= off]
                if u:
                    return ok(u)
                await asyncio.sleep(0.05)
            return ok([])
        if met in ("sendMessage", "sendPhoto", "sendDocument", "sendVideo"):
            if self.xatolar:
                st, body = self.xatolar.pop(0)
                return web.json_response({"ok": False, **body}, status=st)
            self._id += 1
            rasm = d.get("photo")
            if rasm is not None and hasattr(rasm, "file"):
                rasm = rasm.file.read()
            elif rasm is not None:  # attach://
                rasm = next(v.file.read() for k, v in d.items() if hasattr(v, "file"))
            fayl = next((v for k, v in d.items() if hasattr(v, "file")), None) if met in ("sendDocument", "sendVideo") else None
            self.xabarlar.append({"id": self._id, "usul": met, "javob": json.loads(d["reply_parameters"])["message_id"] if d.get("reply_parameters") else None, "fayl": (fayl.filename, fayl.file.read()) if fayl else None, "chat_id": int(d["chat_id"]), "matn": d.get("text") or d.get("caption"), "rasm": rasm, "tugmalar": d.get("reply_markup")})
            return ok(self._msg(int(d["chat_id"]), self._id, d.get("text") or d.get("caption")))
        if met in ("editMessageCaption", "editMessageText"):
            x = next((x for x in self.xabarlar if x["id"] == int(d["message_id"]) and x["chat_id"] == int(d["chat_id"])), None)
            maydon = "caption" if met == "editMessageCaption" else "text"
            if x is None or (x["rasm"] is not None) != (maydon == "caption"):     # haqiqiy Telegram kabi
                sabab = "message to edit not found" if x is None else f"there is no {maydon} in the message to edit"
                return web.json_response({"ok": False, "error_code": 400, "description": f"Bad Request: {sabab}"}, status=400)
            if (x["matn"], x["tugmalar"]) == (d[maydon], d.get("reply_markup")):
                return web.json_response({"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"}, status=400)
            x["matn"], x["tugmalar"] = d[maydon], d.get("reply_markup")
        self.chaqiruvlar.append((met, {k: v for k, v in d.items() if isinstance(v, str)}))
        return ok(True)

    def _msg(self, chat: int, mid: int, matn: str) -> dict:
        return {"message_id": mid, "date": int(time.time()), "chat": {"id": chat, "type": "private"}, "text": matn}

    def yoz(self, chat: int, matn: str) -> None:
        kim = {"id": chat, "is_bot": False, "first_name": "Sinov"}
        ent = [{"type": "bot_command", "offset": 0, "length": len(matn.split()[0])}]
        self.yangiliklar.append({"update_id": self._upd, "message": {**self._msg(chat, 1, matn), "from": kim, "entities": ent}})
        self._upd += 1

    def tugma(self, chat: int, mid: int, data: str) -> None:
        kim = {"id": chat, "is_bot": False, "first_name": "Sinov"}
        self.yangiliklar.append({"update_id": self._upd, "callback_query": {"id": str(self._upd), "from": kim, "chat_instance": "1", "data": data, "message": self._msg(chat, mid, "x")}})
        self._upd += 1
