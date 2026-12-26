from __future__ import annotations

import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ai_engine as ai
from app.core.config import settings
from app.core.enums import AiLogStatus, AiLogTaskType, ErrorCode
from app.core.exceptions import DomainError
from app.core.logging import emit_alert
from app.core.security import sha256_hex
from app.core.utils import mask_ip, mask_pii, to_iso, utcnow
from app.db.models import (
    AccessLog,
    AiCallLog,
    AuditLog,
    ChatSession,
    Chunk,
    Document,
    FeedbackRecord,
    ModelConfig,
    PrivacyConsent,
)
from app.db.models import ChatMessage as ChatMessageModel
from app.services_analytics import record_event


async def write_audit(
    session: AsyncSession,
    event_type: str,
    actor: str,
    target: str | None = None,
    detail: dict | None = None,
    request_id: str | None = None,
) -> None:
    session.add(
        AuditLog(
            event_type=event_type,
            actor=actor,
            target=target,
            detail=detail or {},
            request_id=request_id,
            created_at=utcnow(),
        )
    )


async def write_access_log(
    session: AsyncSession,
    ip: str | None,
    path: str,
    mode: str,
    user_agent: str | None,
    session_tag: str | None,
) -> None:
    try:
        masked = mask_ip(ip)
        hashed_ua = sha256_hex(user_agent or "", 16) if user_agent else None
        masked_tag = (session_tag or "")[:8] or None
        session.add(
            AccessLog(
                ip_encrypted=ip or "unknown",
                ip_masked=masked,
                access_time=utcnow(),
                path=(path or "/")[:512],
                mode=mode if mode in ("guest", "admin") else "guest",
                user_agent_hash=hashed_ua,
                session_tag=masked_tag,
                created_at=utcnow(),
            )
        )
    except Exception as exc:  # pragma: no cover - access log must never block
        emit_alert("access_log_write_failed", str(exc)[:200])


async def has_current_consent(session: AsyncSession, session_tag: str | None) -> bool:
    if not session_tag:
        return False
    row = (
        await session.execute(
            select(PrivacyConsent).where(
                PrivacyConsent.session_tag == session_tag,
                PrivacyConsent.notice_version == settings.privacy_notice_version,
            )
        )
    ).scalar_one_or_none()
    return row is not None


def owner_key_for(role: str, admin_id: str | None, session_tag: str | None) -> str:
    if role == "admin" and admin_id:
        return f"admin:{admin_id}"
    return sha256_hex(session_tag or "anonymous")


async def get_active_model_config(session: AsyncSession) -> ModelConfig | None:
    return (
        await session.execute(
            select(ModelConfig).where(
                ModelConfig.is_active.is_(True), ModelConfig.enabled.is_(True)
            )
        )
    ).scalar_one_or_none()


def builtin_model_version() -> str:
    return "builtin:fallback:local"


def config_model_version(config: ModelConfig) -> str:
    return f"{config.provider}:{config.model_name}:{config.id}"


async def record_ai_log(
    session: AsyncSession,
    task_type: str,
    model_version: str,
    knowledge_version: str | None,
    latency_ms: int,
    fallback_used: bool,
    status: str = AiLogStatus.SUCCESS.value,
    error_code: str | None = None,
    input_ref: str | None = None,
    output_ref: str | None = None,
    token_usage: dict | None = None,
) -> AiCallLog:
    log = AiCallLog(
        task_type=task_type,
        input_ref=input_ref,
        output_ref=output_ref,
        model_version=model_version,
        prompt_version=settings.prompt_version,
        knowledge_version=knowledge_version,
        rule_version=settings.rule_version,
        latency_ms=latency_ms,
        token_usage=token_usage,
        fallback_used=fallback_used,
        status=status,
        error_code=error_code,
        created_at=utcnow(),
    )
    session.add(log)
    await session.flush()
    if status == AiLogStatus.FAILED.value:
        emit_alert("ai_call_failed", f"{task_type}:{error_code or 'unknown'}", task_type=task_type)
    await check_budget_alert(session)
    return log


async def check_budget_alert(session: AsyncSession) -> None:
    threshold = float(settings.monthly_budget_alert_usd or 0)
    if threshold <= 0:
        return
    month_start = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = (
        (await session.execute(select(AiCallLog).where(AiCallLog.created_at >= month_start)))
        .scalars()
        .all()
    )
    total = 0.0
    for row in rows:
        usage = row.token_usage or {}
        try:
            total += float(usage.get("cost_usd") or 0)
        except (TypeError, ValueError):
            continue
    if total > threshold:
        emit_alert(
            "ai_budget_exceeded", f"monthly cost {total:.2f} > {threshold:.2f}", cost_usd=total
        )


# ---------- chat ----------


async def _decorate_doc_names(session: AsyncSession, chunks: list) -> None:
    if not chunks:
        return
    doc_ids = {c.document_id for c in chunks}
    docs = (await session.execute(select(Document).where(Document.id.in_(doc_ids)))).scalars().all()
    name_map = {d.id: d.file_name for d in docs}
    for c in chunks:
        c._document_name = name_map.get(c.document_id, "")


async def create_chat_session(
    session: AsyncSession,
    role: str,
    admin_id: str | None,
    session_tag: str | None,
    selected_document_id: str | None,
    api_enabled: bool,
) -> ChatSession:
    if role == "guest":
        if api_enabled:
            raise DomainError(ErrorCode.GUEST_API_FORBIDDEN)
        if not selected_document_id:
            raise DomainError(ErrorCode.DOCUMENT_REQUIRED)
    if selected_document_id:
        doc = await session.get(Document, selected_document_id)
        if not doc or doc.deleted_at is not None or doc.status != "completed":
            raise DomainError(ErrorCode.DOCUMENT_NOT_READY)
    cs = ChatSession(
        role=role,
        owner_key=owner_key_for(role, admin_id, session_tag),
        selected_document_id=selected_document_id,
        api_enabled=False if role == "guest" else api_enabled,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(cs)
    await session.flush()
    return cs


async def _assert_session_owner(
    session: AsyncSession, session_id: str, role: str, admin_id: str | None, session_tag: str | None
) -> ChatSession:
    cs = await session.get(ChatSession, session_id)
    if not cs:
        raise DomainError(ErrorCode.SESSION_NOT_FOUND)
    if cs.owner_key != owner_key_for(role, admin_id, session_tag):
        raise DomainError(ErrorCode.SESSION_NOT_FOUND)
    return cs


async def serialize_session(
    session: AsyncSession, cs: ChatSession, message_count: int | None = None
) -> dict:
    doc_name = None
    source_deleted = False
    if cs.selected_document_id:
        doc = await session.get(Document, cs.selected_document_id)
        if doc:
            doc_name = doc.file_name
            source_deleted = doc.deleted_at is not None or doc.status != "completed"
    if message_count is None:
        message_count = (
            await session.execute(
                select(func.count(ChatMessageModel.id)).where(ChatMessageModel.session_id == cs.id)
            )
        ).scalar_one()
    return {
        "id": cs.id,
        "role": cs.role,
        "selected_document_id": cs.selected_document_id,
        "selected_document_name": doc_name,
        "source_deleted": source_deleted,
        "api_enabled": cs.api_enabled,
        "message_count": int(message_count),
        "created_at": to_iso(cs.created_at),
        "updated_at": to_iso(cs.updated_at),
    }


def serialize_message(m: ChatMessageModel) -> dict:
    return {
        "id": m.id,
        "session_id": m.session_id,
        "question": m.question,
        "answer": m.answer,
        "citations": m.citations or [],
        "confidence": m.confidence,
        "versions": {
            "model_version": m.model_version,
            "prompt_version": m.prompt_version,
            "knowledge_version": m.knowledge_version,
            "rule_version": m.rule_version,
        },
        "fallback_used": bool(m.fallback_used),
        "draft_flag": bool(m.draft_flag),
        "ai_log_id": m.ai_log_id,
        "created_at": to_iso(m.created_at),
    }


async def list_chat_sessions(
    session: AsyncSession,
    role: str,
    admin_id: str | None,
    session_tag: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    owner = owner_key_for(role, admin_id, session_tag)
    msg_count = func.count(ChatMessageModel.id).label("message_count")
    base = (
        select(ChatSession, msg_count)
        .outerjoin(ChatMessageModel, ChatMessageModel.session_id == ChatSession.id)
        .where(ChatSession.owner_key == owner)
        .group_by(ChatSession.id)
        .having(msg_count >= 1)
    )
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await session.execute(
            base.order_by(ChatSession.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = []
    for cs, cnt in rows:
        items.append(await serialize_session(session, cs, int(cnt)))
    return items, int(total)


async def get_chat_session_detail(
    session: AsyncSession, session_id: str, role: str, admin_id: str | None, session_tag: str | None
) -> dict:
    cs = await _assert_session_owner(session, session_id, role, admin_id, session_tag)
    msgs = (
        (
            await session.execute(
                select(ChatMessageModel)
                .where(ChatMessageModel.session_id == cs.id)
                .order_by(ChatMessageModel.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    data = await serialize_session(session, cs, len(msgs))
    data["messages"] = [serialize_message(m) for m in msgs]
    return data


async def patch_chat_session(
    session: AsyncSession,
    session_id: str,
    role: str,
    admin_id: str | None,
    session_tag: str | None,
    api_enabled: bool | None,
    selected_document_id: str | None,
) -> dict:
    cs = await _assert_session_owner(session, session_id, role, admin_id, session_tag)
    if selected_document_id is not None:
        raise DomainError(ErrorCode.SESSION_DOCUMENT_LOCKED)
    if api_enabled is not None:
        if role != "admin":
            if api_enabled:
                raise DomainError(ErrorCode.GUEST_API_FORBIDDEN)
        else:
            cs.api_enabled = api_enabled
            cs.updated_at = utcnow()
    return await serialize_session(session, cs)


async def _call_external_or_fallback(
    session: AsyncSession,
    cs: ChatSession,
    question: str,
    retrieved: list,
    session_tag: str | None,
) -> tuple[dict, str, bool, str | None, int]:
    """Returns (answer_result, model_version, fallback_used, knowledge_version, latency_ms)."""
    start = time.perf_counter()
    config = await get_active_model_config(session)
    can_external = bool(cs.api_enabled and config and cs.role == "admin")
    if can_external:
        if not await has_current_consent(session, session_tag):
            raise DomainError(ErrorCode.CONSENT_REQUIRED)
        from app.core.encryption import decrypt_str

        if ai.circuit_allows(config.id):
            try:
                url = config.base_url
                key = decrypt_str(config.api_key_encrypted)
                raw_context = "\n".join(getattr(c, "content", "")[:1000] for c in retrieved)
                masked_question, _ = mask_pii(question)
                masked_context, _ = mask_pii(raw_context)
                messages = [
                    {"role": "user", "content": f"问题：{masked_question}\n资料：{masked_context}"}
                ]
                answer = await ai.external_chat(
                    url, config.model_name, key, config.timeout_s, messages
                )
                ai.record_external_result(config.id, True)
                ms = int((time.perf_counter() - start) * 1000)
                citations = ai.build_citations(retrieved[:3]) if retrieved else []
                return (
                    {
                        "answer": answer,
                        "citations": citations,
                        "confidence": 0.75,
                        "draft_flag": False,
                    },
                    config_model_version(config),
                    False,
                    getattr(cs, "_knowledge_version", None),
                    ms,
                )
            except DomainError:
                raise
            except Exception as exc:  # noqa: BLE001
                ai.record_external_result(config.id, False)
                emit_alert("external_model_call_failed", str(exc)[:200])
        else:
            emit_alert("external_model_circuit_open", "circuit breaker open; using fallback")
    # builtin fallback
    try:
        if cs.selected_document_id:
            result = ai.builtin_chat_answer(question, retrieved)
            result["confidence"] = ai.retrieval_confidence(question, retrieved)
        else:
            result = {
                "answer": "这是一次普通对话（未选择资料），未引用任何资料内容。",
                "citations": [],
                "confidence": 0.0,
                "draft_flag": False,
            }
    except Exception as exc:  # noqa: BLE001
        await write_audit(
            session,
            "AI_SERVICE_UNAVAILABLE",
            "system",
            cs.id,
            {"failure_reason": str(exc)[:200], "fallback_attempted": True},
        )
        await session.commit()
        raise DomainError(
            ErrorCode.AI_SERVICE_UNAVAILABLE,
            "模型暂不可用，请稍后重试",
            details={
                "input": question[:200],
                "actions": ["chat_fallback_attempted"],
                "failure_reason": str(exc)[:200],
                "continue_from": f"chat_session:{cs.id}",
                "fallback_attempted": True,
            },
        ) from exc
    ms = int((time.perf_counter() - start) * 1000)
    if can_external:
        # external configured & allowed but failed -> fallback marked
        return result, builtin_model_version(), True, getattr(cs, "_knowledge_version", None), ms
    return result, builtin_model_version(), False, getattr(cs, "_knowledge_version", None), ms


async def send_message(
    session: AsyncSession,
    session_id: str,
    role: str,
    admin_id: str | None,
    session_tag: str | None,
    question: str,
    selected_document_id: str | None,
) -> dict:
    cs = await _assert_session_owner(session, session_id, role, admin_id, session_tag)
    if selected_document_id is not None and selected_document_id != cs.selected_document_id:
        raise DomainError(ErrorCode.SESSION_DOCUMENT_LOCKED)
    if ai.is_prompt_injection(question):
        await write_audit(
            session, "PROMPT_INJECTION_BLOCKED", f"{role}:{admin_id or session_tag}", session_id
        )
        raise DomainError(ErrorCode.PROMPT_INJECTION_BLOCKED)

    retrieved: list = []
    knowledge_version = None
    if cs.selected_document_id:
        doc = await session.get(Document, cs.selected_document_id)
        if not doc or doc.deleted_at is not None or doc.status != "completed":
            raise DomainError(ErrorCode.INVALID_STATE, "来源资料已删除，请新建对话")
        knowledge_version = doc.knowledge_version
        chunks = (
            (
                await session.execute(
                    select(Chunk).where(Chunk.document_id == cs.selected_document_id)
                )
            )
            .scalars()
            .all()
        )
        retrieved = ai.retrieve_chunks(list(chunks), question)
        await _decorate_doc_names(session, retrieved)
    cs._knowledge_version = knowledge_version

    result, model_version, fallback_used, kver, latency = await _call_external_or_fallback(
        session, cs, question, retrieved, session_tag
    )
    confidence = float(result.get("confidence") or 0.0)
    draft_flag = bool(result.get("citations")) and confidence < settings.low_confidence_threshold
    # persist message (original question kept in DB, answer/citations masked)
    msg = ChatMessageModel(
        session_id=cs.id,
        question=question,
        answer=result["answer"],
        citations=result.get("citations") or [],
        confidence=confidence,
        model_version=model_version,
        prompt_version=settings.prompt_version,
        knowledge_version=kver,
        rule_version=settings.rule_version,
        fallback_used=fallback_used,
        draft_flag=draft_flag,
        created_at=utcnow(),
    )
    session.add(msg)
    await session.flush()
    log = await record_ai_log(
        session,
        AiLogTaskType.CHAT.value,
        model_version,
        kver,
        latency,
        fallback_used,
        input_ref=cs.id,
        output_ref=msg.id,
    )
    msg.ai_log_id = log.id
    cs.updated_at = utcnow()
    await record_event(
        session,
        "chat_send",
        {"session_id": cs.id, "role": cs.role, "fallback_used": fallback_used},
    )
    return serialize_message(msg)


async def create_feedback(
    session: AsyncSession,
    target_type: str,
    target_id: str,
    field_name: str,
    reason: str | None,
    corrected_value: str | None,
    ai_log_id: int | None = None,
) -> FeedbackRecord:
    rec = FeedbackRecord(
        ai_log_id=ai_log_id,
        target_type=target_type,
        target_id=target_id,
        field_name=field_name,
        reason=reason,
        corrected_value=corrected_value,
        created_at=utcnow(),
    )
    session.add(rec)
    await session.flush()
    await record_event(
        session, "ai_feedback", {"target_type": target_type, "field_name": field_name}
    )
    return rec
