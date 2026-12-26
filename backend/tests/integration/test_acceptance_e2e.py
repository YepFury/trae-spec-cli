from __future__ import annotations

import io
import zipfile
from datetime import datetime, timedelta, timezone

from tests.helpers import admin_headers, guest_consent, run_tasks, upload_and_parse


async def test_full_learning_chain_acceptance(client):
    headers = await admin_headers(client)
    await guest_consent(client)

    # visit + upload + parse
    assert (await client.post("/api/public/visit", json={"path": "/learning"})).status_code == 204
    doc = await upload_and_parse(
        client,
        headers,
        "端到端资料.md",
        "# 注意力机制\n\n注意力机制是 Transformer 的核心组件，用于计算查询与键的相似度。\n",
    )
    assert doc["status"] == "completed"

    # chat + feedback
    session = (
        await client.post(
            "/api/chat/sessions", json={"selected_document_id": doc["id"]}, headers=headers
        )
    ).json()
    msg = await client.post(
        f"/api/chat/sessions/{session['id']}/messages",
        json={"question": "注意力机制是什么"},
        headers=headers,
    )
    assert msg.status_code == 200 and msg.json()["citations"]
    assert (
        await client.post(
            f"/api/chat/messages/{msg.json()['message_id']}/feedback",
            json={"field_name": "answer"},
            headers=headers,
        )
    ).status_code == 201

    # paper + exam + result
    paper = (
        await client.post(
            "/api/papers",
            json={
                "document_ids": [doc["id"]],
                "question_count": 3,
                "type_counts": {"single_choice": 1, "true_false": 1, "short_answer": 1},
            },
            headers=headers,
        )
    ).json()
    await run_tasks()
    detail = (await client.get(f"/api/papers/{paper['id']}", headers=headers)).json()
    assert detail["status"] == "generated"
    attempt = (await client.post(f"/api/papers/{paper['id']}/attempts", headers=headers)).json()
    answers = [
        {"question_id": q["id"], "user_answer": q["standard_answer"]} for q in detail["questions"]
    ]
    assert (
        await client.post(
            f"/api/attempts/{attempt['id']}/submit", json={"answers": answers}, headers=headers
        )
    ).status_code == 200
    await run_tasks()
    result = (await client.get(f"/api/attempts/{attempt['id']}/result", headers=headers)).json()
    assert result["score"] == 100.0

    # progress + note
    progress = (await client.get("/api/progress/overview", headers=headers)).json()
    assert progress["cards"]["documents_total"] == 1
    assert (
        await client.put(
            f"/api/documents/{doc['id']}/note", json={"content": "端到端笔记"}, headers=headers
        )
    ).status_code == 200
    assert (
        "端到端笔记"
        in (await client.get(f"/api/documents/{doc['id']}/note", headers=headers)).json()["content"]
    )

    # report
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    report = (
        await client.post(
            "/api/reports", json={"date_from": today, "date_to": today}, headers=headers
        )
    ).json()
    await run_tasks()
    report = (await client.get(f"/api/reports/{report['id']}", headers=headers)).json()
    assert report["status"] == "generated" and report["has_md"] and report["has_pdf"]
    assert (
        await client.get(f"/api/reports/{report['id']}/preview?format=md", headers=headers)
    ).status_code == 200

    # access logs + export
    logs = (await client.get("/api/access-logs", headers=headers)).json()
    assert logs["total"] >= 1 and "ip_masked" in logs["items"][0]
    export = await client.get("/api/export/my-data", headers=headers)
    assert export.status_code == 200 and export.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(export.content))
    names = set(zf.namelist())
    assert {"manifest.json", "notes.json", "assessments.json"}.issubset(names)
