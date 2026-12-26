from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import ai_engine as ai
from app.core.config import settings
from app.core.enums import DocumentStatus, ErrorCode, KnowledgeSource, TaskType
from app.core.exceptions import DomainError
from app.core.utils import normalize_knowledge_name, utcnow
from app.db.models import Chunk, Document, KnowledgePoint, Note, PaperDocument, TaskJob
from app.services_analytics import record_event

MIME_ALLOWED = {
    ".pdf": {"application/pdf"},
    ".ppt": {"application/vnd.ms-powerpoint"},
    ".pptx": {"application/vnd.openxmlformats-officedocument.presentationml.presentation"},
    ".md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
}


def _safe_name(name: str) -> str:
    base = Path(name or "file").name
    base = re.sub(r"[^A-Za-z0-9._\u4e00-\u9fff-]", "_", base).strip("._") or "file"
    return base[:120]


def _scan_malicious_content(ext: str, data: bytes) -> None:
    """Basic malicious content scan (NFR-004)."""
    if ext == ".md":
        text = data.decode("utf-8", errors="ignore").lower()
        if "<script" in text or "javascript:" in text or "\x00" in text:
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "检测到疑似恶意脚本内容")
    if ext == ".pdf":
        lowered = data.lower()
        if any(
            token in lowered
            for token in (b"/javascript", b"/launch", b"/embeddedfile", b"/openaction")
        ):
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "检测到疑似恶意 PDF 内容")
    if ext == ".pptx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                total = 0
                for info in zf.infolist():
                    name = info.filename.lower()
                    if name.endswith("vbaproject.bin"):
                        raise DomainError(
                            ErrorCode.FILE_TYPE_NOT_ALLOWED, "检测到宏项目，已拒绝上传"
                        )
                    total += info.file_size
                    if info.file_size > 150 * 1024 * 1024 or total > 300 * 1024 * 1024:
                        raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "检测到疑似压缩炸弹")
        except DomainError:
            raise
        except zipfile.BadZipFile as exc:
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "PPTX 文件损坏或无法读取") from exc
    if settings.clamav_enabled:
        scanner = shutil.which(settings.clamav_path)
        if scanner:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(data)
                tmp_path = tmp.name
            try:
                proc = subprocess.run(
                    [scanner, "--no-summary", tmp_path], capture_output=True, timeout=60
                )
                if proc.returncode == 1:
                    raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "检测到恶意内容（ClamAV）")
            finally:
                Path(tmp_path).unlink(missing_ok=True)


def validate_upload(file_name: str, content_type: str | None, data: bytes) -> str:
    if not data:
        raise DomainError(ErrorCode.FILE_EMPTY)
    if len(data) > settings.max_upload_size_mb * 1024 * 1024:
        raise DomainError(ErrorCode.FILE_TOO_LARGE)
    ext = Path(file_name or "").suffix.lower()
    if ext not in settings.allowed_extension_set or ext not in MIME_ALLOWED:
        raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED)
    if content_type:
        ctype = content_type.split(";")[0].strip().lower()
        if ctype and ctype not in MIME_ALLOWED[ext] and ctype != "application/octet-stream":
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED)
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED)
    if ext == ".pptx" and not data.startswith(b"PK"):
        raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED)
    if ext == ".ppt" and not data.startswith(bytes.fromhex("D0CF11E0")):
        raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED)
    if ext == ".md":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED) from exc
    _scan_malicious_content(ext, data)
    if ext == ".pdf":
        try:
            import fitz

            doc = fitz.open(stream=data, filetype="pdf")
            if doc.page_count > settings.max_pdf_pages:
                raise DomainError(ErrorCode.PAGE_LIMIT_EXCEEDED)
        except DomainError:
            raise
        except Exception as exc:
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "PDF 文件损坏或无法读取") from exc
    if ext == ".pptx":
        try:
            from io import BytesIO

            from pptx import Presentation

            prs = Presentation(BytesIO(data))
            if len(prs.slides) > settings.max_pdf_pages:
                raise DomainError(ErrorCode.PAGE_LIMIT_EXCEEDED)
        except DomainError:
            raise
        except Exception as exc:
            raise DomainError(ErrorCode.FILE_TYPE_NOT_ALLOWED, "PPTX 文件损坏或无法读取") from exc
    return ext.lstrip(".")


async def create_document(
    session: AsyncSession,
    file_name: str,
    content_type: str | None,
    data: bytes,
    consent_tag: str | None = None,
) -> Document:
    file_type = validate_upload(file_name, content_type, data)
    doc_id = str(uuid4())
    safe = _safe_name(file_name)
    target_dir = Path(settings.upload_dir).resolve() / doc_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / safe
    target.write_bytes(data)
    doc = Document(
        id=doc_id,
        file_name=file_name,
        file_type=file_type,
        size_bytes=len(data),
        storage_path=f"{doc_id}/{safe}",
        status=DocumentStatus.PARSING.value,
        chunk_count=0,
        created_at=utcnow(),
    )
    session.add(doc)
    await session.flush()
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        TaskType.PARSE_DOCUMENT.value,
        "document",
        doc_id,
        f"parse:{doc_id}",
        payload={"consent_tag": consent_tag},
    )
    return doc


# ---------- parsing ----------


def _chunk_text(pages: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """pages: list of (text, page_or_section). Returns list of (chunk, page_or_section)."""
    chunks: list[tuple[str, str]] = []
    min_size, max_size = settings.chunk_size_min, settings.chunk_size_max
    for text, loc in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
        if not paragraphs:
            continue
        buf = ""
        for para in paragraphs:
            if len(para) > max_size:
                if buf:
                    chunks.append((buf.strip(), loc))
                    buf = ""
                sentences = re.split(r"(?<=[。！？!?\.])\s*", para)
                part = ""
                for sent in sentences:
                    if len(part) + len(sent) > max_size and part:
                        chunks.append((part.strip(), loc))
                        part = ""
                    part += sent
                if part.strip():
                    chunks.append((part.strip(), loc))
                continue
            if len(buf) + len(para) + 1 <= max_size:
                buf = (buf + "\n" + para).strip() if buf else para
            else:
                if buf:
                    chunks.append((buf.strip(), loc))
                buf = para
            if len(buf) >= min_size and len(para) < 40:
                # allow packing small paragraphs until max
                pass
        if buf:
            chunks.append((buf.strip(), loc))
    return chunks


def extract_pages(file_type: str, path: Path) -> tuple[list[tuple[str, str]], int | None]:
    if file_type == "md":
        text = path.read_text(encoding="utf-8-sig")
        return [(text, "document")], None
    if file_type == "pdf":
        import fitz

        doc = fitz.open(path)
        if getattr(doc, "is_encrypted", False):
            raise _ParseError("PARSE_ENCRYPTED", "加密 PDF 无法解析")
        pages = []
        for i, page in enumerate(doc):
            text = page.get_text("text") or ""
            pages.append((text, f"p{i + 1}"))
        if not any(t.strip() for t, _ in pages):
            raise _ParseError("PARSE_NO_TEXT", "PDF 未提取到文本（可能为扫描件）")
        return pages, doc.page_count
    if file_type == "pptx":
        from pptx import Presentation

        prs = Presentation(str(path))
        if len(prs.slides) > settings.max_pdf_pages:
            raise _ParseError("PAGE_LIMIT_EXCEEDED", "文件超过 300 页上限")
        pages = []
        for i, slide in enumerate(prs.slides):
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    texts.append(shape.text)
            pages.append(("\n".join(texts), f"slide {i + 1}"))
        if not any(t.strip() for t, _ in pages):
            raise _ParseError("PARSE_NO_TEXT", "PPT 未提取到文本")
        return pages, len(prs.slides)
    if file_type == "ppt":
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            raise _ParseError("PARSE_FAILED", "旧版 PPT 需要安装 LibreOffice 进行转换")
        with tempfile.TemporaryDirectory() as tmp:
            try:
                subprocess.run(
                    [soffice, "--headless", "--convert-to", "pptx", "--outdir", tmp, str(path)],
                    check=True,
                    timeout=120,
                    capture_output=True,
                )
            except Exception as exc:
                raise _ParseError("PARSE_FAILED", "PPT 转换失败") from exc
            converted = list(Path(tmp).glob("*.pptx"))
            if not converted:
                raise _ParseError("PARSE_FAILED", "PPT 转换失败")
            pages, count = extract_pages("pptx", converted[0])
            if count and count > settings.max_pdf_pages:
                raise _ParseError("PAGE_LIMIT_EXCEEDED", "文件超过 300 页上限")
            return pages, count
    raise _ParseError("PARSE_FAILED", "不支持的文件类型")


class _ParseError(Exception):
    def __init__(self, code: str, reason: str) -> None:
        self.code = code
        self.reason = reason
        super().__init__(reason)


async def process_parse_document(
    session: AsyncSession, doc_id: str, consent_tag: str | None = None
) -> None:
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None:
        return
    if doc.status == DocumentStatus.COMPLETED.value:
        return
    doc.status = DocumentStatus.PARSING.value
    doc.fail_code = None
    doc.fail_reason = None
    path = Path(settings.upload_dir).resolve() / doc.storage_path
    try:
        pages, page_count = extract_pages(doc.file_type, path)
        chunks = _chunk_text(pages)
        if not chunks:
            raise _ParseError("PARSE_NO_TEXT", "未提取到有效文本")
        knowledge_version = f"k-{utcnow().strftime('%Y%m%d%H%M%S')}-{doc.id[:4]}"
        # replace existing chunks on retry
        await session.execute(delete(Chunk).where(Chunk.document_id == doc_id))
        for idx, (content, loc) in enumerate(chunks):
            vec = ai.embed_text(content)
            session.add(
                Chunk(
                    document_id=doc_id,
                    content=content,
                    page_or_section=loc,
                    chunk_index=idx,
                    knowledge_version=knowledge_version,
                    embedding=ai.embedding_to_bytes(vec),
                    embedding_model=settings.embedding_model,
                    created_at=utcnow(),
                )
            )
        doc.chunk_count = len(chunks)
        doc.page_count = page_count
        doc.knowledge_version = knowledge_version
        doc.status = DocumentStatus.COMPLETED.value
        doc.parsed_at = utcnow()
        await session.flush()
        from app.tasks import enqueue_task

        await enqueue_task(
            session,
            TaskType.EXTRACT_KNOWLEDGE.value,
            "document",
            doc_id,
            f"extract:{doc_id}",
            payload={"consent_tag": consent_tag},
        )
    except _ParseError as exc:
        doc.status = DocumentStatus.FAILED.value
        doc.fail_code = exc.code
        doc.fail_reason = exc.reason
    except Exception as exc:  # noqa: BLE001
        doc.status = DocumentStatus.FAILED.value
        doc.fail_code = "PARSE_FAILED"
        doc.fail_reason = f"解析失败：{str(exc)[:200]}"
    await record_event(
        session,
        "document_parse_done",
        {"document_id": doc_id, "status": doc.status, "fail_code": doc.fail_code},
    )


async def process_extract_knowledge(
    session: AsyncSession, doc_id: str, consent_tag: str | None = None
) -> None:
    doc = await session.get(Document, doc_id)
    if not doc or doc.deleted_at is not None or doc.status != DocumentStatus.COMPLETED.value:
        return
    chunks = (
        (
            await session.execute(
                select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)
            )
        )
        .scalars()
        .all()
    )
    heuristic: list[str] = []
    for ch in chunks[:5]:
        for name in ai.extract_knowledge_names(ch.content):
            if name not in heuristic:
                heuristic.append(name)

    def _fallback_names() -> list[str]:
        return list(heuristic)

    prompt = (
        "请从以下学习资料片段中抽取不超过 5 个核心知识点名称，输出 JSON 字符串数组。\n\n"
        + "\n\n".join(ch.content[:800] for ch in chunks[:5])
    )
    parsed, model_version, fallback_used, latency = await ai.run_json_task(
        session, "knowledge_extract", prompt, _fallback_names, consent_tag=consent_tag
    )
    names = [str(n) for n in parsed] if isinstance(parsed, list) else list(heuristic)
    from app.services_chat import record_ai_log

    await record_ai_log(
        session,
        "knowledge_extract",
        model_version,
        doc.knowledge_version,
        latency,
        fallback_used,
        input_ref=doc_id,
    )
    existing = (
        (await session.execute(select(KnowledgePoint).where(KnowledgePoint.document_id == doc_id)))
        .scalars()
        .all()
    )
    existing_norm = {kp.normalized_name for kp in existing}
    for name in names[:5]:
        norm = normalize_knowledge_name(name)
        if not norm or norm in existing_norm:
            continue
        session.add(
            KnowledgePoint(
                document_id=doc_id,
                name=name.strip()[:120],
                normalized_name=norm[:120],
                source=KnowledgeSource.EXTRACT.value,
                created_at=utcnow(),
            )
        )
        existing_norm.add(norm)


# ---------- document CRUD ----------


def serialize_document(doc: Document) -> dict:
    from app.core.utils import to_iso

    return {
        "id": doc.id,
        "file_name": doc.file_name,
        "file_type": doc.file_type,
        "size_bytes": doc.size_bytes,
        "page_count": doc.page_count,
        "status": doc.status,
        "fail_code": doc.fail_code,
        "fail_reason": doc.fail_reason,
        "chunk_count": doc.chunk_count,
        "created_at": to_iso(doc.created_at),
        "deleted_at": to_iso(doc.deleted_at),
    }


async def list_documents(
    session: AsyncSession, page: int, page_size: int
) -> tuple[list[Document], int]:
    from sqlalchemy import func

    base = select(Document).where(Document.deleted_at.is_(None))
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        (
            await session.execute(
                base.order_by(Document.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return list(rows), int(total)


async def get_document(session: AsyncSession, doc_id: str, allow_deleted: bool = False) -> Document:
    doc = await session.get(Document, doc_id)
    if not doc or (doc.deleted_at is not None and not allow_deleted):
        raise DomainError(ErrorCode.RESOURCE_NOT_FOUND)
    return doc


async def retry_document(
    session: AsyncSession, doc_id: str, consent_tag: str | None = None
) -> Document:
    doc = await get_document(session, doc_id)
    if doc.status == DocumentStatus.COMPLETED.value:
        raise DomainError(ErrorCode.INVALID_STATE, "已完成的资料无需重试")
    if doc.status == DocumentStatus.PARSING.value:
        existing = (
            await session.execute(
                select(TaskJob).where(
                    TaskJob.idempotency_key == f"parse:{doc_id}",
                    TaskJob.status.in_(["pending", "running"]),
                )
            )
        ).scalar_one_or_none()
        if existing:
            return doc
    doc.status = DocumentStatus.PARSING.value
    doc.fail_code = None
    doc.fail_reason = None
    from app.tasks import enqueue_task

    await enqueue_task(
        session,
        TaskType.PARSE_DOCUMENT.value,
        "document",
        doc_id,
        f"parse:{doc_id}",
        payload={"consent_tag": consent_tag},
        reset_failed=True,
    )
    return doc


async def delete_document(session: AsyncSession, doc_id: str, actor: str) -> None:
    doc = await get_document(session, doc_id)
    doc.deleted_at = utcnow()
    # cancel pending tasks
    jobs = (
        (
            await session.execute(
                select(TaskJob).where(
                    TaskJob.target_id == doc_id, TaskJob.status.in_(["pending", "running"])
                )
            )
        )
        .scalars()
        .all()
    )
    for job in jobs:
        job.status = "failed"
        job.error_code = "CANCELLED"
        job.finished_at = utcnow()
    await session.execute(delete(Chunk).where(Chunk.document_id == doc_id))
    await session.execute(delete(Note).where(Note.document_id == doc_id))
    await session.execute(delete(KnowledgePoint).where(KnowledgePoint.document_id == doc_id))
    pds = (
        (await session.execute(select(PaperDocument).where(PaperDocument.document_id == doc_id)))
        .scalars()
        .all()
    )
    for pd in pds:
        pd.source_deleted = True
