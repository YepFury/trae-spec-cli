from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ai_engine as ai
from app.core.config import settings
from app.core.enums import (
    AiLogTaskType,
    AttemptStatus,
    DocumentStatus,
    ErrorCode,
    KnowledgeSource,
    PaperStatus,
    QuestionType,
    ReportStatus,
)
from app.core.exceptions import DomainError
from app.core.utils import (
    as_utc,
    beijing_day_range_utc,
    mask_pii,
    normalize_knowledge_name,
    round1,
    to_iso,
    utcnow,
)
from app.db.models import (
    ChatMessage,
    ChatSession,
    Chunk,
    Document,
    ExamAttempt,
    KnowledgePoint,
    Note,
    Paper,
    PaperDocument,
    Question,
    QuestionAnswer,
    Report,
)
from app.services_analytics import record_event

# ====================== PAPERS ======================

_QUESTION_TYPES = [
    QuestionType.SINGLE_CHOICE.value,
    QuestionType.TRUE_FALSE.value,
    QuestionType.SHORT_ANSWER.value,
]


def default_type_counts(total: int) -> dict[str, int]:
    weights = {
        QuestionType.SINGLE_CHOICE.value: 0.5,
        QuestionType.TRUE_FALSE.value: 0.3,
        QuestionType.SHORT_ANSWER.value: 0.2,
    }
    raw = {k: total * w for k, w in weights.items()}
    floors = {k: int(math.floor(v)) for k, v in raw.items()}
    remainder = total - sum(floors.values())
    order = sorted(
        weights.keys(),
        key=lambda k: (-(raw[k] - floors[k]), _QUESTION_TYPES.index(k)),
    )
    for k in order[:remainder]:
        floors[k] += 1
    return floors


def resolve_type_counts(total: int, type_counts: dict[str, int] | None) -> dict[str, int]:
    if type_counts is None:
        return default_type_counts(total)
    counts = {k: int(type_counts.get(k, 0)) for k in _QUESTION_TYPES}
    if any(v < 0 for v in counts.values()) or sum(counts.values()) != total:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "题型数量合计必须等于总题数且非负")
    return counts


def serialize_paper(session: AsyncSession, paper: Paper, document_count: int | None = None) -> dict:
    return {
        "id": paper.id,
        "status": paper.status,
        "requested_question_count": paper.requested_question_count,
        "requested_type_counts": paper.requested_type_counts,
        "question_count": paper.question_count,
        "score": paper.score,
        "fail_code": paper.fail_code,
        "fail_reason": paper.fail_reason,
        "created_at": to_iso(paper.created_at),
        "updated_at": to_iso(paper.updated_at),
        "document_count": document_count,
    }


def serialize_question(q: Question, include_answer: bool = False) -> dict:
    data = {
        "id": q.id,
        "paper_id": q.paper_id,
        "order_index": q.order_index,
        "type": q.type,
        "difficulty": q.difficulty,
        "content": q.content,
        "options": q.options,
        "knowledge_points": q.knowledge_points or [],
    }
    if include_answer:
        data.update(
            {
                "standard_answer": q.standard_answer,
                "scoring_points": q.scoring_points,
            }
        )
    return data


async def create_paper(
    session: AsyncSession,
    document_ids: list[str],
    question_count: int,
    type_counts_in: dict | None,
    consent_tag: str | None = None,
) -> Paper:
    counts = resolve_type_counts(question_count, type_counts_in)
    docs: list[Document] = []
    for doc_id in document_ids:
        doc = await session.get(Document, doc_id)
        if not doc or doc.deleted_at is not None:
            raise DomainError(ErrorCode.RESOURCE_NOT_FOUND, "资料不存在或已删除")
        if doc.status != DocumentStatus.COMPLETED.value:
            raise DomainError(ErrorCode.DOCUMENT_NOT_READY)
        docs.append(doc)
    paper = Paper(
        status=PaperStatus.GENERATING.value,
        requested_question_count=question_count,
        requested_type_counts=counts,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(paper)
    await session.flush()
    for doc in docs:
        session.add(
            PaperDocument(
                paper_id=paper.id,
                document_id=doc.id,
                source_file_name=doc.file_name,
                source_deleted=False,
            )
        )
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "generate_paper",
        "paper",
        paper.id,
        f"generate:{paper.id}",
        payload={"consent_tag": consent_tag},
    )
    await record_event(
        session,
        "paper_create",
        {"paper_id": paper.id, "question_count": question_count, "document_count": len(docs)},
    )
    return paper


async def list_papers(session: AsyncSession, page: int, page_size: int) -> tuple[list[dict], int]:
    total = (await session.execute(select(func.count()).select_from(Paper))).scalar_one()
    papers = (
        (
            await session.execute(
                select(Paper)
                .order_by(Paper.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    items = []
    for p in papers:
        dc = (
            await session.execute(
                select(func.count())
                .select_from(PaperDocument)
                .where(PaperDocument.paper_id == p.id)
            )
        ).scalar_one()
        items.append(serialize_paper(session, p, int(dc)))
    return items, int(total)


async def get_paper(session: AsyncSession, paper_id: str) -> Paper:
    paper = await session.get(Paper, paper_id)
    if not paper:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return paper


async def paper_detail(session: AsyncSession, paper_id: str) -> dict:
    paper = await get_paper(session, paper_id)
    questions = (
        (
            await session.execute(
                select(Question).where(Question.paper_id == paper.id).order_by(Question.order_index)
            )
        )
        .scalars()
        .all()
    )
    data = serialize_paper(session, paper, None)
    docs = (
        (await session.execute(select(PaperDocument).where(PaperDocument.paper_id == paper.id)))
        .scalars()
        .all()
    )
    data["document_count"] = len(docs)
    data["documents"] = [
        {
            "document_id": d.document_id,
            "file_name": d.source_file_name,
            "source_deleted": d.source_deleted,
        }
        for d in docs
    ]
    data["questions"] = [
        serialize_question(q, include_answer=paper.status == PaperStatus.GENERATED.value)
        for q in questions
    ]
    return data


async def regenerate_paper(
    session: AsyncSession, paper_id: str, consent_tag: str | None = None
) -> Paper:
    old = await get_paper(session, paper_id)
    if old.status not in (PaperStatus.GENERATION_FAILED.value, PaperStatus.GENERATED.value):
        raise DomainError(ErrorCode.INVALID_STATE, "当前状态不允许重新生成")
    docs = (
        (await session.execute(select(PaperDocument).where(PaperDocument.paper_id == old.id)))
        .scalars()
        .all()
    )
    new_paper = Paper(
        status=PaperStatus.GENERATING.value,
        requested_question_count=old.requested_question_count,
        requested_type_counts=old.requested_type_counts,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(new_paper)
    await session.flush()
    for d in docs:
        session.add(
            PaperDocument(
                paper_id=new_paper.id,
                document_id=d.document_id,
                source_file_name=d.source_file_name,
                source_deleted=d.source_deleted,
            )
        )
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "generate_paper",
        "paper",
        new_paper.id,
        f"generate:{new_paper.id}",
        payload={"consent_tag": consent_tag},
    )
    return new_paper


async def _backfill_question_knowledge_points(
    session: AsyncSession, doc_ids: list[str], labels: list[str]
) -> None:
    existing = (
        (
            await session.execute(
                select(KnowledgePoint).where(KnowledgePoint.document_id.in_(doc_ids))
            )
        )
        .scalars()
        .all()
    )
    existing_map = {(kp.document_id, kp.normalized_name) for kp in existing}
    for label in labels:
        norm = normalize_knowledge_name(label)
        if not norm:
            continue
        for doc_id in doc_ids:
            if (doc_id, norm) in existing_map:
                continue
            session.add(
                KnowledgePoint(
                    document_id=doc_id,
                    name=label.strip()[:120],
                    normalized_name=norm[:120],
                    source=KnowledgeSource.QUESTION.value,
                    created_at=utcnow(),
                )
            )
            existing_map.add((doc_id, norm))


async def process_generate_paper(
    session: AsyncSession, paper_id: str, consent_tag: str | None = None
) -> None:
    paper = await session.get(Paper, paper_id)
    if not paper or paper.status != PaperStatus.GENERATING.value:
        return
    try:
        pds = (
            (await session.execute(select(PaperDocument).where(PaperDocument.paper_id == paper_id)))
            .scalars()
            .all()
        )
        doc_ids = [pd.document_id for pd in pds]
        chunks = (
            (
                await session.execute(
                    select(Chunk)
                    .where(Chunk.document_id.in_(doc_ids))
                    .order_by(Chunk.document_id, Chunk.chunk_index)
                )
            )
            .scalars()
            .all()
        )
        active_chunks = []
        for ch in chunks:
            doc = await session.get(Document, ch.document_id)
            if doc and doc.deleted_at is None:
                active_chunks.append(ch)
        chunk_texts = []
        for c in active_chunks:
            names = ai.extract_knowledge_names(c.content, limit=1)
            topic = names[0] if names else "综合理解"
            chunk_texts.append((c.content, topic))
        counts = resolve_type_counts(paper.requested_question_count, paper.requested_type_counts)

        def _fallback_questions() -> list[dict]:
            return ai.builtin_generate_questions(chunk_texts, counts)[0]

        prompt = (
            "请根据以下学习资料片段生成结构化试题，输出 JSON 数组；每题字段："
            "type(single_choice/true_false/short_answer)、difficulty(easy/medium/hard)、content、"
            "options、standard_answer、scoring_points、knowledge_points。\n"
            f"题型数量要求：{json.dumps(counts, ensure_ascii=False)}\n\n"
            + "\n\n".join(text[:1000] for text, _ in chunk_texts[:5])
        )
        parsed_q, model_version, fallback_used, latency = await ai.run_json_task(
            session, "paper_generate", prompt, _fallback_questions, consent_tag=consent_tag
        )
        questions_payload = parsed_q if isinstance(parsed_q, list) else []
        generated = len(questions_payload)
        if generated == 0:
            paper.status = PaperStatus.GENERATION_FAILED.value
            paper.fail_code = "INSUFFICIENT_CONTENT"
            paper.fail_reason = "所选资料信息不足，无法生成题目"
            paper.updated_at = utcnow()
            return
        if any(not ai.validate_question_payload(q) for q in questions_payload):
            paper.status = PaperStatus.GENERATION_FAILED.value
            paper.fail_code = "OUTPUT_INVALID"
            paper.fail_reason = "出题结果不符合结构化契约"
            paper.updated_at = utcnow()
            return
        await session.execute(Question.__table__.delete().where(Question.paper_id == paper_id))
        all_labels: list[str] = []
        for idx, q in enumerate(questions_payload):
            session.add(
                Question(
                    paper_id=paper_id,
                    order_index=idx,
                    type=q["type"],
                    difficulty=q.get("difficulty", "medium"),
                    content=q["content"],
                    options=q.get("options"),
                    standard_answer=q["standard_answer"],
                    scoring_points=q.get("scoring_points"),
                    knowledge_points=q.get("knowledge_points") or [],
                    created_at=utcnow(),
                )
            )
            for label in q.get("knowledge_points") or []:
                if label not in all_labels:
                    all_labels.append(label)
        await _backfill_question_knowledge_points(session, doc_ids, all_labels)
        paper.question_count = generated
        paper.status = PaperStatus.GENERATED.value
        paper.fail_code = None
        paper.fail_reason = None
        paper.updated_at = utcnow()
        await record_ai_log_safe(
            session,
            AiLogTaskType.PAPER_GENERATE.value,
            "paper",
            paper_id,
            model_version=model_version,
            latency_ms=latency,
            fallback_used=fallback_used,
        )
    except Exception as exc:  # noqa: BLE001
        paper.status = PaperStatus.GENERATION_FAILED.value
        paper.fail_code = "AI_GENERATION_ERROR"
        paper.fail_reason = str(exc)[:300]
        paper.updated_at = utcnow()


async def record_ai_log_safe(
    session: AsyncSession,
    task_type: str,
    input_ref: str,
    output_ref: str,
    *,
    model_version: str | None = None,
    knowledge_version: str | None = None,
    latency_ms: int = 0,
    fallback_used: bool = False,
    status: str = "success",
    error_code: str | None = None,
) -> None:
    from app.services_chat import builtin_model_version, record_ai_log

    await record_ai_log(
        session,
        task_type,
        model_version or builtin_model_version(),
        knowledge_version,
        latency_ms,
        fallback_used,
        status=status,
        error_code=error_code,
        input_ref=input_ref,
        output_ref=output_ref,
    )


# ====================== EXAMS / GRADING ======================


def _attempt_max_score(n: int) -> float:
    return 100.0 / n if n else 0.0


async def start_attempt(session: AsyncSession, paper_id: str) -> tuple[ExamAttempt, bool]:
    paper = await get_paper(session, paper_id)
    if paper.status not in (
        PaperStatus.GENERATED.value,
        PaperStatus.COMPLETED.value,
        PaperStatus.IN_PROGRESS.value,
    ):
        raise DomainError(ErrorCode.INVALID_STATE, "当前试卷状态不可进入考试")
    existing = (
        await session.execute(
            select(ExamAttempt).where(
                ExamAttempt.paper_id == paper_id,
                ExamAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return existing, False
    attempt = ExamAttempt(
        paper_id=paper_id,
        status=AttemptStatus.IN_PROGRESS.value,
        started_at=utcnow(),
        created_at=utcnow(),
    )
    session.add(attempt)
    paper.status = PaperStatus.IN_PROGRESS.value
    paper.updated_at = utcnow()
    await session.flush()
    return attempt, True


async def _questions_for_paper(session: AsyncSession, paper_id: str) -> list[Question]:
    return list(
        (
            await session.execute(
                select(Question).where(Question.paper_id == paper_id).order_by(Question.order_index)
            )
        )
        .scalars()
        .all()
    )


async def exam_attempt_view(
    session: AsyncSession, attempt_id: str, consent_tag: str | None = None
) -> dict:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    await timeout_attempt_if_needed(session, attempt, consent_tag)
    paper = await get_paper(session, attempt.paper_id)
    questions = await _questions_for_paper(session, attempt.paper_id)
    answers = (
        (
            await session.execute(
                select(QuestionAnswer).where(QuestionAnswer.attempt_id == attempt.id)
            )
        )
        .scalars()
        .all()
    )
    answer_map = {a.question_id: a for a in answers}
    q_list = []
    for q in questions:
        data = serialize_question(q, include_answer=False)
        ans = answer_map.get(q.id)
        data["saved_answer"] = ans.user_answer if ans else None
        q_list.append(data)
    return {
        "id": attempt.id,
        "paper_id": attempt.paper_id,
        "paper_status": paper.status,
        "status": attempt.status,
        "started_at": to_iso(attempt.started_at),
        "submitted_at": to_iso(attempt.submitted_at),
        "duration_ms": attempt.duration_ms,
        "timeout_flag": attempt.timeout_flag,
        "abandoned": attempt.abandoned,
        "score": attempt.score,
        "questions": q_list,
    }


async def timeout_attempt_if_needed(
    session: AsyncSession, attempt: ExamAttempt, consent_tag: str | None = None
) -> None:
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        return
    started = as_utc(attempt.started_at) or utcnow()
    if utcnow() - started < timedelta(hours=settings.exam_timeout_hours):
        return
    attempt.timeout_flag = True
    await _begin_grading(session, attempt, [], consent_tag)


async def auto_submit_timed_out_attempts(session: AsyncSession) -> int:
    attempts = (
        (
            await session.execute(
                select(ExamAttempt).where(ExamAttempt.status == AttemptStatus.IN_PROGRESS.value)
            )
        )
        .scalars()
        .all()
    )
    changed = 0
    for attempt in attempts:
        if attempt.status == AttemptStatus.IN_PROGRESS.value:
            started = as_utc(attempt.started_at) or utcnow()
            if utcnow() - started >= timedelta(hours=settings.exam_timeout_hours):
                attempt.timeout_flag = True
                await _begin_grading(session, attempt, [])
                changed += 1
    return changed


async def _begin_grading(
    session: AsyncSession,
    attempt: ExamAttempt,
    answers: list[dict],
    consent_tag: str | None = None,
) -> None:
    paper = await get_paper(session, attempt.paper_id)
    questions = await _questions_for_paper(session, attempt.paper_id)
    n = len(questions) or paper.question_count or 0
    max_score = _attempt_max_score(n)
    answer_map = {a["question_id"]: a.get("user_answer") for a in answers}
    existing = (
        (
            await session.execute(
                select(QuestionAnswer).where(QuestionAnswer.attempt_id == attempt.id)
            )
        )
        .scalars()
        .all()
    )
    if existing:
        for ea in existing:
            if ea.question_id in answer_map:
                ea.user_answer = answer_map[ea.question_id]
    else:
        for q in questions:
            session.add(
                QuestionAnswer(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    user_answer=answer_map.get(q.id),
                    max_score=max_score,
                )
            )
    now = utcnow()
    attempt.submitted_at = now
    attempt.status = AttemptStatus.GRADING.value
    started = as_utc(attempt.started_at) or now
    attempt.duration_ms = int((now - started).total_seconds() * 1000)
    attempt.grading_fail_code = None
    attempt.grading_fail_reason = None
    paper.status = PaperStatus.GRADING.value
    paper.updated_at = now
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "grade_attempt",
        "attempt",
        attempt.id,
        f"grade:{attempt.id}",
        payload={"consent_tag": consent_tag},
        reset_failed=True,
    )


async def submit_attempt(
    session: AsyncSession,
    attempt_id: str,
    answers: list[dict],
    consent_tag: str | None = None,
) -> dict:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    if attempt.status in (AttemptStatus.GRADING.value, AttemptStatus.COMPLETED.value):
        if attempt.status == AttemptStatus.COMPLETED.value and attempt.abandoned:
            raise DomainError(ErrorCode.INVALID_STATE, "已放弃的作答不可提交")
        return {"attempt_id": attempt.id, "status": attempt.status}
    if attempt.status == AttemptStatus.GRADING_FAILED.value:
        raise DomainError(ErrorCode.INVALID_STATE, "判卷失败，请使用重试判卷")
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        raise DomainError(ErrorCode.INVALID_STATE)
    await _begin_grading(session, attempt, answers, consent_tag)
    await record_event(
        session, "paper_submit", {"attempt_id": attempt.id, "paper_id": attempt.paper_id}
    )
    return {"attempt_id": attempt.id, "status": attempt.status}


async def abandon_attempt(session: AsyncSession, attempt_id: str) -> dict:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    if attempt.status == AttemptStatus.COMPLETED.value and attempt.abandoned:
        return {"attempt_id": attempt.id, "status": attempt.status, "score": 0.0, "abandoned": True}
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        raise DomainError(ErrorCode.INVALID_STATE, "当前状态不可放弃")
    now = utcnow()
    attempt.abandoned = True
    attempt.score = 0.0
    attempt.correct_count = 0
    attempt.wrong_count = 0
    attempt.submitted_at = now
    attempt.graded_at = now
    started = as_utc(attempt.started_at) or now
    attempt.duration_ms = int((now - started).total_seconds() * 1000)
    attempt.status = AttemptStatus.COMPLETED.value
    paper = await get_paper(session, attempt.paper_id)
    paper.status = PaperStatus.COMPLETED.value
    paper.score = 0.0
    paper.updated_at = now
    await record_event(
        session, "paper_abandon", {"attempt_id": attempt.id, "paper_id": attempt.paper_id}
    )
    return {"attempt_id": attempt.id, "status": attempt.status, "score": 0.0, "abandoned": True}


async def process_grade_attempt(
    session: AsyncSession, attempt_id: str, consent_tag: str | None = None
) -> None:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt or attempt.status != AttemptStatus.GRADING.value:
        return
    try:
        paper = await get_paper(session, attempt.paper_id)
        questions = await _questions_for_paper(session, attempt.paper_id)
        n = len(questions)
        max_score = _attempt_max_score(n)
        answers = (
            (
                await session.execute(
                    select(QuestionAnswer).where(QuestionAnswer.attempt_id == attempt.id)
                )
            )
            .scalars()
            .all()
        )
        answer_map = {a.question_id: a for a in answers}
        # ensure every question has an answer row
        for q in questions:
            if q.id not in answer_map:
                row = QuestionAnswer(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    user_answer=None,
                    max_score=max_score,
                )
                session.add(row)
                await session.flush()
                answer_map[q.id] = row
        total = 0.0
        correct = 0
        wrong = 0
        grading_model_version: str | None = None
        grading_fallback = False
        grading_latency = 0
        for q in questions:
            row = answer_map[q.id]
            row.max_score = max_score
            if q.type in (QuestionType.SINGLE_CHOICE.value, QuestionType.TRUE_FALSE.value):
                is_correct = (row.user_answer or "") == q.standard_answer
                row.is_correct = is_correct
                raw_score = max_score if is_correct else 0.0
                row.score = raw_score
                row.graded_by = "rule"
                row.ai_comment = {
                    "score": round1(raw_score),
                    "max_score": max_score,
                    "correct_points": ["回答正确"] if is_correct else [],
                    "weak_points": [] if is_correct else [f"正确答案：{q.standard_answer}"],
                    "improvement": "" if is_correct else "请回看资料原文并核对答案。",
                    "point_hits": [],
                }
                if is_correct:
                    correct += 1
                else:
                    wrong += 1
            else:
                points = q.scoring_points or []
                fallback_comment = ai.grade_short_answer_builtin(points, row.user_answer, max_score)
                prompt = (
                    "请按评分要点判分，输出 JSON："
                    '{"point_hits":[{"point":"要点文本","hit":true/false}],'
                    '"correct_points":[],"weak_points":[],"improvement":"..."}。\n'
                    f"题目：{q.content}\n评分要点：{json.dumps(points, ensure_ascii=False)}\n"
                    f"学生答案：{row.user_answer or ''}"
                )
                parsed_c, mver, fb, lat = await ai.run_json_task(
                    session,
                    "grading",
                    prompt,
                    lambda payload=fallback_comment: payload,
                    consent_tag=consent_tag,
                )
                valid_external = (
                    isinstance(parsed_c, dict)
                    and isinstance(parsed_c.get("point_hits"), list)
                    and len(parsed_c["point_hits"]) == len(points)
                    and all(isinstance(p, dict) and "hit" in p for p in parsed_c["point_hits"])
                )
                if valid_external:
                    comment = dict(parsed_c)
                    comment.setdefault("correct_points", [])
                    comment.setdefault("weak_points", [])
                    comment.setdefault("improvement", "")
                    grading_model_version = mver
                    grading_fallback = grading_fallback or fb
                    grading_latency += lat
                else:
                    comment = fallback_comment
                    from app.services_chat import builtin_model_version

                    grading_model_version = builtin_model_version()
                    grading_fallback = grading_fallback or fb
                hits = sum(1 for p in comment.get("point_hits", []) if p.get("hit"))
                raw_score = max_score * (hits / len(points)) if points else 0.0
                comment["score"] = round1(raw_score)
                comment["max_score"] = max_score
                comment.setdefault(
                    "review_required", bool(max_score) and raw_score < max_score * 0.6
                )
                row.ai_comment = comment
                row.score = raw_score
                row.is_correct = hits == len(points) and len(points) > 0
                row.graded_by = "ai"
                if row.is_correct:
                    correct += 1
                else:
                    wrong += 1
            total += float(raw_score or 0.0)
        attempt.score = round1(min(100.0, max(0.0, total)))
        attempt.correct_count = correct
        attempt.wrong_count = wrong
        attempt.status = AttemptStatus.COMPLETED.value
        attempt.graded_at = utcnow()
        attempt.grading_fail_code = None
        attempt.grading_fail_reason = None
        paper.status = PaperStatus.COMPLETED.value
        paper.score = attempt.score
        paper.updated_at = utcnow()
        if grading_model_version is None:
            from app.services_chat import builtin_model_version

            grading_model_version = builtin_model_version()
        await record_ai_log_safe(
            session,
            AiLogTaskType.GRADING.value,
            attempt.id,
            paper.id,
            model_version=grading_model_version,
            latency_ms=grading_latency,
            fallback_used=grading_fallback,
        )
    except Exception as exc:  # noqa: BLE001
        attempt.status = AttemptStatus.GRADING_FAILED.value
        attempt.grading_fail_code = "GRADING_AI_ERROR"
        attempt.grading_fail_reason = str(exc)[:300]
        paper = await session.get(Paper, attempt.paper_id)
        if paper:
            paper.updated_at = utcnow()


async def regrade_attempt(
    session: AsyncSession, attempt_id: str, consent_tag: str | None = None
) -> None:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    if attempt.status != AttemptStatus.GRADING_FAILED.value:
        raise DomainError(ErrorCode.INVALID_STATE, "仅判卷失败可重试判卷")
    attempt.status = AttemptStatus.GRADING.value
    attempt.grading_fail_code = None
    attempt.grading_fail_reason = None
    paper = await get_paper(session, attempt.paper_id)
    paper.status = PaperStatus.GRADING.value
    paper.updated_at = utcnow()
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "grade_attempt",
        "attempt",
        attempt.id,
        f"grade:{attempt.id}",
        payload={"consent_tag": consent_tag},
        reset_failed=True,
    )


async def exam_result_view(
    session: AsyncSession, attempt_id: str, consent_tag: str | None = None
) -> dict:
    attempt = await session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    await timeout_attempt_if_needed(session, attempt, consent_tag)
    if attempt.status != AttemptStatus.COMPLETED.value:
        raise DomainError(ErrorCode.INVALID_STATE, "考试尚未完成判卷")
    paper = await get_paper(session, attempt.paper_id)
    questions = await _questions_for_paper(session, attempt.paper_id)
    answers = (
        (
            await session.execute(
                select(QuestionAnswer).where(QuestionAnswer.attempt_id == attempt.id)
            )
        )
        .scalars()
        .all()
    )
    answer_map = {a.question_id: a for a in answers}
    q_results = []
    for q in questions:
        a = answer_map.get(q.id)
        q_results.append(
            {
                "id": q.id,
                "order_index": q.order_index,
                "type": q.type,
                "difficulty": q.difficulty,
                "content": q.content,
                "options": q.options,
                "standard_answer": q.standard_answer,
                "user_answer": a.user_answer if a else None,
                "is_correct": a.is_correct if a else None,
                "score": round1(a.score) if a and a.score is not None else None,
                "max_score": a.max_score if a else _attempt_max_score(len(questions)),
                "ai_comment": a.ai_comment if a else None,
                "knowledge_points": q.knowledge_points or [],
            }
        )
    history_rows = (
        (
            await session.execute(
                select(ExamAttempt)
                .where(ExamAttempt.paper_id == paper.id)
                .order_by(ExamAttempt.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    history = [
        {
            "id": h.id,
            "status": h.status,
            "score": h.score,
            "abandoned": h.abandoned,
            "timeout_flag": h.timeout_flag,
            "duration_ms": h.duration_ms,
            "submitted_at": to_iso(h.submitted_at),
            "created_at": to_iso(h.created_at),
        }
        for h in history_rows
    ]
    return {
        "attempt_id": attempt.id,
        "paper_id": paper.id,
        "score": attempt.score,
        "correct_count": attempt.correct_count or 0,
        "wrong_count": attempt.wrong_count or 0,
        "duration_ms": attempt.duration_ms or 0,
        "abandoned": attempt.abandoned,
        "timeout_flag": attempt.timeout_flag,
        "questions": q_results,
        "history": history,
    }


# ====================== PROGRESS / NOTES ======================


async def note_view(session: AsyncSession, doc_id: str) -> dict:
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    note = await session.get(Note, doc_id)
    return {
        "document_id": doc_id,
        "content": note.content if note else "",
        "updated_at": to_iso(note.updated_at) if note else None,
    }


async def upsert_note(session: AsyncSession, doc_id: str, content: str) -> dict:
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    note = await session.get(Note, doc_id)
    if note is None:
        note = Note(document_id=doc_id, content=content, updated_at=utcnow())
        session.add(note)
    else:
        note.content = content
        note.updated_at = utcnow()
    await session.flush()
    await record_event(session, "note_autosave", {"document_id": doc_id})
    return {
        "document_id": doc_id,
        "content": note.content,
        "updated_at": to_iso(note.updated_at),
        "save_status": "saved",
    }


async def delete_note(session: AsyncSession, doc_id: str) -> None:
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    note = await session.get(Note, doc_id)
    if note:
        await session.delete(note)


def _level_for(mastery: float, assessed: bool) -> str:
    if not assessed:
        return "not_started"
    if mastery < 60:
        return "beginner"
    if mastery < 80:
        return "familiar"
    return "mastered"


async def _compute_knowledge_state(session: AsyncSession) -> list[dict]:
    docs = (
        (await session.execute(select(Document).where(Document.deleted_at.is_(None))))
        .scalars()
        .all()
    )
    doc_map = {d.id: d for d in docs}
    doc_ids = list(doc_map.keys())
    kps = (
        (
            await session.execute(
                select(KnowledgePoint).where(KnowledgePoint.document_id.in_(doc_ids))
            )
        )
        .scalars()
        .all()
        if doc_ids
        else []
    )
    groups: dict[str, list[KnowledgePoint]] = {}
    for kp in kps:
        groups.setdefault(kp.normalized_name, []).append(kp)

    # completed non-abandoned attempts
    attempts = (
        (
            await session.execute(
                select(ExamAttempt).where(
                    ExamAttempt.status == AttemptStatus.COMPLETED.value,
                    ExamAttempt.abandoned.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    attempts_sorted = sorted(
        attempts,
        key=lambda a: (as_utc(a.submitted_at) or as_utc(a.created_at) or utcnow()),
        reverse=True,
    )
    # per attempt per normalized kp accumulations
    kp_attempt_rates: dict[str, list[tuple[datetime, float]]] = {}
    for attempt in attempts_sorted:
        questions = await _questions_for_paper(session, attempt.paper_id)
        qmap = {q.id: q for q in questions}
        answers = (
            (
                await session.execute(
                    select(QuestionAnswer).where(QuestionAnswer.attempt_id == attempt.id)
                )
            )
            .scalars()
            .all()
        )
        acc: dict[str, list[float]] = {}
        for ans in answers:
            q = qmap.get(ans.question_id)
            if not q:
                continue
            labels = q.knowledge_points or []
            for label in labels:
                norm = normalize_knowledge_name(str(label))
                if not norm:
                    continue
                acc.setdefault(norm, [0.0, 0.0])
                acc[norm][0] += float(ans.score or 0.0)
                acc[norm][1] += float(ans.max_score or 0.0)
        when = (
            as_utc(attempt.submitted_at)
            or as_utc(attempt.graded_at)
            or as_utc(attempt.created_at)
            or utcnow()
        )
        for norm, (sc, mx) in acc.items():
            if mx > 0:
                kp_attempt_rates.setdefault(norm, []).append((when, sc / mx))
    weights = [0.5, 0.3, 0.2]
    entries: list[dict] = []
    for norm, group in groups.items():
        group_sorted = sorted(group, key=lambda k: (as_utc(k.created_at) or utcnow(), k.id))
        display_name = group_sorted[0].name
        doc_names = []
        for kp in sorted(
            group, key=lambda k: (as_utc(doc_map[k.document_id].created_at) or utcnow())
        ):
            d = doc_map.get(kp.document_id)
            if d and d.file_name not in doc_names:
                doc_names.append(d.file_name)
        rates = sorted(kp_attempt_rates.get(norm, []), key=lambda x: x[0], reverse=True)[:3]
        assessed = bool(rates)
        if assessed:
            used_weights = weights[: len(rates)]
            total_w = sum(used_weights) or 1.0
            mastery = round1(sum(w * r for w, (_, r) in zip(used_weights, rates)) / total_w * 100)
        else:
            mastery = 0.0
        entries.append(
            {
                "normalized_name": norm,
                "name": display_name,
                "document_names": doc_names,
                "mastery": mastery,
                "level": _level_for(mastery, assessed),
                "assessed": assessed,
                "is_weak": assessed and mastery < 60,
            }
        )
    entries.sort(key=lambda e: (e["mastery"], e["name"]))
    return entries


async def _average_score(
    session: AsyncSession, start: datetime | None = None, end: datetime | None = None
) -> float | None:
    attempts = (
        (
            await session.execute(
                select(ExamAttempt).where(
                    ExamAttempt.status == AttemptStatus.COMPLETED.value,
                    ExamAttempt.abandoned.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    latest_by_paper: dict[str, ExamAttempt] = {}
    for a in attempts:
        when = as_utc(a.submitted_at) or as_utc(a.graded_at) or as_utc(a.created_at) or utcnow()
        if start and when < start:
            continue
        if end and when >= end:
            continue
        prev = latest_by_paper.get(a.paper_id)
        prev_when = (
            (as_utc(prev.submitted_at) or as_utc(prev.graded_at) or as_utc(prev.created_at))
            if prev
            else None
        )
        if prev is None or prev_when is None or when > prev_when:
            latest_by_paper[a.paper_id] = a
    scores = [float(a.score or 0.0) for a in latest_by_paper.values() if a.score is not None]
    if not scores:
        return None
    return round1(sum(scores) / len(scores))


async def progress_overview(session: AsyncSession) -> dict:
    docs = (
        (
            await session.execute(
                select(Document)
                .where(Document.deleted_at.is_(None))
                .order_by(Document.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    entries = await _compute_knowledge_state(session)
    # mastered documents
    doc_kp_names: dict[str, set[str]] = {}
    if docs:
        kps = (
            (
                await session.execute(
                    select(KnowledgePoint).where(
                        KnowledgePoint.document_id.in_([d.id for d in docs])
                    )
                )
            )
            .scalars()
            .all()
        )
        for kp in kps:
            doc_kp_names.setdefault(kp.document_id, set()).add(kp.normalized_name)
    mastery_map = {e["normalized_name"]: e for e in entries}
    mastered_docs = 0
    for d in docs:
        if d.status != DocumentStatus.COMPLETED.value:
            continue
        names = doc_kp_names.get(d.id) or set()
        if not names:
            continue
        if all(
            mastery_map.get(n, {}).get("assessed")
            and mastery_map.get(n, {}).get("mastery", 0) >= 80
            for n in names
        ):
            mastered_docs += 1
    # learning count: non-empty sessions
    session_count = (
        await session.execute(
            select(func.count(func.distinct(ChatSession.id)))
            .select_from(ChatSession)
            .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
        )
    ).scalar_one()
    avg = await _average_score(session)
    weak = [
        {
            "name": e["name"],
            "normalized_name": e["normalized_name"],
            "document_names": e["document_names"],
            "mastery": e["mastery"],
            "advice": f"复习「{e['name']}」相关原文与错题，建议重新生成相关测评。",
        }
        for e in entries
        if e["is_weak"]
    ]
    return {
        "cards": {
            "documents_total": len(docs),
            "mastered_documents": mastered_docs,
            "learning_count": int(session_count),
            "average_score": avg,
            "weak_points_count": len(weak),
        },
        "knowledge_points": [
            {
                "name": e["name"],
                "normalized_name": e["normalized_name"],
                "mastery": e["mastery"],
                "level": e["level"],
                "assessed": e["assessed"],
                "document_names": e["document_names"],
            }
            for e in entries
        ],
        "weak_points": weak,
        "documents": [
            {
                "id": d.id,
                "file_name": d.file_name,
                "status": d.status,
                "chunk_count": d.chunk_count,
                "created_at": to_iso(d.created_at),
            }
            for d in docs
        ],
    }


# ====================== REPORTS ======================


def _in_range(dt: datetime | None, start: datetime, end: datetime) -> bool:
    value = as_utc(dt)
    return value is not None and start <= value < end


async def _has_learning_data(session: AsyncSession, start: datetime, end: datetime) -> bool:
    docs = (
        (await session.execute(select(Document).where(Document.deleted_at.is_(None))))
        .scalars()
        .all()
    )
    if any(_in_range(d.created_at, start, end) for d in docs):
        return True
    sessions = (await session.execute(select(ChatSession))).scalars().all()
    messages = (await session.execute(select(ChatMessage))).scalars().all()
    msg_by_session: dict[str, int] = {}
    for m in messages:
        msg_by_session[m.session_id] = msg_by_session.get(m.session_id, 0) + 1
    for cs in sessions:
        if msg_by_session.get(cs.id, 0) > 0 and _in_range(cs.created_at, start, end):
            return True
    if any(_in_range(m.created_at, start, end) for m in messages):
        return True
    attempts = (await session.execute(select(ExamAttempt))).scalars().all()
    if any(
        a.status == AttemptStatus.COMPLETED.value
        and not a.abandoned
        and _in_range(a.submitted_at, start, end)
        for a in attempts
    ):
        return True
    notes = (await session.execute(select(Note))).scalars().all()
    if any(_in_range(n.updated_at, start, end) for n in notes):
        return True
    return False


def render_markdown(summary: dict) -> str:
    lines = [f"# 学习报告（{summary['range']['date_from']} ~ {summary['range']['date_to']}）", ""]
    lines.append("## 一、学了什么")
    for d in summary["learned"]["documents"]:
        lines.append(f"- 资料：{d['file_name']}")
    c = summary["learned"]["chats"]
    lines.append(f"- 对话：{c['session_count']} 个会话，{c['message_count']} 条消息")
    a = summary["learned"]["assessments"]
    avg = a["average_score"] if a["average_score"] is not None else "--"
    lines.append(f"- 测评：{a['completed_count']} 次完成，平均分 {avg}")
    lines.append("")
    lines.append("## 二、哪里薄弱")
    if summary["weak_points"]:
        for wp in summary["weak_points"]:
            docs = "、".join(wp.get("document_names") or [])
            lines.append(f"- {wp['name']}（{docs}）：掌握度 {wp['mastery']}")
    else:
        lines.append("- 暂无薄弱知识点")
    lines.append("")
    lines.append("## 三、学习建议")
    for s in summary["suggestions"]:
        lines.append(f"- {s}")
    lines.append("")
    lines.append(
        f"统计范围：{summary['range']['date_from']} 00:00:00 至 {summary['range']['date_to']} 23:59:59（北京时间）；日期含首尾。"
    )
    lines.append("")
    lines.append(f"生成时间：{summary['generated_at']}")
    return "\n".join(lines)


def render_pdf(text: str, target: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        style = ParagraphStyle("zh", fontName="STSong-Light", fontSize=11, leading=18)
    except Exception:  # pragma: no cover - font fallback
        style = ParagraphStyle("zh", fontSize=11, leading=18)
    doc = SimpleDocTemplate(str(target), pagesize=A4)
    story = []
    for line in text.splitlines():
        safe_line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        story.append(Paragraph(safe_line or " ", style))
        story.append(Spacer(1, 4))
    doc.build(story)


def serialize_report(r: Report) -> dict:
    return {
        "id": r.id,
        "date_from": r.date_from,
        "date_to": r.date_to,
        "version": r.version,
        "status": r.status,
        "summary_json": r.summary_json,
        "has_md": bool(r.md_path),
        "has_pdf": bool(r.pdf_path),
        "fail_code": r.fail_code,
        "fail_reason": r.fail_reason,
        "created_at": to_iso(r.created_at),
        "completed_at": to_iso(r.completed_at),
        "title": f"学习报告 {r.date_from} ~ {r.date_to}",
    }


async def create_report(
    session: AsyncSession,
    date_from: str,
    date_to: str,
    consent_tag: str | None = None,
) -> Report:
    start, end = beijing_day_range_utc(date_from, date_to)
    if not await _has_learning_data(session, start, end):
        raise DomainError(ErrorCode.NO_LEARNING_DATA)
    existing_versions = (
        (
            await session.execute(
                select(Report.version).where(
                    Report.date_from == date_from, Report.date_to == date_to
                )
            )
        )
        .scalars()
        .all()
    )
    version = (max(existing_versions) + 1) if existing_versions else 1
    report = Report(
        date_from=date_from,
        date_to=date_to,
        version=version,
        status=ReportStatus.GENERATING.value,
        created_at=utcnow(),
    )
    session.add(report)
    await session.flush()
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "generate_report",
        "report",
        report.id,
        f"report:{report.id}",
        payload={"consent_tag": consent_tag},
        reset_failed=True,
    )
    return report


async def process_generate_report(
    session: AsyncSession, report_id: str, consent_tag: str | None = None
) -> None:
    report = await session.get(Report, report_id)
    if not report or report.status != ReportStatus.GENERATING.value:
        return
    try:
        start, end = beijing_day_range_utc(report.date_from, report.date_to)
        docs = (
            (await session.execute(select(Document).where(Document.deleted_at.is_(None))))
            .scalars()
            .all()
        )
        docs_in_range = [d for d in docs if _in_range(d.created_at, start, end)]
        sessions = (await session.execute(select(ChatSession))).scalars().all()
        messages = (await session.execute(select(ChatMessage))).scalars().all()
        msg_by_session: dict[str, list[ChatMessage]] = {}
        for m in messages:
            msg_by_session.setdefault(m.session_id, []).append(m)
        session_ids = []
        message_count = 0
        for cs in sessions:
            msgs = msg_by_session.get(cs.id, [])
            if not msgs:
                continue
            in_range_msgs = [m for m in msgs if _in_range(m.created_at, start, end)]
            if _in_range(cs.created_at, start, end) or in_range_msgs:
                session_ids.append(cs.id)
                message_count += len(in_range_msgs) if in_range_msgs else len(msgs)
        attempts = (await session.execute(select(ExamAttempt))).scalars().all()
        attempts_in_range = [
            a
            for a in attempts
            if a.status == AttemptStatus.COMPLETED.value
            and not a.abandoned
            and _in_range(a.submitted_at, start, end)
        ]
        avg = await _average_score(session, start, end)
        entries = await _compute_knowledge_state(session)
        weak_points = []
        suggestions = []
        for e in entries:
            if e["is_weak"]:
                masked_name, _ = mask_pii(e["name"])
                masked_docs = [mask_pii(n)[0] for n in e["document_names"]]
                weak_points.append(
                    {
                        "name": masked_name,
                        "document_names": masked_docs,
                        "mastery": e["mastery"],
                    }
                )

        def _fallback_suggestions() -> list[str]:
            return ai.builtin_report_suggestions(weak_points)

        suggestion_prompt = (
            "请根据以下学习报告摘要给出 2-5 条可执行的学习建议，输出 JSON 字符串数组。\n"
            + json.dumps(
                {
                    "range": {"from": report.date_from, "to": report.date_to},
                    "weak_points": weak_points,
                },
                ensure_ascii=False,
            )
        )
        parsed_s, report_model_version, report_fallback, report_latency = await ai.run_json_task(
            session,
            "report_generate",
            suggestion_prompt,
            _fallback_suggestions,
            consent_tag=consent_tag,
        )
        if isinstance(parsed_s, list) and parsed_s:
            suggestions = [mask_pii(str(s))[0] for s in parsed_s]
        else:
            suggestions = [mask_pii(s)[0] for s in _fallback_suggestions()]
        summary = {
            "range": {"date_from": report.date_from, "date_to": report.date_to},
            "learned": {
                "documents": [
                    {
                        "id": d.id,
                        "file_name": mask_pii(d.file_name)[0],
                        "uploaded_at": to_iso(d.created_at),
                    }
                    for d in docs_in_range
                ],
                "chats": {
                    "session_count": len(session_ids),
                    "message_count": message_count,
                    "session_ids": session_ids,
                },
                "assessments": {
                    "completed_count": len(attempts_in_range),
                    "average_score": avg,
                    "attempt_ids": [a.id for a in attempts_in_range],
                },
            },
            "weak_points": weak_points,
            "suggestions": suggestions,
            "sources": {
                "document_ids": [d.id for d in docs_in_range],
                "session_ids": session_ids,
                "attempt_ids": [a.id for a in attempts_in_range],
                "knowledge_names": [w["name"] for w in weak_points],
            },
            "generated_at": to_iso(utcnow()),
        }
        md_text = mask_pii(render_markdown(summary))[0]
        out_dir = Path(settings.report_dir).resolve() / report.id
        out_dir.mkdir(parents=True, exist_ok=True)
        base = f"学习报告_{report.date_from.replace('-', '')}_{report.date_to.replace('-', '')}_v{report.version}"
        md_path = out_dir / f"{base}.md"
        md_path.write_text(md_text, encoding="utf-8")
        report.md_path = str(md_path.relative_to(Path(settings.report_dir).resolve()))
        report.summary_json = summary
        pdf_path = out_dir / f"{base}.pdf"
        try:
            render_pdf(md_text, pdf_path)
            report.pdf_path = str(pdf_path.relative_to(Path(settings.report_dir).resolve()))
            report.status = ReportStatus.GENERATED.value
            report.fail_code = None
            report.fail_reason = None
        except Exception as exc:  # noqa: BLE001
            report.status = ReportStatus.GENERATION_FAILED.value
            report.fail_code = "PDF_RENDER_FAILED"
            report.fail_reason = f"PDF 生成失败：{str(exc)[:200]}"
        report.completed_at = utcnow()
        await record_ai_log_safe(
            session,
            AiLogTaskType.REPORT_GENERATE.value,
            report.id,
            report.id,
            model_version=report_model_version,
            latency_ms=report_latency,
            fallback_used=report_fallback,
        )
        await record_event(
            session, "report_generate", {"report_id": report.id, "status": report.status}
        )
    except Exception as exc:  # noqa: BLE001
        report.status = ReportStatus.GENERATION_FAILED.value
        report.fail_code = "AI_REPORT_ERROR"
        report.fail_reason = str(exc)[:300]
        report.completed_at = utcnow()
        await record_event(
            session, "report_generate", {"report_id": report.id, "status": report.status}
        )


async def list_reports(session: AsyncSession, page: int, page_size: int) -> tuple[list[dict], int]:
    total = (await session.execute(select(func.count()).select_from(Report))).scalar_one()
    rows = (
        (
            await session.execute(
                select(Report)
                .order_by(Report.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return [serialize_report(r) for r in rows], int(total)


async def get_report(session: AsyncSession, report_id: str) -> Report:
    r = await session.get(Report, report_id)
    if not r:
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return r


async def retry_report(
    session: AsyncSession, report_id: str, consent_tag: str | None = None
) -> Report:
    r = await get_report(session, report_id)
    if r.status != ReportStatus.GENERATION_FAILED.value:
        raise DomainError(ErrorCode.INVALID_STATE, "仅生成失败的报告可重试")
    r.status = ReportStatus.GENERATING.value
    r.fail_code = None
    r.fail_reason = None
    r.completed_at = None
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        "generate_report",
        "report",
        r.id,
        f"report:{r.id}",
        payload={"consent_tag": consent_tag},
        reset_failed=True,
    )
    return r


def report_file(report: Report, fmt: str) -> tuple[Path, str, str]:
    if fmt not in ("md", "pdf"):
        raise DomainError(ErrorCode.VALIDATION_ERROR, "format 仅支持 md 或 pdf")
    base = f"学习报告_{report.date_from.replace('-', '')}_{report.date_to.replace('-', '')}_v{report.version}"
    if fmt == "md":
        if not report.md_path or report.status not in (
            ReportStatus.GENERATED.value,
            ReportStatus.GENERATION_FAILED.value,
        ):
            raise DomainError(ErrorCode.INVALID_STATE, "报告尚未生成")
        path = Path(settings.report_dir).resolve() / report.md_path
        return path, f"{base}.md", "text/markdown; charset=utf-8"
    if report.status != ReportStatus.GENERATED.value or not report.pdf_path:
        raise DomainError(ErrorCode.INVALID_STATE, "PDF 尚未生成")
    path = Path(settings.report_dir).resolve() / report.pdf_path
    return path, f"{base}.pdf", "application/pdf"
