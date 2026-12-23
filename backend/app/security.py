import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings
from .errors import AppError

_hasher = PasswordHasher()
# Mavjud bo'lmagan email uchun ham bir xil vaqt sarflash (email bor-yo'qligini bildirmaslik)
_DUMMY_HASH = _hasher.hash("timing-equalizer")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
        return password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256(value: str | bytes) -> str:
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def biometric_cipher() -> Fernet:
    key = get_settings().biometric_key
    if not key:
        raise AppError(503, "biometric_key_missing", "Biometrik shifrlash kaliti (BIOMETRIC_KEY) serverda sozlanmagan.")
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise AppError(503, "biometric_key_invalid", "BIOMETRIC_KEY noto‘g‘ri formatda.") from exc


def decrypt_template(blob: bytes) -> bytes | None:
    try:
        return biometric_cipher().decrypt(blob)
    except InvalidToken:
        return None


class RateLimiter:
    """Jarayon ichidagi sirpanuvchi oyna. Login cheklovi esa bazada (routers/auth.py)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float = 60.0) -> None:
        t = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and t - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                raise AppError(429, "rate_limited", "So‘rovlar juda ko‘p. Birozdan keyin urinib ko‘ring.")
            q.append(t)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
