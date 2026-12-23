class AppError(Exception):
    """Foydalanuvchiga ko'rsatish xavfsiz bo'lgan xato."""

    def __init__(self, status: int, code: str, message: str, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, fields or {}


def not_found(what: str = "Yozuv") -> AppError:
    return AppError(404, "not_found", f"{what} topilmadi.")


def conflict(message: str, code: str = "conflict") -> AppError:
    return AppError(409, code, message)


def invalid(field: str, message: str) -> AppError:
    return AppError(422, "validation_error", message, {field: message})
