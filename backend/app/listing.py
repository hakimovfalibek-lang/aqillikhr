"""Ro'yxatlarni saralash. Ustun nomi faqat ruxsat etilgan ro'yxatdan olinadi, SQL ga foydalanuvchi matni tushmaydi."""
from typing import Annotated, Any, Literal

from fastapi import Query

from .errors import invalid

Sort = Annotated[str | None, Query(max_length=20, description="Saralash ustuni")]
Order = Literal["asc", "desc"]


def ordered(columns: dict[str, Any], sort: str | None, order: str, *default: Any) -> list:
    if not sort:
        return list(default)
    if sort not in columns:
        raise invalid("sort", "Bu ustun bo‘yicha saralab bo‘lmaydi.")
    c = columns[sort]
    return [(c.asc() if order == "asc" else c.desc()).nulls_last(), *default]
