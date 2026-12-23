import threading

from ...config import get_settings
from .base import Analysis, FaceProvider

__all__ = ["Analysis", "FaceProvider", "get_provider", "provider_status", "set_provider"]

_lock = threading.Lock()
_loaded = False
_provider: FaceProvider | None = None
_reason = ""


def get_provider() -> FaceProvider | None:
    global _loaded, _provider, _reason
    with _lock:
        if not _loaded:
            _loaded = True
            if get_settings().faceid_provider == "off":
                _reason = "Face ID server sozlamasida o‘chirilgan."
            else:
                try:
                    from .local import LocalProvider
                    _provider = LocalProvider(get_settings().models_dir)
                except ImportError:
                    _reason = "Face ID kutubxonalari o‘rnatilmagan (requirements-faceid.txt)."
                except Exception as exc:  # model fayli buzilgan va h.k.
                    _reason = f"Face ID dvigateli ishga tushmadi: {type(exc).__name__}."
        return _provider


def set_provider(p: FaceProvider | None, reason: str = "") -> None:
    """Testlar va boshqa provayder ulash uchun."""
    global _loaded, _provider, _reason
    with _lock:
        _loaded, _provider, _reason = True, p, reason


def provider_status() -> dict:
    p = get_provider()
    key = bool(get_settings().biometric_key)
    ready = p is not None and key
    if p is None:
        msg = _reason
    elif not key:
        msg = "BIOMETRIC_KEY sozlanmagan, shuning uchun shablonlarni saqlab bo‘lmaydi."
    elif not p.has_liveness:
        msg = "Tiriklik modeli o‘rnatilmagan: natijalar menejer tasdig‘ini kutadi."
    else:
        msg = "Yuzni tanish va passiv tiriklik tekshiruvi serverda ishlayapti."
    return {"ready": ready, "provider": p.name if p else None, "recognition": ready, "liveness": bool(ready and p.has_liveness), "message": msg}
