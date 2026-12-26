from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ai_engine as ai
from app.core.config import settings
from app.core.encryption import decrypt_str, encrypt_str
from app.core.enums import ErrorCode, ModelRegion
from app.core.exceptions import DomainError
from app.core.utils import as_utc, beijing_day_range_utc, mask_pii, to_iso, utcnow
from app.db.models import (
    AccessLog,
    AiCallLog,
    AuditLog,
    ChatMessage,
    ChatSession,
    Document,
    ExamAttempt,
    ModelConfig,
    Note,
    Paper,
    QuestionAnswer,
    Report,
)
from app.services_chat import write_audit

EXPORT_KEYS = ["documents", "notes", "assessments", "reports", "chats", "access_logs", "ai_logs"]
EXPORT_DEFAULT = ["documents", "notes", "assessments", "reports"]


def _parse_filter_range(
    date_from: str | None, date_to: str | None
) -> tuple[datetime | None, datetime | None]:
    if bool(date_from) != bool(date_to):
        raise DomainError(ErrorCode.VALIDATION_ERROR, "date_from 与 date_to 必须同时提供")
    if not date_from or not date_to:
        return None, None
    try:
        return beijing_day_range_utc(date_from, date_to)
    except ValueError as exc:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR, "日期格式无效，应为合法的 YYYY-MM-DD"
        ) from exc


# ---------- model configs ----------


def serialize_model_config(cfg: ModelConfig) -> dict:
    return {
        "id": cfg.id,
        "provider": cfg.provider,
        "region": cfg.region,
        "base_url": cfg.base_url,
        "model_name": cfg.model_name,
        "timeout_s": cfg.timeout_s,
        "enabled": cfg.enabled,
        "connectivity_status": cfg.connectivity_status,
        "connectivity_checked_at": to_iso(cfg.connectivity_checked_at),
        "is_active": cfg.is_active,
        "has_api_key": bool(cfg.api_key_encrypted),
        "created_at": to_iso(cfg.created_at),
        "updated_at": to_iso(cfg.updated_at),
    }


def _check_region(region: str) -> None:
    if region == ModelRegion.OVERSEAS.value and not settings.allow_overseas_model:
        raise DomainError(ErrorCode.OVERSEAS_MODEL_BLOCKED)


async def list_model_configs(session: AsyncSession) -> list[ModelConfig]:
    return list(
        (await session.execute(select(ModelConfig).order_by(ModelConfig.created_at.desc())))
        .scalars()
        .all()
    )


async def create_model_config(session: AsyncSession, data, actor: str) -> ModelConfig:
    _check_region(data.region)
    cfg = ModelConfig(
        provider=data.provider,
        region=data.region,
        base_url=data.base_url,
        model_name=data.model_name,
        api_key_encrypted=encrypt_str(data.api_key),
        timeout_s=data.timeout_s,
        enabled=True,
        connectivity_status="unknown",
        is_active=False,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(cfg)
    await session.flush()
    await write_audit(session, "MODEL_CONFIG_CREATE", actor, cfg.id, {"provider": cfg.provider})
    return cfg


async def get_model_config(session: AsyncSession, config_id: str) -> ModelConfig:
    cfg = await session.get(ModelConfig, config_id)
    if not cfg:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return cfg


async def update_model_config(
    session: AsyncSession, config_id: str, data, actor: str
) -> ModelConfig:
    cfg = await get_model_config(session, config_id)
    if data.region is not None:
        _check_region(data.region)
        cfg.region = data.region
    for field in ("provider", "base_url", "model_name", "timeout_s"):
        value = getattr(data, field)
        if value is not None:
            setattr(cfg, field, value)
    if data.api_key is not None:
        cfg.api_key_encrypted = encrypt_str(data.api_key)
        cfg.connectivity_status = "unknown"
        cfg.connectivity_checked_at = None
    cfg.updated_at = utcnow()
    await write_audit(
        session,
        "MODEL_CONFIG_UPDATE",
        actor,
        cfg.id,
        {"fields": data.model_dump(exclude_unset=True, exclude={"api_key"})},
    )
    return cfg


async def test_model_config(session: AsyncSession, config_id: str) -> dict:
    cfg = await get_model_config(session, config_id)
    key = decrypt_str(cfg.api_key_encrypted)
    result = await ai.test_openai_compatible(cfg.base_url, cfg.model_name, key, cfg.timeout_s)
    cfg.connectivity_status = "ok" if result.get("ok") else "failed"
    cfg.connectivity_checked_at = utcnow()
    return result


async def activate_model_config(session: AsyncSession, config_id: str, actor: str) -> ModelConfig:
    cfg = await get_model_config(session, config_id)
    _check_region(cfg.region)
    if cfg.connectivity_status != "ok":
        raise DomainError(ErrorCode.MODEL_NOT_VERIFIED)
    others = (
        (await session.execute(select(ModelConfig).where(ModelConfig.is_active.is_(True))))
        .scalars()
        .all()
    )
    for o in others:
        o.is_active = False
    await session.flush()
    cfg.is_active = True
    cfg.enabled = True
    cfg.updated_at = utcnow()
    await write_audit(session, "MODEL_CONFIG_ACTIVATE", actor, cfg.id, {})
    return cfg


async def deactivate_model_config(session: AsyncSession, config_id: str, actor: str) -> ModelConfig:
    cfg = await get_model_config(session, config_id)
    cfg.is_active = False
    cfg.enabled = False
    cfg.updated_at = utcnow()
    await write_audit(session, "MODEL_CONFIG_DEACTIVATE", actor, cfg.id, {})
    return cfg


# ---------- access logs / audit / ai logs ----------


async def list_access_logs(
    session: AsyncSession,
    date_from: str | None,
    date_to: str | None,
    mode: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    rows = (
        (await session.execute(select(AccessLog).order_by(AccessLog.access_time.desc())))
        .scalars()
        .all()
    )
    start, end = _parse_filter_range(date_from, date_to)
    filtered = []
    for r in rows:
        when = as_utc(r.access_time)
        if mode and r.mode != mode:
            continue
        if start and end and when and not (start <= when < end):
            continue
        filtered.append(r)
    total = len(filtered)
    start_idx = (page - 1) * page_size
    items = [
        {
            "id": r.id,
            "ip_masked": r.ip_masked,
            "access_time": to_iso(r.access_time),
            "path": r.path,
            "mode": r.mode,
            "user_agent_hash": r.user_agent_hash,
            "session_tag": r.session_tag,
        }
        for r in filtered[start_idx : start_idx + page_size]
    ]
    return items, total


async def list_ai_logs(
    session: AsyncSession,
    task_type: str | None,
    model_version: str | None,
    date_from: str | None,
    date_to: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    rows = (
        (await session.execute(select(AiCallLog).order_by(AiCallLog.created_at.desc())))
        .scalars()
        .all()
    )
    start, end = _parse_filter_range(date_from, date_to)
    filtered = []
    for r in rows:
        if task_type and r.task_type != task_type:
            continue
        if model_version and r.model_version != model_version:
            continue
        when = as_utc(r.created_at)
        if start and end and when and not (start <= when < end):
            continue
        filtered.append(r)
    total = len(filtered)
    start_idx = (page - 1) * page_size
    items = [
        {
            "id": r.id,
            "task_type": r.task_type,
            "input_ref": r.input_ref,
            "output_ref": r.output_ref,
            "model_version": r.model_version,
            "prompt_version": r.prompt_version,
            "knowledge_version": r.knowledge_version,
            "rule_version": r.rule_version,
            "latency_ms": r.latency_ms,
            "token_usage": r.token_usage,
            "fallback_used": r.fallback_used,
            "status": r.status,
            "error_code": r.error_code,
            "created_at": to_iso(r.created_at),
        }
        for r in filtered[start_idx : start_idx + page_size]
    ]
    return items, total


async def list_audit_logs(
    session: AsyncSession,
    event_type: str | None,
    date_from: str | None,
    date_to: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    rows = (
        (await session.execute(select(AuditLog).order_by(AuditLog.created_at.desc())))
        .scalars()
        .all()
    )
    start, end = _parse_filter_range(date_from, date_to)
    filtered = []
    for r in rows:
        if event_type and r.event_type != event_type:
            continue
        when = as_utc(r.created_at)
        if start and end and when and not (start <= when < end):
            continue
        filtered.append(r)
    total = len(filtered)
    start_idx = (page - 1) * page_size
    items = [
        {
            "id": r.id,
            "event_type": r.event_type,
            "actor": r.actor,
            "target": r.target,
            "detail": r.detail,
            "request_id": r.request_id,
            "created_at": to_iso(r.created_at),
        }
        for r in filtered[start_idx : start_idx + page_size]
    ]
    return items, total


async def audit_csv(session: AsyncSession) -> bytes:
    rows = (
        (await session.execute(select(AuditLog).order_by(AuditLog.created_at.desc())))
        .scalars()
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "event_type", "actor", "target", "detail", "request_id", "created_at"])
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.event_type,
                r.actor,
                r.target or "",
                json.dumps(r.detail or {}, ensure_ascii=False),
                r.request_id or "",
                to_iso(r.created_at) or "",
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


# ---------- export ----------


def parse_export_include(include: str | None) -> list[str]:
    if include is None or include.strip() == "":
        return list(EXPORT_DEFAULT)
    keys = [k.strip() for k in include.split(",") if k.strip()]
    if not keys or any(k not in EXPORT_KEYS for k in keys):
        raise DomainError(ErrorCode.VALIDATION_ERROR, "include 为空或包含未知类别")
    # preserve canonical order, dedupe
    return [k for k in EXPORT_KEYS if k in set(keys)]


async def build_export_zip(session: AsyncSession, include: list[str]) -> tuple[bytes, str]:
    buf = io.BytesIO()
    files: list[str] = []
    counts: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        docs = (
            (
                await session.execute(
                    select(Document)
                    .where(Document.deleted_at.is_(None))
                    .order_by(Document.created_at)
                )
            )
            .scalars()
            .all()
        )
        doc_ids = [d.id for d in docs]
        doc_map = {d.id: d for d in docs}

        if "documents" in include:
            n = 0
            for d in docs:
                src = Path(settings.upload_dir).resolve() / d.storage_path
                if src.exists():
                    arc = f"documents/{d.id}/{Path(d.file_name).name or Path(d.storage_path).name}"
                    zf.write(src, arc)
                    files.append(arc)
                    n += 1
            counts["documents"] = n

        if "notes" in include:
            notes = (
                (await session.execute(select(Note).where(Note.document_id.in_(doc_ids))))
                .scalars()
                .all()
                if doc_ids
                else []
            )
            note_list = []
            for n in notes:
                masked, _ = mask_pii(n.content)
                d = doc_map.get(n.document_id)
                note_list.append(
                    {
                        "document_id": n.document_id,
                        "file_name": mask_pii(d.file_name)[0] if d else "",
                        "content": masked,
                        "updated_at": to_iso(n.updated_at),
                    }
                )
                arc = f"notes/{n.document_id}.md"
                zf.writestr(arc, masked)
                files.append(arc)
            zf.writestr("notes.json", json.dumps(note_list, ensure_ascii=False, indent=2))
            files.append("notes.json")
            counts["notes"] = len(notes)

        if "assessments" in include:
            papers = (
                (await session.execute(select(Paper).order_by(Paper.created_at))).scalars().all()
            )
            attempts = (
                (await session.execute(select(ExamAttempt).order_by(ExamAttempt.created_at)))
                .scalars()
                .all()
            )
            answers = (await session.execute(select(QuestionAnswer))).scalars().all()
            payload = {
                "papers": [
                    {
                        "id": p.id,
                        "status": p.status,
                        "question_count": p.question_count,
                        "score": p.score,
                        "requested_question_count": p.requested_question_count,
                        "requested_type_counts": p.requested_type_counts,
                        "created_at": to_iso(p.created_at),
                    }
                    for p in papers
                ],
                "attempts": [
                    {
                        "id": a.id,
                        "paper_id": a.paper_id,
                        "status": a.status,
                        "score": a.score,
                        "abandoned": a.abandoned,
                        "timeout_flag": a.timeout_flag,
                        "duration_ms": a.duration_ms,
                        "submitted_at": to_iso(a.submitted_at),
                    }
                    for a in attempts
                ],
                "question_answers": [
                    {
                        "attempt_id": qa.attempt_id,
                        "question_id": qa.question_id,
                        "user_answer": (
                            mask_pii(qa.user_answer)[0] if qa.user_answer else qa.user_answer
                        ),
                        "score": qa.score,
                        "max_score": qa.max_score,
                        "is_correct": qa.is_correct,
                        "ai_comment": qa.ai_comment,
                    }
                    for qa in answers
                ],
            }
            zf.writestr("assessments.json", json.dumps(payload, ensure_ascii=False, indent=2))
            files.append("assessments.json")
            counts["assessments"] = len(papers) + len(attempts)

        if "reports" in include:
            reports = (
                (await session.execute(select(Report).order_by(Report.created_at))).scalars().all()
            )
            report_meta = []
            n = 0
            for r in reports:
                report_meta.append(
                    {
                        "id": r.id,
                        "date_from": r.date_from,
                        "date_to": r.date_to,
                        "version": r.version,
                        "status": r.status,
                        "fail_code": r.fail_code,
                        "created_at": to_iso(r.created_at),
                    }
                )
                for rel in (r.md_path, r.pdf_path):
                    if rel:
                        src = Path(settings.report_dir).resolve() / rel
                        if src.exists():
                            arc = f"reports/{src.name}"
                            zf.write(src, arc)
                            files.append(arc)
                            n += 1
            zf.writestr("reports.json", json.dumps(report_meta, ensure_ascii=False, indent=2))
            files.append("reports.json")
            counts["reports"] = n

        if "chats" in include:
            sessions = (
                (
                    await session.execute(
                        select(ChatSession)
                        .where(ChatSession.role == "admin")
                        .order_by(ChatSession.created_at)
                    )
                )
                .scalars()
                .all()
            )
            out_sessions = []
            for cs in sessions:
                msgs = (
                    (
                        await session.execute(
                            select(ChatMessage)
                            .where(ChatMessage.session_id == cs.id)
                            .order_by(ChatMessage.created_at)
                        )
                    )
                    .scalars()
                    .all()
                )
                out_sessions.append(
                    {
                        "id": cs.id,
                        "selected_document_id": cs.selected_document_id,
                        "api_enabled": cs.api_enabled,
                        "created_at": to_iso(cs.created_at),
                        "messages": [
                            {
                                "id": m.id,
                                "question": mask_pii(m.question)[0],
                                "answer": mask_pii(m.answer or "")[0],
                                "citations": m.citations or [],
                                "created_at": to_iso(m.created_at),
                            }
                            for m in msgs
                        ],
                    }
                )
            zf.writestr("chats.json", json.dumps(out_sessions, ensure_ascii=False, indent=2))
            files.append("chats.json")
            counts["chats"] = len(out_sessions)

        if "access_logs" in include:
            logs = (
                (await session.execute(select(AccessLog).order_by(AccessLog.access_time)))
                .scalars()
                .all()
            )
            payload = [
                {
                    "id": r.id,
                    "ip_masked": r.ip_masked,
                    "access_time": to_iso(r.access_time),
                    "path": r.path,
                    "mode": r.mode,
                    "user_agent_hash": r.user_agent_hash,
                    "session_tag": r.session_tag,
                }
                for r in logs
            ]
            zf.writestr(
                "access_logs_masked.json", json.dumps(payload, ensure_ascii=False, indent=2)
            )
            files.append("access_logs_masked.json")
            counts["access_logs"] = len(payload)

        if "ai_logs" in include:
            logs = (
                (await session.execute(select(AiCallLog).order_by(AiCallLog.created_at)))
                .scalars()
                .all()
            )
            payload = [
                {
                    "id": r.id,
                    "task_type": r.task_type,
                    "model_version": r.model_version,
                    "prompt_version": r.prompt_version,
                    "knowledge_version": r.knowledge_version,
                    "rule_version": r.rule_version,
                    "latency_ms": r.latency_ms,
                    "fallback_used": r.fallback_used,
                    "status": r.status,
                    "error_code": r.error_code,
                    "created_at": to_iso(r.created_at),
                }
                for r in logs
            ]
            zf.writestr("ai_logs.json", json.dumps(payload, ensure_ascii=False, indent=2))
            files.append("ai_logs.json")
            counts["ai_logs"] = len(payload)

        manifest = {
            "exported_at": to_iso(utcnow()),
            "include": include,
            "counts": counts,
            "files": files + ["manifest.json"],
            "pii_masked": True,
            "original_files_unchanged": True,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    filename = f"学习助手数据导出_{utcnow().strftime('%Y%m%d%H%M%S')}.zip"
    return buf.getvalue(), filename


# ---------- cleanup ----------


async def cleanup_logs(session: AsyncSession) -> dict:
    now = utcnow()
    access_cutoff = now - timedelta(days=settings.access_log_retention_days)
    ai_cutoff = now - timedelta(days=settings.ai_log_retention_days)
    empty_cutoff = now - timedelta(hours=24)
    access_rows = (await session.execute(select(AccessLog))).scalars().all()
    removed_access = 0
    for r in access_rows:
        if (as_utc(r.access_time) or now) < access_cutoff:
            await session.delete(r)
            removed_access += 1
    ai_rows = (await session.execute(select(AiCallLog))).scalars().all()
    removed_ai = 0
    for r in ai_rows:
        if (as_utc(r.created_at) or now) < ai_cutoff:
            await session.delete(r)
            removed_ai += 1
    sessions = (await session.execute(select(ChatSession))).scalars().all()
    removed_sessions = 0
    for cs in sessions:
        cnt = (
            await session.execute(
                select(func.count(ChatMessage.id)).where(ChatMessage.session_id == cs.id)
            )
        ).scalar_one()
        if cnt == 0 and (as_utc(cs.created_at) or now) < empty_cutoff:
            await session.delete(cs)
            removed_sessions += 1
    await write_audit(
        session,
        "ACCESS_LOG_CLEANUP",
        "system",
        None,
        {
            "removed_access_logs": removed_access,
            "removed_ai_logs": removed_ai,
            "removed_empty_sessions": removed_sessions,
        },
    )
    return {
        "access_logs": removed_access,
        "ai_logs": removed_ai,
        "empty_sessions": removed_sessions,
    }
