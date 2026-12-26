from __future__ import annotations

from typing import Any

from app.core.enums import ERROR_DEFAULT_MESSAGE, ERROR_HTTP_MAP, ErrorCode


class DomainError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        details: Any = None,
        status_code: int | None = None,
    ) -> None:
        self.code = code
        self.message = message or ERROR_DEFAULT_MESSAGE.get(code, code.value)
        self.details = details if details is not None else []
        self.status_code = status_code or ERROR_HTTP_MAP.get(code, 400)
        super().__init__(self.message)


def invalid_state(message: str = "当前状态不允许该操作", details: Any = None) -> DomainError:
    return DomainError(ErrorCode.INVALID_STATE, message, details)
