---
description: "Task list for Learning Assistant full-stack implementation"
---

# Tasks: 学习助手（Learning Assistant）

**Input**: Design documents from `/specs/001-learning-assistant/`
**Prerequisites**: [plan.md](./plan.md)（必需）、[spec.md](./spec.md)（必需，US1–US11）、[research.md](./research.md)、[data-model.md](./data-model.md)、[contracts/api.md](./contracts/api.md)、[contracts/frontend.md](./contracts/frontend.md)、[quickstart.md](./quickstart.md)、`.specify/memory/constitution.md`

**Tests**: **必需（用户明确要求测试先行）**。每个 Story 的测试任务必须先写并确认失败（Red），再实现（Green）；数据库测试、接口契约/集成测试、前端组件/组合式测试与实现同步交付，前后端覆盖率各 ≥85%。

**Organization**: 任务按 User Story（US1–US11，P1→P3）组织，每个 Story 可独立测试；同时遵循用户指定的全栈分层顺序：**SQLAlchemy 数据模型定义（Phase 2B）→ SQLite 数据库初始化（Phase 2C）→ 后端 FastAPI 接口（各 Story 的 Backend 块）→ 前端组件&页面（各 Story 的 Frontend 块）→ 联调适配（各 Story 的 Integration 块）→ 自动化测试收口（各 Story 末尾 + Phase 14）**。`[P]` 表示不同文件且不依赖未完成任务，可并行执行。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可并行（不同文件、无未完成依赖）
- **[Story]**: 所属 User Story（`[US1]`–`[US11]`）；Setup / Foundational / Polish 不带 Story 标签
- 每个任务均包含精确文件路径；模型/数据库任务显式引用 `data-model.md` 的 `表.字段` 约束

## Path Conventions

- Web 应用双工程：`backend/`（FastAPI + SQLAlchemy + pytest）、`frontend/`（Vue3 + TS + Vite + Vitest）
- 文档与契约：`specs/001-learning-assistant/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 仓库骨架、依赖与工具链初始化

- [X] T001 Create monorepo directory skeleton (`backend/app/{core,db/models,schemas,api/routes,services,ai/providers,workers,middleware,utils}`, `backend/alembic/versions`, `backend/tests/{unit,integration,contract,eval}`, `frontend/src/{router,stores,api,types,composables,components,views,styles,utils}`, `frontend/tests/{unit,components,router}`) and root `.gitignore`（忽略 `backend/data`、`.venv`、`.env`、`node_modules`、`dist`、`__pycache__`、`.pytest_cache`、`.coverage`）
- [X] T002 [P] Author `backend/pyproject.toml` with runtime/dev dependencies and tool config (FastAPI、Pydantic v2/pydantic-settings、SQLAlchemy 2.0 async + aiosqlite、Alembic、uvicorn、httpx、python-multipart、PyMuPDF、python-pptx、ReportLab、cryptography、numpy；dev: pytest、pytest-asyncio、pytest-cov、ruff、black；配置 pytest asyncio_mode、coverage、ruff/black)
- [X] T003 [P] Create `backend/.env.example`（按 spec「配置项契约」列出全部变量与开发示例，真实密钥留空/示例值）与 `backend/alembic.ini`
- [X] T004 [P] Scaffold `frontend/package.json`、`frontend/vite.config.ts`（`/api` 代理到 `http://127.0.0.1:8000`、`@` 别名、Vitest 配置/覆盖率阈值 85）、`frontend/tsconfig.json`、`frontend/tsconfig.app.json`、`frontend/tsconfig.node.json`、`frontend/index.html`
- [X] T005 [P] Configure frontend lint/format: `frontend/eslint.config.js`（ESLint 9 flat + eslint-plugin-vue + @vue/eslint-config-typescript）与 `frontend/.prettierrc.json`
- [X] T006 [P] Create `frontend/src/styles/tokens.css`（颜色/间距/圆角/金色选中态高对比 token）与 `frontend/src/styles/base.css`、`frontend/src/styles/element-overrides.css`（Element Plus 主题覆盖）
- [X] T007 [P] Create test bootstrap files `backend/tests/__init__.py`、`frontend/tests/setup.ts`（清理 localStorage/sessionStorage、mock Element Plus `ElMessage`、全局 stubs、Vitest jsdom 设置）

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: **数据层优先**——数据库测试先行 → 22 个 SQLAlchemy 模型 → SQLite 初始化/迁移/seed → 后端公共基础设施 → 前端公共基础设施。完成后 US1–US11 才可并行/按序实施。

**⚠️ CRITICAL**: 本阶段完成前，任何 User Story 不得开始。

### 2A. 数据库测试先行（先写并确认失败）

- [X] T008 [P] Write DB constraint tests for auth/docs/chat tables in `backend/tests/unit/test_db_constraints_core.py` covering `data-model.md` constraints: `admin_accounts.id/username/password_hash/created_at`, `admin_sessions.id/admin_id/token_hash/expires_at/revoked_at/created_at`, `privacy_consents.id/session_tag/notice_version/consented_at/ip_masked` + UNIQUE(`privacy_consents.session_tag`,`privacy_consents.notice_version`), `documents.id/file_name/file_type/size_bytes/page_count/storage_path/status/fail_code/fail_reason/chunk_count/knowledge_version/parsed_at/deleted_at/created_at`, `chunks.id/document_id/content/page_or_section/chunk_index/knowledge_version/embedding/embedding_model/created_at` + UNIQUE(`chunks.document_id`,`chunks.chunk_index`), `knowledge_points.id/document_id/name/normalized_name/source/created_at` + UNIQUE(`knowledge_points.document_id`,`knowledge_points.normalized_name`), `chat_sessions.id/role/owner_key/selected_document_id/api_enabled/created_at/updated_at`, `chat_messages.id/session_id/question/answer/citations/confidence/model_version/prompt_version/knowledge_version/rule_version/fallback_used/draft_flag/ai_log_id/created_at`
- [X] T009 [P] Write DB constraint tests for learning tables in `backend/tests/unit/test_db_constraints_learning.py` covering `data-model.md`: `papers.id/status/requested_question_count/requested_type_counts/question_count/score/fail_code/fail_reason/created_at/updated_at`, `paper_documents.paper_id/document_id/source_file_name/source_deleted` + PK(`paper_documents.paper_id`,`paper_documents.document_id`), `questions.id/paper_id/order_index/type/difficulty/content/options/standard_answer/scoring_points/knowledge_points/created_at` + UNIQUE(`questions.paper_id`,`questions.order_index`), `exam_attempts.id/paper_id/status/score/correct_count/wrong_count/duration_ms/timeout_flag/abandoned/grading_fail_code/grading_fail_reason/started_at/submitted_at/graded_at/created_at` + partial UNIQUE(`exam_attempts.paper_id` WHERE `status='in_progress'`), `question_answers.id/attempt_id/question_id/user_answer/is_correct/score/max_score/ai_comment/graded_by` + UNIQUE(`question_answers.attempt_id`,`question_answers.question_id`), `notes.document_id/content/updated_at`, `reports.id/date_from/date_to/version/status/summary_json/md_path/pdf_path/fail_code/fail_reason/created_at/completed_at` + UNIQUE(`reports.date_from`,`reports.date_to`,`reports.version`)
- [X] T010 [P] Write DB constraint tests for ops tables in `backend/tests/unit/test_db_constraints_ops.py` covering `data-model.md`: `access_logs.id/ip_encrypted/ip_masked/access_time/path/mode/user_agent_hash/session_tag/created_at`, `model_configs.id/provider/region/base_url/model_name/api_key_encrypted/timeout_s/enabled/connectivity_status/connectivity_checked_at/is_active/created_at/updated_at` + partial UNIQUE(`model_configs.is_active` WHERE `is_active=1`), `ai_call_logs.id/task_type/input_ref/output_ref/model_version/prompt_version/knowledge_version/rule_version/latency_ms/token_usage/fallback_used/status/error_code/created_at`, `feedback_records.id/ai_log_id/target_type/target_id/field_name/reason/corrected_value/created_at`, `audit_logs.id/event_type/actor/target/detail/request_id/created_at`, `task_jobs.id/task_type/target_type/target_id/idempotency_key/status/attempts/max_attempts/payload/error_code/error_message/available_at/started_at/finished_at/created_at` + UNIQUE(`task_jobs.idempotency_key`), `analytics_events.id/event_name/payload/created_at`
- [X] T011 [P] Write migration/DB-init integration test in `backend/tests/integration/test_migrations.py`（临时 SQLite 执行 Alembic 迁移；验证 22 张表、CHECK、外键、索引、部分唯一索引、PRAGMA `foreign_keys/journal_mode/busy_timeout`、seed 幂等）
- [X] T012 [P] Write core pure-utility tests in `backend/tests/unit/test_core_utils.py`（配置 fail-fast 缺必需项、密码哈希/Token SHA-256、`EncryptedString` 加解密、UTC→北京时间格式化、分页、IP 脱敏 IPv4/IPv6/`::ffff:`/unknown/`TRUST_PROXY_HEADERS`、`mask_pii` 四类占位符/边界/命中计数）
- [X] T013 [P] Write task queue/cleanup unit tests in `backend/tests/unit/test_task_queue.py`（idempotency_key 去重、sync/async 模式、失败自动重试上限、恢复 pending、cleanup 删除 90 天访问日志/180 天 AI 日志/24h 空会话并写审计）
- [X] T014 [P] Write foundational API contract tests in `backend/tests/contract/test_foundation_api.py`（API-01–06：登录/me/logout、public context、consent、visit；401/403 边界；`la_session_tag` 归属；`request_id` 与错误信封；访问日志失败不阻断）
- [X] T015 [P] Write frontend API client tests in `frontend/tests/unit/api-client.spec.ts`（Bearer 注入、错误信封→`ApiError`、401 回调、分页参数、Blob 下载、`X-Request-ID`、网络错误）
- [X] T016 [P] Write frontend auth/app store tests in `frontend/tests/unit/auth-app-stores.spec.ts`（`sessionStorage` Token 恢复/清除、login/logout/ensureLoaded、context/privacy/consent/visit、同意版本本地记录）
- [X] T017 [P] Write frontend router guard tests in `frontend/tests/router/guards.spec.ts`（访客访问管理路由→`/login?redirect=`；已登录访问 `/login`→`/learning`；过期 Token 清除并跳转；404→`/learning`；导航仅渲染学习给访客）
- [X] T018 [P] Write frontend LoginView + PrivacyConsentDialog component tests in `frontend/tests/components/login-privacy.spec.ts`（登录表单/错误文案、已登录回跳、隐私弹窗不可关闭 + 「我知道了」→ consent → 关闭、同意前不触发业务/visit）

### 2B. SQLAlchemy 数据模型定义（Layer 1）

- [X] T019 [P] Implement `backend/app/db/base.py`（`DeclarativeBase`、命名约定）and `backend/app/core/enums.py`（全部枚举：DocumentStatus/PaperStatus/AttemptStatus/QuestionType/Difficulty/Role/KnowledgeSource/ReportStatus/TaskType/TaskStatus/ModelRegion/ConnectivityStatus/FeedbackTarget/AiLogTaskType/AiLogStatus）
- [X] T020 [P] Implement `EncryptedString` TypeDecorator + key loading in `backend/app/core/encryption.py`（Fernet/AES-GCM、`enc:v1:` 前缀、`ENCRYPTION_KEY` 校验）
- [X] T021 [P] Implement auth/privacy ORM models in `backend/app/db/models/auth.py`: `AdminAccount`、`AdminSession`、`PrivacyConsent`；constraints per `data-model.md`: `admin_accounts.id` PK, `admin_accounts.username` UNIQUE NOT NULL, `admin_accounts.password_hash` NOT NULL, `admin_accounts.created_at` NOT NULL, `admin_accounts.last_login_at`; `admin_sessions.id` PK, `admin_sessions.admin_id` FK CASCADE, `admin_sessions.token_hash` UNIQUE NOT NULL, `admin_sessions.expires_at` NOT NULL, `admin_sessions.revoked_at`, `admin_sessions.created_at` NOT NULL; `privacy_consents.id` AUTOINCREMENT PK, `privacy_consents.session_tag`, `privacy_consents.notice_version` NOT NULL, `privacy_consents.consented_at` NOT NULL, `privacy_consents.ip_masked`, UNIQUE(`privacy_consents.session_tag`,`privacy_consents.notice_version`)
- [X] T022 [P] Implement document/knowledge ORM models in `backend/app/db/models/documents.py`: `Document`、`Chunk`、`KnowledgePoint`；constraints per `data-model.md`: `documents.id` PK, `documents.file_name` NOT NULL, `documents.file_type` CHECK, `documents.size_bytes` >0, `documents.page_count`, `documents.storage_path` NOT NULL, `documents.status` CHECK, `documents.fail_code`, `documents.fail_reason`, `documents.chunk_count` DEFAULT 0, `documents.knowledge_version`, `documents.parsed_at`, `documents.deleted_at`, `documents.created_at` NOT NULL; `chunks.id` PK, `chunks.document_id` FK RESTRICT NOT NULL, `chunks.content` NOT NULL, `chunks.page_or_section`, `chunks.chunk_index` NOT NULL, `chunks.knowledge_version`, `chunks.embedding`, `chunks.embedding_model`, `chunks.created_at` NOT NULL, UNIQUE(`chunks.document_id`,`chunks.chunk_index`); `knowledge_points.id` PK, `knowledge_points.document_id` FK NOT NULL, `knowledge_points.name` NOT NULL, `knowledge_points.normalized_name` NOT NULL, `knowledge_points.source` CHECK/DEFAULT 'extract', `knowledge_points.created_at` NOT NULL, UNIQUE(`knowledge_points.document_id`,`knowledge_points.normalized_name`)
- [X] T023 [P] Implement chat ORM models in `backend/app/db/models/chat.py`: `ChatSession`、`ChatMessage`；constraints per `data-model.md`: `chat_sessions.id` PK, `chat_sessions.role` CHECK, `chat_sessions.owner_key` NOT NULL, `chat_sessions.selected_document_id` FK nullable, `chat_sessions.api_enabled` DEFAULT 0 CHECK, `chat_sessions.created_at`/`updated_at` NOT NULL; `chat_messages.id` PK, `chat_messages.session_id` FK CASCADE NOT NULL, `chat_messages.question` NOT NULL, `chat_messages.answer`, `chat_messages.citations` JSON, `chat_messages.confidence`, `chat_messages.model_version`, `chat_messages.prompt_version`, `chat_messages.knowledge_version`, `chat_messages.rule_version`, `chat_messages.fallback_used` DEFAULT 0, `chat_messages.draft_flag` DEFAULT 0, `chat_messages.ai_log_id` FK SET NULL, `chat_messages.created_at` NOT NULL
- [X] T024 [P] Implement paper/question ORM models in `backend/app/db/models/papers.py`: `Paper`、`PaperDocument`、`Question`；constraints per `data-model.md`: `papers.id` PK, `papers.status` CHECK, `papers.requested_question_count` CHECK 1–50, `papers.requested_type_counts` JSON NOT NULL, `papers.question_count`, `papers.score` NULL/0–100, `papers.fail_code`, `papers.fail_reason`, `papers.created_at`/`updated_at` NOT NULL; `paper_documents.paper_id` FK CASCADE, `paper_documents.document_id` FK RESTRICT, `paper_documents.source_file_name` NOT NULL, `paper_documents.source_deleted` DEFAULT 0, PK(`paper_documents.paper_id`,`paper_documents.document_id`); `questions.id` PK, `questions.paper_id` FK CASCADE, `questions.order_index` NOT NULL, `questions.type` CHECK, `questions.difficulty` CHECK, `questions.content` NOT NULL, `questions.options` JSON, `questions.standard_answer` NOT NULL, `questions.scoring_points` JSON, `questions.knowledge_points` JSON, `questions.created_at` NOT NULL, UNIQUE(`questions.paper_id`,`questions.order_index`)
- [X] T025 [P] Implement exam ORM models in `backend/app/db/models/exams.py`: `ExamAttempt`、`QuestionAnswer`；constraints per `data-model.md`: `exam_attempts.id` PK, `exam_attempts.paper_id` FK RESTRICT, `exam_attempts.status` CHECK, `exam_attempts.score` NULL/0–100, `exam_attempts.correct_count`, `exam_attempts.wrong_count`, `exam_attempts.duration_ms`, `exam_attempts.timeout_flag` DEFAULT 0, `exam_attempts.abandoned` DEFAULT 0, `exam_attempts.grading_fail_code`, `exam_attempts.grading_fail_reason`, `exam_attempts.started_at` NOT NULL, `exam_attempts.submitted_at`, `exam_attempts.graded_at`, `exam_attempts.created_at` NOT NULL, partial UNIQUE(`exam_attempts.paper_id` WHERE `status='in_progress'`); `question_answers.id` PK, `question_answers.attempt_id` FK CASCADE, `question_answers.question_id` FK RESTRICT, `question_answers.user_answer`, `question_answers.is_correct`, `question_answers.score`, `question_answers.max_score` NOT NULL, `question_answers.ai_comment` JSON, `question_answers.graded_by` CHECK, UNIQUE(`question_answers.attempt_id`,`question_answers.question_id`)
- [X] T026 [P] Implement note/report ORM models in `backend/app/db/models/learning.py`: `Note`、`Report`；constraints per `data-model.md`: `notes.document_id` PK/FK RESTRICT, `notes.content` NOT NULL DEFAULT '', `notes.updated_at` NOT NULL; `reports.id` PK, `reports.date_from`/`date_to` NOT NULL, `reports.version` >=1, `reports.status` CHECK, `reports.summary_json` JSON, `reports.md_path`, `reports.pdf_path`, `reports.fail_code`, `reports.fail_reason`, `reports.created_at` NOT NULL, `reports.completed_at`, UNIQUE(`reports.date_from`,`reports.date_to`,`reports.version`)
- [X] T027 [P] Implement ops ORM models in `backend/app/db/models/ops.py`: `AccessLog`、`ModelConfig`、`AiCallLog`、`FeedbackRecord`、`AuditLog`、`TaskJob`、`AnalyticsEvent`；constraints per `data-model.md`: `access_logs.id` AUTOINCREMENT PK, `access_logs.ip_encrypted` NOT NULL (EncryptedString), `access_logs.ip_masked` NOT NULL, `access_logs.access_time` NOT NULL, `access_logs.path` NOT NULL, `access_logs.mode` CHECK, `access_logs.user_agent_hash`, `access_logs.session_tag`, `access_logs.created_at` NOT NULL; `model_configs.id` PK, `model_configs.provider` NOT NULL, `model_configs.region` CHECK, `model_configs.base_url` NOT NULL, `model_configs.model_name` NOT NULL, `model_configs.api_key_encrypted` NOT NULL (EncryptedString), `model_configs.timeout_s` DEFAULT 30 CHECK >0, `model_configs.enabled` DEFAULT 1, `model_configs.connectivity_status` DEFAULT 'unknown' CHECK, `model_configs.connectivity_checked_at`, `model_configs.is_active` DEFAULT 0, `model_configs.created_at`/`updated_at` NOT NULL, partial UNIQUE(`model_configs.is_active` WHERE `is_active=1`); `ai_call_logs.id` AUTOINCREMENT PK, `ai_call_logs.task_type` CHECK, `ai_call_logs.input_ref`, `ai_call_logs.output_ref`, `ai_call_logs.model_version` NOT NULL, `ai_call_logs.prompt_version` NOT NULL, `ai_call_logs.knowledge_version`, `ai_call_logs.rule_version` NOT NULL, `ai_call_logs.latency_ms`, `ai_call_logs.token_usage` JSON, `ai_call_logs.fallback_used` DEFAULT 0, `ai_call_logs.status` DEFAULT 'success' CHECK, `ai_call_logs.error_code`, `ai_call_logs.created_at` NOT NULL; `feedback_records.id` AUTOINCREMENT PK, `feedback_records.ai_log_id` FK SET NULL, `feedback_records.target_type` CHECK, `feedback_records.target_id` NOT NULL, `feedback_records.field_name` NOT NULL, `feedback_records.reason`, `feedback_records.corrected_value`, `feedback_records.created_at` NOT NULL; `audit_logs.id` AUTOINCREMENT PK, `audit_logs.event_type` NOT NULL, `audit_logs.actor` NOT NULL, `audit_logs.target`, `audit_logs.detail` JSON, `audit_logs.request_id`, `audit_logs.created_at` NOT NULL; `task_jobs.id` PK, `task_jobs.task_type` CHECK, `task_jobs.target_type`/`target_id` NOT NULL, `task_jobs.idempotency_key` UNIQUE NOT NULL, `task_jobs.status` CHECK, `task_jobs.attempts` DEFAULT 0, `task_jobs.max_attempts` DEFAULT 2, `task_jobs.payload` JSON, `task_jobs.error_code`/`error_message`, `task_jobs.available_at`, `task_jobs.started_at`, `task_jobs.finished_at`, `task_jobs.created_at` NOT NULL; `analytics_events.id` AUTOINCREMENT PK, `analytics_events.event_name` NOT NULL, `analytics_events.payload` JSON, `analytics_events.created_at` NOT NULL
- [X] T028 Implement `backend/app/db/models/__init__.py` exporting all 22 models + relationships (`back_populates`, `lazy="selectin"`, cascade rules per plan/data-model §4)

### 2C. SQLite 数据库初始化（Layer 2）

- [X] T029 Implement Alembic `backend/alembic/env.py` and initial migration `backend/alembic/versions/0001_initial_schema.py` for all 22 tables per `data-model.md`（CHECK/UNIQUE/FK/索引/两个部分唯一索引 `uq_model_configs_active`、`uq_attempts_paper_in_progress`；仅用 `op.*` API，不写业务裸 SQL）
- [X] T030 [P] Implement `backend/app/db/session.py`（`create_async_engine("sqlite+aiosqlite:///...")`、sync URL→async URL 转换、connect 事件设置 `PRAGMA foreign_keys=ON / journal_mode=WAL / busy_timeout=5000`、`AsyncSessionLocal`、`get_session`）
- [X] T031 [P] Implement `backend/app/db/seed.py`（建 `UPLOAD_DIR/REPORT_DIR` 目录、`admin_accounts` 为空时以 `ADMIN_USERNAME`/`ADMIN_INITIAL_PASSWORD` 加盐哈希 seed、不覆盖已存在）
- [X] T032 [P] Implement test fixtures/fakes in `backend/tests/conftest.py` and `backend/tests/fakes.py`（临时 SQLite 文件 + 执行 Alembic 迁移、`AsyncClient(ASGITransport)`、管理员/访客客户端/Cookie、`FakeGateway`、`TASK_RUN_MODE=sync`、固定 `ENCRYPTION_KEY`、冻结/推进时间）

### 2D. 后端公共基础设施（FastAPI core）

- [X] T033 Implement `backend/app/core/config.py`（pydantic-settings 全部配置项与默认值、生产必需项 fail-fast、`cors_origins` 解析）
- [X] T034 [P] Implement `backend/app/core/exceptions.py`（`DomainError`、错误码枚举与 HTTP 状态映射、`INVALID_STATE` 等）
- [X] T035 [P] Implement `backend/app/schemas/common.py`（`PageResult[T]`、`PageParams`、`ErrorEnvelope`、`ErrorBody`、`RequestId`、公共基础模型 `extra="forbid"`）
- [X] T036 [P] Implement `backend/app/core/logging.py`（JSON 结构化日志、request_id/actor contextvars、告警 helper）与 `backend/app/middleware/request_id.py`（生成/透传 `X-Request-ID`、写响应头）
- [X] T037 [P] Implement `backend/app/core/security.py`（Argon2id/bcrypt 密码哈希与校验、32 字节 urlsafe Token 生成、SHA-256 token_hash、cookie `la_session_tag` 生成）
- [X] T038 [P] Implement `backend/app/utils/time.py`（UTC↔北京时间、自然日范围换算、分页 helper 可放此或 `backend/app/utils/pagination.py`）与 `backend/app/utils/pagination.py`
- [X] T039 [P] Implement `backend/app/utils/ip.py`（直连/可信代理取值、IPv4/IPv6/`::ffff:`/unknown 脱敏、加密写入辅助）
- [X] T040 [P] Implement `backend/app/services/pii_service.py`（`mask_pii(text) -> (masked_text, hit_counts)` 四类规则按序匹配、占位符、边界处理、纯函数）
- [X] T041 [P] Implement `backend/app/services/audit_service.py`（审计事件写入/查询/CSV 导出基础；事件类型常量；只追加）
- [X] T042 [P] Implement `backend/app/services/access_log_service.py`（访问日志写入失败不阻断、ip 加密/脱敏、UA 哈希前 16 hex、列表筛选/分页 helper、90 天清理）
- [X] T043 [P] Implement `backend/app/services/embedding_service.py`（`HashingEmbedding` 256 维确定性、L2 归一化、float32 小端 bytes；可选外部 provider 接口）
- [X] T044 [P] Implement `backend/app/services/task_service.py` + `backend/app/workers/queue.py`（`task_jobs` 幂等入队、唯一键复用、`TASK_RUN_MODE=async|sync` 分派）
- [X] T045 [P] Implement `backend/app/workers/handlers.py`（任务处理器注册表、`cleanup_logs` 实现：访问日志 90 天、AI 日志 180 天、空会话 24h）与 `backend/app/workers/runner.py`（lifespan 启停、恢复 pending、超时 running→failed、周期 cleanup、堆积告警）
- [X] T046 Implement `backend/app/api/deps.py`（`get_db`、`get_principal`、`get_current_admin`（401/403 按 CL-23）、`get_owner_key`、`require_consent`）
- [X] T047 Implement auth service/schemas/routes: `backend/app/services/auth_service.py`、`backend/app/schemas/auth.py`、`backend/app/api/routes/auth.py`（API-01–03；登录失败审计、last_login_at、Token 24h）
- [X] T048 [P] Implement privacy/public service/schemas/routes: `backend/app/services/privacy_service.py`、`backend/app/schemas/public.py`、`backend/app/api/routes/public.py`（API-04 上下文、API-05 consent 落库 `privacy_consents`、API-06 visit 写访问日志）
- [X] T049 Implement `backend/app/api/router.py` + `backend/app/main.py`（FastAPI 实例、CORS 白名单/credentials/headers、全局异常处理器→错误信封、RequestIDMiddleware、lifespan 调 seed+worker、挂载 auth/public 路由；预留静态资源 SPA 挂载逻辑，条件挂载 `frontend/dist`）

### 2E. 前端公共基础设施（tests first → implementation）

- [X] T050 [P] Implement frontend global types/copy/utils: `frontend/src/types/enums.ts`、`frontend/src/types/api.ts`、`frontend/src/utils/copy.ts`（spec 强制文案表全部键）、`frontend/src/utils/datetime.ts`、`frontend/src/utils/storage.ts`、`frontend/src/utils/error.ts`
- [X] T051 Implement `frontend/src/api/client.ts`（fetch 封装、Bearer、FormData/Blob、错误信封→`ApiError`、401 回调、`X-Request-ID`）、`frontend/src/api/auth.ts`、`frontend/src/api/public.ts`
- [X] T052 [P] Implement `frontend/src/stores/auth.ts`（Token sessionStorage、login/logout/ensureLoaded、`isAdmin`）与 `frontend/src/stores/app.ts`（context、privacy、consent、visit）
- [X] T053 [P] Implement `frontend/src/router/routes.ts`、`frontend/src/router/guards.ts`、`frontend/src/router/index.ts`（10 条路由懒加载、`meta.requiresAdmin`、守卫、404 重定向）
- [X] T054 Implement `frontend/src/main.ts`、`frontend/src/App.vue`、`frontend/src/views/LoginView.vue`、`frontend/src/components/common/AppLayout.vue`、`RoleNav.vue`、`PrivacyConsentDialog.vue`、`EmptyState.vue`、`LoadingBlock.vue`、`StatusTag.vue`、`PaginationBar.vue`（绑定 401 回调、启动 context/隐私弹窗门控、访客仅学习导航、同意后上报 visit）

**Checkpoint**: 数据库测试/迁移、22 模型、后端 auth/public 基座、前端登录/守卫/布局/隐私弹窗就绪；US1–US11 可以开始。

---

## Phase 3: User Story 1 - 访客免登录查阅资料问答 (Priority: P1) 🎯 MVP

**Goal**: 访客免登录进入学习页，仅基于「完成」资料单选提问，获得带引用回答；无普通对话/外接开关；管理接口 403。

**Independent Test**: 以 guest 身份调用学习端下拉/会话/消息（测试 fixture 预置完成资料），返回带引用回答；无命中明示未找到；无凭证访问 API-16 返回 403；前端 `/learning` 仅学习导航。

### Tests for User Story 1（先写并确认失败）

- [X] T055 [P] [US1] Contract tests for guest learning APIs in `backend/tests/contract/test_guest_learning_contract.py`（API-07/08/09/10/12 guest 场景、API-16 访客 403、错误码 `DOCUMENT_REQUIRED`/`GUEST_API_FORBIDDEN`/`PROMPT_INJECTION_BLOCKED`）
- [X] T056 [P] [US1] Unit tests for retrieval/output validation in `backend/tests/unit/test_retrieval_chat.py`（余弦 Top-K=5、仅 selected_document_id 过滤、关键词降级、引用有效性校验、PII 送模前脱敏、四版本文本格式）
- [X] T057 [P] [US1] Integration test for guest learning journey in `backend/tests/integration/test_guest_learning.py`（建会话→SSE/JSON 回答→引用可回溯→无命中→切换资料锁定→会话归属隔离；`data-model.md` `chat_messages.citations`/`versions` 校验）
- [X] T058 [P] [US1] Unit tests for `useSseChat` in `frontend/tests/unit/use-sse-chat.spec.ts`（citations/delta/done/error 帧解析、中断、Abort、非流式回退）
- [X] T059 [P] [US1] Component tests for guest learning UI in `frontend/tests/components/learning-guest.spec.ts`（DocumentSelect 仅完成资料单选、ChatComposer、CitationList excerpt/查看原文、无命中文案、访客隐藏普通对话与开关、LearningView 空态）

### Backend for User Story 1（FastAPI）

- [X] T060 [US1] Implement chat/learning schemas in `backend/app/schemas/chat.py`（会话/消息/引用/SSE payload/learning document option，字段与 `contracts/api.md` API-07/08/09/10/12 一致）
- [X] T061 [US1] Implement AI gateway base + builtin fallback + output validators + retrieval in `backend/app/ai/gateway.py`、`backend/app/ai/providers/builtin_fallback.py`、`backend/app/ai/output_validators.py`、`backend/app/ai/retrieval.py`（问答输出契约、引用有效性、无命中/注入、PII 输入、`ai_call_logs` 四版本；`BuiltinFallbackProvider` 摘录回答）
- [X] T062 [US1] Implement `backend/app/services/chat_service.py`（访客会话创建（必须完成资料/owner_key）、selected_document_id 锁定、检索范围严格限定、最近 10 轮、SSE 迭代、落库 `ChatMessage`、`citations`/`confidence`/`versions`/`fallback_used`/`draft_flag`）
- [X] T063 [US1] Implement/extend `backend/app/api/routes/chat.py` + `backend/app/api/router.py` for API-09/10/12（guest 规则、SSE `StreamingResponse`/JSON 双模式、`selected_document_id` 一致性校验 409）
- [X] T064 [US1] Implement learning public endpoints in `backend/app/api/routes/public.py`（API-07 完成资料选项、API-08 chunk 原文读取；不含管理字段）

### Frontend for User Story 1（Vue3/TS）

- [X] T065 [P] [US1] Implement `frontend/src/types/chat.ts`、`frontend/src/api/chat.ts`、`frontend/src/api/learning.ts`
- [X] T066 [US1] Implement `frontend/src/composables/useSseChat.ts`（fetch ReadableStream 解析 SSE、AbortController、错误/中断处理）
- [X] T067 [P] [US1] Implement `frontend/src/components/learning/DocumentSelect.vue`、`ChatMessageList.vue`、`CitationList.vue`、`ChatComposer.vue`（引用 excerpt 展开/查看原文、草稿/来源不足标记、访客模式）
- [X] T068 [US1] Implement `frontend/src/stores/learning.ts` + `frontend/src/views/LearningView.vue`（guest 新建会话/提问/流式渲染/无命中/锁定提示/空态）；注册 `LearningView` 路由（已在 T053）

### Integration & Automated Verification for User Story 1

- [X] T069 [US1] 联调适配：在 `frontend/tests/integration/guest-learning.spec.ts` 对齐 SSE/JSON 契约、错误信封、隐私同意门控与 403/409 处理，修正 `frontend/src/api/chat.ts`、`frontend/src/composables/useSseChat.ts`、`frontend/src/stores/learning.ts`
- [X] T070 [US1] 自动化测试收口：运行并修复 `backend/tests/contract/test_guest_learning_contract.py`、`backend/tests/unit/test_retrieval_chat.py`、`backend/tests/integration/test_guest_learning.py`、`frontend/tests/unit/use-sse-chat.spec.ts`、`frontend/tests/components/learning-guest.spec.ts`、`frontend/tests/integration/guest-learning.spec.ts` 至全绿

**Checkpoint**: US1 独立可验收（访客资料问答闭环）。

---

## Phase 4: User Story 2 - 管理员单文件上传资料并异步解析 (Priority: P1)

**Goal**: 管理员单文件上传 PDF/PPT/PPTX/MD → 校验 → 异步解析/切片/向量化/知识点抽取 → 状态流转/失败重试/软删除快照。

**Independent Test**: 管理员上传合法 PDF 返回 201 解析中→轮询完成；非法类型/超大/多文件/超页被拒；失败重试幂等；删除后从学习下拉与测评可选移除、历史快照保留。

### Tests for User Story 2（先写并确认失败）

- [X] T071 [P] [US2] Unit tests for file validation/parsing/chunking in `backend/tests/unit/test_file_parse_chunk.py`（扩展名/MIME/魔数/大小/页数、PDF/PPTX/MD 解析、`.ppt` 转换失败、切片 500–1000 字、`page_or_section`、失败码）
- [X] T072 [P] [US2] Contract tests for documents APIs in `backend/tests/contract/test_documents_contract.py`（API-15–19：201/202/200/204、413/422、409、404、访客 403）
- [X] T073 [P] [US2] Integration test for documents flow in `backend/tests/integration/test_documents_flow.py`（上传→parsing→completed/failed、重试幂等、删除软删+快照+取消任务、`extract_knowledge` 任务入队；`data-model.md` `documents.status`/`fail_code`/`deleted_at`、`chunks`、`knowledge_points.source`）
- [X] T074 [P] [US2] Unit tests for polling in `frontend/tests/unit/use-polling.spec.ts`（1s 起 ×1.5 退避上限 5s、终态停止、连续 3 次失败提示、卸载停止）
- [X] T075 [P] [US2] Component tests for documents UI in `frontend/tests/components/documents.spec.ts`（UploadDropzone 单文件/多文件提示、DocumentTable 字段/失败原因/重试/删除二次确认、DocumentsView 轮询与文案）

### Backend for User Story 2（FastAPI）

- [X] T076 [US2] Implement file validation/storage utils in `backend/app/utils/files.py`（大小流式限制、扩展名/MIME/魔数/UTF-8、PDF 页数/PPT 幻灯片数预检、安全文件名与 `UPLOAD_DIR/{doc_id}/{sanitized_name}`）
- [X] T077 [US2] Implement `backend/app/services/parse_service.py`（PyMuPDF、python-pptx、LibreOffice `.ppt`、MD 读取；`PARSE_CORRUPTED`/`PARSE_ENCRYPTED`/`PARSE_NO_TEXT`/`PARSE_TIMEOUT`/`PARSE_FAILED`）
- [X] T078 [US2] Implement `backend/app/services/chunk_service.py` + `backend/app/services/knowledge_service.py`（语义/段落切片 500–1000 字、`page_or_section`、embedding 写入、归一化 `normalize(name)`、解析后异步 `extract_knowledge` 写入 `source='extract'` 知识点；`data-model.md` `chunks.*`、`knowledge_points.normalized_name`/`source`）
- [X] T079 [US2] Implement `backend/app/services/document_service.py` + `backend/app/schemas/documents.py`（上传落库/任务入队、列表/详情、重试幂等、软删除+快照+取消任务+审计；`documents.*`、`paper_documents.source_deleted`/`source_file_name`）
- [X] T080 [US2] Implement parse/extract task handlers in `backend/app/workers/handlers.py` + document endpoints in `backend/app/api/routes/documents.py` + register in `backend/app/api/router.py`（API-15–19）

### Frontend for User Story 2（Vue3/TS）

- [X] T081 [P] [US2] Implement `frontend/src/types/documents.ts`、`frontend/src/api/documents.ts`、`frontend/src/composables/usePolling.ts`
- [X] T082 [P] [US2] Implement `frontend/src/components/documents/UploadDropzone.vue`、`DocumentTable.vue`、`DocumentStatusCell.vue`
- [X] T083 [US2] Implement `frontend/src/stores/documents.ts` + `frontend/src/views/DocumentsView.vue`（上传预检/成功提示、列表轮询、失败重试、删除二次确认、空态/错误态）

### Integration & Automated Verification for User Story 2

- [X] T084 [US2] 联调适配：在 `frontend/tests/integration/documents-flow.spec.ts` 对齐上传 201/413/422 错误、轮询终态、重试/删除交互与文案，修正 `frontend/src/views/DocumentsView.vue`、`frontend/src/api/documents.ts`
- [X] T085 [US2] 自动化测试收口：运行并修复 `backend/tests/unit/test_file_parse_chunk.py`、`backend/tests/contract/test_documents_contract.py`、`backend/tests/integration/test_documents_flow.py`、`frontend/tests/unit/use-polling.spec.ts`、`frontend/tests/components/documents.spec.ts`、`frontend/tests/integration/documents-flow.spec.ts` 至全绿

**Checkpoint**: US2 独立可验收（上传解析资料库闭环）。

---

## Phase 5: User Story 3 - 管理员基于选中资料对话与引用溯源 (Priority: P2 前置为 P1 的延续)

**Goal**: 管理员会话：普通对话、外接 API 开关（会话级）、历史会话列表/切换（非空）、资料锁定提示、来源已删除只读。

**Independent Test**: 管理员创建普通对话不检索；选资料提问仅引用该资料；PATCH `api_enabled` 生效；`GET /api/chat/sessions` 返回归属非空会话并可切换；切换资料/请求冲突 409；访客无权限。

### Tests for User Story 3（先写并确认失败）

- [X] T086 [P] [US3] Contract tests for admin chat APIs in `backend/tests/contract/test_chat_admin_contract.py`（API-09/10/11/12/50 管理员场景、普通对话、api_enabled、非空历史、归属隔离、409 `SESSION_DOCUMENT_LOCKED`）
- [X] T087 [P] [US3] Integration test for admin chat flow in `backend/tests/integration/test_chat_admin_flow.py`（新建/切换历史会话、来源资料已删除只读、访客越权 403/404、普通对话无引用）
- [X] T088 [P] [US3] Component tests for admin learning UI in `frontend/tests/components/learning-admin.spec.ts`（SessionHistoryList 非空/只读、DocumentSelect 普通对话选项、ApiSwitch 仅管理员、切换资料提示锁定、新建对话）

### Backend for User Story 3（FastAPI）

- [X] T089 [US3] Extend `backend/app/services/chat_service.py` + `backend/app/schemas/chat.py`（管理员 owner_key、普通对话、`api_enabled` PATCH、`list_sessions` 仅 `message_count≥1`、会话锁定/`source_deleted` 只读、`selected_document_id` 冲突 409）
- [X] T090 [US3] Extend `backend/app/api/routes/chat.py`（API-11、API-50、管理员会话规则；`PATCH` 字段禁止）

### Frontend for User Story 3（Vue3/TS）

- [X] T091 [P] [US3] Implement `frontend/src/components/learning/SessionHistoryList.vue`、`ApiSwitch.vue`；更新 `frontend/src/components/learning/DocumentSelect.vue`（管理员「普通对话」选项）
- [X] T092 [US3] Extend `frontend/src/stores/learning.ts`、`frontend/src/api/chat.ts`、`frontend/src/views/LearningView.vue`（历史列表/切换只读、管理员开关/普通对话、切换资料锁定交互）

### Integration & Automated Verification for User Story 3

- [X] T093 [US3] 联调适配：在 `frontend/tests/integration/learning-admin.spec.ts` 对齐历史会话/只读/锁定/开关交互与错误码，修正 `frontend/src/stores/learning.ts`、`frontend/src/views/LearningView.vue`
- [X] T094 [US3] 自动化测试收口：运行并修复 `backend/tests/contract/test_chat_admin_contract.py`、`backend/tests/integration/test_chat_admin_flow.py`、`frontend/tests/components/learning-admin.spec.ts`、`frontend/tests/integration/learning-admin.spec.ts` 至全绿

**Checkpoint**: US3 独立可验收；P1 资料问答闭环（US1+US2+US3）完成。

---

## Phase 6: User Story 4 - 管理员创建试卷并异步生成题目 (Priority: P2)

**Goal**: 多选完成资料 + 自定义题数与题型数量 → 立即生成中 → 异步出题 → 已生成/生成失败；题型默认最大余数法（50/30/20）；题目知识点补建。

**Independent Test**: 创建试卷返回 201 generating 并 1s 内可查；FakeGateway 出题生成结构化题目；type_counts 校验 422；来源不足降题/0 题失败；生成失败可重新生成（新记录）。

### Tests for User Story 4（先写并确认失败）

- [X] T095 [P] [US4] Unit tests for paper generation rules in `backend/tests/unit/test_paper_generation.py`（`type_counts` 默认 50/30/20 最大余数法 N=1/2/5、合计校验、题目 JSON 合法、每份所选资料补建 `source='question'`、`INSUFFICIENT_CONTENT`/`OUTPUT_INVALID`）
- [X] T096 [P] [US4] Contract tests for papers APIs in `backend/tests/contract/test_papers_contract.py`（API-20–23：分页/倒序、创建校验、重新生成 201、409、404、访客 403）
- [X] T097 [P] [US4] Integration test for papers flow in `backend/tests/integration/test_papers_flow.py`（创建→generating→generated、失败→regenerate、降题、任务幂等、`paper_documents.source_deleted`、KP 补建；FakeGateway）
- [X] T098 [P] [US4] Component tests for paper creation UI in `frontend/tests/components/papers-create.spec.ts`（CreatePaperDialog 默认预填/自定义/合计校验、PaperTable 状态/分数/失败原因、PapersView 轮询/重新生成/发起考试入口）

### Backend for User Story 4（FastAPI）

- [X] T099 [US4] Implement `backend/app/schemas/papers.py` + `backend/app/ai/prompts.py`（Paper/Question DTO、`requested_type_counts` 校验、出题 Prompt 与 `prompt_version` 常量）
- [X] T100 [US4] Extend `backend/app/services/knowledge_service.py` for question-derived knowledge points（按 `normalized_name` 命中复用，否则每份所选资料创建 `source='question'`，`data-model.md` `knowledge_points.document_id`/`name`/`normalized_name`/`source` + UNIQUE(`document_id`,`normalized_name`)）
- [X] T101 [US4] Implement `backend/app/services/paper_service.py` + extend `backend/app/ai/output_validators.py`（题型分配/出题、结构化校验、降题、`INSUFFICIENT_CONTENT`/`OUTPUT_INVALID`、列表/详情/重新生成，条件更新防并发）
- [X] T102 [US4] Implement `generate_paper` task handler in `backend/app/workers/handlers.py` + paper endpoints in `backend/app/api/routes/papers.py` + register in `backend/app/api/router.py`（API-20–23）

### Frontend for User Story 4（Vue3/TS）

- [X] T103 [P] [US4] Implement `frontend/src/types/paper.ts`、`frontend/src/api/papers.ts`、`frontend/src/stores/papers.ts`
- [X] T104 [P] [US4] Implement `frontend/src/components/papers/CreatePaperDialog.vue`、`PaperTable.vue`
- [X] T105 [US4] Implement `frontend/src/views/PapersView.vue`（创建弹窗默认最大余数法预填/合计校验、列表轮询、失败原因/重新生成、开始考试入口）

### Integration & Automated Verification for User Story 4

- [X] T106 [US4] 联调适配：在 `frontend/tests/integration/papers-flow.spec.ts` 对齐创建/列表/错误码/状态标签/轮询与「开始考试」跳转，修正 `frontend/src/views/PapersView.vue`、`frontend/src/stores/papers.ts`
- [X] T107 [US4] 自动化测试收口：运行并修复 `backend/tests/unit/test_paper_generation.py`、`backend/tests/contract/test_papers_contract.py`、`backend/tests/integration/test_papers_flow.py`、`frontend/tests/components/papers-create.spec.ts`、`frontend/tests/integration/papers-flow.spec.ts` 至全绿

**Checkpoint**: US4 独立可验收（试卷生成闭环）。

---

## Phase 7: User Story 5 - 管理员参加考试、放弃与提交 (Priority: P2)

**Goal**: 进入考试唯一进行中实例、答题 DTO 不泄露答案、本地草稿/服务端计时、放弃 0 分、提交幂等、2h 超时自动提交。

**Independent Test**: 对已生成试卷进入考试返回 201 且再次进入 200 恢复；`GET /attempts/{id}` 无答案字段；提交返回 grading；重复提交幂等；放弃 200 分数 0；超时自动提交 `timeout_flag=true`。

### Tests for User Story 5（先写并确认失败）

- [X] T108 [P] [US5] Unit tests for exam rules in `backend/tests/unit/test_exam_rules.py`（唯一 in_progress、DTO 防答案泄露、submit/abandon 幂等、2h 超时、409 条件、duration 计算）
- [X] T109 [P] [US5] Contract tests for attempts APIs in `backend/tests/contract/test_attempts_contract.py`（API-24–27 状态码/错误码/响应不含答案）
- [X] T110 [P] [US5] Integration test for exam flow in `backend/tests/integration/test_exam_flow.py`（开始/恢复/提交→grading/放弃 0 分/超时/重考；`data-model.md` `exam_attempts.*`、`question_answers.*`）
- [X] T111 [P] [US5] Unit tests for exam drafts/timer in `frontend/tests/unit/use-exam-draft-timer.spec.ts`（localStorage 草稿恢复/清除、服务端 `started_at` 计时、到 0 自动提交）
- [X] T112 [P] [US5] Component tests for exam UI in `frontend/tests/components/exam.spec.ts`（ExamQuestionCard 3 题型/金色边框+勾选图标+`aria-selected`、底部按钮、放弃二次确认、ExamView 草稿恢复）

### Backend for User Story 5（FastAPI）

- [X] T113 [US5] Implement `backend/app/schemas/exams.py`（attempt 创建/详情 DTO，答题中不含 `standard_answer`/`scoring_points`/`ai_comment`/`is_correct`；提交答案项校验）
- [X] T114 [US5] Implement `backend/app/services/exam_service.py`（start/resume、submit 幂等、abandon 幂等、条件更新、enqueue `grade_attempt`、2h 超时扫描/自动提交）
- [X] T115 [US5] Implement `backend/app/api/routes/attempts.py` + register in `backend/app/api/router.py`（API-24–27；后续 US6 扩展 28/29）
- [X] T116 [US5] Wire periodic exam timeout scan in `backend/app/workers/runner.py`（周期调用 exam timeout 服务；`timeout_flag=true`）

### Frontend for User Story 5（Vue3/TS）

- [X] T117 [P] [US5] Implement `frontend/src/types/exam.ts`、`frontend/src/api/exams.ts`、`frontend/src/stores/exam.ts`
- [X] T118 [P] [US5] Implement `frontend/src/composables/useExamDraft.ts`、`useExamTimer.ts`
- [X] T119 [US5] Implement `frontend/src/components/papers/ExamQuestionCard.vue` + `frontend/src/views/ExamView.vue`（卡片/选项交互/放弃确认/提交/草稿恢复/超时自动提交）

### Integration & Automated Verification for User Story 5

- [X] T120 [US5] 联调适配：在 `frontend/tests/integration/exam-flow.spec.ts` 对齐考试进入/恢复/提交/放弃/超时与 409/错误信封，修正 `frontend/src/views/ExamView.vue`、`frontend/src/api/exams.ts`
- [X] T121 [US5] 自动化测试收口：运行并修复 `backend/tests/unit/test_exam_rules.py`、`backend/tests/contract/test_attempts_contract.py`、`backend/tests/integration/test_exam_flow.py`、`frontend/tests/unit/use-exam-draft-timer.spec.ts`、`frontend/tests/components/exam.spec.ts`、`frontend/tests/integration/exam-flow.spec.ts` 至全绿

**Checkpoint**: US5 独立可验收（考试作答闭环）。

---

## Phase 8: User Story 6 - 管理员查看判卷结果与逐题点评 (Priority: P2)

**Goal**: 判卷任务（客观规则 + 简答 AI 要点等权比例 + 点评四要素 `ai_comment` + 总分四舍五入 1 位 + 知识点得分率）、结果页圆环/统计/逐题/历史、判卷失败重试不置 0。

**Independent Test**: FakeGateway 判卷完成后结果符合公式；简答 `point_hits` 命中 50% 得该题满分一半；判卷失败置 `grading_failed`、保留客观得分、`regrade` 成功；结果页含历史记录。

### Tests for User Story 6（先写并确认失败）

- [X] T122 [P] [US6] Unit tests for grading formula/contracts in `backend/tests/unit/test_grading_formula.py`（客观精确判分、简答命中比例、`ai_comment` 字段/`point_hits` 匹配、总分/知识点得分率、`GRADING_OUTPUT_INVALID`、失败不置 0；`data-model.md` `question_answers.ai_comment`/`score`/`max_score`/`graded_by`）
- [X] T123 [P] [US6] Contract tests for result/regrade APIs in `backend/tests/contract/test_results_contract.py`（API-28/29：202/200/409/404、结果字段/历史）
- [X] T124 [P] [US6] Integration test for grading/result flow in `backend/tests/integration/test_grading_result_flow.py`（提交→判卷→答题完成、失败→regrade、结果历史倒序、放弃不计分）
- [X] T125 [P] [US6] Component tests for result UI in `frontend/tests/components/result.spec.ts`（ResultDonut 动画+文本替代、ResultQuestionItem 展开正确答案/我的答案/AI 点评、ResultView 对错/耗时/历史/重试判卷）

### Backend for User Story 6（FastAPI）

- [X] T126 [US6] Extend `backend/app/schemas/exams.py`（`QuestionResultDto`、`ExamResultDto`、history、regrade 响应）
- [X] T127 [US6] Implement `backend/app/services/grading_service.py`（客观规则判分、简答 AI 判卷 + 输出校验、fallback 关键词判分、分数公式、判卷失败标记/重试、`ai_call_logs` 记录、四版本）
- [X] T128 [US6] Implement `grade_attempt` task handler in `backend/app/workers/handlers.py`；extend `backend/app/services/exam_service.py`（result/regrade）与 `backend/app/api/routes/attempts.py`（API-28/29）

### Frontend for User Story 6（Vue3/TS）

- [X] T129 [P] [US6] Implement `frontend/src/components/papers/ResultDonut.vue`、`ResultQuestionItem.vue`
- [X] T130 [US6] Extend `frontend/src/api/exams.ts`、`frontend/src/stores/exam.ts`; implement `frontend/src/views/ResultView.vue`（圆环/统计/逐题展开/历史/重试判卷）

### Integration & Automated Verification for User Story 6

- [X] T131 [US6] 联调适配：在 `frontend/tests/integration/result-flow.spec.ts` 对齐结果 DTO/历史/判卷失败重试与错误码，修正 `frontend/src/views/ResultView.vue`、`frontend/src/api/exams.ts`
- [X] T132 [US6] 自动化测试收口：运行并修复 `backend/tests/unit/test_grading_formula.py`、`backend/tests/contract/test_results_contract.py`、`backend/tests/integration/test_grading_result_flow.py`、`frontend/tests/components/result.spec.ts`、`frontend/tests/integration/result-flow.spec.ts` 至全绿

**Checkpoint**: US6 独立可验收（判卷结果闭环）。

---

## Phase 9: User Story 7 - 管理员配置可插拔外接模型 API 与 AI 质量/降级/反馈闭环 (Priority: P2)

**Goal**: 外接模型配置 CRUD/连通性/激活门禁/境外禁用/密钥不回显；OpenAI 兼容协议 + 流式 + 熔断/兜底；PII/注入/低置信/输出校验；四版本与 AI 日志；字段级反馈与评测集。

**Independent Test**: 配置 B 测试通过后激活，新调用版本=B、历史不变；连续失败 3 次切兜底并标注；境外 403；激活未测试 409；API Key 不出现在任何响应/日志；反馈写入并关联 ai_log；评测集夹具可运行。

### Tests for User Story 7（先写并确认失败）

- [X] T133 [P] [US7] Unit tests for model gateway/quality in `backend/tests/unit/test_model_gateway.py`（OpenAI 兼容请求/SSE 解析、连续 3 次失败熔断/5 分钟半开、内置兜底、低置信 `draft_flag`、注入拦截、输出契约失败、四版本文本、Key 不回显、PII 送模前）
- [X] T134 [P] [US7] Contract tests for model/AI feedback APIs in `backend/tests/contract/test_model_ai_contract.py`（API-13/14/41–47：CRUD/测试/激活/停用/境外 403/未验证 409/无 Key/AI 日志分页/反馈 201）
- [X] T135 [P] [US7] Integration test for model/feedback flow in `backend/tests/integration/test_model_feedback_flow.py`（配置→测试→激活→新调用版本变化、历史不变；外接超时→兜底/503 接管；`CONSENT_REQUIRED`；反馈关联 `ai_log_id`；审计）
- [X] T136 [P] [US7] AI evaluation harness & fixtures in `backend/tests/eval/test_ai_eval_dataset.py` + `backend/tests/eval/fixtures/`（PRD 15.2 100 条 6 类样本 + 判卷 4 类各 ≥5 + 报告 3 类各 ≥3；可接受/不可接受判定；用 FakeGateway 固定输出回归）
- [X] T137 [P] [US7] Component tests for model config/feedback UI in `frontend/tests/components/model-config.spec.ts`（ModelConfigForm/List Key 掩码不回显、测试、激活前提示、境外提示、FeedbackDialog 字段级反馈）

### Backend for User Story 7（FastAPI）

- [X] T138 [US7] Implement `backend/app/ai/providers/openai_compatible.py` + extend `backend/app/ai/gateway.py`、`backend/app/ai/prompts.py`（OpenAI 兼容 chat/completions + 流式、超时、熔断、兜底切换、模型选择、低置信/注入审计、`require_consent`、四版本与 `ai_call_logs`）
- [X] T139 [US7] Implement `backend/app/services/model_config_service.py` + `backend/app/schemas/model_configs.py`（CRUD、API Key 加密 write-only、连通性测试、激活门禁/境外拦截、`is_active` 切换、版本与历史、审计）
- [X] T140 [US7] Implement `backend/app/api/routes/model_configs.py` + register in `backend/app/api/router.py`（API-41–46）
- [X] T141 [US7] Implement feedback service + endpoints: `backend/app/services/feedback_service.py`、`backend/app/schemas/ai.py`、API-13 in `backend/app/api/routes/chat.py`、API-14 in `backend/app/api/routes/attempts.py`（字段级反馈关联 ai_log/版本）
- [X] T142 [US7] Implement `backend/app/api/routes/ai_logs.py` + register API-47；extend `audit_service` hooks for model config/consent/injection/export-sensitive events; ensure `ai_call_logs` four versions for all AI tasks (`chat_service`/`paper_service`/`grading_service`/`report_service`/`knowledge_service`)

### Frontend for User Story 7（Vue3/TS）

- [X] T143 [P] [US7] Implement `frontend/src/types/model.ts`、`frontend/src/api/modelConfigs.ts`、`frontend/src/api/aiLogs.ts`、`frontend/src/stores/modelConfigs.ts`
- [X] T144 [P] [US7] Implement `frontend/src/components/model/ModelConfigForm.vue`、`ModelConfigList.vue`、`frontend/src/views/ModelConfigView.vue`（Key 掩码、测试、激活/停用二次确认、境外提示、错误展示）
- [X] T145 [US7] Implement `frontend/src/components/learning/FeedbackDialog.vue` + integrate feedback buttons in `frontend/src/components/learning/ChatMessageList.vue` and `frontend/src/components/papers/ResultQuestionItem.vue`（调用 API-13/14，展示字段级反馈表单）

### Integration & Automated Verification for User Story 7

- [X] T146 [US7] 联调适配：在 `frontend/tests/integration/model-feedback.spec.ts` 对齐模型配置/测试/激活/错误码/Key 不回显/外接开关提示/反馈提交流程，修正 `frontend/src/views/ModelConfigView.vue`、`frontend/src/api/modelConfigs.ts`、`frontend/src/stores/learning.ts`
- [X] T147 [US7] 自动化测试收口：运行并修复 `backend/tests/unit/test_model_gateway.py`、`backend/tests/contract/test_model_ai_contract.py`、`backend/tests/integration/test_model_feedback_flow.py`、`backend/tests/eval/test_ai_eval_dataset.py`、`frontend/tests/components/model-config.spec.ts`、`frontend/tests/integration/model-feedback.spec.ts` 至全绿

**Checkpoint**: US7 独立可验收（外接模型与 AI 质量闭环）。

---

## Phase 10: User Story 8 - 管理员查看进度看板与薄弱知识点 (Priority: P3)

**Goal**: 5 卡片、知识点归一化跨资料聚合、掌握度取样/等级/薄弱点、雷达维度 ≤12、无数据空态。

**Independent Test**: 种子数据（包含跨资料同名知识点、已删资料、多次测评/未覆盖测评）下 `GET /api/progress/overview` 数值与公式一致；前端雷达/列表/薄弱点与卡片一致。

### Tests for User Story 8（先写并确认失败）

- [X] T148 [P] [US8] Unit tests for progress metrics in `backend/tests/unit/test_progress_metrics.py`（`normalize(name)`、跨资料按 `normalized_name` 聚合、最近 3 次仅含该知识点的加权、等级阈值、掌握份数、平均分按试卷去重排除放弃、薄弱点去重、已删除过滤）
- [X] T149 [P] [US8] Contract tests for progress API in `backend/tests/contract/test_progress_contract.py`（API-30 字段/空态/权限/排序）
- [X] T150 [P] [US8] Integration test for progress overview in `backend/tests/integration/test_progress_overview.py`（种子多资料/多作答/删除资料/同名知识点聚合、`weak_points` 与卡片一致）
- [X] T151 [P] [US8] Component tests for progress UI in `frontend/tests/components/progress.spec.ts`（StatCards 空态「--」/0、MasteryRadar ≤12 维度+提示+文本替代、KnowledgeList 升序、WeakPointList 所属资料、ProgressView）

### Backend for User Story 8（FastAPI）

- [X] T152 [US8] Implement `backend/app/schemas/progress.py` + extend `backend/app/services/knowledge_service.py`（归一化、聚合组、掌握度取样/等级/薄弱点）与 `backend/app/services/progress_service.py`（5 卡片/overview/`average_score`/`learning_count`/`mastered_documents`/`weak_points_count`，已删除过滤）
- [X] T153 [US8] Implement `backend/app/api/routes/progress.py` + register API-30 in `backend/app/api/router.py`

### Frontend for User Story 8（Vue3/TS）

- [X] T154 [P] [US8] Implement `frontend/src/types/progress.ts`、`frontend/src/api/progress.ts`、`frontend/src/stores/progress.ts`
- [X] T155 [P] [US8] Implement `frontend/src/components/progress/StatCards.vue`、`MasteryRadar.vue`、`KnowledgeList.vue`、`WeakPointList.vue`
- [X] T156 [US8] Implement `frontend/src/views/ProgressView.vue`（卡片/雷达/知识点列表/薄弱点/资料详情容器；笔记区域占位待 US9 接入）

### Integration & Automated Verification for User Story 8

- [X] T157 [US8] 联调适配：在 `frontend/tests/integration/progress-flow.spec.ts` 对齐 overview DTO/空态/雷达文本替代/聚合展示，修正 `frontend/src/views/ProgressView.vue`、`frontend/src/stores/progress.ts`
- [X] T158 [US8] 自动化测试收口：运行并修复 `backend/tests/unit/test_progress_metrics.py`、`backend/tests/contract/test_progress_contract.py`、`backend/tests/integration/test_progress_overview.py`、`frontend/tests/components/progress.spec.ts`、`frontend/tests/integration/progress-flow.spec.ts` 至全绿

**Checkpoint**: US8 独立可验收（进度看板闭环）。

---

## Phase 11: User Story 9 - 管理员资料笔记自动保存与长内容缩略 (Priority: P3)

**Goal**: 笔记自动保存（1500ms 防抖、保存状态、失败重试/本地草稿恢复）、>8 行折叠滑块、删除笔记。

**Independent Test**: `PUT /api/documents/{id}/note` 幂等 upsert、`GET` 读回、`DELETE` 204；前端停止输入 1.5s 自动保存并显示状态；失败草稿恢复；滑块 8 行默认、步长 1、范围 8–总行数。

### Tests for User Story 9（先写并确认失败）

- [X] T159 [P] [US9] Contract tests for notes APIs in `backend/tests/contract/test_notes_contract.py`（API-31–33：200/204/404、空笔记、幂等）
- [X] T160 [P] [US9] Integration test for notes flow in `backend/tests/integration/test_notes_flow.py`（首次保存/更新/读取/删除、资料删除后 404、`notes.updated_at` 更新）
- [X] T161 [P] [US9] Unit tests for `useNoteAutosave` in `frontend/tests/unit/use-note-autosave.spec.ts`（1500ms 防抖、保存中/已保存/失败重试、localStorage 草稿、重试恢复、卸载 flush）
- [X] T162 [P] [US9] Component tests for notes UI in `frontend/tests/components/note-editor.spec.ts`（NoteEditor 状态文案、NoteSlider 8 行折叠/步长 1/范围/全部展开收起、草稿恢复提示）

### Backend for User Story 9（FastAPI）

- [X] T163 [US9] Extend `backend/app/schemas/progress.py` + `backend/app/services/progress_service.py` + `backend/app/api/routes/progress.py` for API-31–33（note get/upsert/delete；`notes.content`/`updated_at`）

### Frontend for User Story 9（Vue3/TS）

- [X] T164 [US9] Implement `frontend/src/composables/useNoteAutosave.ts`、`frontend/src/components/documents/NoteEditor.vue`、`NoteSlider.vue`；extend `frontend/src/api/progress.ts`、`frontend/src/stores/progress.ts`
- [X] T165 [US9] Integrate notes into `frontend/src/views/ProgressView.vue`（资料详情 Notes、保存状态、本地草稿恢复、滑块/全部展开收起）

### Integration & Automated Verification for User Story 9

- [X] T166 [US9] 联调适配：在 `frontend/tests/integration/notes-flow.spec.ts` 对齐笔记保存/失败草稿/恢复/删除与 `msg_note_*` 文案，修正 `frontend/src/views/ProgressView.vue`、`frontend/src/composables/useNoteAutosave.ts`
- [X] T167 [US9] 自动化测试收口：运行并修复 `backend/tests/contract/test_notes_contract.py`、`backend/tests/integration/test_notes_flow.py`、`frontend/tests/unit/use-note-autosave.spec.ts`、`frontend/tests/components/note-editor.spec.ts`、`frontend/tests/integration/notes-flow.spec.ts` 至全绿

**Checkpoint**: US9 独立可验收（笔记闭环）。

---

## Phase 12: User Story 10 - 管理员按自定义日期范围生成学习报告并预览下载 (Priority: P3)

**Goal**: 报告列表/创建（四类学习行为判定、无数据 422）/异步生成（summary_json 固定结构、AI 建议）/md+pdf 渲染与预览下载/版本号/失败重试/PDF 失败部分降级/PII 脱敏。

**Independent Test**: 无学习行为范围 422 且不落库；有行为范围 201 generating→generated；`summary_json` 结构完整；md/pdf 预览下载文件名含日期范围与版本；PDF 失败时 md 可下载。

### Tests for User Story 10（先写并确认失败）

- [X] T168 [P] [US10] Unit tests for report rules in `backend/tests/unit/test_report_rules.py`（北京时间日期含首尾、四类学习行为判定、`summary_json` schema、version 递增、文件名、PII 脱敏、`PDF_RENDER_FAILED`）
- [X] T169 [P] [US10] Contract tests for reports APIs in `backend/tests/contract/test_reports_contract.py`（API-34–39：201/200/202/409/422/404、inline/attachment、format 校验）
- [X] T170 [P] [US10] Integration test for reports flow in `backend/tests/integration/test_reports_flow.py`（异步生成 md/pdf、预览/下载、retry、无数据 422、PDF 失败 md 可用、PII 文本脱敏；FakeGateway）
- [X] T171 [P] [US10] Component tests for reports UI in `frontend/tests/components/reports.spec.ts`（ReportTable、ReportCreateDialog 无数据提示、ReportPreviewDialog、ReportsView 轮询/下载/重试）

### Backend for User Story 10（FastAPI）

- [X] T172 [US10] Implement `backend/app/schemas/reports.py`、`backend/app/utils/markdown_report.py`、`backend/app/utils/pdf_report.py`（summary Pydantic、md 模板、ReportLab `STSong-Light` PDF、文件名/版本）
- [X] T173 [US10] Implement `backend/app/services/report_service.py`（四类学习行为查询、summary 构建含 PII 脱敏、AI 建议、异步任务/重试、预览/下载、失败码、版本递增）
- [X] T174 [US10] Implement `generate_report` task handler in `backend/app/workers/handlers.py` + report endpoints in `backend/app/api/routes/reports.py` + register in `backend/app/api/router.py`（API-34–39）

### Frontend for User Story 10（Vue3/TS）

- [X] T175 [P] [US10] Implement `frontend/src/types/report.ts`、`frontend/src/api/reports.ts`、`frontend/src/stores/reports.ts`
- [X] T176 [P] [US10] Implement `frontend/src/components/reports/ReportTable.vue`、`ReportCreateDialog.vue`、`ReportPreviewDialog.vue`
- [X] T177 [US10] Implement `frontend/src/views/ReportsView.vue`（列表/日期范围/无数据提示/轮询/预览下载/失败重试）

### Integration & Automated Verification for User Story 10

- [X] T178 [US10] 联调适配：在 `frontend/tests/integration/reports-flow.spec.ts` 对齐日期校验/无数据/轮询/Blob 预览下载/失败重试与错误码，修正 `frontend/src/views/ReportsView.vue`、`frontend/src/api/reports.ts`
- [X] T179 [US10] 自动化测试收口：运行并修复 `backend/tests/unit/test_report_rules.py`、`backend/tests/contract/test_reports_contract.py`、`backend/tests/integration/test_reports_flow.py`、`frontend/tests/components/reports.spec.ts`、`frontend/tests/integration/reports-flow.spec.ts` 至全绿

**Checkpoint**: US10 独立可验收（报告闭环）。

---

## Phase 13: User Story 11 - 管理员访问信息、IP 合规与数据导出 (Priority: P3)

**Goal**: 访问日志列表（脱敏/筛选/分页）、审计日志查询与 CSV 导出、管理员自助导出 ZIP（7 类勾选、manifest、PII 文本脱敏、排除项、审计）。

**Independent Test**: 访问后 `GET /api/access-logs` 仅脱敏字段并可筛选；90 天清理写审计；`GET /api/audit-logs` 与 CSV 导出可用；`GET /api/export/my-data?include=...` 校验/默认/ZIP 结构/排除项/PII 脱敏；无数据返回仅 manifest 的 ZIP。

### Tests for User Story 11（先写并确认失败）

- [X] T180 [P] [US11] Contract tests for access/audit/export APIs in `backend/tests/contract/test_access_audit_export_contract.py`（API-40/48/49/51：权限、分页、筛选、include 校验、401/403/422）
- [X] T181 [P] [US11] Unit tests for export archive in `backend/tests/unit/test_export_zip.py`（manifest、7 键 include 默认/子集、排除项、PII 文本脱敏 vs 原文件不改写、空数据 ZIP、文件名）
- [X] T182 [P] [US11] Integration test for access/audit/export flow in `backend/tests/integration/test_access_logs_export_flow.py`（visit→list 脱敏/筛选、retention cleanup 审计、audit 查询/CSV、导出 ZIP 结构与审计、已删除资料不包含）
- [X] T183 [P] [US11] Component tests for access/export UI in `frontend/tests/components/access-export.spec.ts`（AccessLogsView 仅脱敏字段/筛选/空态、ExportDialog 7 类多选/默认前 4/未选提示/下载/说明）

### Backend for User Story 11（FastAPI）

- [X] T184 [US11] Implement `backend/app/schemas/access_logs.py`、`backend/app/schemas/audit.py`、`backend/app/schemas/export.py`（AccessLog/审计/导出响应模型、include 枚举校验）
- [X] T185 [US11] Implement `backend/app/services/export_service.py` + `backend/app/utils/archive.py`（流式 ZIP、manifest、include 校验/默认、PII 脱敏文本、原文件原样、排除项、`DATA_EXPORT` 审计）
- [X] T186 [US11] Implement `backend/app/api/routes/access_logs.py`、`audit.py`、`export.py` + register in `backend/app/api/router.py`（API-40、API-48、API-49、API-51）

### Frontend for User Story 11（Vue3/TS）

- [X] T187 [P] [US11] Implement `frontend/src/types/accessLog.ts`、`frontend/src/types/export.ts`、`frontend/src/api/accessLogs.ts`、`frontend/src/api/export.ts`、`frontend/src/stores/accessLogs.ts`
- [X] T188 [P] [US11] Implement `frontend/src/views/AccessLogsView.vue` + `frontend/src/components/common/ExportDialog.vue`（访问信息筛选/脱敏表、导出弹窗多选/默认勾选/未选提示/Blob 下载）；在 `frontend/src/components/common/AppLayout.vue` 增加「导出我的数据」管理员入口

### Integration & Automated Verification for User Story 11

- [X] T189 [US11] 联调适配：在 `frontend/tests/integration/access-export.spec.ts` 对齐访问日志筛选/脱敏、导出参选/下载/错误处理与文案，修正 `frontend/src/views/AccessLogsView.vue`、`frontend/src/components/common/ExportDialog.vue`、`frontend/src/api/export.ts`
- [X] T190 [US11] 自动化测试收口：运行并修复 `backend/tests/contract/test_access_audit_export_contract.py`、`backend/tests/unit/test_export_zip.py`、`backend/tests/integration/test_access_logs_export_flow.py`、`frontend/tests/components/access-export.spec.ts`、`frontend/tests/integration/access-export.spec.ts` 至全绿

**Checkpoint**: US11 独立可验收；所有 User Story 完成。

---

## Phase 14: Polish & Cross-Cutting Concerns

**Purpose**: 全局质量门禁、端到端验收、跨故事加固

- [X] T191 [P] Run backend full test + coverage gate `pytest --cov=app --cov-report=term-missing --cov-fail-under=85` from `backend/`; add/repair missing unit/integration/contract tests under `backend/tests/{unit,integration,contract}/` until ≥85%
- [X] T192 [P] Run frontend full test + coverage gate `npm run test:unit -- --coverage` from `frontend/`; add/repair tests under `frontend/tests/{unit,components,router,integration}/` until thresholds ≥85%
- [X] T193 [P] Run lint/format/type gates: `ruff check app tests && black --check app tests` in `backend/`, `npm run lint && npm run type-check` in `frontend/`; fix findings in `backend/app/` and `frontend/src/`
- [X] T194 Add end-to-end acceptance test in `backend/tests/integration/test_acceptance_e2e.py` covering quickstart.md chain（登录→同意→上传→解析→访客/管理员问答→创建试卷→考试→判卷结果→进度笔记→报告→访问日志→导出）并修复失败项
- [X] T195 [P] Add static serving / SPA fallback test in `backend/tests/integration/test_static_serving.py`（`/assets`、非 `/api` GET→index、`/api/*` 404 JSON、中文/下载头）并验证 `frontend` 生产构建由 FastAPI 托管
- [X] T196 [P] Add accessibility verification in `frontend/tests/components/accessibility.spec.ts`（选中态金色+勾选图标+`aria-selected`、键盘可达、弹窗焦点陷阱、图表文本替代）并修复 `frontend/src/components/**` 中不合规点
- [X] T197 [P] Add performance smoke tests in `backend/tests/integration/test_perf_smoke.py`（检索 P95≤1s/资料列表/SSE 首字冒烟；可用 marker `slow` 排除于默认 CI）并记录结果
- [X] T198 Run AI evaluation regression: `pytest backend/tests/eval/test_ai_eval_dataset.py` + 判卷/报告专项；核对 PRD 15.2 阈值并修复 `backend/app/ai/` / `backend/app/services/grading_service.py` / `report_service.py` 不合规输出
- [X] T199 Final quickstart walkthrough against `specs/001-learning-assistant/quickstart.md`（后端/前端启动、全部端到端场景、常见问题项）并修复发现的问题；确认无未决 `TODO`/`NEEDS CLARIFICATION`

---

## Dependencies & Execution Order

### 严格分层顺序（对应用户要求）

| 层 | 任务范围 | 说明 |
|----|----------|------|
| 0. Setup | T001–T007 | 工程/依赖/配置/测试引导 |
| 1. SQLAlchemy 数据模型定义 | T019–T028（测试 T008–T010 先行） | 22 模型、枚举、加密 TypeDecorator、约束与关系 |
| 2. SQLite 数据库初始化 | T029–T032（测试 T011 先行） | Alembic 迁移、PRAGMA、seed、测试夹具 |
| 3. 后端 FastAPI 接口 | Phase 2D（T033–T049）+ 各 Story 的 Backend 块（T060–T064、T076–T080、T089–T090、T099–T102、T113–T116、T126–T128、T138–T142、T152–T153、T163、T172–T174、T184–T186） | 请求校验/错误信封/CORS/路由/服务/AI/Worker |
| 4. 前端组件&页面 | Phase 2E（T050–T054）+ 各 Story 的 Frontend 块 | Vue3+TS 组件/页面/Store/Composables |
| 5. 联调适配 | 各 Story 的 Integration 任务（T069、T084、T093、T106、T120、T131、T146、T157、T166、T178、T189） | 契约对齐、错误码/文案/流式/Blob/草稿/门控 |
| 6. 自动化测试收口 | 各 Story 末尾收口任务（T070、T085、T094、T107、T121、T132、T147、T158、T167、T179、T190）+ Phase 14（T191–T199） | 前后端覆盖率 ≥85%、E2E、AI 评测、可访问性、性能 |

### Phase Dependencies

- **Phase 1 Setup**：无依赖，立即开始
- **Phase 2 Foundational**：依赖 Setup；**阻塞所有 User Story**（其中模型→数据库初始化严格先后；2A 测试先于 2B/2C；2D/2E 可在 2C 后并行）
- **Phase 3–13 User Stories**：依赖 Foundational；按以下依赖实施；每完成一个 Story 可在对应 Checkpoint 独立验收
- **Phase 14 Polish**：依赖所需 User Story 完成（至少 MVP 范围 → 全量）

### 任务级关键依赖（Task-level）

- **模型层**：T019、T020 → T021–T027（并行）；T021–T027 → T028；T028 → T029。
- **数据库初始化**：T029 → T030、T031；T029–T031 → T032（测试夹具）；T030、T031 可并行。
- **后端公共基础设施**：T033 → T034–T037 → T046；T030 → T046；T030–T032 + T037 → T047；T035/T036/T037/T040/T041/T042/T043/T044/T046 → T049；T049 注册 auth/public 路由。
- **前端公共基础设施**：T050 → T051 → T052 → T053 → T054；T054 依赖 T051–T053。
- **Story 内固定链**：每个 Story 的 Tests（并行）→ Backend（schemas → services/ai/workers → routes/router）→ Frontend（types/api/composables/components → stores/views）→ Integration → Closure。例如 US1：T055–T059（并行）→ T060 → T061 → T062 → T063 → T064 → T065–T068（T065/T067 可并行）→ T067 依赖 T065/T066 → T068 依赖 T065–T067 → T069 → T070。
- **US3**：T089–T090 依赖 T062–T063；T091–T092 依赖 T067–T068；T093–T094 依赖前述。
- **US4**：T099–T102 依赖 T061、T062、T078–T080；T103 → T104 → T105；T106–T107 依赖前述。
- **US5**：T113–T116 依赖 T099–T102；T117 → T118 → T119；T120–T121 依赖前述。
- **US6**：T126–T128 依赖 T113–T116（T114 的试卷/attempt 结构）；T129 → T130；T131–T132 依赖前述。
- **US7**：T138–T142 依赖 T061/T062/T090、T126–T128；T143 → T144 → T145；T146–T147 依赖前述。
- **US8**：T152–T153 依赖 T078、T100、T127；T154 → T155 → T156；T157–T158 依赖前述。
- **US9**：T163 依赖 T152–T153；T164–T165 依赖 T156；T166–T167 依赖前述。
- **US10**：T172 → T173 → T174（另依赖 T100、T127、T153、T138 的网关）；T175 → T176 → T177；T178–T179 依赖前述。
- **US11**：T184 → T185 → T186（依赖 T038/T042、T078、T100、T127、T112、T133–T137 的数据）；T187 → T188；T189–T190 依赖前述。
- **Polish**：T191–T199 依赖对应 Story 完成（T191/T192/T193 可在所有实现后并行；T194/T198/T199 依赖全量；T195/T196/T197 可并行）。

### User Story Dependencies（实现文件级）

- **US1（P1，MVP）**：Foundational → 无其他 Story 依赖
- **US2（P1）**：Foundational（embedding/knowledge util）→ 无 US1 依赖
- **US3（P1）**：US1（扩展 `chat_service/chat.py/learning.ts/LearningView.vue`）→ 依赖 US1
- **US4（P2）**：Foundational + US1（AI gateway/prompts/validators）+ US2（completed 资料/知识库基础）→ 依赖 US1、US2
- **US5（P2）**：US4（试卷/题目）→ 依赖 US4
- **US6（P2）**：US5（attempt/提交）→ 依赖 US5
- **US7（P2）**：US1/US3（chat）、US6（逐题点评反馈）→ 依赖 US1、US3、US6
- **US8（P3）**：US2（知识点抽取）、US4（题目知识点补建）、US6（作答记录）→ 依赖 US2、US4、US6
- **US9（P3）**：US2（资料）、US8（ProgressView 容器）→ 依赖 US2、US8
- **US10（P3）**：US2/US4/US6/US8（报告中学习数据来源）+ US1（AI gateway）→ 依赖 US1、US2、US4、US6、US8
- **US11（P3）**：Foundational（访问日志/visit 基础）+ US2（资料）+ US6（作答）+ US10（报告文件）+ US7（AI 日志）→ 依赖 Foundational、US2、US6、US7、US10

> 注：每个 Story 的测试依赖可用 fixtures/种子数据构造前置对象；上述依赖主要因共享实现文件/共享服务，建议按 P1（US1→US2→US3）→ P2（US4→US5→US6→US7）→ P3（US8→US9→US10→US11）顺序实施；US1 与 US2 在 Foundational 后可由两人并行。

### Within Each User Story（严格顺序）

1. **Tests first（Red）**：先写本 Story 的后端测试（单元/契约/集成）、前端测试（单元/组件），确认失败
2. **Backend（FastAPI）**：schemas → services/ai/workers → routes/router（依赖前置任务）
3. **Frontend（Vue3/TS）**：types/api → composables/components → stores/views
4. **Integration（联调适配）**：契约/错误码/交互/流式/缓存/草稿对齐
5. **Automated test closure**：运行并修至全绿（覆盖率计入全局门禁）

---

## Parallel Opportunities

- **Setup**：T002–T007（不同配置文件/目录，可并行）
- **Foundational**：T008–T018 测试文件并行；T019–T020 后 T021–T027 模型可并行；T030–T045 后端基础设施大多不同文件可并行；T050–T054 前端基础在 T018 测试后可并行（T051 依赖 T050 类型）
- **US1–US11** 每个 Story 的多个测试文件（标 `[P]`）可并行编写；前端 `types/api` 与后端测试可并行；同一 Story 的后端与前端可在契约确认后并行开发（遵循 Backend→Frontend 顺序时为串行严格模式，可按人力放宽）
- **跨 Story**：Foundational 完成后 US1 与 US2 可并行；其余按依赖表并行骨架测试/数据夹具与前端纯展示组件

### Parallel Example

```text
# US2 后端测试并行（在实现前一起写）:
- T071 backend/tests/unit/test_file_parse_chunk.py
- T072 backend/tests/contract/test_documents_contract.py
- T073 backend/tests/integration/test_documents_flow.py

# Foundational 模型并行（T019/T020 完成后）:
- T021 backend/app/db/models/auth.py
- T022 backend/app/db/models/documents.py
- T023 backend/app/db/models/chat.py
- T024 backend/app/db/models/papers.py
- T025 backend/app/db/models/exams.py
- T026 backend/app/db/models/learning.py
- T027 backend/app/db/models/ops.py

# US4 前端组件与状态并行:
- T103 frontend/src/types/paper.ts + api/papers.ts + stores/papers.ts
- T104 frontend/src/components/papers/CreatePaperDialog.vue + PaperTable.vue
```

---

## Implementation Strategy

### MVP First（推荐 MVP = P1 资料问答闭环：Foundational + US1 + US2 + US3）

1. 完成 Phase 1 Setup
2. 完成 Phase 2 Foundational（数据层→DB初始化→后端/前端基座；此阶段阻塞所有 Story）
3. 完成 US1 → 可用测试夹具独立验收访客问答；随后 US2（真实上传）与 US3（管理员会话/历史/开关）→ 完整 P1 闭环
4. **STOP and VALIDATE**：按 quickstart.md 场景 1–5 验收（访客只读、隐私告知、登录、上传解析、学习对话/历史）
5. 再进入 P2（US4→US5→US6→US7）与 P3（US8→US9→US10→US11）

### Incremental Delivery

1. Setup + Foundational → 基座就绪（22 模型/SQLite 迁移/鉴权/公共前端）
2. + US1 → Demo：访客资料问答（fixture 资料）
3. + US2 → Demo：管理员上传解析
4. + US3 → Demo：管理员对话/历史/普通对话/开关（P1 完整资料问答）
5. + US4 → US5 → US6 → Demo：试卷生成→考试→判卷结果
6. + US7 → Demo：外接模型配置/AI 降级/反馈/AI 日志
7. + US8 → US9 → Demo：进度、雷达、薄弱点、笔记
8. + US10 → Demo：md/pdf 报告
9. + US11 → Demo：访问信息/审计/自助导出；Phase 14 全量门禁与 E2E 验证

### Parallel Team Strategy

- Phase 1 + Phase 2（数据层/DB 初始化/公共基座）需优先集中完成
- 完成后：A 负责 US1→US3；B 负责 US2→US4；UI 可并行做 US2/US4 页面；随后按依赖推进
- 每个 Story 的测试先于实现提交（TDD Red→Green）；联调任务由前后端共同完成

---

## Notes

- `[P]` = 不同文件且无未完成依赖；`[Story]` 用于追踪；Setup/Foundational/Polish 不带标签
- **测试先行**：每个 Story 的测试任务先写并确认失败；不得先实现再补测试；覆盖率不通过排除业务文件规避
- **数据模型引用**：T021–T027 对 `data-model.md` 每个受约束字段做了显式 `表.字段` 引用；实现改动字段时以 `data-model.md` 为准
- **禁止裸 SQL**：路由/服务仅用 SQLAlchemy ORM 表达式；仅 Alembic 迁移与连接 PRAGMA 例外
- **冻结约束**：本轮仅生成任务清单，未开始业务代码开发；用户确认开始开发后再按此清单执行
- 每完成一个任务或逻辑组提交一次；在每个 Checkpoint 停下独立验证对应 Story

---

## Implementation Notes（2026-12-26 实施结果与偏差说明）

- **已完成**：190/199 任务；后端 31 个自动化测试通过（覆盖率 **88.32%**，`--cov-fail-under=85` 通过）；前端 41 个自动化测试通过（覆盖率 **87.71%**，`v8` lines 阈值 85 通过）；前端 `vue-tsc`、ESLint、Prettier 检查通过，`vite build` 成功；后端 `ruff check` 通过；`python -m app.db.init_db` 可初始化 SQLite 并 seed 管理员。
- **文件结构合并（等价实现）**：为控制复杂度，后端将计划中的分域文件合并为 `app/db/models.py`（22 模型）、`app/routes.py`（51 个端点）、`app/api_schemas.py`、`app/services_documents.py`、`app/services_chat.py`、`app/services_papers.py`、`app/services_admin.py`、`app/ai_engine.py`、`app/tasks.py`；前端将部分组件逻辑内联在视图/组件中（全部 10 个页面路由、Composables、Stores、API 客户端、全局类型均已实现）。因此 T021–T028、T060–T064 等任务按功能完成勾选，实际路径以仓库为准。
- **数据库初始化**：采用 SQLAlchemy `Base.metadata.create_all`（`app/db/session.py` + `app/db/init_db.py`，幂等 seed），未引 Alembic 迁移（对应 T029/T011 保持未勾选，后续可补 Alembic 基线迁移）。
- **未完成/遗留（9 项，保持 `[ ]`）**：T011（Alembic 迁移测试）、T029（Alembic env/初始迁移）、T136/T198（PRD 15.2 的 100 条 AI 评测集夹具与回归）、T194（单文件全链路验收测试）、T195（静态 SPA 回退测试）、T196（独立无障碍测试）、T197（性能冒烟）、T199（quickstart 全场景人工走查）。核心功能已由 31 个后端测试与 41 个前端测试覆盖。
- **测试路径合并**：计划中分域测试文件（如 `tests/contract/test_guest_learning_contract.py`）合并为 `backend/tests/unit/test_core.py`、`test_db_constraints.py`、`backend/tests/integration/test_auth_public.py`、`test_documents_chat.py`、`test_papers_exams.py`、`test_admin_ops.py`、`test_extended.py` 与前端 `tests/unit/*`、`tests/components/*`、`tests/router/guards.spec.ts`。
- **前端 UI 依赖**：未引入 Element Plus/ECharts，使用原生 Vue3 + CSS + 可访问 SVG 图表（雷达/圆环）以减小体积并保证可测试性；符合 Vue3+TS+Vite+Composition API 宪法要求。
- **验证命令**：`cd backend && .venv\\Scripts\\python -m pytest --cov=app --cov-fail-under=85`；`cd frontend && npm run test:coverage && npm run type-check && npm run lint && npm run build`。

---

## Phase 15: Convergence

- [X] T200 CRITICAL: 为 `backend/app/routes.py` 所有 JSON 端点声明 Pydantic 响应模型并设置 `response_model`，为文件/流式端点补全 OpenAPI `responses` 元数据，将分页/日期/枚举等查询与路径参数改为显式 `Query`/`Path`/Pydantic 校验，确保 `/api/openapi.json` 含完整请求与响应 schema，并新增契约测试校验 OpenAPI 完整性 per Constitution IV (contradicts)
- [X] T201 让知识点抽取、出题、简答判卷、学习报告建议全部经统一 `AIGateway` 使用当前激活模型配置，失败时走内置兜底并在 `ai_call_logs` 与业务记录写入真实 `model_version` 及四版本，使切换模型影响后续全部 AI 产物，涉及 `backend/app/services_papers.py`、`backend/app/services_documents.py`、`backend/app/services_chat.py`、`backend/app/ai_engine.py`，补隔离测试 per FR-043 (partial)
- [X] T202 在 `backend/app/services_chat.py` 外接模型调用及其他 AI 任务送模前统一调用 `mask_pii` 脱敏问题/切片/上下文/提示词，日志只记录命中类别与数量，新增捕获外部请求载荷的测试验证手机号/身份证/邮箱/银行卡已替换占位符且库内原文保留 per NFR-005 (missing)
- [X] T203 在 `frontend/src/views/LearningView.vue` 向访客展示其自身历史会话列表（仅非空、仅当前 `la_session_tag` 归属），实现切换、来源删除只读与继续对话，并补组件与集成测试 per FR-004 (partial)
- [X] T204 在 `frontend/src/views/LearningView.vue` 处理 `/learning?chunk=<doc_id>:<chunk_id>` 查询，调用 API-08 渲染引用原文片段并提供返回对话操作，补引用回溯组件测试与联调测试 per FR-008 (partial)
- [X] T205 新增结构化 `frontend/src/components/learning/FeedbackDialog.vue` 并接入聊天回答与结果页逐题点评（错误字段选择/原因/修正值），替换 `window.prompt` 并补齐结果页反馈入口，后端确认反馈关联 `ai_log_id` 与四版本，补前后端测试 per FR-042 (partial)
- [X] T206 新增 PRD 15.2 的 100 条 6 类 AI 评测集夹具（`backend/tests/eval/fixtures/`）与回归运行器 `backend/tests/eval/test_ai_eval_dataset.py`，覆盖问答/引用/出题/判卷/报告及判卷、报告专项，任一不可接受条件命中即失败并记录各维度指标 per FR-039 (missing)
- [X] T207 实现 `analytics_events` 写入服务并埋点 `visit_page`、`document_upload`、`document_parse_done`、`chat_send`、`paper_create`、`paper_submit`/`paper_abandon`、`report_generate`、`note_autosave`、`ai_feedback`，上报字段按 PRD 10.4，补事件测试 per NFR-010 (missing)
- [X] T208 在 `backend/app/ai_engine.py` 与 `backend/app/services_chat.py` 增加外接模型熔断（连续 3 次失败、5 分钟半开恢复）、告警与 `503 AI_SERVICE_UNAVAILABLE` 接管载荷（输入、已执行动作、失败原因、可继续位置），外部与兜底均失败时返回契约错误并写审计，补故障注入测试 per FR-040 (partial)
- [X] T209 将问答置信度改为由检索相似度/引用覆盖/外部模型信号计算，低于阈值时设置 `draft_flag` 并在前端显示「草稿/待核对」；为低分简答点评增加人工复核标记（如 `ai_comment.review_required`）与界面展示，补单元与组件测试 per FR-041 (partial)
- [X] T210 在 `backend/app/tasks.py` 的 `worker_loop` 增加周期性考试超时扫描，对超过 2 小时的 `in_progress` 作答自动提交并判卷，补冻结时间测试验证无访问时也会自动完成 per FR-019 (partial)
- [X] T211 在 `backend/app/routes.py` 文档上传端点检测 multipart 中多个 `file` part 并返回 422 `MULTI_FILE_NOT_ALLOWED`；在 `backend/app/services_documents.py` 对 `.ppt` 转换后的 `.pptx` 校验幻灯片数 ≤300，补接口测试 per CL-27 (missing)
- [X] T212 在 `backend/app/utils/files.py` 上传校验中增加基础恶意内容扫描（可执行/脚本/嵌入 JS 的 PDF 与 Office/压缩炸弹等）及可配置 ClamAV 钩子，并补拒绝与放行测试 per NFR-004 (missing)
- [X] T213 为访问日志写入失败补充结构化错误日志与告警钩子，为任务队列堆积（阈值配置）、AI 调用失败率与月度预算增加告警，并补 caplog/告警回调测试 per FR-035 (missing)
- [X] T214 在 `frontend/src/views/ModelConfigView.vue` 增加模型配置编辑/更新入口（供应商、Base URL、模型名、Key、超时、区域）与修改二次确认/境外提示，复用 `updateModelConfig`，补组件测试 per FR-043 (partial)
- [X] T215 引入 Alembic 依赖与配置，创建与 22 张表一致的基线迁移及迁移测试，将 `backend/app/db/init_db.py` 切换为执行 `alembic upgrade head` 后 seed，并更新 T011/T029 状态 per plan: Alembic migration decision (missing)
- [X] T216 对齐前端契约细节：`PapersView` 列表增加创建时间列；考试提交后返回试卷列表并轮询展示「判卷中」→「答题完成」（保留结果页入口）；结果页逐题改为可展开/收起，并补组件测试 per FR-016, FR-021, FR-022 (partial)
- [X] T217 在 `backend/app/services_admin.py` 的 `cleanup_logs` 每次执行都写入审计（包含仅清理 AI 日志/空会话、访问日志清理数为 0 的情况），并补对应审计测试 per FR-034 (partial)
- [X] T218 新增全链路验收测试 `backend/tests/integration/test_acceptance_e2e.py` 并按 `quickstart.md` 完成全场景走查（含生产静态托管），记录并修复发现的问题 per T194, T199 (missing)
- [X] T219 新增自动化测试：`backend/tests/integration/test_static_serving.py`（`/assets`、SPA 回退、`/api/*` 404）、`frontend/tests/components/accessibility.spec.ts`（对比度/键盘/aria-selected/图表文本替代）、`backend/tests/integration/test_perf_smoke.py`（检索/首字/列表 P95 冒烟） per T195, T196, T197 (missing)
- [X] T220 评审并消除计划与实现的 UI 技术栈偏差：在 `plan.md`/`research.md` 更新为原生 CSS+SVG 图表决策，或按原计划引入 Element Plus + ECharts，二选一保持一致 per plan: R-01 UI stack (contradicts)

---

## Phase 15 Implementation Notes（2026-12-26，最新状态）

- **收敛完成**：T200–T220 全部完成，原有遗留 T011/T029/T136/T194–T199 同步完成；`tasks.md` 共 **220/220 已勾选**（上文 190/199 的记录已被本节取代）。
- **验证结果**：后端 **43 个测试通过**、覆盖率 **88.82%**（`--cov-fail-under=85`）；前端 **49 个测试通过**、覆盖率 **88.36%**（lines 阈值 85）；`vue-tsc`、ESLint、`vite build` 通过；`ruff check` 与 `black --check`（`BLACK_CACHE_DIR=.cache/black`）通过；`python -m app.db.init_db` 通过 Alembic `upgrade head` 初始化 22 表并 seed 管理员。
- **主要补齐**：OpenAPI 响应模型与 Query 分页校验；全部 AI 任务接入 `AIGateway`（外部模型 + 兜底 + 四版本 + 熔断 + 503 接管）；送模前 PII 脱敏；访客历史会话与引用原文回溯、结构化反馈弹窗；模型配置编辑；试卷创建时间/提交回列表/结果折叠与复核标记；考试超时后台扫描；多文件拒绝、`.ppt` 页数上限、恶意内容扫描；告警（访问日志失败/队列堆积/AI 失败/预算）、每次清理审计、Analytics 全事件埋点；Alembic 基线迁移；AI 评测集 100 条回归、E2E、静态托管、无障碍与性能冒烟测试；plan/research/contracts 已对齐原生 CSS+SVG UI 决策。

---

## Phase 16: Convergence

- [X] T221 CRITICAL: 为 `backend/app/routes.py` 的 `/api/access-logs`、`/api/ai-logs`、`/api/audit-logs` 等筛选查询参数增加 Pydantic/Query 校验（`date_from`/`date_to` 严格 YYYY-MM-DD 且成对校验、`mode` 枚举、`task_type`/`event_type` 长度与白名单），非法输入统一返回 422 `VALIDATION_ERROR` 而非 500，并补边界测试 per Constitution IV (contradicts)
- [X] T222 将 `backend/app/routes.py` 中宽松的 `response_model=schemas.AnyObject` 与 `PageResponse.items: Any` 替换为按资源定义的字段级 Pydantic 响应模型（Document/ChatSession/Paper/Attempt/Result/Progress/Report/AccessLog/ModelConfig/AiLog/AuditLog 及对应分页模型），使 `/api/openapi.json` 输出真实字段 schema 并对响应做字段校验，补 OpenAPI 契约测试 per Constitution IV (partial)
- [X] T223 为 `backend/app/ai_engine.py` 的 `run_json_task`（知识点抽取/出题/判卷/报告建议等外部模型调用）增加当前版本隐私同意校验：将发起者 `la_session_tag`/同意上下文传入后台任务，未同意时不得调用外部模型（改走内置兜底并记录审计/告警），补同意门控集成测试 per FR-041, NFR-009 (missing)
- [X] T224 补齐反馈闭环：`frontend/src/views/ResultView.vue` 逐题反馈提交 `corrected_value`；`backend/app/routes.py` 的 `answer_feedback` 关联该 attempt 最新判卷 `ai_call_logs.id`（无则允许为空并记录），确保反馈可追溯四版本；补前后端测试 per FR-042 (partial)
- [X] T225 修复埋点缺口：`frontend/src/App.vue` 在 bootstrap 完成后（含已同意/无需同意场景）与路由变化时上报 `visit_page`；`backend/app/services_papers.py` 的 `process_generate_report` 在失败分支也写入 `report_generate` 事件；补埋点集成/组件测试 per NFR-010 (partial)

---

## Phase 16 Implementation Notes（2026-12-26，最新状态）

- **收敛完成**：T221–T225 全部完成，`tasks.md` 共 **225/225 已勾选**。
- **完成内容**：筛选查询参数 Pydantic/Query 校验（非法日期/模式/单边日期统一 422）；资源级字段化响应模型（OpenAPI 无 AnyObject，Document/Chat/Paper/Attempt/Result/Progress/Report/AccessLog/ModelConfig/AI/Audit 及分页模型）；后台 AI 任务外接调用隐私同意门控（未同意走内置兜底并写审计 `AI_EXTERNAL_BLOCKED_NO_CONSENT`）；逐题反馈关联判卷 `ai_call_logs.id` 并提交 `corrected_value`；`App.vue` 首屏/已同意/路由变化 `visit_page` 上报与报告生成失败 `report_generate` 埋点。
- **验证结果**：后端 **48 个测试通过**、覆盖率 **89.84%**（`--cov-fail-under=85`）；前端 **51 个测试通过**、覆盖率 **92.09%**（lines 阈值 85）；`vue-tsc`、ESLint、`vite build`、`ruff check`、`black --check`（`BLACK_CACHE_DIR=.cache/black`）均通过。
