"""Klipni MP4 ga o'tkazish. Telegram va ko'p pleyerlar WebM ni ko'rsatmaydi. ffmpeg bo'lmasa, asl fayl o'zgarishsiz beriladi."""
import logging
import shutil
import struct
import subprocess
import tempfile
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("aqillik")
TIMEOUT = 90


@lru_cache
def ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def duration(src: Path) -> Decimal | None:
    """Davomiylik, soniya. MP4 da sarlavhadan o'qiladi, boshqasida ffprobe bilan; aniqlab bo'lmasa None (taxmin qilinmaydi)."""
    try:
        with src.open("rb") as f:
            head = f.read(1_000_000)
        i = head.find(b"mvhd")
        if head[4:8] == b"ftyp" and i > 0:
            v = head[i + 4]
            scale, dur = struct.unpack(">II", head[i + 16:i + 24]) if v == 0 else struct.unpack(">IQ", head[i + 24:i + 36])
            return Decimal(dur / scale).quantize(Decimal("0.1")) if scale and dur else None
        if probe := shutil.which("ffprobe"):
            p = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, timeout=10, text=True)
            return Decimal(p.stdout.strip()).quantize(Decimal("0.1")) if p.returncode == 0 else None
    except (OSError, struct.error, InvalidOperation, subprocess.TimeoutExpired):
        pass
    return None


def cut(src: Path, start: float, seconds: float) -> Path | None:
    """Videodan bir bo'lak (demo hodisa lahzasi), MP4."""
    return to_mp4(src, ["-ss", f"{max(0.0, start):.2f}", "-t", f"{seconds:.2f}"])


def to_mp4(src: Path, part: list[str] | None = None) -> Path | None:
    """Vaqtinchalik MP4 fayl (o'chirish chaqiruvchining ishi). O'tkazib bo'lmasa None."""
    if not ffmpeg():
        return None
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        out = Path(f.name)
    # Kodek MP4 ga mos bo'lsa qayta siqilmaydi (-c copy), aks holda tez siqish
    for codec in (["-c", "copy"], ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-an"]):
        if codec[1] == "copy" and src.suffix == ".webm":
            continue      # VP8/VP9 MP4 ichida ko'p pleyerda ochilmaydi
        try:
            p = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", *(part or []), "-i", str(src), *codec, "-movflags", "+faststart", str(out)], capture_output=True, timeout=TIMEOUT)
        except (subprocess.TimeoutExpired, OSError):
            log.warning("mp4 conversion failed: timeout")
            break
        if p.returncode == 0 and out.stat().st_size:
            return out
        log.warning("mp4 conversion failed: %s", p.stderr.decode(errors="replace")[:200])
    out.unlink(missing_ok=True)
    return None
