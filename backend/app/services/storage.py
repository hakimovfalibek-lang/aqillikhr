"""Dalil fayllari: web-ildizdan tashqarida, tasodifiy nom bilan, faqat autentifikatsiyalangan endpoint orqali beriladi."""
import io
import re
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from ..config import get_settings
from ..errors import AppError
from ..security import sha256
from ..timeutil import local, today

Image.MAX_IMAGE_PIXELS = 40_000_000
IMAGE_MIME = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}


@dataclass
class Stored:
    path: str
    mime: str
    size: int
    sha256: str


def read_limited(file, max_mb: int, field: str) -> bytes:
    data = file.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        raise AppError(413, "file_too_large", f"Fayl {max_mb} MB dan oshmasligi kerak.", {field: "Fayl juda katta."})
    if not data:
        raise AppError(422, "empty_file", "Fayl bo‘sh.", {field: "Fayl bo‘sh."})
    return data


def sniff_image(data: bytes) -> tuple[str, str]:
    """Kengaytma yoki Content-Type'ga ishonilmaydi: fayl haqiqatan rasm sifatida ochiladi."""
    try:
        with Image.open(io.BytesIO(data), formats=list(IMAGE_MIME)) as im:
            fmt = im.format
            im.verify()
        if fmt in IMAGE_MIME:
            return IMAGE_MIME[fmt]
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        pass
    raise AppError(415, "bad_image", "Rasm JPEG, PNG yoki WEBP formatida bo‘lishi kerak.")


def sniff_video(data: bytes) -> tuple[str, str]:
    if data[4:8] == b"ftyp":
        return "video/mp4", ".mp4"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "video/webm", ".webm"
    raise AppError(415, "bad_video", "Video MP4 yoki WebM formatida bo‘lishi kerak.")


def root() -> Path:
    return get_settings().storage_dir.resolve()


def save(org_id: uuid.UUID, data: bytes, mime: str, ext: str, folder: str = "evidence") -> Stored:
    rel = Path(str(org_id)) / folder / f"{today():%Y-%m}" / f"{uuid.uuid4().hex}{ext}"
    full = root() / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    tmp = full.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(full)
    return Stored(rel.as_posix(), mime, len(data), sha256(data))


def resolve(rel: str) -> Path:
    full = (root() / rel).resolve()
    if not full.is_relative_to(root()) or not full.is_file():
        raise AppError(404, "file_missing", "Fayl topilmadi yoki saqlash muddati tugagan.")
    return full


def stream(path: Path, chunk: int = 256 * 1024) -> Iterator[bytes]:
    """Fayl xotiraga to'liq o'qilmaydi: bo'lak-bo'lak uzatiladi."""
    with path.open("rb") as f:
        while part := f.read(chunk):
            yield part


class _Pipe(io.RawIOBase):
    """ZIP yozuvchi uchun: yozilgan baytlar yig'ilib, darhol tarmoqqa chiqadi."""

    def __init__(self) -> None:
        self.buf, self.n = bytearray(), 0

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self.buf += b
        self.n += len(b)
        return len(b)

    def tell(self) -> int:
        return self.n

    def take(self) -> bytes:
        out, self.buf = bytes(self.buf), bytearray()
        return out


def stream_zip(files: list[tuple[str, Path]]) -> Iterator[bytes]:
    """Bir nechta faylni oqim ko'rinishida ZIP qiladi. Video va rasm qayta siqilmaydi. Yo'qolgan fayl arxivni buzmaydi, tashlab ketiladi."""
    p = _Pipe()
    with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for name, path in files:
            if not path.is_file():
                continue
            with z.open(zipfile.ZipInfo.from_file(path, name), "w", force_zip64=True) as out:
                for part in stream(path):
                    out.write(part)
                    yield p.take()
            yield p.take()
    yield p.take()


def file_name(camera: str, code: str | None, at: datetime, ext: str) -> str:
    """kamera_sana_vaqt.mp4 — faqat xavfsiz ASCII belgilar."""
    clean = lambda s: re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"[‘’ʻʼ'`]", "", s)).strip("-")  # noqa: E731
    return f"{clean(camera) or clean(code or '') or 'kamera'}_{local(at):%Y-%m-%d_%H-%M-%S}{ext}"[-120:]


def remove(rel: str | None) -> None:
    if rel:
        full = (root() / rel).resolve()
        if full.is_relative_to(root()):
            full.unlink(missing_ok=True)
