from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import ai_engine
from app.core.config import settings
from app.db.models import AiCallLog, AnalyticsEvent, AuditLog, FeedbackRecord, PrivacyConsent
from app.db.session import AsyncSessionLocal
from app.main import app
from tests.helpers import admin_headers, guest_consent, run_tasks, upload_and_parse, upload_md


async def test_filter_query_validation_returns_422(client):
    headers = await admin_headers(client)
    bad_urls = [
        "/api/access-logs?date_from=2026-99-99&date_to=2026-01-01",
        "/api/access-logs?date_from=bad&date_to=bad",
        "/api/access-logs?date_from=2026-01-01",
        "/api/access-logs?mode=hacker",
        "/api/ai-logs?task_type=unknown",
        "/api/ai-logs?date_from=2026-02-30&date_to=2026-03-01",
        "/api/audit-logs?date_from=2026-01-01",
    ]
    for url in bad_urls:
        r = await client.get(url, headers=headers)
        assert r.status_code == 422, (url, r.status_code, r.text)
        assert r.json()["error"]["code"] == "VALIDATION_ERROR", url
    # valid filters still work
    r = await client.get(
        "/api/access-logs?date_from=2026-01-01&date_to=2026-01-02&mode=guest", headers=headers
    )
    assert r.status_code == 200
    r = await client.get("/api/ai-logs?task_type=chat", headers=headers)
    assert r.status_code == 200


def _resolve(spec: dict, schema: dict) -> tuple[str | None, dict]:
    if "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        return name, spec["components"]["schemas"][name]
    return schema.get("title"), schema


def test_openapi_field_level_response_models():
    spec = app.openapi()
    doc_get = spec["paths"]["/api/documents"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    _, page_schema = _resolve(spec, doc_get)
    assert "items" in page_schema["properties"] and "total" in page_schema["properties"]
    item_ref = page_schema["properties"]["items"]["items"]
    name, doc_schema = _resolve(spec, item_ref)
    assert name == "DocumentResponse"
    assert {"file_name", "status", "chunk_count", "fail_code"}.issubset(doc_schema["properties"])

    progress = spec["paths"]["/api/progress/overview"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    _, progress_schema = _resolve(spec, progress)
    assert {"cards", "knowledge_points", "weak_points", "documents"}.issubset(
        progress_schema["properties"]
    )
    result = spec["paths"]["/api/attempts/{attempt_id}/result"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    _, result_schema = _resolve(spec, result)
    assert {"score", "questions", "history"}.issubset(result_schema["properties"])
    chat = spec["paths"]["/api/chat/sessions"]["post"]["responses"]["201"]["content"][
        "application/json"
    ]["schema"]
    name, chat_schema = _resolve(spec, chat)
    assert name == "ChatSessionResponse"
    assert {"selected_document_id", "api_enabled", "message_count"}.issubset(
        chat_schema["properties"]
    )
    assert "AnyObject" not in json.dumps(spec)


async def test_external_ai_tasks_require_privacy_consent(client, monkeypatch):
    headers = await admin_headers(client)

    async def fake_test(base_url, model_name, api_key, timeout_s):
        return {"ok": True, "error_code": None, "latency_ms": 1}

    monkeypatch.setattr(ai_engine, "test_openai_compatible", fake_test)
    r = await client.post(
        "/api/model-configs",
        json={
            "provider": "acme",
            "region": "domestic",
            "base_url": "https://example.com/v1",
            "model_name": "m1",
            "api_key": "sk-consent",
        },
        headers=headers,
    )
    cfg = r.json()
    await client.post(f"/api/model-configs/{cfg['id']}/test", headers=headers)
    await client.post(f"/api/model-configs/{cfg['id']}/activate", headers=headers)

    calls = {"n": 0}

    async def fake_external(base_url, model_name, api_key, timeout_s, messages):
        calls["n"] += 1
        return '["注意力机制"]'

    monkeypatch.setattr(ai_engine, "external_chat", fake_external)

    doc1 = await upload_md(client, headers, "未同意.md", "# 注意力机制\n\n注意力机制内容。\n")
    await run_tasks()
    assert calls["n"] == 0
    async with AsyncSessionLocal() as s:
        audit = (
            (
                await s.execute(
                    select(AuditLog).where(AuditLog.event_type == "AI_EXTERNAL_BLOCKED_NO_CONSENT")
                )
            )
            .scalars()
            .all()
        )
        logs = (
            (await s.execute(select(AiCallLog).where(AiCallLog.task_type == "knowledge_extract")))
            .scalars()
            .all()
        )
    assert audit
    assert logs and logs[-1].model_version == "builtin:fallback:local" and logs[-1].fallback_used

    # consent recorded by another session must not unlock this initiator's background tasks
    async with AsyncSessionLocal() as s:
        s.add(
            PrivacyConsent(
                session_tag="another-session-tag",
                notice_version=settings.privacy_notice_version,
            )
        )
        await s.commit()
    doc2 = await upload_md(client, headers, "他人同意.md", "# 位置编码\n\n位置编码内容。\n")
    await run_tasks()
    assert calls["n"] == 0
    async with AsyncSessionLocal() as s:
        audits = (
            (
                await s.execute(
                    select(AuditLog).where(AuditLog.event_type == "AI_EXTERNAL_BLOCKED_NO_CONSENT")
                )
            )
            .scalars()
            .all()
        )
        logs2 = (
            (
                await s.execute(
                    select(AiCallLog).where(
                        AiCallLog.task_type == "knowledge_extract",
                        AiCallLog.input_ref == doc2["id"],
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(audits) >= 2
    assert logs2 and logs2[-1].model_version == "builtin:fallback:local" and logs2[-1].fallback_used

    # initiator's own consent unlocks external model calls for its background tasks
    await guest_consent(client)
    doc3 = await upload_md(client, headers, "已同意.md", "# 预训练目标\n\n预训练目标内容。\n")
    await run_tasks()
    assert calls["n"] >= 1
    async with AsyncSessionLocal() as s:
        logs = (
            (
                await s.execute(
                    select(AiCallLog).where(
                        AiCallLog.task_type == "knowledge_extract",
                        AiCallLog.input_ref == doc3["id"],
                    )
                )
            )
            .scalars()
            .all()
        )
    assert any(log.model_version.startswith("acme:m1:") for log in logs)
    assert doc1["id"] and doc2["id"] and doc3["id"]


async def test_answer_feedback_links_grading_log_and_corrected_value(client):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)
    r = await client.post(
        "/api/papers", json={"document_ids": [doc["id"]], "question_count": 3}, headers=headers
    )
    paper_id = r.json()["id"]
    await run_tasks()
    paper = (await client.get(f"/api/papers/{paper_id}", headers=headers)).json()
    attempt = (await client.post(f"/api/papers/{paper_id}/attempts", headers=headers)).json()
    answers = [
        {"question_id": q["id"], "user_answer": q["standard_answer"]} for q in paper["questions"]
    ]
    await client.post(
        f"/api/attempts/{attempt['id']}/submit", json={"answers": answers}, headers=headers
    )
    await run_tasks()
    qid = paper["questions"][0]["id"]
    r = await client.post(
        f"/api/attempts/{attempt['id']}/questions/{qid}/feedback",
        json={
            "field_name": "ai_comment",
            "reason": "点评不对",
            "corrected_value": "应当说明注意力计算方式",
        },
        headers=headers,
    )
    assert r.status_code == 201
    async with AsyncSessionLocal() as s:
        fb = (
            (
                await s.execute(
                    select(FeedbackRecord)
                    .where(FeedbackRecord.target_type == "question_answer")
                    .order_by(FeedbackRecord.id.desc())
                )
            )
            .scalars()
            .first()
        )
        grading_log = (
            (
                await s.execute(
                    select(AiCallLog)
                    .where(AiCallLog.task_type == "grading", AiCallLog.input_ref == attempt["id"])
                    .order_by(AiCallLog.id.desc())
                )
            )
            .scalars()
            .first()
        )
    assert fb is not None
    assert fb.corrected_value == "应当说明注意力计算方式"
    assert grading_log is not None and fb.ai_log_id == grading_log.id


async def test_report_generate_failure_emits_analytics(client, monkeypatch):
    headers = await admin_headers(client)
    await upload_and_parse(client, headers)
    import app.services_papers as sp

    monkeypatch.setattr(
        sp, "render_markdown", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("md failed"))
    )
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    r = await client.post(
        "/api/reports", json={"date_from": today, "date_to": today}, headers=headers
    )
    report_id = r.json()["id"]
    await run_tasks()
    r = await client.get(f"/api/reports/{report_id}", headers=headers)
    assert r.json()["status"] == "generation_failed"
    async with AsyncSessionLocal() as s:
        events = (
            (
                await s.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.event_name == "report_generate",
                    )
                )
            )
            .scalars()
            .all()
        )
    assert any(
        e.payload.get("report_id") == report_id and e.payload.get("status") == "generation_failed"
        for e in events
    )
