import asyncio
from collections.abc import AsyncIterator

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

naming = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=naming)


# Har jarayonda ko'pi bilan POOL ulanish. SLOTS undan kichik: zaxira health va fon vazifalari uchun
POOL, SLOTS = 30, 25
engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=15, max_overflow=POOL - 15, connect_args={"connect_timeout": 5})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


_slots = asyncio.Semaphore(SLOTS)


async def get_db() -> AsyncIterator[Session]:
    """Har so'rovga bitta tranzaksiya: endpoint o'zi commit qiladi, xatoda rollback.

    Bo'sh ulanish shu yerda, ish oqimini band qilmasdan kutiladi. Aks holda barcha oqimlar ulanish kutib,
    ulanish egalari esa oqim kutib, server 30 soniya qotib qoladi. close() ataylab oqimsiz: u hech qachon navbat kutmasin.
    """
    async with _slots:
        db = SessionLocal()
        try:
            yield db
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
