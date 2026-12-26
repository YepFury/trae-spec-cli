from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from app.core.config import settings

try:
    from zoneinfo import ZoneInfo

    BEIJING_TZ = ZoneInfo("Asia/Shanghai")
except Exception:  # pragma: no cover - fallback when tzdata unavailable
    BEIJING_TZ = timezone(timedelta(hours=8))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime | str | None) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    value = as_utc(dt)
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def beijing_day_range_utc(date_from: str, date_to: str) -> tuple[datetime, datetime]:
    start_date = date.fromisoformat(date_from)
    end_date = date.fromisoformat(date_to)
    start_bj = datetime.combine(start_date, time.min, tzinfo=BEIJING_TZ)
    end_bj = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=BEIJING_TZ)
    return start_bj.astimezone(timezone.utc), end_bj.astimezone(timezone.utc)


def normalize_knowledge_name(name: str) -> str:
    value = unicodedata.normalize("NFKC", name or "")
    value = re.sub(r"\s+", " ", value).strip()
    value = "".join(ch.lower() if "A" <= ch <= "Z" else ch for ch in value)
    return value.strip(".,;:!?，。；：！？、 ")


# ---------- IP masking ----------


def _mask_ipv4(ip: str) -> str:
    parts = ip.split(".")
    if len(parts) != 4:
        return "unknown"
    return f"{parts[0]}.{parts[1]}.***.{parts[3]}"


def mask_ip(ip: str | None) -> str:
    if not ip:
        return "unknown"
    raw = ip.strip()
    if raw.lower().startswith("::ffff:"):
        raw = raw[7:]
    if "." in raw and ":" not in raw:
        return _mask_ipv4(raw)
    if ":" in raw:
        groups = [g for g in raw.split(":") if g != ""]
        if len(groups) < 3:
            return "unknown"
        return f"{groups[0]}:{groups[1]}:" + ":".join(["****"] * 4) + f":{groups[-1]}"
    return "unknown"


def client_ip_from_headers(
    peer_ip: str | None, forwarded_for: str | None, real_ip: str | None
) -> str:
    if settings.trust_proxy_headers:
        if forwarded_for:
            first = forwarded_for.split(",")[0].strip()
            if first:
                return first
        if real_ip:
            return real_ip.strip()
    return (peer_ip or "unknown").strip()


# ---------- PII masking ----------

_MOBILE_RE = re.compile(r"(?<![0-9A-Za-z])(?:\+?86[-\s]?)?1[3-9]\d{9}(?![0-9A-Za-z])")
_ID_RE = re.compile(
    r"(?<![0-9A-Za-z])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9A-Za-z])"
)
_EMAIL_RE = re.compile(
    r"(?<![0-9A-Za-z._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![0-9A-Za-z])"
)
_BANK_RE = re.compile(r"(?<![0-9A-Za-z])\d{13,19}(?![0-9A-Za-z])")


def mask_pii(text: str) -> tuple[str, dict[str, int]]:
    if not text or not settings.pii_masking_enabled:
        return text or "", {}
    counts: dict[str, int] = {}
    masked = text

    def _sub(pattern: re.Pattern[str], key: str, placeholder: str) -> None:
        nonlocal masked

        def repl(match: re.Match[str]) -> str:
            counts[key] = counts.get(key, 0) + 1
            return placeholder

        masked = pattern.sub(repl, masked)

    _sub(_ID_RE, "ID", "[ID]")
    _sub(_MOBILE_RE, "PHONE", "[PHONE]")
    _sub(_EMAIL_RE, "EMAIL", "[EMAIL]")
    _sub(_BANK_RE, "BANK", "[BANK]")
    return masked, counts


# ---------- pagination ----------


def page_offset(page: int, page_size: int) -> tuple[int, int]:
    return (max(page, 1) - 1) * page_size, page_size


def paged(items: list[Any], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = math.fsum(x * y for x, y in zip(a, b))
    na = math.sqrt(math.fsum(x * x for x in a)) or 1.0
    nb = math.sqrt(math.fsum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def round1(value: float) -> float:
    return round(float(value) + 1e-9, 1)
