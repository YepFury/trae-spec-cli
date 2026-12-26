from __future__ import annotations

import io
import zipfile
from datetime import timedelta

from sqlalchemy import select

from app import ai_engine
from app.core.encryption import encrypt_str
from app.core.utils import utcnow
from app.db.models import AccessLog, AuditLog
from app.db.session import AsyncSessionLocal
from app.services_admin import cleanup_logs
from tests.helpers import admin_headers, guest_consent, upload_and_parse


async def test_model_config_crud_test_activate_and_overseas_block(client, monkeypatch):
    headers = await admin_headers(client)
    payload = {
        "provider": "acme",
        "region": "overseas",
        "base_url": "https://example.com/v1",
        "model_name": "m1",
        "api_key": "sk-secret-value",
    }
    r = await client.post("/api/model-configs", json=payload, headers=headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "OVERSEAS_MODEL_BLOCKED"

    payload["region"] = "domestic"
    r = await client.post("/api/model-configs", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    cfg = r.json()
    assert cfg["has_api_key"] is True
    assert "api_key" not in cfg and "sk-secret-value" not in r.text
    r = await client.get("/api/model-configs", headers=headers)
    assert "sk-secret-value" not in r.text and len(r.json()) == 1

    # activate before test -> 409
    r = await client.post(f"/api/model-configs/{cfg['id']}/activate", headers=headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MODEL_NOT_VERIFIED"

    async def fake_test(base_url, model_name, api_key, timeout_s):
        assert api_key == "sk-secret-value"
        return {"ok": True, "error_code": None, "latency_ms": 5}

    monkeypatch.setattr(ai_engine, "test_openai_compatible", fake_test)
    r = await client.post(f"/api/model-configs/{cfg['id']}/test", headers=headers)
    assert r.status_code == 200 and r.json()["ok"] is True
    r = await client.post(f"/api/model-configs/{cfg['id']}/activate", headers=headers)
    assert r.status_code == 200 and r.json()["is_active"] is True

    # second config activates -> first inactive
    payload2 = dict(payload, provider="acme2", model_name="m2")
    r2 = await client.post("/api/model-configs", json=payload2, headers=headers)
    cfg2 = r2.json()
    r = await client.post(f"/api/model-configs/{cfg2['id']}/test", headers=headers)
    assert r.status_code == 200
    r = await client.post(f"/api/model-configs/{cfg2['id']}/activate", headers=headers)
    assert r.status_code == 200
    configs = (await client.get("/api/model-configs", headers=headers)).json()
    active = [c for c in configs if c["is_active"]]
    assert len(active) == 1 and active[0]["id"] == cfg2["id"]

    r = await client.post(f"/api/model-configs/{cfg2['id']}/deactivate", headers=headers)
    assert r.status_code == 200 and r.json()["is_active"] is False


async def test_access_logs_audit_ai_logs_cleanup_and_export(client):
    headers = await admin_headers(client)
    await guest_consent(client)
    content = "# 注意力机制\n\n注意力机制是核心组件，联系人手机 13812345678。\n"
    doc = await upload_and_parse(client, headers, "含PII资料.md", content)
    session = (
        await client.post(
            "/api/chat/sessions", json={"selected_document_id": doc["id"]}, headers=headers
        )
    ).json()
    r = await client.post(
        f"/api/chat/sessions/{session['id']}/messages",
        json={"question": "注意力机制是什么"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["citations"]
    r = await client.put(
        f"/api/documents/{doc['id']}/note",
        json={"content": "我的笔记：13812345678 注意力机制"},
        headers=headers,
    )
    assert r.status_code == 200

    # visit + access logs
    r = await client.post("/api/public/visit", json={"path": "/progress"})
    assert r.status_code == 204
    r = await client.get("/api/access-logs?mode=guest", headers=headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and all("ip_masked" in i and "ip_encrypted" not in i for i in items)

    # AI logs
    r = await client.get("/api/ai-logs?task_type=chat", headers=headers)
    assert r.status_code == 200 and r.json()["total"] >= 1
    log = r.json()["items"][0]
    assert log["model_version"] == "builtin:fallback:local" and log["prompt_version"] == "prompt-v1"

    # audit logs & CSV
    r = await client.get("/api/audit-logs", headers=headers)
    assert r.status_code == 200 and r.json()["total"] >= 1
    r = await client.get("/api/audit-logs/export?format=csv", headers=headers)
    assert r.status_code == 200 and r.content.startswith(b"\xef\xbb\xbf")

    # cleanup old access log
    async with AsyncSessionLocal() as s:
        old = AccessLog(
            ip_encrypted=encrypt_str("10.1.2.3"),
            ip_masked="10.1.***.3",
            access_time=utcnow() - timedelta(days=100),
            path="/old",
            mode="guest",
            created_at=utcnow() - timedelta(days=100),
        )
        s.add(old)
        await s.commit()
        old_id = old.id
    async with AsyncSessionLocal() as s:
        removed = await cleanup_logs(s)
        await s.commit()
        assert removed["access_logs"] >= 1
    async with AsyncSessionLocal() as s:
        assert await s.get(AccessLog, old_id) is None
        cleanup_audit = (
            (await s.execute(select(AuditLog).where(AuditLog.event_type == "ACCESS_LOG_CLEANUP")))
            .scalars()
            .all()
        )
        assert cleanup_audit

    # export default
    r = await client.get("/api/export/my-data", headers=headers)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    assert "manifest.json" in names and "notes.json" in names and "assessments.json" in names
    assert not any(n.startswith("chats") for n in names)
    manifest = __import__("json").loads(zf.read("manifest.json"))
    assert manifest["include"] == ["documents", "notes", "assessments", "reports"]
    assert manifest["pii_masked"] is True and manifest["original_files_unchanged"] is True
    notes_text = zf.read("notes.json").decode("utf-8")
    assert "[PHONE]" in notes_text and "13812345678" not in notes_text
    doc_files = [n for n in names if n.startswith("documents/")]
    assert doc_files and "13812345678" in zf.read(doc_files[0]).decode(
        "utf-8"
    )  # original unchanged

    # invalid include
    r = await client.get("/api/export/my-data?include=unknown", headers=headers)
    assert r.status_code == 422
    r = await client.get("/api/export/my-data?include=chats,access_logs,ai_logs", headers=headers)
    assert r.status_code == 200
    zf2 = zipfile.ZipFile(io.BytesIO(r.content))
    names2 = set(zf2.namelist())
    assert {"chats.json", "access_logs_masked.json", "ai_logs.json"}.issubset(names2)
    assert "13812345678" not in zf2.read("chats.json").decode("utf-8")
    # DATA_EXPORT audit recorded
    r = await client.get("/api/audit-logs?event_type=DATA_EXPORT", headers=headers)
    assert r.json()["total"] >= 2

    # guest forbidden on admin export
    r = await client.get("/api/export/my-data")
    assert r.status_code == 403
