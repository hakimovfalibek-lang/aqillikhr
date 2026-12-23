"""Haqiqiy server (uvicorn) va haqiqiy parallel so'rovlar: server ulanish kutib qotib qolmasin."""
import asyncio
import socket
import threading
import time

import httpx
import uvicorn

from app.db import POOL, SLOTS
from app.main import app


def test_burst_of_requests_does_not_freeze_server(a, anon):
    c, key = a.client("viewer"), a.key("ingest")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, port=port, log_level="critical"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    while not srv.started:
        time.sleep(0.05)

    async def burst():
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=60, limits=httpx.Limits(max_connections=None), trust_env=False) as h:
            ck = {"Cookie": f"aq_session={c.cookies['aq_session']}"}
            many = [h.get("/events", headers=ck) for _ in range(200)]
            event = h.post("/ingest/events", headers=key, data={"kamera": "CAM-01", "matn": "Odam paydo bo'ldi (1 kishi)"})
            t = time.monotonic()
            rs = await asyncio.gather(*many, event)
            return [r.status_code for r in rs], time.monotonic() - t

    try:
        codes, took = asyncio.run(burst())
    finally:
        srv.should_exit = True
        th.join(10)
    assert codes[:-1] == [200] * 200 and codes[-1] == 201
    assert took < 20      # tuzatishdan oldin: 30 soniya qotish va 500 xatolar
    assert SLOTS < POOL   # zaxira ulanish qoladi
