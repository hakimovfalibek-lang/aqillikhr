"""Jonli kadr uzatish: kamera dasturi → server → brauzer.

Oxirgi kadr va uning qutilari BITTA faylda turadi: brauzerda qutilar har doim aynan o'sha kadr ustiga tushadi.
Fayl orqali, chunki server bir necha jarayonda ishlaydi va xotirasi umumiy emas. Tarix saqlanmaydi: keyingi kadr oldingisining o'rnini oladi.
"""
import asyncio
import json
import os
import struct
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from . import storage

FRESH = 5.0          # soniya: shundan eski kadr jonli hisoblanmaydi
WATCH = 8.0          # tomoshabin ketgach shuncha vaqt kadr yuborish davom etadi
SESSION = 60.0       # oqim shuncha turadi, keyin brauzer qayta ulanadi (ruxsat qayta tekshiriladi)


def _dir() -> Path:
    d = storage.root() / "live"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _age(p: Path) -> float:
    try:
        return time.time() - p.stat().st_mtime
    except OSError:
        return 1e9


def pack(meta: dict, jpeg: bytes) -> bytes:
    j = json.dumps(meta, separators=(",", ":")).encode()
    return struct.pack(">II", len(j), len(jpeg)) + j + jpeg


def write(cid: uuid.UUID, meta: dict, jpeg: bytes) -> None:
    f = _dir() / f"{cid}.bin"
    tmp = f.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(pack(meta, jpeg))
    tmp.replace(f)


def streaming(cid: uuid.UUID) -> bool:
    return _age(_dir() / f"{cid}.bin") < FRESH


def watch(cid: uuid.UUID) -> None:
    (_dir() / f"{cid}.watch").touch()


def watched(cid: uuid.UUID) -> bool:
    return _age(_dir() / f"{cid}.watch") < WATCH


async def stream(cid: uuid.UUID) -> AsyncIterator[bytes]:
    """[4 bayt meta uzunligi][4 bayt kadr uzunligi][meta JSON][JPEG] ketma-ketligi. Kadr bo'lmasa bo'sh bo'lak: aloqa tirikligini bildiradi."""
    f, last, end, beat = _dir() / f"{cid}.bin", 0, time.time() + SESSION, 0.0
    while time.time() < end:
        t = time.time()
        if t - beat > 2:
            watch(cid)
            beat = t
            if not streaming(cid):
                yield pack({"waiting": True}, b"")
        try:
            st = f.stat()
            if st.st_mtime_ns != last and t - st.st_mtime < FRESH:
                last = st.st_mtime_ns
                yield f.read_bytes()
        except OSError:
            pass
        await asyncio.sleep(0.04)
