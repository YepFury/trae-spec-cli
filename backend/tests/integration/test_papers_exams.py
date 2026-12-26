from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.helpers import admin_headers, run_tasks, upload_and_parse


async def _setup_doc_and_paper(client):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)
    r = await client.post(
        "/api/papers",
        json={
            "document_ids": [doc["id"]],
            "question_count": 3,
            "type_counts": {"single_choice": 1, "true_false": 1, "short_answer": 1},
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    paper = r.json()
    assert paper["status"] == "generating"
    await run_tasks()
    r = await client.get(f"/api/papers/{paper['id']}", headers=headers)
    assert r.status_code == 200
    paper = r.json()
    assert paper["status"] == "generated" and paper["question_count"] == 3
    assert len(paper["questions"]) == 3
    return headers, doc, paper


async def test_paper_create_validation_and_regenerate(client):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers)
    r = await client.post(
        "/api/papers",
        json={
            "document_ids": [doc["id"]],
            "question_count": 5,
            "type_counts": {"single_choice": 1, "true_false": 1, "short_answer": 1},
        },
        headers=headers,
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = await client.post(
        "/api/papers", json={"document_ids": [doc["id"]], "question_count": 51}, headers=headers
    )
    assert r.status_code == 422
    # default type counts (N=5 -> 3/1/1)
    r = await client.post(
        "/api/papers", json={"document_ids": [doc["id"]], "question_count": 5}, headers=headers
    )
    assert r.status_code == 201
    paper = r.json()
    assert paper["requested_type_counts"] == {
        "single_choice": 3,
        "true_false": 1,
        "short_answer": 1,
    }
    await run_tasks()
    r = await client.get(f"/api/papers/{paper['id']}", headers=headers)
    assert r.json()["status"] == "generated"
    r = await client.get("/api/papers", headers=headers)
    assert r.json()["total"] == 1 and r.json()["items"][0]["document_count"] == 1
    # regenerate on generated -> new paper record
    r = await client.post(f"/api/papers/{paper['id']}/regenerate", headers=headers)
    assert r.status_code == 201 and r.json()["id"] != paper["id"]
    await run_tasks()
    r = await client.get("/api/papers", headers=headers)
    assert r.json()["total"] == 2


async def test_exam_submit_grade_result_abandon_and_progress(client):
    headers, doc, paper = await _setup_doc_and_paper(client)
    # start attempt
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    assert r.status_code == 201, r.text
    attempt = r.json()
    attempt_id = attempt["id"]
    assert attempt["status"] == "in_progress"
    assert all("standard_answer" not in q for q in attempt["questions"])
    # re-enter returns same attempt 200
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    assert r.status_code == 200 and r.json()["id"] == attempt_id

    # submit all correct
    answers = [
        {"question_id": q["id"], "user_answer": q["standard_answer"]} for q in paper["questions"]
    ]
    r = await client.post(
        f"/api/attempts/{attempt_id}/submit", json={"answers": answers}, headers=headers
    )
    assert r.status_code == 200 and r.json()["status"] == "grading"
    # duplicate submit idempotent
    r = await client.post(
        f"/api/attempts/{attempt_id}/submit", json={"answers": answers}, headers=headers
    )
    assert r.status_code == 200 and r.json()["status"] == "grading"
    # result before completion -> 409
    r = await client.get(f"/api/attempts/{attempt_id}/result", headers=headers)
    assert r.status_code == 409
    await run_tasks()
    r = await client.get(f"/api/attempts/{attempt_id}/result", headers=headers)
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["score"] == 100.0 and result["correct_count"] == 3 and result["wrong_count"] == 0
    assert all(q["ai_comment"] is not None for q in result["questions"])
    short_q = [q for q in result["questions"] if q["type"] == "short_answer"][0]
    assert short_q["ai_comment"]["point_hits"]
    assert len(result["history"]) == 1

    # feedback on question answer
    r = await client.post(
        f"/api/attempts/{attempt_id}/questions/{short_q['id']}/feedback",
        json={"field_name": "ai_comment", "reason": "点评不准确"},
        headers=headers,
    )
    assert r.status_code == 201

    # re-exam and abandon
    r = await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)
    assert r.status_code == 201
    second_id = r.json()["id"]
    r = await client.post(f"/api/attempts/{second_id}/abandon", headers=headers)
    assert r.status_code == 200 and r.json()["score"] == 0.0 and r.json()["abandoned"] is True
    r = await client.post(f"/api/attempts/{second_id}/abandon", headers=headers)
    assert r.status_code == 200  # idempotent
    r = await client.post(
        f"/api/attempts/{second_id}/submit", json={"answers": []}, headers=headers
    )
    assert r.status_code == 409

    # progress overview
    r = await client.get("/api/progress/overview", headers=headers)
    assert r.status_code == 200, r.text
    overview = r.json()
    assert overview["cards"]["documents_total"] == 1
    assert overview["cards"]["average_score"] == 100.0
    assert overview["cards"]["weak_points_count"] == 0
    assert overview["knowledge_points"]
    assert any(
        k["assessed"] and k["mastery"] == 100.0 and k["level"] == "mastered"
        for k in overview["knowledge_points"]
    )


async def test_notes_reports_and_pdf(client):
    headers, doc, paper = await _setup_doc_and_paper(client)
    # note workflow
    r = await client.get(f"/api/documents/{doc['id']}/note", headers=headers)
    assert r.status_code == 200 and r.json()["content"] == ""
    r = await client.put(
        f"/api/documents/{doc['id']}/note",
        json={"content": "笔记一\n手机 13812345678\n" + "\n".join(f"第{i}行" for i in range(10))},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["save_status"] == "saved"
    r = await client.get(f"/api/documents/{doc['id']}/note", headers=headers)
    assert "笔记一" in r.json()["content"]
    # report requires learning data: today has upload
    today = datetime.now(timezone(timedelta(hours=8))).date()
    date_str = today.strftime("%Y-%m-%d")
    r = await client.post(
        "/api/reports", json={"date_from": "2020-01-01", "date_to": "2020-01-02"}, headers=headers
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "NO_LEARNING_DATA"
    r = await client.post(
        "/api/reports", json={"date_from": date_str, "date_to": date_str}, headers=headers
    )
    assert r.status_code == 201, r.text
    report = r.json()
    assert report["status"] == "generating" and report["version"] == 1
    await run_tasks()
    r = await client.get(f"/api/reports/{report['id']}", headers=headers)
    assert r.status_code == 200
    report = r.json()
    assert report["summary_json"]["range"]["date_from"] == date_str
    assert report["summary_json"]["learned"]
    assert report["status"] in ("generated", "generation_failed")
    if report["status"] == "generation_failed":
        assert report["fail_code"] == "PDF_RENDER_FAILED" and report["has_md"]
    r = await client.get(f"/api/reports/{report['id']}/preview?format=md", headers=headers)
    assert r.status_code == 200 and "学习报告" in r.text
    r = await client.get(f"/api/reports/{report['id']}/download?format=md", headers=headers)
    assert r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "")
    if report["status"] == "generated":
        r = await client.get(f"/api/reports/{report['id']}/download?format=pdf", headers=headers)
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    r = await client.post(f"/api/reports/{report['id']}/retry", headers=headers)
    assert r.status_code == 409  # not generation_failed (or generated)
    r = await client.delete(f"/api/documents/{doc['id']}/note", headers=headers)
    assert r.status_code == 204
    r = await client.get(f"/api/documents/{doc['id']}/note", headers=headers)
    assert r.json()["content"] == ""
