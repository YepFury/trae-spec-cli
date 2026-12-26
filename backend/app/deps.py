from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ErrorCode
from app.core.exceptions import DomainError
from app.core.security import hash_token
from app.core.utils import as_utc, client_ip_from_headers, utcnow
from app.db.models import AdminAccount, AdminSession
from app.db.session import get_session
from app.services_chat import owner_key_for


@dataclass
class Principal:
    role: str
    admin_id: str | None = None
    username: str | None = None
    session_tag: str | None = None
    owner_key: str = ""
    token_hash: str | None = None


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def get_session_tag(request: Request) -> str:
    tag = (
        getattr(request.state, "session_tag", None)
        or request.cookies.get("la_session_tag")
        or "anonymous"
    )
    return tag


def get_client_ip(request: Request) -> str | None:
    peer = request.client.host if request.client else None
    return client_ip_from_headers(
        peer, request.headers.get("x-forwarded-for"), request.headers.get("x-real-ip")
    )


def _guest(request: Request, *, token_present: bool = False) -> Principal:
    tag = get_session_tag(request)
    return Principal(role="guest", session_tag=tag, owner_key=owner_key_for("guest", None, tag))


async def _resolve_admin(
    request: Request, session: AsyncSession
) -> tuple[Principal | None, str | None]:
    auth = request.headers.get("authorization")
    if not auth:
        return None, "none"
    if not auth.lower().startswith("bearer "):
        return None, "invalid"
    token = auth[7:].strip()
    if not token:
        return None, "invalid"
    token_hash = hash_token(token)
    row = (
        await session.execute(select(AdminSession).where(AdminSession.token_hash == token_hash))
    ).scalar_one_or_none()
    if not row or row.revoked_at is not None:
        return None, "expired"
    expires = as_utc(row.expires_at)
    if expires is None or expires <= utcnow():
        return None, "expired"
    account = await session.get(AdminAccount, row.admin_id)
    if not account:
        return None, "expired"
    tag = get_session_tag(request)
    return (
        Principal(
            role="admin",
            admin_id=account.id,
            username=account.username,
            session_tag=tag,
            owner_key=owner_key_for("admin", account.id, tag),
            token_hash=token_hash,
        ),
        None,
    )


async def get_public_principal(
    request: Request, session: AsyncSession = Depends(get_session)
) -> Principal:
    principal, _ = await _resolve_admin(request, session)
    return principal or _guest(request)


async def get_principal(
    request: Request, session: AsyncSession = Depends(get_session)
) -> Principal:
    principal, error = await _resolve_admin(request, session)
    if principal:
        return principal
    if request.headers.get("authorization") and error in ("invalid", "expired"):
        raise DomainError(ErrorCode.AUTH_SESSION_EXPIRED)
    return _guest(request)


async def get_current_admin(
    request: Request, session: AsyncSession = Depends(get_session)
) -> Principal:
    principal, error = await _resolve_admin(request, session)
    if principal:
        return principal
    if not request.headers.get("authorization"):
        raise DomainError(ErrorCode.AUTH_FORBIDDEN)
    raise DomainError(ErrorCode.AUTH_SESSION_EXPIRED)


def actor_of(principal: Principal) -> str:
    return f"{principal.role}:{principal.admin_id or principal.session_tag}"


def pagination_params(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)
) -> tuple[int, int]:
    return page, page_size
