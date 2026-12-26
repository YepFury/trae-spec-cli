from __future__ import annotations

import logging
from typing import Any, Callable

_alerts: list[dict[str, Any]] = []
_hooks: list[Callable[[dict[str, Any]], None]] = []


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def register_alert_hook(hook: Callable[[dict[str, Any]], None]) -> None:
    _hooks.append(hook)


def clear_alerts() -> None:
    _alerts.clear()
    _hooks.clear()


def get_alerts() -> list[dict[str, Any]]:
    return list(_alerts)


def emit_alert(kind: str, message: str, **extra: Any) -> dict[str, Any]:
    record = {"kind": kind, "message": message, **extra}
    _alerts.append(record)
    logging.getLogger("learning_assistant.alert").warning("ALERT %s: %s %s", kind, message, extra)
    for hook in list(_hooks):
        try:
            hook(record)
        except Exception:  # pragma: no cover - alert hook must not break flow
            pass
    return record
