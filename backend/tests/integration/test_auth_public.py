from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.core.utils import utcnow
from app.db.models import AdminSession, AuditLog
from app.db.session import AsyncSessionLocal
from tests.helpers import admin_headers


async def test_guest_context_consent_visit_and_access_logs(client):
    r = await client.get("/api/public/context")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "guest"
    assert body["privacy"]["consent_required"] is True
    assert "la_session_tag" in r.cookies

    version = body["privacy"]["notice_version"]
    r = await client.post("/api/public/consent", json={"notice_version": "bad-version"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = await client.post("/api/public/consent", json={"notice_version": version})
    assert r.status_code == 201

    r = await client.get("/api/public/context")
    assert r.json()["privacy"]["consent_required"] is False

    r = await client.post("/api/public/visit", json={"path": "/learning"})
    assert r.status_code == 204

    r = await client.get("/api/access-logs")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "AUTH_FORBIDDEN"

    headers = await admin_headers(client)
    r = await client.get("/api/access-logs", headers=headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["path"] == "/learning"
    assert items[0]["mode"] == "guest"
    assert "ip_encrypted" not in items[0]


async def test_admin_login_me_logout_and_expiry(client):
    r = await client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"

    r = await client.post("/api/auth/login", json={"username": "admin", "password": "ChangeMe123!"})
    assert r.status_code == 200
    token = r.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200 and r.json()["username"] == "admin"

    r = await client.post("/api/auth/logout", headers=headers)
    assert r.status_code == 204
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 401 and r.json()["error"]["code"] == "AUTH_SESSION_EXPIRED"

    # no credentials -> 403 for admin API; malformed token -> 401
    r = await client.get("/api/documents")
    assert r.status_code == 403 and r.json()["error"]["code"] == "AUTH_FORBIDDEN"
    r = await client.get("/api/documents", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "AUTH_SESSION_EXPIRED"

    # expired session -> 401
    r = await client.post("/api/auth/login", json={"username": "admin", "password": "ChangeMe123!"})
    token2 = r.json()["token"]
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(AdminSession))).scalars().all()
        for s in rows:
            s.expires_at = utcnow() - timedelta(hours=1)
        await session.commit()
    r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"})
    assert r.status_code == 401

    # audit logs recorded login success/failure
    async with AsyncSessionLocal() as session:
        events = [a.event_type for a in (await session.execute(select(AuditLog))).scalars().all()]
    assert "LOGIN_FAILED" in events and "LOGIN_SUCCESS" in events


async def test_public_endpoints_ignore_invalid_token(client):
    r = await client.get("/api/learning/documents", headers={"Authorization": "Bearer broken"})
    assert r.status_code == 200 and r.json() == []
    r = await client.get("/api/chat/sessions", headers={"Authorization": "Bearer broken"})
    assert r.status_code == 401
    r = await client.get("/api/chat/sessions")
    assert r.status_code == 200 and r.json()["items"] == []
