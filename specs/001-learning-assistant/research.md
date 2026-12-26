# Phase 0 Research: 学习助手技术决策

**Feature**: `001-learning-assistant` | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md)
**说明**：规格与宪法已消除阻塞性歧义，本文件记录技术选型的 Decision / Rationale / Alternatives，供 Phase 1 设计与实现阶段直接引用。

## R-01 前端工程与组件生态

- **Decision**（T220 对齐后定稿）: Vue 3.5 + TypeScript 5.x + Vite 6；Vue Router 4；Pinia（setup store）；API 使用自研 `fetch` 封装（不引 Axios）；UI 与图表采用原生 CSS + 可访问 SVG 组件（雷达/圆环），不引入 Element Plus/ECharts；测试用 Vitest + Vue Test Utils + jsdom + `@vitest/coverage-v8`；ESLint 9 flat config + Prettier + eslint-plugin-vue；`vue-tsc --noEmit` 做类型检查。
- **Rationale**: 满足宪法原则 III（Vue3 + TS + Vite + Composition API）；原生组件 + SVG 图表体积小、离线可运行、无第三方 UI 版本/样式耦合，且天然可写 aria/文本替代与单元测试；`fetch` 封装可直接处理 SSE（POST + ReadableStream）与统一错误信封，避免 Axios 对流式响应的额外适配。
- **Alternatives considered**: Element Plus + ECharts（组件齐全，但增加体积/主题覆盖/Canvas 测试成本，最终未采用）；手写全部 UI（已控制为精简原生组件，表单/弹窗/图表规模可控）；Axios（对 POST SSE 支持弱，仍需原生 fetch）。

## R-02 后端运行时与框架

- **Decision**: Python 3.12 + FastAPI 0.115+ + Uvicorn + Pydantic v2 + pydantic-settings；`uvicorn app.main:app` 单进程运行；`multipart` 用 python-multipart；HTTP 客户端用 httpx。
- **Rationale**: 宪法原则 I 强制 FastAPI；Pydantic v2 同时承担请求校验、响应序列化与 JSON 字段校验（宪法原则 IV）；`pydantic-settings` 集中环境配置与 fail-fast 校验。
- **Alternatives considered**: Flask/Django（宪法禁止）；Litestar（团队/生态不匹配）；多进程 gunicorn（SQLite + 进程内任务队列不适用，个人工具单进程足够）。

## R-03 数据层：SQLAlchemy 2.0 + SQLite

- **Decision**: SQLAlchemy 2.0 声明式映射（`DeclarativeBase` + `Mapped`/`mapped_column`）+ `sqlite+aiosqlite` 异步引擎 + `AsyncSession`；Alembic 管理迁移（`op.create_table` 等 ORM/迁移 API）；连接事件中仅设置 `PRAGMA foreign_keys=ON / journal_mode=WAL / busy_timeout=5000`；禁止在路由/服务中写裸 SQL；JSON 字段用 `JSON`，枚举用 `Enum(native_enum=False)` + `CheckConstraint`；敏感字段用 `EncryptedString` TypeDecorator（`ENCRYPTION_KEY`）；部分唯一索引用 `Index(..., unique=True, sqlite_where=text(...))`。
- **Rationale**: 宪法原则 II 强制 SQLAlchemy + SQLite；异步引擎契合 FastAPI 异步路由、SSE 与后台 Worker；WAL + 条件更新（`UPDATE ... WHERE id=? AND status=?` 校验 rowcount）满足并发幂等；个人规模（≤200 文档）无需外部数据库/Redis/向量库。
- **Alternatives considered**: 同步 SQLAlchemy（在线程池中混用异步 AI/SSE 易阻塞，复杂度更高）；Tortoise/SQLModel（偏离宪法）；PostgreSQL/pgvector（违背 SQLite 约束）。

## R-04 认证、会话与访客身份

- **Decision**: 管理员登录签发 32 字节 urlsafe 不透明 Token；`admin_sessions` 存 `token_hash=SHA-256(token)`、固定 24h 过期、支持登出吊销；前端存 `sessionStorage["la_admin_token"]`，请求头 `Authorization: Bearer`；访客/所有访问者使用 `la_session_tag` HttpOnly Cookie（UUID v4、SameSite=Lax、24h、生产 Secure）；访客会话 `owner_key=SHA-256(session_tag)`，管理员会话 `owner_key=admin:{admin_id}`；401（无效/过期 Token）与 403（无凭证访客请求管理接口）按规格 CL-23 区分。
- **Rationale**: 不透明 Token 可吊销、实现简单、无 JWT 密钥轮换负担；SHA-256 存哈希确保数据库泄露不可直接复用；Cookie 提供匿名访客归属与隐私同意关联。
- **Alternatives considered**: JWT（无法即时吊销，需额外黑名单）；Cookie 会话管理端 Token（与规格的 Bearer/sessionStorage 约定不符，且 CSRF 面更大）。

## R-05 AI 网关与可插拔模型协议

- **Decision**: 统一 `AIGateway` 接口，适配器实现：
  1. `OpenAICompatibleProvider`：`POST {base_url}/chat/completions`（httpx 异步；支持 `stream=true` 解析 SSE 增量；从响应解析 usage）；`provider/region/base_url/model_name/api_key/timeout_s` 来自 `model_configs`（激活行）。
  2. `BuiltinFallbackProvider`：离线确定性兜底（不依赖外部服务）：问答返回检索片段摘录+引用+「已降级」；出题用句段模板生成；判卷按要点关键词命中；报告用指标模板生成；标记 `fallback_used=true`、`model_version="builtin:fallback:local"`。
  3. 测试用 `FakeGateway`（通过依赖注入覆盖，可编排超时/401/503/非法 JSON/低置信/注入样本）。
  四版本：`model_version="{provider}:{model_name}:{config_id}"`（兜底 `builtin:fallback:local`）；`prompt_version`/`rule_version` 读配置；`knowledge_version="k-{YYYYMMDDHHmmss}-{4位批次}"`。输出经 Pydantic 契约校验；失败/超时/熔断（3 次连续失败、5 分钟半开恢复）后切兜底；仍失败返回 503 `AI_SERVICE_UNAVAILABLE` + 接管上下文。
- **Rationale**: OpenAI 兼容协议是行业事实标准，便于接国内/本地模型（Ollama、vLLM、各家兼容网关）；可插拔配置满足 FR-043；内置确定性兜底保证外部不可用时核心流程仍可用且可测试；四版本落库满足可追溯。
- **Alternatives considered**: 为每个供应商写专用适配器（成本高、易锁死）；只用本地 Ollama（部署门槛高，不满足“可插拔外接 API”）；不做兜底（与实际模型不可用场景冲突）。

## R-06 Embedding 与检索

- **Decision**: `HashingEmbedding`（离线、确定性）：文本按空白/标点切词，使用 `blake2b` 将 token 映射到 256 维并加符号位、L2 归一化，输出 `float32` 小端字节存入 `chunks.embedding`；`embedding_model="hashing-v1"`；生产可配置外部 embedding（新切片使用新模型）。检索：按 `document_id` + `status=completed` 过滤 chunks，用 numpy 计算余弦相似度取 Top-K=5；embedding 缺失或服务不可用 → 关键词/词项重叠检索降级并标 `fallback_used=true`、回答标注「已降级为关键词检索」。
- **Rationale**: 默认零依赖、离线可用、测试可复现（同文本同向量）；SQLite 存 BLOB 无需扩展；个人规模文档切片数可内存计算；保留外部 embedding 升级路径。
- **Alternatives considered**: sqlite-vec/FAISS（增加二进制/平台依赖）；仅关键词检索（召回质量差，PRD 方案 A 要求向量检索）；外接 embedding API 为默认（离线/合规/成本风险）。

## R-07 文档解析与切片

- **Decision**:
  - PDF：PyMuPDF（`fitz`）读取；先检查页数（≤300）与加密（`is_encrypted`→`PARSE_ENCRYPTED`），逐页提取文本，空文本→`PARSE_NO_TEXT`，损坏→`PARSE_CORRUPTED`。
  - PPTX：python-pptx 读取每页形状文本；PPT（旧格式）：LibreOffice headless（`soffice --headless --convert-to pptx`）转换后用 python-pptx 解析；`soffice` 不可用或转换失败→`PARSE_FAILED` 并写明原因。
  - Markdown：UTF-8 解码（去 BOM），非法编码→422 `FILE_TYPE_NOT_ALLOWED`。
  - 切片：按标题/空行/段落切分，合并至 500–1000 字（`CHUNK_SIZE_MIN/MAX`），超长段落按句子标点切分；`page_or_section`：PDF `p{起页}` 或 `p{起}-{止}`、PPT `slide {n}`、MD `section: {标题路径}` 或 `paragraph:{n}`；chunk_index 顺序递增；解析批次生成 `knowledge_version`。
  - 解析超时 600s（`PARSE_TIMEOUT_SECONDS`），超时→`PARSE_TIMEOUT`；任务幂等键 `parse:{doc_id}`。
- **Rationale**: PyMuPDF 对中文 PDF 文本/页数/加密判断成熟；python-pptx 是 Python 生态标准；`.ppt` 兼容需 LibreOffice（文档化部署依赖，测试用假解析器/样例文件覆盖）；切片与定位字符串符合规格的数据契约。
- **Alternatives considered**: pdfplumber（速度慢）；unstructured（依赖重、体积大）；不处理 `.ppt`（违背 FR-011/A4）；OCR（明确不在本期范围）。

## R-08 异步任务与 Worker

- **Decision**: `task_jobs` 表持久化（`idempotency_key UNIQUE`、`status`、`attempts/max_attempts`、`available_at`、`payload`）；`TaskDispatcher` 在 `TASK_RUN_MODE=async` 时入队到进程内 `asyncio.Queue`，由 lifespan 启动的 Worker 协程消费（并发 2，轮询 DB 待办）；启动时恢复 `pending`，`running` 超 10 分钟标 `failed`；`TASK_RUN_MODE=sync` 用于测试同步执行；`cleanup_logs` 周期任务（清理访问日志 90 天、AI 日志 180 天、超 24h 空会话）随 Worker 周期运行；队列堆积（≥20 或最老 pending >5 分钟）写告警日志。
- **Rationale**: 不引入 Redis/Celery 等外部组件，符合个人工具与 SQLite 部署；任务状态在界面可查、失败原因可展示、重试可控；sync 模式利于测试确定性。
- **Alternatives considered**: Celery/RQ（需 Redis/额外进程，部署重）；FastAPI BackgroundTasks（无持久化/恢复/幂等）；同步执行（长任务阻塞请求，不满足 PRD 异步要求）。

## R-09 报告文件生成（Markdown / PDF）

- **Decision**: `summary_json` 用 Pydantic 固定模型；Markdown 由 Jinja2/字符串模板从 `summary_json` 渲染；PDF 用 ReportLab Platypus 渲染（内置 `UnicodeCIDFont("STSong-Light")` 支持中文），输出到 `REPORT_DIR/{report_id}/`；文件命名 `学习报告_{YYYYMMDD}_{YYYYMMDD}_v{version}.{md|pdf}`；PDF 渲染失败标 `generation_failed` + `PDF_RENDER_FAILED`，md 成功仍可预览/下载。
- **Rationale**: ReportLab 纯 Python、中文 CID 字体无需系统字体依赖；与纯文本渲染分离，便于降级；满足 FR-032 双格式与 EX-16。
- **Alternatives considered**: WeasyPrint（依赖系统 GTK/Pango，Windows 部署不稳）；Pandoc/wkhtmltopdf（外部二进制依赖）；仅提供 md（违背 FR-032）。

## R-10 文件校验与存储

- **Decision**: 上传单文件 multipart `file`；流式读取并累计字节（>50MB→413），按扩展名小写白名单 + MIME 映射 + 魔数（PDF `%PDF-`、PPTX `PK`、PPT OLE `D0CF11E0`）+ MD UTF-8 校验；PDF 页数 / PPT 幻灯片数 >300→422；文件保存到 `UPLOAD_DIR/{doc_id}/{sanitized_name}`（重命名去除路径分隔符/控制字符，仅保留安全字符）；软删除保留 `documents` 行，物理删除 chunks/notes；原文件不通过静态目录暴露，导出时服务端读取打包。
- **Rationale**: 满足 CL-27 与 NFR-004，防止路径穿越/可执行写入；DB 只保存相对路径。
- **Alternatives considered**: 存储到数据库 BLOB（SQLite 体积膨胀、备份慢）；允许任意文件名（路径穿越风险）；前端校验为主（不可信）。

## R-11 错误处理、响应与可观测性

- **Decision**: 全局异常处理器：`DomainError(code, http_status, message, details)` → 规格错误信封；Pydantic `RequestValidationError` → 422 `VALIDATION_ERROR`（details 含字段错误）；未捕获异常 → 500 `INTERNAL_ERROR`（不泄露堆栈，记录 request_id）；`RequestIDMiddleware` 生成/透传 `X-Request-ID` 并写响应头；访问日志与业务审计分离；结构化日志（stdlib `logging` + JSON formatter 或 structlog，建议后者可选，最小可用为 JSON formatter）；成功响应不额外包 `data`，直接返回资源或 `Page[T]`（与规格一致）。
- **Rationale**: 宪法原则 IV 要求统一错误与校验；集中处理避免路由重复 try/except；Request-ID 便于问题追踪与前端展示。
- **Alternatives considered**: 每个路由手写错误返回（不一致）；统一包 `{code, data, message}` 成功信封（与已澄清的 API 契约不兼容，会增加联调成本）。

## R-12 配置管理与启动校验

- **Decision**: `pydantic-settings` `Settings` 从环境变量 / `.env` 读取规格第 8 节全部配置项；生产必需项（`ENCRYPTION_KEY`、`ADMIN_INITIAL_PASSWORD`、`DATABASE_URL`）缺失时启动即失败；启动时创建 `data/` 目录；`admin_accounts` 为空时用 `ADMIN_USERNAME`/`ADMIN_INITIAL_PASSWORD`（加盐哈希）seed；`.env.example` 提供开发示例（非真实密钥）。
- **Rationale**: fail-fast 避免带默认弱密钥上线；集中配置便于测试覆盖与口径校准（CL-42/44）。
- **Alternatives considered**: 代码内硬编码默认值（不可安全部署）；运行时懒加载（错误延迟暴露）。

## R-13 测试策略与夹具

- **Decision**:
  - 后端：pytest + pytest-asyncio + httpx `AsyncClient(ASGITransport)`；临时 SQLite 文件（每个测试 session 建库/迁移，用例间事务回滚或重建）；`TASK_RUN_MODE=sync`；`FakeGateway` 覆盖 AI 各任务；`HashingEmbedding` 默认；`freezegun`/time-machine 冻结并推进时间（90/180 天清理、2h 超时）；覆盖率 `pytest --cov=app --cov-fail-under=85`。
  - 前端：Vitest + Vue Test Utils + jsdom；`vi.useFakeTimers()` 驱动轮询退避、笔记 1500ms 防抖；mock `fetch` 与 SSE 流（ReadableStream 夹具）；localStorage/sessionStorage 清理；覆盖率 85% thresholds。
  - 用例映射：FR-001~043、EX-01~18、CL-01~44、PRD TC-01~55、15.2 评测集（100 条 + 判卷/报告专项）在测试名/注释中标注编号。
- **Rationale**: 宪法原则 V 强制单元 + 集成测试与 ≥85%；同步任务、假网关、确定性 embedding、冻结时间让异步/时间相关用例稳定可复现。
- **Alternatives considered**: 依赖真实外接模型跑 CI（不稳定/成本高）；只写端到端（慢、难定位）；跳过前端覆盖率（违反宪法）。

## R-14 前后端分离与静态资源

- **Decision**: 开发态：`npm run dev`（5173）通过 Vite `server.proxy` 将 `/api` 代理到 `http://127.0.0.1:8000`，同源访问、Cookie 正常；生产态：`npm run build` 产出 `frontend/dist`，由 FastAPI 挂载：`/assets/*` 静态文件、非 `/api` 的 GET 路由回退 `index.html`（SPA），`/api/*` 未匹配返回 JSON 404 信封，`/docs` `/redoc` `/api/openapi.json` 保留；上传文件与报告目录不挂静态，报告经 API 预览/下载；生产推荐 Nginx 反代时同样保持该路径优先级。
- **Rationale**: 满足前后端分离与本地一体化部署；避免 CORS/Cookie 复杂性；保证 API 404 与 SPA 路由不冲突。
- **Alternatives considered**: 前后端独立域名 + CORS（可用但需处理 credentials/代理头）；把上传目录静态暴露（隐私泄露风险）。

## R-15 待定项处置（非阻塞）

- **Decision**: 按规格 CL-44 / OPEN-01–07：预算告警默认 0（未启用）、境外模型默认禁用、法务时限默认 30 天并注明待确认、未成年人声明写入隐私告知、所有估算阈值走配置；题目难度分布由出题 Prompt 负责（不设硬比例，UI 只展示 AI 返回的难度标签）；外部 embedding 协议复用 OpenAI 兼容 embeddings 或本地实现（实现为可选扩展，默认 hashing）。
- **Rationale**: 不阻塞开发与验收；避免为未确认的法务/运营项引入臆造约束。
