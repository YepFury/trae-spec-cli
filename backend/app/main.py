from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.enums import ERROR_DEFAULT_MESSAGE, ErrorCode
from app.core.exceptions import DomainError
from app.core.logging import setup_logging
from app.core.security import new_guest_tag
from app.db.init_db import init_db
from app.routes import router
from app.tasks import worker_loop

logger = logging.getLogger("learning_assistant")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings.validate_production()
    await init_db()
    stop_event = asyncio.Event()
    worker_task = None
    if settings.task_run_mode == "async":
        worker_task = asyncio.create_task(worker_loop(stop_event))
    app.state.worker_stop = stop_event
    try:
        yield
    finally:
        stop_event.set()
        if worker_task:
            worker_task.cancel()
            try:
                await worker_task
            except (asyncio.CancelledError, Exception):
                pass


app = FastAPI(
    title="Learning Assistant API",
    version="1.0.0",
    lifespan=lifespan,
    openapi_url="/api/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Content-Disposition"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    incoming = request.headers.get("x-request-id")
    if incoming and len(incoming) <= 64 and all(c.isalnum() or c in "-_" for c in incoming):
        request_id = incoming
    else:
        request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    tag = request.cookies.get("la_session_tag") or new_guest_tag()
    new_tag = "la_session_tag" not in request.cookies
    request.state.session_tag = tag
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    if new_tag:
        response.set_cookie(
            "la_session_tag",
            tag,
            max_age=settings.guest_tag_ttl_hours * 3600,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
        )
    return response


def _error_response(
    request: Request, status_code: int, code: str, message: str, details=None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details if details is not None else [],
                "request_id": getattr(request.state, "request_id", ""),
            }
        },
    )


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    return _error_response(request, exc.status_code, exc.code.value, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = []
    for err in exc.errors():
        details.append(
            {
                "loc": list(err.get("loc", [])),
                "msg": err.get("msg", ""),
                "type": err.get("type", ""),
            }
        )
    return _error_response(
        request,
        422,
        ErrorCode.VALIDATION_ERROR.value,
        ERROR_DEFAULT_MESSAGE[ErrorCode.VALIDATION_ERROR],
        details,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        code = ErrorCode.RESOURCE_NOT_FOUND
    elif exc.status_code == 403:
        code = ErrorCode.AUTH_FORBIDDEN
    elif exc.status_code == 401:
        code = ErrorCode.AUTH_SESSION_EXPIRED
    else:
        code = ErrorCode.VALIDATION_ERROR
    message = ERROR_DEFAULT_MESSAGE.get(code, str(exc.detail))
    return _error_response(request, exc.status_code, code.value, message)


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("unhandled error request_id=%s", getattr(request.state, "request_id", ""))
    return _error_response(
        request,
        500,
        ErrorCode.INTERNAL_ERROR.value,
        ERROR_DEFAULT_MESSAGE[ErrorCode.INTERNAL_ERROR],
    )


app.include_router(router)

# ---- static SPA hosting (production build) ----
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_DIST / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(request: Request, full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        return _error_response(
            request=request,
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND.value,
            message="接口不存在",
        )
    index = _DIST / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse(
        {
            "name": "Learning Assistant API",
            "docs": "/docs",
            "openapi": "/api/openapi.json",
        }
    )
