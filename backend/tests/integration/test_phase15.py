from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import ai_engine
from app.core.logging import get_alerts
from app.core.utils import utcnow
from app.db.models import (
    AiCallLog,
    AnalyticsEvent,
    AuditLog,
    ExamAttempt,
    TaskJob,
)
from app.db.session import AsyncSessionLocal
from app.main import app
from app.services_admin import cleanup_logs
from app.services_chat import check_budget_alert, record_ai_log, write_access_log
from app.services_papers import auto_submit_timed_out_attempts
from app.tasks import check_queue_backlog
from tests.helpers import (
    admin_headers,
    guest_consent,
    run_tasks,
    setup_doc_and_paper,
    upload_and_parse,
    upload_md,
)


async def _activate_external_model(client, headers, monkeypatch):
    async def fake_test(base_url, model_name, api_key, timeout_s):
        return {"ok": True, "error_code": None, "latency_ms": 1}

    monkeypatch.setattr(ai_engine, "test_openai_compatible", fake_test)
    payload = {
        "provider": "acme",
        "region": "domestic",
        "base_url": "https://example.com/v1",
        "model_name": "m-ext",
        "api_key": "sk-phase15",
    }
    r = await client.post("/api/model-configs", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    cfg = r.json()
    r = await client.post(f"/api/model-configs/{cfg['id']}/test", headers=headers)
    assert r.status_code == 200
    r = await client.post(f"/api/model-configs/{cfg['id']}/activate", headers=headers)
    assert r.status_code == 200
    return cfg


def test_openapi_response_schemas_and_query_params():
    spec = app.openapi()
    missing = []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if not isinstance(op, dict):
                continue
            resp = op.get("responses", {}).get("200", {})
            content = resp.get("content", {})
            if "application/json" in content and not content["application/json"].get("schema"):
                missing.append((method.upper(), path))
    assert missing == []
    params = spec["paths"]["/api/documents"]["get"].get("parameters", [])
    names = {p["name"]: p for p in params}
    assert "page" in names and "page_size" in names
    assert names["page_size"]["schema"].get("maximum") == 100


async def test_external_model_all_ai_tasks_masks_pii_and_records_version(client, monkeypatch):
    headers = await admin_headers(client)
    await guest_consent(client)
    await _activate_external_model(client, headers, monkeypatch)
    captured: list[str] = []

    async def fake_external(base_url, model_name, api_key, timeout_s, messages):
        content = messages[-1]["content"]
        captured.append(content)
        if "核心知识点" in content:
            return '["注意力机制"]'
        if "生成结构化试题" in content:
            return json.dumps(
                [
                    {
                        "type": "single_choice",
                        "difficulty": "easy",
                        "content": "以下哪项正确？",
                        "options": [
                            {"key": "A", "text": "注意力机制"},
                            {"key": "B", "text": "无关"},
                            {"key": "C", "text": "无关2"},
                            {"key": "D", "text": "无关3"},
                        ],
                        "standard_answer": "A",
                        "scoring_points": None,
                        "knowledge_points": ["注意力机制"],
                    },
                    {
                        "type": "short_answer",
                        "difficulty": "medium",
                        "content": "请简述注意力机制",
                        "options": None,
                        "standard_answer": "注意力机制",
                        "scoring_points": [{"point": "注意力机制", "weight": 1}],
                        "knowledge_points": ["注意力机制"],
                    },
                ],
                ensure_ascii=False,
            )
        if "评分要点" in content:
            return json.dumps(
                {
                    "point_hits": [{"point": "注意力机制", "hit": True}],
                    "correct_points": ["注意力机制"],
                    "weak_points": [],
                    "improvement": "回答正确",
                },
                ensure_ascii=False,
            )
        if "学习建议" in content:
            return '["建议一：复习注意力机制", "建议二：完成错题"]'
        return "外部模型回答：注意力机制"

    monkeypatch.setattr(ai_engine, "external_chat", fake_external)
    content = "# 注意力机制\n\n注意力机制是核心组件，联系人手机 13812345678。\n"
    doc = await upload_md(client, headers, "外部模型资料.md", content)
    await run_tasks()
    r = await client.get(f"/api/documents/{doc['id']}", headers=headers)
    assert r.json()["status"] == "completed"

    # knowledge extraction used external model
    async with AsyncSessionLocal() as s:
        logs = (
            (await s.execute(select(AiCallLog).where(AiCallLog.task_type == "knowledge_extract")))
            .scalars()
            .all()
        )
    assert logs and logs[-1].model_version.startswith("acme:m-ext:")

    # paper generation used external model
    r = await client.post(
        "/api/papers",
        json={
            "document_ids": [doc["id"]],
            "question_count": 2,
            "type_counts": {"single_choice": 1, "true_false": 0, "short_answer": 1},
        },
        headers=headers,
    )
    assert r.status_code == 201
    paper_id = r.json()["id"]
    await run_tasks()
    paper = (await client.get(f"/api/papers/{paper_id}", headers=headers)).json()
    assert paper["status"] == "generated" and paper["question_count"] == 2

    r = await client.post(f"/api/papers/{paper_id}/attempts", headers=headers)
    attempt = r.json()
    answers = [
        {"question_id": q["id"], "user_answer": q["standard_answer"]} for q in paper["questions"]
    ]
    r = await client.post(
        f"/api/attempts/{attempt['id']}/submit", json={"answers": answers}, headers=headers
    )
    assert r.status_code == 200
    await run_tasks()
    r = await client.get(f"/api/attempts/{attempt['id']}/result", headers=headers)
    assert r.status_code == 200 and r.json()["score"] == 100.0

    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    r = await client.post(
        "/api/reports", json={"date_from": today, "date_to": today}, headers=headers
    )
    assert r.status_code == 201
    await run_tasks()
    report = (await client.get(f"/api/reports/{r.json()['id']}", headers=headers)).json()
    assert report["status"] == "generated"
    assert "建议一" in " ".join(report["summary_json"]["suggestions"])

    async with AsyncSessionLocal() as s:
        logs = (await s.execute(select(AiCallLog))).scalars().all()
    versions = {log.task_type: log.model_version for log in logs}
    for task_type in ("knowledge_extract", "paper_generate", "grading", "report_generate"):
        assert versions.get(task_type, "").startswith("acme:m-ext:"), (task_type, versions)
    assert captured and all("13812345678" not in c for c in captured)
    assert any("[PHONE]" in c for c in captured)

    # chat external call also masks PII
    r = await client.post(
        "/api/chat/sessions",
        json={"selected_document_id": doc["id"], "api_enabled": True},
        headers=headers,
    )
    assert r.status_code == 201
    sid = r.json()["id"]
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages",
        json={"question": "我的手机 13812345678，注意力机制是什么"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert "13812345678" not in captured[-1] and "[PHONE]" in captured[-1]


async def test_circuit_breaker_and_503_takeover(client, monkeypatch):
    headers = await admin_headers(client)
    await guest_consent(client)
    doc = await upload_and_parse(client, headers)
    await _activate_external_model(client, headers, monkeypatch)
    session = (
        await client.post(
            "/api/chat/sessions",
            json={"selected_document_id": doc["id"], "api_enabled": True},
            headers=headers,
        )
    ).json()
    sid = session["id"]
    calls = {"n": 0}

    async def failing_external(*args, **kwargs):
        calls["n"] += 1
        raise RuntimeError("upstream down")

    monkeypatch.setattr(ai_engine, "external_chat", failing_external)
    for i in range(3):
        r = await client.post(
            f"/api/chat/sessions/{sid}/messages",
            json={"question": f"注意力机制是什么 {i}"},
            headers=headers,
        )
        assert r.status_code == 200 and r.json()["fallback_used"] is True
    assert calls["n"] == 3
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages",
        json={"question": "注意力机制是什么 4"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["fallback_used"] is True
    assert calls["n"] == 3  # circuit open: external not called
    assert any(a["kind"] == "external_model_circuit_open" for a in get_alerts())

    # both external and builtin fail -> 503 takeover payload + audit
    ai_engine.reset_circuits()
    monkeypatch.setattr(ai_engine, "external_chat", failing_external)

    def broken_builtin(*args, **kwargs):
        raise RuntimeError("builtin broken")

    monkeypatch.setattr(ai_engine, "builtin_chat_answer", broken_builtin)
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages",
        json={"question": "注意力机制是什么 5"},
        headers=headers,
    )
    assert r.status_code == 503
    err = r.json()["error"]
    assert err["code"] == "AI_SERVICE_UNAVAILABLE"
    details = err["details"]
    assert details["fallback_attempted"] is True
    assert details["continue_from"] == f"chat_session:{sid}"


async def test_confidence_draft_and_review_required(client, monkeypatch):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)
    await guest_consent(client)
    session = (
        await client.post(
            "/api/chat/sessions", json={"selected_document_id": doc["id"]}, headers=headers
        )
    ).json()
    monkeypatch.setattr(ai_engine, "retrieval_confidence", lambda q, r: 0.3)
    r = await client.post(
        f"/api/chat/sessions/{session['id']}/messages",
        json={"question": "注意力机制是什么"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["draft_flag"] is True
    low = ai_engine.grade_short_answer_builtin(
        [{"point": "要点甲", "weight": 1}, {"point": "要点乙", "weight": 1}],
        "只答了要点甲",
        10.0,
    )
    assert low["review_required"] is True
    high = ai_engine.grade_short_answer_builtin(
        [{"point": "要点甲", "weight": 1}, {"point": "要点乙", "weight": 1}],
        "要点甲 要点乙",
        10.0,
    )
    assert high["review_required"] is False


async def test_auto_timeout_scan_and_analytics_events(client):
    headers, doc, paper = await setup_doc_and_paper(client)
    r = await client.post("/api/public/visit", json={"path": "/learning"})
    assert r.status_code == 204
    r = await client.put(
        f"/api/documents/{doc['id']}/note", json={"content": "n1"}, headers=headers
    )
    assert r.status_code == 200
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
    assert r.status_code == 200
    msg_id = r.json()["message_id"]
    r = await client.post(
        f"/api/chat/messages/{msg_id}/feedback", json={"field_name": "answer"}, headers=headers
    )
    assert r.status_code == 201

    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    attempt_id = r.json()["id"]
    r = await client.post(
        f"/api/attempts/{attempt_id}/submit", json={"answers": []}, headers=headers
    )
    assert r.status_code == 200
    await run_tasks()
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    assert r.status_code == 201
    r = await client.post(f"/api/attempts/{r.json()['id']}/abandon", headers=headers)
    assert r.status_code == 200
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    r = await client.post(
        "/api/reports", json={"date_from": today, "date_to": today}, headers=headers
    )
    assert r.status_code == 201
    await run_tasks()

    # auto timeout scan (no GET access)
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    third_id = r.json()["id"]
    async with AsyncSessionLocal() as s:
        a = await s.get(ExamAttempt, third_id)
        a.started_at = utcnow() - timedelta(hours=3)
        await s.commit()
    async with AsyncSessionLocal() as s:
        changed = await auto_submit_timed_out_attempts(s)
        await s.commit()
    assert changed >= 1
    async with AsyncSessionLocal() as s:
        a = await s.get(ExamAttempt, third_id)
        assert a.status == "grading" and a.timeout_flag is True
    await run_tasks()

    async with AsyncSessionLocal() as s:
        events = {e.event_name for e in (await s.execute(select(AnalyticsEvent))).scalars().all()}
    expected = {
        "visit_page",
        "document_upload",
        "document_parse_done",
        "chat_send",
        "paper_create",
        "paper_submit",
        "paper_abandon",
        "report_generate",
        "note_autosave",
        "ai_feedback",
    }
    assert expected.issubset(events), expected - events


async def test_upload_multifile_malware_and_ppt_page_limit(client, tmp_path):
    headers = await admin_headers(client)
    r = await client.post(
        "/api/documents",
        files=[
            ("file", ("a.md", b"# A\n\ncontent", "text/markdown")),
            ("file", ("b.md", b"# B\n\ncontent", "text/markdown")),
        ],
        headers=headers,
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "MULTI_FILE_NOT_ALLOWED"

    r = await client.post(
        "/api/documents",
        files={"file": ("evil.md", b"# hi\n<script>alert(1)</script>", "text/markdown")},
        headers=headers,
    )
    assert r.status_code == 422 and "恶意" in r.json()["error"]["message"]

    r = await client.post(
        "/api/documents",
        files={"file": ("evil.pdf", b"%PDF-1.4\n/JavaScript (alert(1))", "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 422

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("ppt/vbaProject.bin", b"macro")
    r = await client.post(
        "/api/documents",
        files={
            "file": (
                "macro.pptx",
                zbuf.getvalue(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        headers=headers,
    )
    assert r.status_code == 422

    from pptx import Presentation

    prs = Presentation()
    for _ in range(301):
        prs.slides.add_slide(prs.slide_layouts[6])
    big = tmp_path / "big.pptx"
    prs.save(str(big))
    from app.services_documents import _ParseError, extract_pages

    try:
        extract_pages("pptx", big)
        raised = False
    except _ParseError as exc:
        raised = exc.code == "PAGE_LIMIT_EXCEEDED"
    assert raised is True


async def test_alerts_cleanup_audit_and_budget(client, monkeypatch):
    class BadSession:
        def add(self, obj):
            raise RuntimeError("db down")

    await write_access_log(BadSession(), "1.2.3.4", "/learning", "guest", "ua", "tag")
    assert any(a["kind"] == "access_log_write_failed" for a in get_alerts())

    monkeypatch.setattr("app.tasks.settings.task_queue_alert_threshold", 1)
    async with AsyncSessionLocal() as s:
        s.add(
            TaskJob(task_type="cleanup_logs", target_type="x", target_id="1", idempotency_key="q1")
        )
        s.add(
            TaskJob(task_type="cleanup_logs", target_type="x", target_id="2", idempotency_key="q2")
        )
        await s.commit()
    await check_queue_backlog()
    assert any(a["kind"] == "task_queue_backlog" for a in get_alerts())

    monkeypatch.setattr("app.services_chat.settings.monthly_budget_alert_usd", 1.0)
    async with AsyncSessionLocal() as s:
        await record_ai_log(
            s,
            "chat",
            "builtin:fallback:local",
            None,
            1,
            False,
            status="failed",
            error_code="X",
            token_usage={"cost_usd": 2.5},
        )
        await check_budget_alert(s)
        await s.commit()
    alerts = [a["kind"] for a in get_alerts()]
    assert "ai_call_failed" in alerts and "ai_budget_exceeded" in alerts

    async with AsyncSessionLocal() as s:
        s.add(
            AiCallLog(
                task_type="chat",
                model_version="builtin:fallback:local",
                prompt_version="prompt-v1",
                rule_version="rules-v1",
                created_at=utcnow() - timedelta(days=200),
            )
        )
        await s.commit()
    async with AsyncSessionLocal() as s:
        removed = await cleanup_logs(s)
        await s.commit()
    assert removed["ai_logs"] >= 1
    async with AsyncSessionLocal() as s:
        audits = (
            (await s.execute(select(AuditLog).where(AuditLog.event_type == "ACCESS_LOG_CLEANUP")))
            .scalars()
            .all()
        )
    assert audits and audits[-1].detail.get("removed_ai_logs", 0) >= 1
