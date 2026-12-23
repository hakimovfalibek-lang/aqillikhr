"""Uch til: o'zbekcha (manba), ruscha, inglizcha.

Kod va bazada matn o'zbekcha turadi, tarjima faqat chiqish nuqtasida qo'yiladi: JSON javob (TilJSON), PDF, Excel, Telegram. Shu sababli eski hodisa va hisobotlar ham
tanlangan tilda o'qiladi, API shakli esa o'zgarmaydi. Lug'at: locales/ru.json, locales/en.json, kaliti — o'zbekcha matn. {0} — qiymat, {0~} — o'zi ham tarjima
qilinadigan qiymat, {0|событие|события|событий} — songa mos so'z shakli. Kalitdagi {0#} faqat
raqam (birligi bilan) o'rnini bildiradi: "{0} {1#} daromad" gapi noto'g'ri joydan bo'linmaydi. Foydalanuvchi yozgan matn (ism, izoh, kamera nomi) lug'atda yo'q, shuning uchun o'zgarmaydi.
"""
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from fastapi.responses import JSONResponse

from .config import BASE_DIR

LANGS = ("uz", "ru", "en")
NAMES = {"uz": "O‘zbekcha", "ru": "Русский", "en": "English"}


class _Cell:
    """So'rov tili. Obyekt bo'lgani uchun boshqa oqimda ishlagan endpoint qo'ygan qiymat ham ko'rinadi."""
    __slots__ = ("v",)

    def __init__(self, v: str = "uz"):
        self.v = v


_cur: ContextVar[_Cell | None] = ContextVar("aq_lang", default=None)


def current() -> str:
    c = _cur.get()
    return c.v if c else "uz"


def set_current(v: str | None) -> None:
    c = _cur.get()
    if c and v in LANGS:
        c.v = v


@contextmanager
def use(v: str) -> Iterator[None]:
    """Shu blokdagi matnlar berilgan tilda (fon ishchisi, PDF, Telegram)."""
    t = _cur.set(_Cell(v if v in LANGS else "uz"))
    try:
        yield
    finally:
        _cur.reset(t)


def pick(header: str | None) -> str | None:
    """Accept-Language: 'ru-RU,ru;q=0.9,en;q=0.8' → ru. Noma'lum tillar o'tkazib yuboriladi."""
    best: tuple[float, str] | None = None
    for part in (header or "")[:200].split(","):
        tag, _, q = part.strip().partition(";q=")
        code = tag.strip()[:2].lower()
        try:
            w = float(q) if q else 1.0
        except ValueError:
            continue
        if code in LANGS and w > 0 and (best is None or w > best[0]):
            best = (w, code)
    return best[1] if best else None


# ---------- lug'at ----------
_HOLE = re.compile(r"\{(\d+)(~?)((?:\|[^{}|]*)*)\}")
_SLOT = re.compile(r"\{(\d)(#?)\}")
_FIG = "[−+-]?\\d[\\d\u00a0]*(?:,\\d+)?(?:\u00a0(?:so‘m|soat))?"
_NUM = re.compile(r"[−+-]?\d[\d\u00a0]*(?:,\d+)?")
_MONEY = re.compile(r"([−+-]?\d[\d\u00a0]*(?:,\d+)?)\u00a0(so‘m|soat)")
UNIT = {"ru": {"so‘m": "сум", "soat": "ч"}, "en": {"so‘m": "UZS", "soat": "h"}}


@lru_cache
def _book(to: str) -> tuple[dict[str, str], list[tuple[str, re.Pattern, str]]]:
    d = json.loads((BASE_DIR / "app" / "locales" / f"{to}.json").read_text("utf-8"))
    pats = [(len(_SLOT.sub("", k)), k) for k in d if "{" in k]
    rx = [(max(_SLOT.split(k)[::3], key=len), re.compile("".join(f"(?P<a{x[1]}>{_FIG if x[2] == '#' else '.+?'})" if re.fullmatch(r"\{\d#?\}", x) else re.escape(x) for x in re.split(r"(\{\d#?\})", k)), re.S), d[k]) for _, k in sorted(pats, reverse=True)]
    return d, rx


def number(s: str, to: str) -> str:
    """139 000 000,5 → inglizchada 139,000,000.5"""
    return _NUM.sub(lambda g: g[0].replace(",", ".").replace("\u00a0", ","), s) if to == "en" else s


def figures(s: str, to: str) -> str:
    """Gap ichidagi raqam va birliklar: 1 500 000 so‘m → 1 500 000 сум / 1,500,000 UZS. AI yozgan matn uchun."""
    return s if to == "uz" else number(_MONEY.sub(lambda g: f"{g[1]}\u00a0{UNIT[to][g[2]]}", s), to)


def _plural(n: str, forms: list[str], to: str) -> str:
    try:
        x = abs(int(float(n.replace("\u00a0", "").replace(",", ".").replace("−", "-"))))
    except ValueError:
        x = 0
    if len(forms) == 2:
        return forms[x != 1]
    return forms[0 if x % 10 == 1 and x % 100 != 11 else 1 if 2 <= x % 10 <= 4 and not 12 <= x % 100 <= 14 else 2]


@lru_cache(maxsize=20_000)
def _tr(s: str, to: str) -> str:
    d, rx = _book(to)
    core = s.strip()
    if core in d and "{" not in core:
        return s.replace(core, d[core], 1)
    if g := _MONEY.fullmatch(core):
        return f"{number(g[1], to)}\u00a0{UNIT[to][g[2]]}"
    for part, r, out in rx:
        if part in core and (g := r.fullmatch(core)):
            def one(h: re.Match) -> str:
                v = g[f"a{h[1]}"]
                if h[3]:
                    return _plural(v, h[3][1:].split("|"), to)
                return _tr(v, to) if h[2] else number(v, to) if _NUM.fullmatch(v) else v
            return _HOLE.sub(one, out)
    return number(s, to) if _NUM.fullmatch(core.rstrip("%")) else s


def _(s: str, to: str | None = None) -> str:
    """Tizim matnini tilga o'giradi. Lug'atda yo'q matn (foydalanuvchi yozgani) o'zgarmaydi."""
    to = to or current()
    return s if to == "uz" or not s else _tr(s, to)


# Javobdagi qaysi maydonlar tizim matni bo'lishi mumkin. Ism, email, izoh, raqam kabi maydonlar bu ro'yxatda yo'q va hech qachon tegilmaydi.
KEYS = frozenset("""label title text message summary body because warnings gaps notes hint detail details_text role_label kind_label status_label category_label source_label account_label
 description missing current previous diff previous_text diff_text abs_text period previous_period current_text reason_text last_error error error_text why note_text rules recon_summary state_text
 result_label group_label unit_label position_label tag headline trend_text pct pct_text fields basis_text rejected_reason model groups blocked chain""".split())


def tree(x: Any, to: str, on: bool = False) -> Any:
    """Tayyor javob daraxtidagi tizim matnlarini almashtiradi."""
    if isinstance(x, dict):
        return {k: {_tr(n, to): c for n, c in v.items()} if k == "counts" and isinstance(v, dict) else tree(v, to, k in KEYS or on and k not in ("name", "note", "id", "key", "code", "email", "start", "end")) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tree(v, to, on) for v in x]
    return _tr(x, to) if on and isinstance(x, str) and x else x


class TilJSON(JSONResponse):
    """Standart javob: o'zbekcha bo'lmagan so'rovda tizim matnlari tarjima qilinadi."""

    def render(self, content: Any) -> bytes:
        to = current()
        return super().render(content if to == "uz" else tree(content, to))


class Til:
    """ASGI: so'rov tili. Tartib: ?lang= → foydalanuvchi sozlamasi (deps.get_ctx) → Accept-Language → o'zbekcha."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            h = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"accept-language"), None)
            _cur.set(_Cell(pick(h) or "uz"))
        await self.app(scope, receive, send)
