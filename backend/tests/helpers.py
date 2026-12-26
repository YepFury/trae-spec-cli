from __future__ import annotations

from app.tasks import run_pending_jobs


async def admin_headers(client, username: str = "admin", password: str = "ChangeMe123!") -> dict:
    r = await client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    return {"Authorization": f"Bearer {token}"}


async def guest_consent(client) -> None:
    ctx = await client.get("/api/public/context")
    assert ctx.status_code == 200
    version = ctx.json()["privacy"]["notice_version"]
    r = await client.post("/api/public/consent", json={"notice_version": version})
    assert r.status_code == 201, r.text


async def upload_md(client, headers: dict, name: str = "大模型资料.md", content: str | None = None):
    if content is None:
        content = (
            "# 注意力机制\n\n"
            "注意力机制是 Transformer 架构的核心组件，它通过计算查询与键之间的相似度来分配权重。\n\n"
            "# 位置编码\n\n"
            "位置编码用于向模型注入序列顺序信息，常见实现包括正弦位置编码和可学习位置编码。\n\n"
            "# 预训练目标\n\n"
            "大语言模型常见预训练目标包括自回归语言建模和掩码语言建模。\n"
        )
    files = {"file": (name, content.encode("utf-8"), "text/markdown")}
    r = await client.post("/api/documents", files=files, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def upload_and_parse(
    client, headers: dict, name: str = "大模型资料.md", content: str | None = None
) -> dict:
    doc = await upload_md(client, headers, name, content)
    await run_pending_jobs()
    r = await client.get(f"/api/documents/{doc['id']}", headers=headers)
    assert r.status_code == 200
    return r.json()


async def create_consented_admin_session(client, headers: dict) -> dict:
    await guest_consent(client)
    r = await client.get("/api/learning/documents", headers=headers)
    assert r.status_code == 200
    docs = r.json()
    doc_id = docs[0]["id"]
    r = await client.post(
        "/api/chat/sessions", json={"selected_document_id": doc_id}, headers=headers
    )
    assert r.status_code == 201, r.text
    return r.json()


async def run_tasks() -> int:
    return await run_pending_jobs()


async def setup_doc_and_paper(client, name: str = "大模型资料.md", content: str | None = None):
    headers = await admin_headers(client)
    doc = await upload_and_parse(client, headers, name, content)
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
    await run_pending_jobs()
    r = await client.get(f"/api/papers/{paper['id']}", headers=headers)
    assert r.status_code == 200
    return headers, doc, r.json()
