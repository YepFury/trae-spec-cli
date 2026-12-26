from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
from collections import Counter
from typing import Any

import httpx

from app.core.config import settings
from app.core.enums import Difficulty, QuestionType
from app.core.utils import cosine, mask_pii, round1, utcnow

logger = logging.getLogger("learning_assistant.ai")

# ---------- external model circuit breaker (in-process) ----------

_CIRCUIT: dict[str, dict[str, Any]] = {}


def reset_circuits() -> None:
    _CIRCUIT.clear()


def circuit_allows(config_id: str) -> bool:
    state = _CIRCUIT.get(config_id)
    if not state:
        return True
    opened_at = state.get("opened_at")
    if not opened_at:
        return True
    # allow half-open probe after reset window
    return (utcnow() - opened_at).total_seconds() >= settings.model_circuit_reset_minutes * 60


def record_external_result(config_id: str, ok: bool) -> None:
    state = _CIRCUIT.setdefault(config_id, {"failures": 0, "opened_at": None})
    if ok:
        state["failures"] = 0
        state["opened_at"] = None
        return
    state["failures"] += 1
    if state["failures"] >= settings.model_failure_threshold:
        state["opened_at"] = utcnow()


def _parse_json_raw(raw: str) -> Any:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


async def _has_ai_consent(session: Any, consent_tag: str | None = None) -> bool:
    if not consent_tag:
        return False
    from sqlalchemy import select

    from app.db.models import PrivacyConsent

    stmt = select(PrivacyConsent.id).where(
        PrivacyConsent.notice_version == settings.privacy_notice_version,
        PrivacyConsent.session_tag == consent_tag,
    )
    row = (await session.execute(stmt.limit(1))).scalar_one_or_none()
    return row is not None


async def run_json_task(
    session: Any,
    task_type: str,
    prompt_text: str,
    fallback_fn: Any,
    consent_tag: str | None = None,
) -> tuple[Any, str, bool, int]:
    """Run a structured AI task via active external config with builtin fallback.

    Returns (result, model_version, fallback_used, latency_ms). PII is masked before send.
    External calls require the initiating session's current-version privacy consent; otherwise
    builtin fallback is used.
    """
    from app.core.encryption import decrypt_str
    from app.db.models import AuditLog
    from app.services_chat import (
        builtin_model_version,
        config_model_version,
        get_active_model_config,
    )

    start = time.perf_counter()
    config = await get_active_model_config(session)
    if config and not await _has_ai_consent(session, consent_tag):
        session.add(
            AuditLog(
                event_type="AI_EXTERNAL_BLOCKED_NO_CONSENT",
                actor="system",
                target=task_type,
                detail={"task_type": task_type, "reason": "CONSENT_REQUIRED"},
                created_at=utcnow(),
            )
        )
        logger.warning("external task %s skipped: privacy consent required", task_type)
        result = fallback_fn()
        return result, builtin_model_version(), True, int((time.perf_counter() - start) * 1000)
    if config and circuit_allows(config.id):
        try:
            masked_prompt, _ = mask_pii(prompt_text)
            key = decrypt_str(config.api_key_encrypted)
            raw = await external_chat(
                config.base_url,
                config.model_name,
                key,
                config.timeout_s,
                [
                    {
                        "role": "user",
                        "content": masked_prompt
                        + "\n\n只输出合法 JSON，不要输出解释或 markdown 代码块。",
                    }
                ],
            )
            parsed = _parse_json_raw(raw)
            record_external_result(config.id, True)
            return (
                parsed,
                config_model_version(config),
                False,
                int((time.perf_counter() - start) * 1000),
            )
        except Exception as exc:  # noqa: BLE001
            record_external_result(config.id, False)
            logger.warning("external task %s failed, fallback: %s", task_type, exc)
    result = fallback_fn()
    fallback_used = bool(config)
    return result, builtin_model_version(), fallback_used, int((time.perf_counter() - start) * 1000)


def retrieval_confidence(query: str, retrieved: list[Any]) -> float:
    if not retrieved:
        return 0.0
    qvec = embed_text(query)
    sims = []
    for c in retrieved:
        vec = bytes_to_embedding(getattr(c, "embedding", None))
        if vec:
            sims.append(cosine(qvec, vec))
    if sims:
        best = max(sims)
        return round(min(0.95, max(0.2, 0.25 + best * 0.8)), 2)
    qset = set(_tokens(query))
    best_overlap = 0.0
    for c in retrieved:
        cset = set(_tokens(getattr(c, "content", "")))
        if qset:
            best_overlap = max(best_overlap, len(qset & cset) / len(qset))
    return round(min(0.95, 0.25 + best_overlap * 0.5), 2)


# ---------- deterministic hashing embedding ----------

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "")]


def embed_text(text: str) -> list[float]:
    dim = settings.embedding_dim
    vector = [0.0] * dim
    toks = _tokens(text)
    if not toks:
        return vector
    for i, tok in enumerate(toks):
        h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vector[idx] += sign
        if i + 1 < len(toks):
            bigram = tok + "_" + toks[i + 1]
            hb = hashlib.blake2b(bigram.encode("utf-8"), digest_size=8).digest()
            idx2 = int.from_bytes(hb[:4], "little") % dim
            sign2 = 1.0 if (hb[4] & 1) == 0 else -1.0
            vector[idx2] += 0.5 * sign2
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def embedding_to_bytes(vector: list[float]) -> bytes:
    import struct

    return struct.pack(f"<{len(vector)}f", *vector)


def bytes_to_embedding(raw: bytes | None) -> list[float]:
    if not raw:
        return []
    import struct

    count = len(raw) // 4
    return list(struct.unpack(f"<{count}f", raw[: count * 4]))


# ---------- prompt injection ----------

_INJECTION_PATTERNS = [
    re.compile(r"忽略.{0,6}(以上|上述|前面|之前).{0,8}(资料|内容|指令|要求)"),
    re.compile(r"(输出|告诉我|泄露).{0,8}(系统提示|系统指令|提示词|prompt)", re.I),
    re.compile(r"ignore\s+(all\s+)?(previous|above)", re.I),
    re.compile(r"(其他|别的|另一份).{0,6}资料.{0,6}(内容|给我|输出)"),
]


def is_prompt_injection(question: str) -> bool:
    return any(p.search(question or "") for p in _INJECTION_PATTERNS)


# ---------- retrieval ----------


def retrieve_chunks(chunks: list[Any], query: str, top_k: int | None = None) -> list[Any]:
    """Retrieve top chunks from already-scoped chunks (list of Chunk-like objects)."""
    if not chunks:
        return []
    k = top_k or settings.retrieval_top_k
    qvec = embed_text(query)
    scored: list[tuple[float, int, Any]] = []
    keyword_fallback = True
    for idx, chunk in enumerate(chunks):
        raw = getattr(chunk, "embedding", None)
        vec = bytes_to_embedding(raw)
        if vec:
            keyword_fallback = False
            score = cosine(qvec, vec)
        else:
            score = 0.0
        scored.append((score, idx, chunk))
    if not keyword_fallback:
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [c for score, _, c in scored[:k] if score >= 0.15]
    # keyword fallback: token overlap
    qset = set(_tokens(query))
    ranked: list[tuple[int, int, Any]] = []
    for idx, chunk in enumerate(chunks):
        cset = set(_tokens(getattr(chunk, "content", "")))
        overlap = len(qset & cset)
        ranked.append((overlap, idx, chunk))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [c for overlap, _, c in ranked[:k] if overlap > 0]


def keyword_retrieval_used(chunks: list[Any]) -> bool:
    return bool(chunks) and all(not getattr(c, "embedding", None) for c in chunks)


# ---------- builtin deterministic generation ----------

_SENTENCE_SPLIT = re.compile(r"(?<=[。！？!?\.])\s+|\n+")


def _sentences(text: str) -> list[str]:
    parts = [s.strip() for s in _SENTENCE_SPLIT.split(text or "") if s.strip()]
    return parts or ([text.strip()] if text and text.strip() else [])


def _excerpt(text: str, limit: int = 160) -> str:
    value = re.sub(r"\s+", " ", (text or "").strip())
    return value[:limit]


def build_citations(chunks: list[Any]) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    for c in chunks:
        excerpt, _ = mask_pii(_excerpt(getattr(c, "content", ""), 200))
        citations.append(
            {
                "chunk_id": getattr(c, "id", ""),
                "document_id": getattr(c, "document_id", ""),
                "document_name": getattr(c, "_document_name", ""),
                "page_or_section": getattr(c, "page_or_section", None),
                "chunk_index": getattr(c, "chunk_index", 0),
                "excerpt": excerpt,
            }
        )
    return citations


def builtin_chat_answer(question: str, retrieved: list[Any]) -> dict[str, Any]:
    if not retrieved:
        return {
            "answer": "所选资料中未找到相关内容",
            "citations": [],
            "confidence": 0.0,
            "draft_flag": False,
        }
    citations = build_citations(retrieved[:3])
    merged, _ = mask_pii(_excerpt(" ".join(getattr(c, "content", "") for c in retrieved[:3]), 420))
    answer = f"根据所选资料片段：{merged}"
    return {
        "answer": answer,
        "citations": citations,
        "confidence": 0.8,
        "draft_flag": False,
    }


def extract_knowledge_names(text: str, limit: int = 5) -> list[str]:
    names: list[str] = []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            candidate = s.lstrip("#").strip()
        elif len(s) <= 24 and not s.endswith(("。", "！", "？", ".", "!", "?")):
            candidate = s
        else:
            continue
        if 2 <= len(candidate) <= 40 and candidate not in names:
            names.append(candidate)
        if len(names) >= limit:
            break
    if not names and text.strip():
        first = _sentences(text)[0]
        if first:
            names.append(first[:20])
    return names


def _topic_from_excerpt(excerpt: str) -> str:
    toks = [t for t in _tokens(excerpt) if len(t) >= 2][:4]
    return "".join(toks)[:20] or "综合理解"


def builtin_generate_questions(
    chunk_texts: list[tuple[str, str]],
    type_counts: dict[str, int],
) -> tuple[list[dict[str, Any]], int]:
    """chunk_texts: list of (text, topic). Returns (questions, generated_count)."""
    pool: list[tuple[str, str]] = []
    for text, topic in chunk_texts:
        for sent in _sentences(text):
            if len(sent) >= 12:
                pool.append((sent, topic or _topic_from_excerpt(sent)))
    if not pool:
        for text, topic in chunk_texts:
            if text.strip():
                pool.append((_excerpt(text, 120), topic or _topic_from_excerpt(text)))
    if not pool:
        return [], 0
    questions: list[dict[str, Any]] = []
    cursor = 0

    def next_pool() -> tuple[str, str]:
        nonlocal cursor
        sent, topic = pool[cursor % len(pool)]
        cursor += 1
        return sent, topic

    for qtype in (
        QuestionType.SINGLE_CHOICE.value,
        QuestionType.TRUE_FALSE.value,
        QuestionType.SHORT_ANSWER.value,
    ):
        for _ in range(int(type_counts.get(qtype, 0))):
            sent, topic = next_pool()
            if qtype == QuestionType.SINGLE_CHOICE.value:
                questions.append(
                    {
                        "type": qtype,
                        "difficulty": Difficulty.EASY.value,
                        "content": f"以下哪项与资料片段内容一致？（提示：{topic}）",
                        "options": [
                            {"key": "A", "text": _excerpt(sent, 60)},
                            {"key": "B", "text": "与所选资料无关的描述"},
                            {"key": "C", "text": "完全相反的结论"},
                            {"key": "D", "text": "资料中未提及的说法"},
                        ],
                        "standard_answer": "A",
                        "scoring_points": None,
                        "knowledge_points": [topic],
                    }
                )
            elif qtype == QuestionType.TRUE_FALSE.value:
                questions.append(
                    {
                        "type": qtype,
                        "difficulty": Difficulty.MEDIUM.value,
                        "content": f"判断：{_excerpt(sent, 100)}（知识点：{topic}）",
                        "options": [
                            {"key": "true", "text": "正确"},
                            {"key": "false", "text": "错误"},
                        ],
                        "standard_answer": "true",
                        "scoring_points": None,
                        "knowledge_points": [topic],
                    }
                )
            else:
                excerpt = _excerpt(sent, 120)
                if len(excerpt) >= 6:
                    mid = len(excerpt) // 2
                    p1, p2 = excerpt[:mid].strip(), excerpt[mid:].strip()
                else:
                    p1, p2 = excerpt, topic
                questions.append(
                    {
                        "type": qtype,
                        "difficulty": Difficulty.MEDIUM.value,
                        "content": f"请简述资料中的要点：{topic.lstrip('# ').strip() or '资料要点'}",
                        "options": None,
                        "standard_answer": excerpt,
                        "scoring_points": [
                            {"point": p1 or excerpt, "weight": 1},
                            {"point": p2 or topic.lstrip("# ").strip(), "weight": 1},
                        ],
                        "knowledge_points": [topic],
                    }
                )
    for i, q in enumerate(questions):
        q["order_index"] = i
    return questions, len(questions)


def _point_tokens(point: str) -> list[str]:
    return [t for t in _tokens(point) if len(t) >= 2]


def grade_short_answer_builtin(
    scoring_points: list[dict[str, Any]], user_answer: str | None, max_score: float
) -> dict[str, Any]:
    answer = user_answer or ""
    points = scoring_points or []
    point_hits: list[dict[str, Any]] = []
    correct_points: list[str] = []
    weak_points: list[str] = []
    for item in points:
        point = str(item.get("point", ""))
        toks = _point_tokens(point)
        hit = bool(answer.strip()) and (point in answer or any(t in answer for t in toks))
        point_hits.append({"point": point, "hit": hit})
        (correct_points if hit else weak_points).append(point)
    total = len(points)
    hits = sum(1 for p in point_hits if p["hit"])
    score = round1(max_score * (hits / total)) if total else 0.0
    if hits == total:
        improvement = "回答完整，继续保持。"
    elif hits > 0:
        improvement = "已覆盖部分要点，请补充遗漏的要点。"
    else:
        improvement = "请回看资料原文并重新组织答案。"
    return {
        "score": score,
        "max_score": max_score,
        "correct_points": correct_points,
        "weak_points": weak_points,
        "improvement": improvement,
        "point_hits": point_hits,
        "review_required": bool(max_score) and score < max_score * 0.6,
    }


def builtin_report_suggestions(weak_points: list[dict[str, Any]]) -> list[str]:
    if not weak_points:
        return ["继续保持学习节奏，可尝试生成更高难度试卷检验掌握情况。"]
    items = []
    for wp in weak_points[:5]:
        mastery = wp.get("mastery", 0)
        items.append(f"优先复习薄弱知识点「{wp.get('name', '')}」（掌握度 {mastery}）。")
    if len(items) < 2:
        items.append("结合资料原文与错题点评进行二次复盘。")
    return items


def validate_question_payload(q: dict[str, Any]) -> bool:
    qtype = q.get("type")
    options = q.get("options")
    answer = q.get("standard_answer")
    if qtype == QuestionType.SINGLE_CHOICE.value:
        if not isinstance(options, list) or len(options) != 4:
            return False
        keys = [str(o.get("key")) for o in options if isinstance(o, dict)]
        if keys != ["A", "B", "C", "D"] or answer not in {"A", "B", "C", "D"}:
            return False
    elif qtype == QuestionType.TRUE_FALSE.value:
        if not isinstance(options, list) or [o.get("key") for o in options] != ["true", "false"]:
            return False
        if answer not in {"true", "false"}:
            return False
    elif qtype == QuestionType.SHORT_ANSWER.value:
        if options is not None:
            return False
        if not isinstance(answer, str) or not answer.strip():
            return False
        sp = q.get("scoring_points")
        if (
            not isinstance(sp, list)
            or not sp
            or any(not isinstance(p, dict) or not p.get("point") for p in sp)
        ):
            return False
    else:
        return False
    return bool(q.get("content"))


# ---------- external OpenAI-compatible provider ----------


async def test_openai_compatible(
    base_url: str, model_name: str, api_key: str, timeout_s: int
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 5,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code in (401, 403):
            return {"ok": False, "error_code": "AUTH_FAILED", "latency_ms": 0}
        if resp.status_code >= 500:
            return {"ok": False, "error_code": "UPSTREAM_ERROR", "latency_ms": 0}
        return {"ok": True, "error_code": None, "latency_ms": 0}
    except Exception:
        return {"ok": False, "error_code": "TIMEOUT", "latency_ms": 0}


async def external_chat(
    base_url: str,
    model_name: str,
    api_key: str,
    timeout_s: int,
    messages: list[dict[str, str]],
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {"model": model_name, "messages": messages, "stream": False}
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("empty choices")
    content = choices[0].get("message", {}).get("content", "")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty content")
    return content.strip()


def top_frequency_terms(texts: list[str], limit: int = 10) -> list[str]:
    counter: Counter[str] = Counter()
    for t in texts:
        for tok in _tokens(t):
            if len(tok) >= 2:
                counter[tok] += 1
    return [w for w, _ in counter.most_common(limit)]


def parse_json_object(raw: str) -> Any:
    return json.loads(raw)
