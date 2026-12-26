from __future__ import annotations

import json
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import api_schemas as schemas
from app.core.config import settings
from app.core.enums import ErrorCode, FeedbackTarget
from app.core.exceptions import DomainError
from app.core.security import generate_token, hash_token, verify_password
from app.core.utils import to_iso, utcnow
from app.db.models import (
    AdminAccount,
    AdminSession,
    AiCallLog,
    ChatMessage,
    ChatSession,
    Chunk,
    Document,
    PrivacyConsent,
    QuestionAnswer,
)
from app.db.session import get_session
from app.deps import (
    Principal,
    actor_of,
    get_client_ip,
    get_current_admin,
    get_principal,
    get_public_principal,
    get_request_id,
    get_session_tag,
)
from app.services_admin import (
    activate_model_config,
    audit_csv,
    build_export_zip,
    create_model_config,
    deactivate_model_config,
    list_access_logs,
    list_ai_logs,
    list_audit_logs,
    list_model_configs,
    parse_export_include,
    serialize_model_config,
    test_model_config,
    update_model_config,
)
from app.services_analytics import record_event
from app.services_chat import (
    create_chat_session,
    create_feedback,
    get_chat_session_detail,
    has_current_consent,
    list_chat_sessions,
    patch_chat_session,
    send_message,
    serialize_session,
    write_access_log,
    write_audit,
)
from app.services_documents import (
    create_document,
    delete_document,
    get_document,
    list_documents,
    retry_document,
    serialize_document,
)
from app.services_papers import (
    abandon_attempt,
    create_paper,
    create_report,
    delete_note,
    exam_attempt_view,
    exam_result_view,
    get_report,
    list_papers,
    list_reports,
    note_view,
    paper_detail,
    progress_overview,
    regenerate_paper,
    regrade_attempt,
    report_file,
    retry_report,
    serialize_paper,
    serialize_report,
    start_attempt,
    submit_attempt,
    upsert_note,
)

router = APIRouter(prefix="/api")


def _err(code: ErrorCode, details=None) -> DomainError:
    return DomainError(code, details=details)


# ==================== AUTH ====================


@router.post("/auth/login", response_model=schemas.LoginResponse)
async def login(
    payload: schemas.LoginRequest, request: Request, session: AsyncSession = Depends(get_session)
):
    account = (
        await session.execute(select(AdminAccount).where(AdminAccount.username == payload.username))
    ).scalar_one_or_none()
    if not account or not verify_password(payload.password, account.password_hash):
        await write_audit(
            session, "LOGIN_FAILED", payload.username, None, {}, get_request_id(request)
        )
        await session.commit()
        raise DomainError(ErrorCode.AUTH_INVALID_CREDENTIALS)
    token = generate_token()
    expires = utcnow() + timedelta(hours=settings.session_ttl_hours)
    session.add(
        AdminSession(
            admin_id=account.id,
            token_hash=hash_token(token),
            expires_at=expires,
            created_at=utcnow(),
        )
    )
    account.last_login_at = utcnow()
    await write_audit(
        session, "LOGIN_SUCCESS", f"admin:{account.username}", None, {}, get_request_id(request)
    )
    await session.commit()
    return {"token": token, "expires_at": to_iso(expires), "role": "admin"}


@router.get("/auth/me", response_model=schemas.MeResponse)
async def me(
    principal: Principal = Depends(get_current_admin), session: AsyncSession = Depends(get_session)
):
    row = (
        await session.execute(
            select(AdminSession).where(AdminSession.token_hash == principal.token_hash)
        )
    ).scalar_one_or_none()
    return {
        "username": principal.username,
        "role": "admin",
        "expires_at": to_iso(row.expires_at) if row else None,
    }


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(
            select(AdminSession).where(AdminSession.token_hash == principal.token_hash)
        )
    ).scalar_one_or_none()
    if row:
        row.revoked_at = utcnow()
    await write_audit(session, "LOGOUT", actor_of(principal), None, {}, get_request_id(request))
    await session.commit()
    return Response(status_code=204)


# ==================== PUBLIC ====================


@router.get("/public/context", response_model=schemas.PublicContextResponse)
async def public_context(
    request: Request,
    principal: Principal = Depends(get_public_principal),
    session: AsyncSession = Depends(get_session),
):
    tag = get_session_tag(request)
    consented = await has_current_consent(session, tag)
    return {
        "mode": principal.role,
        "privacy": {
            "notice_version": settings.privacy_notice_version,
            "consent_required": not consented,
            "notice_text": (
                "本工具会记录访问 IP（加密存储并脱敏展示，留存 90 天）用于安全与访问统计；"
                "上传资料仅用于个人学习检索，送入模型前会进行 PII 脱敏；"
                "外接模型默认仅允许境内或本地模型。不面向未满 14 周岁儿童提供服务。"
            ),
        },
        "admin_login_enabled": True,
    }


@router.post("/public/consent", status_code=201, response_model=schemas.ConsentResponse)
async def consent(
    payload: schemas.ConsentRequest,
    request: Request,
    principal: Principal = Depends(get_public_principal),
    session: AsyncSession = Depends(get_session),
):
    if payload.notice_version != settings.privacy_notice_version:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "告知版本不一致")
    tag = get_session_tag(request)
    existing = (
        await session.execute(
            select(PrivacyConsent).where(
                PrivacyConsent.session_tag == tag,
                PrivacyConsent.notice_version == payload.notice_version,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = PrivacyConsent(
            session_tag=tag,
            notice_version=payload.notice_version,
            consented_at=utcnow(),
            ip_masked=None,
        )
        session.add(existing)
        await session.commit()
    return {"consented_at": to_iso(existing.consented_at)}


@router.post("/public/visit", status_code=204)
async def visit(
    payload: schemas.VisitRequest,
    request: Request,
    principal: Principal = Depends(get_public_principal),
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    await write_access_log(
        session,
        ip,
        payload.path,
        principal.role,
        request.headers.get("user-agent"),
        get_session_tag(request),
    )
    await record_event(session, "visit_page", {"path": payload.path[:200], "mode": principal.role})
    try:
        await session.commit()
    except Exception:  # pragma: no cover - access log must not block
        await session.rollback()
    return Response(status_code=204)


@router.get("/learning/documents", response_model=list[schemas.LearningDocumentResponse])
async def learning_documents(
    principal: Principal = Depends(get_public_principal),
    session: AsyncSession = Depends(get_session),
):
    docs = (
        (
            await session.execute(
                select(Document)
                .where(Document.deleted_at.is_(None), Document.status == "completed")
                .order_by(Document.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [{"id": d.id, "file_name": d.file_name, "file_type": d.file_type} for d in docs]


@router.get("/learning/documents/{doc_id}/chunks/{chunk_id}", response_model=schemas.ChunkResponse)
async def learning_chunk(
    doc_id: str,
    chunk_id: str,
    principal: Principal = Depends(get_public_principal),
    session: AsyncSession = Depends(get_session),
):
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None or doc.status != "completed":
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    ch = await session.get(Chunk, chunk_id)
    if not ch or ch.document_id != doc_id:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return {
        "id": ch.id,
        "document_id": ch.document_id,
        "content": ch.content,
        "page_or_section": ch.page_or_section,
        "chunk_index": ch.chunk_index,
    }


# ==================== CHAT ====================


@router.post("/chat/sessions", status_code=201, response_model=schemas.ChatSessionResponse)
async def chat_create(
    payload: schemas.ChatSessionCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    cs = await create_chat_session(
        session,
        principal.role,
        principal.admin_id,
        principal.session_tag,
        payload.selected_document_id,
        payload.api_enabled,
    )
    await session.commit()
    return await serialize_session(session, cs, 0)


@router.get("/chat/sessions", response_model=schemas.PageResponse[schemas.ChatSessionResponse])
async def chat_sessions(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_chat_sessions(
        session, principal.role, principal.admin_id, principal.session_tag, page, page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/chat/sessions/{session_id}", response_model=schemas.ChatSessionDetailResponse)
async def chat_detail(
    session_id: str,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    return await get_chat_session_detail(
        session, session_id, principal.role, principal.admin_id, principal.session_tag
    )


@router.patch("/chat/sessions/{session_id}", response_model=schemas.ChatSessionResponse)
async def chat_patch(
    session_id: str,
    payload: schemas.ChatSessionPatch,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    data = await patch_chat_session(
        session,
        session_id,
        principal.role,
        principal.admin_id,
        principal.session_tag,
        payload.api_enabled,
        payload.selected_document_id,
    )
    await session.commit()
    return data


@router.post("/chat/sessions/{session_id}/messages", response_model=schemas.ChatSendResponse)
async def chat_send(
    session_id: str,
    payload: schemas.ChatMessageCreate,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    msg = await send_message(
        session,
        session_id,
        principal.role,
        principal.admin_id,
        principal.session_tag,
        payload.question,
        payload.selected_document_id,
    )
    await session.commit()
    accept = request.headers.get("accept", "")
    if "text/event-stream" in accept:

        async def event_gen():
            yield f"event: citations\ndata: {json.dumps({'citations': msg['citations']}, ensure_ascii=False)}\n\n"
            answer = msg["answer"] or ""
            for i in range(0, len(answer), 36):
                yield f"event: delta\ndata: {json.dumps({'text': answer[i:i+36]}, ensure_ascii=False)}\n\n"
            done_payload = {
                "message_id": msg["id"],
                "confidence": msg["confidence"],
                "versions": msg["versions"],
                "fallback_used": msg["fallback_used"],
                "draft_flag": msg["draft_flag"],
            }
            yield f"event: done\ndata: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return {
        "message_id": msg["id"],
        "answer": msg["answer"],
        "citations": msg["citations"],
        "confidence": msg["confidence"],
        "versions": msg["versions"],
        "fallback_used": msg["fallback_used"],
        "draft_flag": msg["draft_flag"],
    }


@router.post(
    "/chat/messages/{message_id}/feedback", status_code=201, response_model=schemas.FeedbackResponse
)
async def chat_feedback(
    message_id: str,
    payload: schemas.FeedbackCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
):
    msg = await session.get(ChatMessage, message_id)
    if not msg:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    cs = await session.get(ChatSession, msg.session_id)
    if not cs or cs.owner_key != principal.owner_key:
        raise DomainError(ErrorCode.SESSION_NOT_FOUND)
    rec = await create_feedback(
        session,
        FeedbackTarget.CHAT_MESSAGE.value,
        msg.id,
        payload.field_name,
        payload.reason,
        payload.corrected_value,
        ai_log_id=msg.ai_log_id,
    )
    await session.commit()
    return {"id": rec.id, "target_type": rec.target_type, "target_id": rec.target_id}


# ==================== DOCUMENTS ====================


@router.post("/documents", status_code=201, response_model=schemas.DocumentResponse)
async def document_upload(
    request: Request,
    file: UploadFile = File(...),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    form = await request.form()
    file_parts = [
        v for k, v in form.multi_items() if k == "file" and getattr(v, "filename", None) is not None
    ]
    if len(file_parts) > 1:
        raise DomainError(ErrorCode.MULTI_FILE_NOT_ALLOWED)
    data = await file.read()
    doc = await create_document(
        session,
        file.filename or "file",
        file.content_type,
        data,
        consent_tag=principal.session_tag,
    )
    await write_audit(
        session,
        "DOCUMENT_UPLOAD",
        actor_of(principal),
        doc.id,
        {"file_name": doc.file_name},
        get_request_id(request),
    )
    await record_event(
        session, "document_upload", {"document_id": doc.id, "file_type": doc.file_type}
    )
    await session.commit()
    return serialize_document(doc)


@router.get("/documents", response_model=schemas.PageResponse[schemas.DocumentResponse])
async def documents_list(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    docs, total = await list_documents(session, page, page_size)
    return {
        "items": [serialize_document(d) for d in docs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/documents/{doc_id}", response_model=schemas.DocumentResponse)
async def document_get(
    doc_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    doc = await get_document(session, doc_id)
    return serialize_document(doc)


@router.post("/documents/{doc_id}/retry", response_model=schemas.DocumentResponse)
async def document_retry(
    doc_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    doc = await get_document(session, doc_id)
    if doc.status == "completed":
        raise DomainError(ErrorCode.INVALID_STATE, "已完成的资料无需重试")
    if doc.status == "parsing":
        return JSONResponse(status_code=200, content=serialize_document(doc))
    doc = await retry_document(session, doc_id, consent_tag=principal.session_tag)
    await session.commit()
    return JSONResponse(status_code=202, content=serialize_document(doc))


@router.delete("/documents/{doc_id}", status_code=204)
async def document_delete(
    doc_id: str,
    request: Request,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    await delete_document(session, doc_id, actor_of(principal))
    await write_audit(
        session, "DOCUMENT_DELETE", actor_of(principal), doc_id, {}, get_request_id(request)
    )
    await session.commit()
    return Response(status_code=204)


@router.get("/documents/{doc_id}/note", response_model=schemas.NoteResponse)
async def note_get(
    doc_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    return await note_view(session, doc_id)


@router.put("/documents/{doc_id}/note", response_model=schemas.NoteResponse)
async def note_put(
    doc_id: str,
    payload: schemas.NoteUpsert,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    data = await upsert_note(session, doc_id, payload.content)
    await session.commit()
    return data


@router.delete("/documents/{doc_id}/note", status_code=204)
async def note_delete(
    doc_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    await delete_note(session, doc_id)
    await session.commit()
    return Response(status_code=204)


# ==================== PAPERS / ATTEMPTS ====================


@router.get("/papers", response_model=schemas.PageResponse[schemas.PaperResponse])
async def papers_list(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_papers(session, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/papers", status_code=201, response_model=schemas.PaperResponse)
async def paper_create(
    payload: schemas.PaperCreate,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    type_counts = payload.type_counts.model_dump() if payload.type_counts else None
    paper = await create_paper(
        session,
        payload.document_ids,
        payload.question_count,
        type_counts,
        consent_tag=principal.session_tag,
    )
    await session.commit()
    return serialize_paper(session, paper, len(payload.document_ids))


@router.get("/papers/{paper_id}", response_model=schemas.PaperDetailResponse)
async def paper_get(
    paper_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    return await paper_detail(session, paper_id)


@router.post("/papers/{paper_id}/regenerate", status_code=201, response_model=schemas.PaperResponse)
async def paper_regenerate(
    paper_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    paper = await regenerate_paper(session, paper_id, consent_tag=principal.session_tag)
    await session.commit()
    return serialize_paper(session, paper)


@router.post("/papers/{paper_id}/attempts", response_model=schemas.AttemptViewResponse)
async def paper_attempt_start(
    paper_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    attempt, created = await start_attempt(session, paper_id)
    await session.commit()
    view = await exam_attempt_view(session, attempt.id, consent_tag=principal.session_tag)
    return JSONResponse(status_code=201 if created else 200, content=view)


@router.get("/attempts/{attempt_id}", response_model=schemas.AttemptViewResponse)
async def attempt_get(
    attempt_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    view = await exam_attempt_view(session, attempt_id, consent_tag=principal.session_tag)
    await session.commit()
    return view


@router.post("/attempts/{attempt_id}/submit", response_model=schemas.AttemptActionResponse)
async def attempt_submit(
    attempt_id: str,
    payload: schemas.AttemptSubmit,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await submit_attempt(
        session,
        attempt_id,
        [a.model_dump() for a in payload.answers],
        consent_tag=principal.session_tag,
    )
    await session.commit()
    return result


@router.post("/attempts/{attempt_id}/abandon", response_model=schemas.AttemptActionResponse)
async def attempt_abandon(
    attempt_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await abandon_attempt(session, attempt_id)
    await session.commit()
    return result


@router.post(
    "/attempts/{attempt_id}/regrade", status_code=202, response_model=schemas.AttemptActionResponse
)
async def attempt_regrade(
    attempt_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    await regrade_attempt(session, attempt_id, consent_tag=principal.session_tag)
    await session.commit()
    return {"attempt_id": attempt_id, "status": "grading"}


@router.get("/attempts/{attempt_id}/result", response_model=schemas.ExamResultResponse)
async def attempt_result(
    attempt_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await exam_result_view(session, attempt_id, consent_tag=principal.session_tag)
    await session.commit()
    return result


@router.post(
    "/attempts/{attempt_id}/questions/{question_id}/feedback",
    status_code=201,
    response_model=schemas.FeedbackResponse,
)
async def answer_feedback(
    attempt_id: str,
    question_id: str,
    payload: schemas.FeedbackCreate,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(
            select(QuestionAnswer).where(
                QuestionAnswer.attempt_id == attempt_id, QuestionAnswer.question_id == question_id
            )
        )
    ).scalar_one_or_none()
    if not row:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    grading_log = (
        await session.execute(
            select(AiCallLog)
            .where(AiCallLog.task_type == "grading", AiCallLog.input_ref == attempt_id)
            .order_by(AiCallLog.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    rec = await create_feedback(
        session,
        FeedbackTarget.QUESTION_ANSWER.value,
        row.id,
        payload.field_name,
        payload.reason,
        payload.corrected_value,
        ai_log_id=grading_log.id if grading_log else None,
    )
    await session.commit()
    return {"id": rec.id, "target_type": rec.target_type, "target_id": rec.target_id}


# ==================== PROGRESS ====================


@router.get("/progress/overview", response_model=schemas.ProgressOverviewResponse)
async def progress_get(
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    return await progress_overview(session)


# ==================== REPORTS ====================


@router.get("/reports", response_model=schemas.PageResponse[schemas.ReportResponse])
async def reports_list(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_reports(session, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/reports", status_code=201, response_model=schemas.ReportResponse)
async def report_create(
    payload: schemas.ReportCreate,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    report = await create_report(
        session, payload.date_from, payload.date_to, consent_tag=principal.session_tag
    )
    await session.commit()
    return serialize_report(report)


@router.get("/reports/{report_id}", response_model=schemas.ReportResponse)
async def report_get(
    report_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    report = await get_report(session, report_id)
    return serialize_report(report)


@router.post("/reports/{report_id}/retry", status_code=202, response_model=schemas.ReportResponse)
async def report_retry(
    report_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    report = await retry_report(session, report_id, consent_tag=principal.session_tag)
    await session.commit()
    return serialize_report(report)


@router.get(
    "/reports/{report_id}/preview",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
            "description": "Report preview file",
        }
    },
)
async def report_preview(
    report_id: str,
    format: str = Query("md"),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    report = await get_report(session, report_id)
    path, filename, media_type = report_file(report, format)
    if not path.exists():
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return FileResponse(
        path, media_type=media_type, filename=filename, content_disposition_type="inline"
    )


@router.get(
    "/reports/{report_id}/download",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
            "description": "Report download file",
        }
    },
)
async def report_download(
    report_id: str,
    format: str = Query("pdf"),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    report = await get_report(session, report_id)
    path, filename, media_type = report_file(report, format)
    if not path.exists():
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return FileResponse(
        path, media_type=media_type, filename=filename, content_disposition_type="attachment"
    )


# ==================== ACCESS LOGS / MODEL CONFIG / AI LOGS / AUDIT ====================


@router.get("/access-logs", response_model=schemas.PageResponse[schemas.AccessLogResponse])
async def access_logs(
    request: Request,
    date_from: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    mode: str | None = Query(None, pattern="^(guest|admin)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_access_logs(session, date_from, date_to, mode, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/model-configs", response_model=list[schemas.ModelConfigResponse])
async def model_configs_list(
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    rows = await list_model_configs(session)
    return [serialize_model_config(r) for r in rows]


@router.post("/model-configs", status_code=201, response_model=schemas.ModelConfigResponse)
async def model_config_create(
    payload: schemas.ModelConfigCreate,
    request: Request,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    cfg = await create_model_config(session, payload, actor_of(principal))
    await session.commit()
    return serialize_model_config(cfg)


@router.put("/model-configs/{config_id}", response_model=schemas.ModelConfigResponse)
async def model_config_update(
    config_id: str,
    payload: schemas.ModelConfigUpdate,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    cfg = await update_model_config(session, config_id, payload, actor_of(principal))
    await session.commit()
    return serialize_model_config(cfg)


@router.post("/model-configs/{config_id}/test", response_model=schemas.ModelTestResponse)
async def model_config_test(
    config_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await test_model_config(session, config_id)
    await session.commit()
    return result


@router.post("/model-configs/{config_id}/activate", response_model=schemas.ModelConfigResponse)
async def model_config_activate(
    config_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    cfg = await activate_model_config(session, config_id, actor_of(principal))
    await session.commit()
    return serialize_model_config(cfg)


@router.post("/model-configs/{config_id}/deactivate", response_model=schemas.ModelConfigResponse)
async def model_config_deactivate(
    config_id: str,
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    cfg = await deactivate_model_config(session, config_id, actor_of(principal))
    await session.commit()
    return serialize_model_config(cfg)


@router.get("/ai-logs", response_model=schemas.PageResponse[schemas.AiLogResponse])
async def ai_logs(
    request: Request,
    task_type: str | None = Query(
        None,
        pattern="^(chat|knowledge_extract|paper_generate|grading|report_generate|embedding)$",
    ),
    model_version: str | None = Query(None, max_length=128),
    date_from: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_ai_logs(
        session, task_type, model_version, date_from, date_to, page, page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/audit-logs", response_model=schemas.PageResponse[schemas.AuditLogResponse])
async def audit_logs(
    request: Request,
    event_type: str | None = Query(None, max_length=64),
    date_from: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    items, total = await list_audit_logs(session, event_type, date_from, date_to, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get(
    "/audit-logs/export",
    response_class=Response,
    responses={
        200: {
            "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
            "description": "Audit log CSV",
        }
    },
)
async def audit_export(
    format: str = Query("csv"),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    if format != "csv":
        raise DomainError(ErrorCode.VALIDATION_ERROR, "format 仅支持 csv")
    data = await audit_csv(session)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit_logs.csv"'},
    )


@router.get(
    "/export/my-data",
    response_class=Response,
    responses={
        200: {
            "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
            "description": "User data export ZIP",
        }
    },
)
async def export_my_data(
    request: Request,
    include: str | None = Query(None),
    principal: Principal = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
):
    keys = parse_export_include(include)
    data, filename = await build_export_zip(session, keys)
    await write_audit(
        session,
        "DATA_EXPORT",
        actor_of(principal),
        None,
        {"include": keys},
        get_request_id(request),
    )
    await session.commit()
    encoded = quote(filename)
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
    )
