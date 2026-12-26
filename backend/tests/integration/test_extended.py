from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO

from sqlalchemy import select

from app import ai_engine
from app.core.encryption import encrypt_str
from app.core.utils import utcnow
from app.db.models import AccessLog, AiCallLog, AuditLog, ChatSession, ExamAttempt
from app.db.session import AsyncSessionLocal
from app.services_admin import cleanup_logs
from tests.helpers import (
    admin_headers,
    guest_consent,
    run_tasks,
    setup_doc_and_paper,
    upload_and_parse,
    upload_md,
)


async def test_parse_pdf_pptx_long_md_and_failed_retry(client, monkeypatch):
    headers = await admin_headers(client)

    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Attention mechanism is a key component of Transformer.")
    pdf_bytes = pdf.tobytes()
    r = await client.post(
        "/api/documents",
        files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    pdf_doc = r.json()
    await run_tasks()
    r = await client.get(f"/api/documents/{pdf_doc['id']}", headers=headers)
    assert r.json()["status"] == "completed" and r.json()["page_count"] == 1

    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tb = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
    tb.text_frame.text = "Tokenization splits text into tokens for language modeling."
    buf = BytesIO()
    prs.save(buf)
    r = await client.post(
        "/api/documents",
        files={
            "file": (
                "slides.pptx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    ppt_doc = r.json()
    await run_tasks()
    r = await client.get(f"/api/documents/{ppt_doc['id']}", headers=headers)
    assert r.json()["status"] == "completed" and r.json()["page_count"] == 1

    long_md = "# 长文\n\n" + ("这是一个很长的句子，用于测试切片逻辑。" * 90)
    doc_long = await upload_md(client, headers, "长文.md", long_md)
    await run_tasks()
    r = await client.get(f"/api/documents/{doc_long['id']}", headers=headers)
    assert r.json()["status"] == "completed" and r.json()["chunk_count"] >= 2

    # corrupt/unsupported ppt parse fails then manual retry allowed
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    r = await client.post(
        "/api/documents",
        files={
            "file": (
                "legacy.ppt",
                bytes.fromhex("D0CF11E0") + b"0" * 64,
                "application/vnd.ms-powerpoint",
            )
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    ppt_old = r.json()
    await run_tasks()
    r = await client.get(f"/api/documents/{ppt_old['id']}", headers=headers)
    assert r.json()["status"] == "failed" and r.json()["fail_code"] == "PARSE_FAILED"
    r = await client.post(f"/api/documents/{ppt_old['id']}/retry", headers=headers)
    assert r.status_code == 202
    await run_tasks()
    r = await client.get(f"/api/documents/{ppt_old['id']}", headers=headers)
    assert r.json()["status"] == "failed"
    # already parsing -> 200 idempotent
    r = await client.get(f"/api/documents/{ppt_old['id']}", headers=headers)
    assert r.status_code == 200


async def test_exam_timeout_regrade_and_delete_snapshot(client, monkeypatch):
    headers, doc, paper = await setup_doc_and_paper(client)
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    attempt_id = r.json()["id"]
    async with AsyncSessionLocal() as s:
        a = await s.get(ExamAttempt, attempt_id)
        a.started_at = utcnow() - timedelta(hours=3)
        await s.commit()
    r = await client.get(f"/api/attempts/{attempt_id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["timeout_flag"] is True and r.json()["status"] == "grading"
    await run_tasks()
    r = await client.get(f"/api/attempts/{attempt_id}/result", headers=headers)
    assert r.status_code == 200 and r.json()["timeout_flag"] is True

    # regrade: second attempt, force grading failure then retry
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    assert r.status_code == 201
    second_id = r.json()["id"]
    r = await client.post(
        f"/api/attempts/{second_id}/submit", json={"answers": []}, headers=headers
    )
    assert r.status_code == 200
    import app.services_papers as sp

    original = sp.ai.grade_short_answer_builtin
    monkeypatch.setattr(
        sp.ai,
        "grade_short_answer_builtin",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("grader down")),
    )
    await run_tasks()
    async with AsyncSessionLocal() as s:
        a = await s.get(ExamAttempt, second_id)
        assert a.status == "grading_failed" and a.grading_fail_code == "GRADING_AI_ERROR"
    r = await client.post(f"/api/attempts/{second_id}/regrade", headers=headers)
    assert r.status_code == 202
    monkeypatch.setattr(sp.ai, "grade_short_answer_builtin", original)
    await run_tasks()
    r = await client.get(f"/api/attempts/{second_id}/result", headers=headers)
    assert r.status_code == 200

    # delete doc -> paper snapshot flag; cannot create new paper from deleted doc
    r = await client.delete(f"/api/documents/{doc['id']}", headers=headers)
    assert r.status_code == 204
    r = await client.get(f"/api/papers/{paper['id']}", headers=headers)
    assert r.json()["documents"][0]["source_deleted"] is True
    r = await client.post(
        "/api/papers",
        json={"document_ids": [doc["id"]], "question_count": 3},
        headers=headers,
    )
    assert r.status_code == 404


async def test_external_model_consent_switch_update_and_fallback(client, monkeypatch):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)

    async def fake_test(base_url, model_name, api_key, timeout_s):
        return {"ok": True, "error_code": None, "latency_ms": 3}

    monkeypatch.setattr(ai_engine, "test_openai_compatible", fake_test)
    config_payload = {
        "provider": "acme",
        "region": "domestic",
        "base_url": "https://example.com/v1",
        "model_name": "m1",
        "api_key": "sk-ext-1",
    }
    r = await client.post("/api/model-configs", json=config_payload, headers=headers)
    assert r.status_code == 201
    cfg = r.json()
    r = await client.post(f"/api/model-configs/{cfg['id']}/test", headers=headers)
    assert r.status_code == 200
    r = await client.post(f"/api/model-configs/{cfg['id']}/activate", headers=headers)
    assert r.status_code == 200

    r = await client.post(
        "/api/chat/sessions",
        json={"selected_document_id": doc["id"], "api_enabled": True},
        headers=headers,
    )
    assert r.status_code == 201
    sid = r.json()["id"]
    # no consent yet -> 403
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages", json={"question": "注意力机制是什么"}, headers=headers
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "CONSENT_REQUIRED"

    await guest_consent(client)

    async def fake_external(base_url, model_name, api_key, timeout_s, messages):
        return "外部模型回答：注意力机制是核心组件"

    monkeypatch.setattr(ai_engine, "external_chat", fake_external)
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages", json={"question": "注意力机制是什么"}, headers=headers
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["answer"].startswith("外部模型回答")
    assert data["fallback_used"] is False
    assert data["versions"]["model_version"].startswith("acme:m1:")

    async def failing_external(*args, **kwargs):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(ai_engine, "external_chat", failing_external)
    r = await client.post(
        f"/api/chat/sessions/{sid}/messages", json={"question": "注意力机制是什么"}, headers=headers
    )
    assert r.status_code == 200
    assert r.json()["fallback_used"] is True
    assert r.json()["versions"]["model_version"] == "builtin:fallback:local"

    # update config (api_key optional, region overseas blocked)
    r = await client.put(
        f"/api/model-configs/{cfg['id']}",
        json={"provider": "acme2", "api_key": "new-key"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["provider"] == "acme2"
    assert "new-key" not in r.text
    r = await client.put(
        f"/api/model-configs/{cfg['id']}", json={"region": "overseas"}, headers=headers
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "OVERSEAS_MODEL_BLOCKED"


async def test_paper_failure_paths_regenerate_and_report_retry(client, monkeypatch):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)
    import app.services_papers as sp

    original_gen = sp.ai.builtin_generate_questions
    monkeypatch.setattr(sp.ai, "builtin_generate_questions", lambda texts, counts: ([], 0))
    r = await client.post(
        "/api/papers", json={"document_ids": [doc["id"]], "question_count": 3}, headers=headers
    )
    assert r.status_code == 201
    bad_paper = r.json()
    await run_tasks()
    r = await client.get(f"/api/papers/{bad_paper['id']}", headers=headers)
    assert (
        r.json()["status"] == "generation_failed"
        and r.json()["fail_code"] == "INSUFFICIENT_CONTENT"
    )
    monkeypatch.setattr(sp.ai, "builtin_generate_questions", original_gen)
    r = await client.post(f"/api/papers/{bad_paper['id']}/regenerate", headers=headers)
    assert r.status_code == 201
    await run_tasks()
    r = await client.get(f"/api/papers/{r.json()['id']}", headers=headers)
    assert r.json()["status"] == "generated"

    # invalid structured output -> generation_failed OUTPUT_INVALID
    monkeypatch.setattr(
        sp.ai,
        "builtin_generate_questions",
        lambda texts, counts: (
            [{"type": "single_choice", "options": [], "content": "x", "standard_answer": "A"}],
            1,
        ),
    )
    r = await client.post(
        "/api/papers", json={"document_ids": [doc["id"]], "question_count": 1}, headers=headers
    )
    await run_tasks()
    r = await client.get(f"/api/papers/{r.json()['id']}", headers=headers)
    assert r.json()["status"] == "generation_failed" and r.json()["fail_code"] == "OUTPUT_INVALID"
    monkeypatch.setattr(sp.ai, "builtin_generate_questions", original_gen)

    # report PDF failure -> md still available; retry after restore -> generated
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    original_pdf = sp.render_pdf
    monkeypatch.setattr(
        sp, "render_pdf", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("pdf down"))
    )
    r = await client.post(
        "/api/reports", json={"date_from": today, "date_to": today}, headers=headers
    )
    assert r.status_code == 201
    report = r.json()
    await run_tasks()
    r = await client.get(f"/api/reports/{report['id']}", headers=headers)
    body = r.json()
    assert body["status"] == "generation_failed" and body["fail_code"] == "PDF_RENDER_FAILED"
    assert body["has_md"] is True and body["has_pdf"] is False
    r = await client.get(f"/api/reports/{report['id']}/preview?format=md", headers=headers)
    assert r.status_code == 200
    r = await client.get(f"/api/reports/{report['id']}/download?format=md", headers=headers)
    assert r.status_code == 200
    r = await client.get(f"/api/reports/{report['id']}/download?format=pdf", headers=headers)
    assert r.status_code == 409
    r = await client.post(f"/api/reports/{report['id']}/retry", headers=headers)
    assert r.status_code == 202
    monkeypatch.setattr(sp, "render_pdf", original_pdf)
    await run_tasks()
    r = await client.get(f"/api/reports/{report['id']}", headers=headers)
    assert r.json()["status"] == "generated" and r.json()["has_pdf"] is True
    r = await client.get(f"/api/reports/{report['id']}/preview?format=pdf", headers=headers)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"


async def test_cleanup_ai_empty_sessions_and_access_filters(client):
    headers = await admin_headers(client)
    async with AsyncSessionLocal() as s:
        s.add(
            AccessLog(
                ip_encrypted=encrypt_str("10.9.8.7"),
                ip_masked="10.9.***.7",
                access_time=utcnow() - timedelta(days=120),
                path="/old",
                mode="guest",
                created_at=utcnow() - timedelta(days=120),
            )
        )
        s.add(
            AiCallLog(
                task_type="chat",
                model_version="builtin:fallback:local",
                prompt_version="prompt-v1",
                rule_version="rules-v1",
                created_at=utcnow() - timedelta(days=200),
            )
        )
        s.add(
            ChatSession(
                role="guest",
                owner_key="old-owner",
                created_at=utcnow() - timedelta(days=3),
                updated_at=utcnow() - timedelta(days=3),
            )
        )
        await s.commit()
    async with AsyncSessionLocal() as s:
        removed = await cleanup_logs(s)
        await s.commit()
    assert (
        removed["access_logs"] >= 1 and removed["ai_logs"] >= 1 and removed["empty_sessions"] >= 1
    )
    async with AsyncSessionLocal() as s:
        assert (
            (await s.execute(select(AuditLog).where(AuditLog.event_type == "ACCESS_LOG_CLEANUP")))
            .scalars()
            .first()
        )

    r = await client.get(
        "/api/access-logs?date_from=2020-01-01&date_to=2020-01-02", headers=headers
    )
    assert r.status_code == 200 and r.json()["total"] == 0
    r = await client.get("/api/access-logs?page_size=0", headers=headers)
    assert r.status_code == 422
    r = await client.get("/api/audit-logs?event_type=ACCESS_LOG_CLEANUP", headers=headers)
    assert r.status_code == 200 and r.json()["total"] >= 1
    r = await client.get("/api/ai-logs?task_type=chat", headers=headers)
    assert r.status_code == 200


async def test_progress_cross_doc_aggregation_and_deleted_filter(client):
    headers = await admin_headers(client)
    content = "# 注意力机制\n\n注意力机制是 Transformer 的核心组件，用于计算查询与键的相似度。\n"
    doc1 = await upload_and_parse(client, headers, "资料一.md", content)
    doc2 = await upload_and_parse(client, headers, "资料二.md", content)
    r = await client.post(
        "/api/papers",
        json={
            "document_ids": [doc1["id"], doc2["id"]],
            "question_count": 3,
            "type_counts": {"single_choice": 1, "true_false": 1, "short_answer": 1},
        },
        headers=headers,
    )
    assert r.status_code == 201
    paper_id = r.json()["id"]
    await run_tasks()
    paper = (await client.get(f"/api/papers/{paper_id}", headers=headers)).json()
    assert paper["status"] == "generated"
    attempt = (await client.post(f"/api/papers/{paper_id}/attempts", headers=headers)).json()
    answers = [
        {"question_id": q["id"], "user_answer": q["standard_answer"]} for q in paper["questions"]
    ]
    r = await client.post(
        f"/api/attempts/{attempt['id']}/submit", json={"answers": answers}, headers=headers
    )
    assert r.status_code == 200
    await run_tasks()

    r = await client.get("/api/progress/overview", headers=headers)
    ov = r.json()
    assert ov["cards"]["documents_total"] == 2
    assert ov["cards"]["mastered_documents"] == 2
    kp = [k for k in ov["knowledge_points"] if k["normalized_name"] == "注意力机制"][0]
    assert set(kp["document_names"]) == {"资料一.md", "资料二.md"}
    assert kp["mastery"] == 100.0 and kp["level"] == "mastered"

    # delete one doc -> excluded from progress aggregation and cards
    await client.delete(f"/api/documents/{doc1['id']}", headers=headers)
    r = await client.get("/api/progress/overview", headers=headers)
    ov2 = r.json()
    assert ov2["cards"]["documents_total"] == 1
    kp2 = [k for k in ov2["knowledge_points"] if k["normalized_name"] == "注意力机制"][0]
    assert kp2["document_names"] == ["资料二.md"]
