# Implementation Plan: 学习助手（Learning Assistant）

**Branch**: `001-learning-assistant` | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md)

**Note**: 本文件由 `/speckit.plan` 生成并填充；Phase 0/1 产物见 [research.md](./research.md)、[data-model.md](./data-model.md)、[contracts/api.md](./contracts/api.md)、[contracts/frontend.md](./contracts/frontend.md)、[quickstart.md](./quickstart.md)。

## Summary

基于 PRD v1.1 与已澄清规格（FR-001~043、NFR-001~010、51 个 API、22 张表），构建前后端分离的个人学习助手：管理员上传 PDF/PPT/Markdown 资料 → 异步解析切片与向量化 → 基于选中资料的 RAG 问答与引用溯源 → 按自定义题数/题型生成试卷 → 考试、判卷与逐题点评 → 进度看板（5 卡片、雷达图、薄弱点）与笔记自动保存 → 自定义日期范围学习报告（md/pdf）→ 访问信息与模型配置 → 数据导出与留存清理。前端 Vue 3 + TypeScript + Vite + Pinia + 原生 CSS + 可访问 SVG 图表（T220 对齐：不引入 Element Plus/ECharts）；后端 FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async, SQLite/aiosqlite) + Alembic；全部持久化经 SQLAlchemy ORM，禁止裸 SQL；AI 采用可插拔 OpenAI 兼容外部模型 + 内置确定性兜底；异步任务用 `task_jobs` 表 + 进程内 asyncio Worker；单进程可本地运行，开发态 Vite 代理 `/api`，生产态 FastAPI 托管构建后的 SPA 静态资源。

## Technical Context

**Language/Version**: Python 3.12+；TypeScript 5.x + Node.js 20 LTS；Vue 3.5 / Vite 6

**Primary Dependencies**:
- 后端：FastAPI 0.115+、Pydantic v2 + pydantic-settings、SQLAlchemy 2.0（async + `aiosqlite`）、Alembic、uvicorn、httpx、python-multipart、PyMuPDF（`fitz`）、python-pptx、ReportLab（CJK CID 字体 `STSong-Light`）、cryptography、numpy；开发/测试：pytest、pytest-asyncio、pytest-cov、ruff、black。可选系统依赖：LibreOffice `soffice`（仅 `.ppt` 旧格式转换）。
- 前端：vue 3.5、vue-router 4、pinia、vite 6、typescript、vue-tsc；图表与 UI 采用原生 CSS + 可访问 SVG 组件（T220 对齐，不引入 Element Plus/ECharts）；测试/质量：vitest、@vue/test-utils、jsdom、@vitest/coverage-v8、eslint 9（flat config）+ eslint-plugin-vue + prettier。

**Storage**: SQLite（WAL、`foreign_keys=ON`、`busy_timeout=5000`）经 SQLAlchemy ORM 访问，Alembic 管理迁移；文件存储在 `data/uploads/{doc_id}/{sanitized_name}` 与 `data/reports/{report_id}/`；不使用外部数据库/Redis/向量库。

**Testing**: 后端 pytest + pytest-asyncio + httpx `AsyncClient(ASGITransport)` + 临时 SQLite 文件 + `TASK_RUN_MODE=sync` + `FakeGateway`/`HashingEmbedding`/冻结时间；前端 Vitest + Vue Test Utils + jsdom + mock fetch/SSE + fake timers；前后端行覆盖率分别 ≥85%（CI 门禁）。

**Target Platform**: 现代浏览器 Chrome/Edge 最近 2 个主版本；服务端单进程部署于 Windows/macOS/Linux（本机或单机服务器）。

**Project Type**: Web application（frontend + backend 分离，单仓库双工程）。

**Performance Goals**: 首屏加载 ≤2s；50MB 上传提交 ≤10s；100 页 PDF 解析 P95 ≤5 分钟；检索 P95 ≤1s；问答首字 P95 ≤3s / 完整 P95 ≤15s；50 题试卷生成 P95 ≤3 分钟；判卷 P95 ≤2 分钟；报告生成 P95 ≤3 分钟。

**Constraints**: 资料 ≤200 份、单份 ≤50MB/≤300 页、并发在线访客 ≤20、单会话 ≤200 轮；异步任务幂等且可重试；越权统一 403、过期 Token 401；API Key 与原始 IP 加密且不出现在响应/日志/导出；PII 送模/展示引用/报告/导出文本脱敏；境外模型默认禁用；无障碍对比度 ≥4.5:1、选中态非仅颜色；自动化覆盖率 ≥85%。

**Scale/Scope**: 单管理员 + 访客；10 个前端页面路由、51 个 API（API-01–51）、22 张 SQLite 表、4 类状态机（资料/试卷+作答/报告/任务）。

**未知项**：无未决澄清项（0 项阻塞性澄清）；实现层非阻塞决策（外接模型协议细节、内置兜底实现、外部 embedding、预算阈值、法务时限）已在 [research.md](./research.md) R-05/R-06/R-15 定稿。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 宪法原则/门禁 | 要求 | 本方案落点 | 预检结果 | Phase 1 后复检 |
|---------------|------|------------|----------|----------------|
| I. FastAPI-Backed Service | 后端 HTTP 仅 FastAPI | 所有路由 `app/api/routes/*.py` 用 FastAPI APIRouter；不引 Flask/Django | ✅ PASS | ✅ PASS |
| II. SQLAlchemy ORM over SQLite | 全部持久化经 SQLAlchemy ORM + SQLite；业务代码无裸 SQL | 22 个 ORM 模型 + `AsyncSession`；Alembic 迁移；仅连接初始化 PRAGMA 与部分索引 `sqlite_where` 用 SQLAlchemy/driver API（非业务 SQL） | ✅ PASS | ✅ PASS |
| III. Vue3 Composition API + TS Frontend | Vue3+TS+Vite；组件 `<script setup>`；禁 Options API/纯 JS 组件 | `frontend/src/**/*.vue` 全部 `<script setup lang="ts">`；`vue-tsc` 类型检查；ESLint+Prettier | ✅ PASS | ✅ PASS |
| IV. Contract-Safe APIs | 全量 Pydantic 校验 + 统一错误处理 + OpenAPI | 每接口声明请求/响应 Pydantic 模型；`DomainError` 统一信封与错误码；OpenAPI `/api/openapi.json` | ✅ PASS | ✅ PASS |
| V. Test-First with Coverage Gate | 每功能单元+集成测试；覆盖率 ≥85% | 后端/前端测试策略与夹具见下；`pytest --cov-fail-under=85`、Vitest thresholds 85 | ✅ PASS | ✅ PASS |
| Tech Stack / Quality Gates | ESLint+Prettier；ruff+black；lint gate、API gate、test gate、review gate | 前端 ESLint+Prettier；后端 ruff+black；测试与覆盖率门禁；实现阶段按门禁交付 | ✅ PASS | ✅ PASS |

**结论**：无违规项，无需 Complexity Tracking 例外；Phase 1 设计后复检全部通过（0 项 waivers）。

## Project Structure

### Documentation (this feature)

```text
specs/001-learning-assistant/
├── plan.md              # 本文件（技术方案）
├── research.md          # Phase 0：技术决策与备选方案
├── data-model.md        # Phase 1：22 张表、约束、关系、状态机、派生口径
├── quickstart.md        # Phase 1：环境/启动/测试/端到端验证指南
├── contracts/
│   ├── api.md           # 后端 API 契约（API-01–51、错误码、SSE、上传/导出）
│   └── frontend.md      # 前端路由/类型/Store/交互/测试契约
├── checklists/
│   └── requirements.md  # 规格质量检查清单
└── tasks.md             # Phase 2 输出（/speckit.tasks 生成，本命令不创建）
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml               # 依赖、ruff/black/pytest/coverage 配置
├── alembic.ini
├── .env.example
├── alembic/
│   ├── env.py
│   └── versions/                # 初始迁移：22 张表、索引、部分唯一索引
├── app/
│   ├── main.py                  # FastAPI 实例、lifespan、中间件、异常处理、CORS、静态挂载
│   ├── core/
│   │   ├── config.py            # pydantic-settings（spec 配置项契约）
│   │   ├── exceptions.py        # DomainError + 错误码枚举
│   │   ├── security.py          # 密码哈希、Token 生成/SHA-256、加盐校验
│   │   ├── encryption.py        # EncryptedString TypeDecorator（ENCRYPTION_KEY）
│   │   └── logging.py           # 结构化日志、request_id contextvar、告警
│   ├── db/
│   │   ├── base.py              # DeclarativeBase + naming conventions
│   │   ├── session.py           # async engine（aiosqlite）、PRAGMA 事件、AsyncSession 依赖
│   │   ├── seed.py              # 管理员首启 seed
│   │   └── models/              # 22 个 ORM 模型（按领域分文件）
│   ├── schemas/                 # Pydantic 请求/响应/分页/错误信封/枚举/JSON 子结构
│   ├── api/
│   │   ├── router.py            # 汇总 include_router（/api 前缀）
│   │   ├── deps.py              # get_db、get_current_admin、get_principal、require_consent
│   │   └── routes/
│   │       ├── auth.py          # API-01–03
│   │       ├── public.py        # API-04–08、API-06 visit
│   │       ├── chat.py          # API-09–13、API-50（SSE）
│   │       ├── documents.py     # API-15–19
│   │       ├── papers.py        # API-20–23
│   │       ├── attempts.py      # API-14、API-24–29
│   │       ├── progress.py      # API-30–33（概览与笔记）
│   │       ├── reports.py       # API-34–39
│   │       ├── access_logs.py   # API-40
│   │       ├── model_configs.py # API-41–46
│   │       ├── ai_logs.py       # API-47
│   │       ├── audit.py         # API-48–49
│   │       └── export.py        # API-51
│   ├── services/                # 业务逻辑（auth/document/parse/chunk/embedding/knowledge/chat/paper/exam/grading/progress/report/export/model_config/access_log/audit/task/privacy/pii/ip）
│   ├── ai/
│   │   ├── gateway.py           # AIGateway 抽象、熔断/兜底、四版本、审计与日志
│   │   ├── providers/openai_compatible.py
│   │   ├── providers/builtin_fallback.py
│   │   ├── prompts.py           # prompt_version 常量与模板
│   │   ├── output_validators.py # 出题/判卷/问答输出 Pydantic 校验
│   │   └── retrieval.py         # 余弦 Top-K + 关键词降级
│   ├── workers/
│   │   ├── queue.py             # TaskDispatcher（async/sync 双模式）、幂等入队
│   │   ├── handlers.py          # parse/extract/generate/grade/report/cleanup 处理器
│   │   └── runner.py            # lifespan 启停、恢复 pending、周期 cleanup、堆积告警
│   ├── middleware/request_id.py
│   └── utils/                   # time(Asia/Shanghai)、ip 脱敏、files、pagination、archive(zip)、pdf_report
├── data/                        # 运行时目录（gitignore）：learning_assistant.db、uploads/、reports/
└── tests/
    ├── conftest.py              # 临时 SQLite + 迁移、AsyncClient、fixtures、FakeGateway、冻结时间
    ├── unit/                    # 纯函数：评分公式、归一化、指标、PII/掩码、脱敏、解析校验、状态机
    ├── integration/             # API + 真实 SQLite 事务：权限、上传解析、对话、试卷、考试、进度、报告、导出、清理
    └── contract/                # API 契约/OpenAPI 字段/错误码/SSE/事件映射

frontend/
├── package.json
├── vite.config.ts               # 代理 /api → 127.0.0.1:8000、@ 别名、构建 dist
├── tsconfig.json / tsconfig.app.json / tsconfig.node.json
├── eslint.config.js / .prettierrc.json
├── index.html
├── src/
│   ├── main.ts / App.vue
│   ├── router/                  # index.ts、routes.ts、guards.ts
│   ├── stores/                  # auth、app、learning、documents、papers、exam、progress、reports、accessLogs、modelConfigs
│   ├── api/                     # client.ts（fetch 封装/401/Blob）、各域接口模块
│   ├── types/                   # enums、api、models、chat、paper、progress、report、export
│   ├── composables/             # usePolling、useNoteAutosave、useExamDraft、useExamTimer、useSseChat、usePagination、usePrivacyConsent、useConfirm
│   ├── components/              # common/、learning/、documents/、papers/、progress/、reports/
│   ├── views/                   # Login、Learning、Documents、Papers、Exam、Result、Progress、Reports、AccessLogs、ModelConfig
│   ├── styles/                  # tokens.css、element-overrides.css、base.css
│   └── utils/                   # datetime、format、storage、error、copy
└── tests/
    ├── setup.ts
    ├── unit/                    # client、stores、composables、utils
    ├── components/              # 组件交互与可访问性
    └── router/                  # 守卫与重定向

data/（运行期，gitignore）        # 或在 backend/data；由 UPLOAD_DIR/REPORT_DIR/DATABASE_URL 决定
```

**Structure Decision**: 采用前后端分离的 Web 应用双工程结构（`backend/` + `frontend/`），根目录仅保留 Spec Kit 配置与 `specs/`；运行数据落在 `backend/data/`（可配置），不提交仓库。前后端通过 `/api` 契约解耦；生产态由 FastAPI 托管 `frontend/dist`（也可由 Nginx 托管静态并反代 `/api`）。不引入 Repository 抽象层，服务层直接使用 SQLAlchemy `AsyncSession`，避免过度设计。

---

## 架构总览

```text
Browser (Vue3 + TS + Vite + Pinia + 原生 CSS + 可访问 SVG 图表)
  │  fetch /api/*  (Bearer Token / la_session_tag Cookie) ；SSE over fetch
  ▼
FastAPI (app/main.py)
  ├─ RequestIDMiddleware → CORS → 异常处理器（统一错误信封）
  ├─ API 路由（auth/public/chat/documents/papers/attempts/progress/reports/access_logs/model_configs/ai_logs/audit/export）
  ├─ 依赖：AsyncSession（SQLAlchemy 2.0 + aiosqlite）、get_principal、require_admin、consent 校验
  ├─ 服务层（业务规则/状态机/指标/脱敏/审计）
  ├─ AI Gateway（OpenAI 兼容外接 ⇄ 内置确定性兜底；输出契约校验；四版本；熔断）
  ├─ Worker（asyncio Queue + task_jobs 持久化；parse/extract/generate/grade/report/cleanup）
  ├─ 文件存储：UPLOAD_DIR（私有）、REPORT_DIR（私有，经 API 预览/下载）
  └─ 静态资源：生产托管 frontend/dist（/assets + SPA fallback）；/api 未匹配返回 JSON 404
  ▼
SQLite (WAL, FK ON) ← Alembic 迁移；22 张表（见 data-model.md）
```

---

## 前端技术方案（Vue3 + TypeScript + Vite）

**统一目录与分层**：见上结构；`views`（页面编排）→ `components`（展示/交互）→ `stores`（状态）→ `api`（HTTP）→ `types`（全局类型）；`composables` 承载轮询/自动保存/草稿/SSE 等可复用逻辑；`utils` 放纯函数与文案。详细契约见 [contracts/frontend.md](./contracts/frontend.md)。

**组件规范（Composition API）**
- 全部 `.vue` 使用 `<script setup lang="ts">`；禁止 Options API 与 `.js/.jsx` 组件。
- `defineProps<Props>()` + `withDefaults`、`defineEmits<{...}>()`；禁止 `any`；复杂 DTO 从 `types/` 导入，不在组件内重复定义。
- `views` 只做路由参数解析、生命周期编排与组件组合；业务状态与请求在 store/composable；纯展示组件通过 props/emits 通信用。
- 采用 `<style scoped>` + CSS 变量设计令牌；通用控件由原生 HTML/Vue 组件实现并统一 token 风格；金色选中态需同时提供勾选图标与 `aria-selected`，对比度 ≥4.5:1。
- 可访问性：弹窗焦点陷阱/`aria-modal`；键盘可达；图表（雷达/圆环）提供文本替代（`aria-label` + 隐藏表格/列表）；加载态 `aria-busy`；表单项错误 `aria-describedby`。

**路由配置**：`router/routes.ts` 定义 10 条业务路由 + 兜底重定向；`meta: { requiresAdmin, title }`；`router/guards.ts` 统一守卫（无 Token 的 `requiresAdmin` 路由 → `/login?redirect=<fullPath>`；有 Token 首次进入调 `GET /api/auth/me` 恢复身份，401 由 API client 统一清 Token 并回登录）；视图懒加载 `() => import('@/views/XxxView.vue')`；导航由 `auth.isAdmin` 控制（访客仅「学习」）。`/login` 已登录自动跳 `/learning`；未匹配路径重定向 `/learning` 并提示「页面不存在」。

**全局 TS 类型定义（`src/types/`）**
- `enums.ts`：与后端一致的字符串联合类型 + 中文映射常量（`DocumentStatus`、`PaperStatus`、`AttemptStatus`、`QuestionType`、`Difficulty`、`ReportStatus`、`ModelRegion`、`KnowledgeLevel`、`NoteSaveStatus` 等）。
- `api.ts`：`PageResult<T>`、`ErrorEnvelope`、`ApiError`、`SseEventMap`；`models.ts` 及各域类型与 `contracts/api.md` 的 DTO 字段一一对应（`snake_case` 原样透传，不做隐式重命名）。
- 所有 `api/*.ts` 导出请求/响应类型；组件/store 不另写近似类型；后端枚举值以 `enums.ts` 常量为唯一来源。

**状态管理（Pinia setup store）**
- 每个领域一个 store（`auth/app/learning/documents/papers/exam/progress/reports/accessLogs/modelConfigs`），使用 `defineStore('domain', () => { ... })` 写法；state 用 `ref`，getter 用 `computed`，action 调 `api/` 模块。
- 服务端数据保持服务端形态；组件仅通过 store action 更新；编辑态（笔记、考试作答）用本地 ref + localStorage 草稿，保存/提交成功后回写。轮询由 `usePolling` 管理，`onUnmounted` 自动停止。
- 关键 store 状态/actions 与交互契约见 [contracts/frontend.md](./contracts/frontend.md) §4/§7；本地存储键固定：`la_admin_token`（sessionStorage）、`la_privacy_consent_version`、`la_exam_attempt_{attemptId}`、`la_note_draft_{documentId}`（localStorage）。

**API 客户端与联调**
- `api/client.ts` 自研 `fetch` 封装：自动加 `Authorization: Bearer`（有 Token 时；公共接口由服务端忽略失效 Token）；JSON/FormData/Blob 处理；统一解析错误信封并抛 `ApiError`；读取 `X-Request-ID`；401 回调由 `main.ts` 绑定（清 `auth`、跳登录带 `redirect`、提示 `msg_session_expired`）；下载/预览用 Blob（不使用 URL Token）。
- SSE：`useSseChat` 以 `fetch` + `ReadableStream` 解析 `event/data` 帧，支持 `AbortController`；`citations`/`delta`/`done`/`error` 映射 `SseEventMap`；中断提示 `msg_response_interrupted` 并可刷新恢复。
- 文案统一放 `utils/copy.ts`（spec「前端提示文案（强制一致）」），组件不得硬编码同义文案。

**UI 组件要点**：`SessionHistoryList`（仅非空会话、切换/只读态）、`DocumentSelect`（仅完成资料、单选、访客无普通对话）、`ApiSwitch`（仅管理员）、`CitationList`（excerpt 展开 + 原文接口）、`UploadDropzone`（单文件拖拽/点击）、`NoteEditor` + `NoteSlider`（1500ms 防抖自动保存、草稿恢复、8 行折叠 + 滑块 1 行步长）、`CreatePaperDialog`（多选资料 + 题数 + 三题型数量默认最大余数法预填/校验）、`ExamQuestionCard`（金色边框 + 勾选图标 + aria-selected）、`ResultDonut`（SVG 圆环 + CSS 动画 + 文本替代）、`MasteryRadar`（≤12 维度 + 文本替代）、`ReportPreviewDialog`、`AccessLog` 表（仅脱敏）、`ModelConfig` 表单（Key 不回显）、`ExportDialog`（7 类多选默认前 4）、隐私告知不可关闭弹窗。

**前端工程**：`vite.config.ts` 配置 `/api` 代理与 `@` 别名；`npm run dev / build / lint / type-check / test:unit`；ESLint + Prettier 强制；Vitest coverage 阈值 85（lines/statements/functions/branches 至少 lines 85，建议全 85）。构建产物 `dist`（assets 带 hash）。

---

## 后端技术方案（Python + FastAPI）

**统一接口路由**：`app/api/router.py` 汇总所有 `APIRouter` 到 `/api` 前缀；路由文件按领域拆分（见 Source Code 树，与 API-01–51 一一对应）；查询/路径/请求体/响应全部由 `app/schemas/` 的 Pydantic 模型声明（`extra="forbid"`）；路由只做参数校验、权限依赖与调用服务层，不写业务细节。

**请求校验与全局响应封装**
- 请求：Pydantic 模型 + 入参约束（题数 1–50、type_counts 合计=题数且 ≥0、日期 YYYY-MM-DD、page/page_size 范围、文件大小/类型/魔数/页数、include 枚举等）。
- 成功响应：通过 `response_model` 输出资源对象或 `PageResult[T]`（`{items,total,page,page_size}`）；不额外添加 `data` 外层（与契约一致）；文件/预览/导出返回 `Response`/`StreamingResponse`。
- 错误：`DomainError(code, http_status, message, details)` 由全局异常处理器转为统一错误信封；`RequestValidationError` → 422 `VALIDATION_ERROR`（details 字段级）；未捕获异常 → 500 `INTERNAL_ERROR`（不泄露堆栈，记录 request_id）；404 路由未匹配 → JSON 错误信封（`/api/*`），不得回退 index.html。
- `RequestIDMiddleware`：生成/透传 `X-Request-ID`，写入响应头、错误信封与日志上下文。

**异常处理约定**：`app/core/exceptions.py` 定义全部错误码枚举与 HTTP 映射（见 [contracts/api.md](./contracts/api.md) §5）；领域状态冲突 → 409 `INVALID_STATE`；AI 降级失败 → 503 `AI_SERVICE_UNAVAILABLE` + `details` 接管信息；权限 → 401/403 按 CL-23；文件/校验 → 413/422。所有异常路径不输出堆栈、Key、原始 IP。

**CORS 配置**：`CORSMiddleware` 的 `allow_origins=settings.cors_origins`（默认 `http://localhost:5173`）、`allow_credentials=True`、`allow_methods=["*"]`、`allow_headers=["Authorization","Content-Type","Accept","X-Request-ID"]`、`expose_headers=["X-Request-ID","Content-Disposition"]`。开发优先使用 Vite 代理（同源）；生产同源托管；CORS 仅服务直连前端开发/分离部署场景。

**认证与权限**
- 依赖 `get_principal`：解析 Bearer Token（`admin_sessions` 校验哈希、未过期、未注销）与 `la_session_tag` Cookie；有效 Token → 管理员，否则访客。
- `get_current_admin`：无凭证/访客 → 403 `AUTH_FORBIDDEN`；Token 无效/过期/注销 → 401 `AUTH_SESSION_EXPIRED`；通过后更新 `last_login_at`（登录时）。
- 访客规则：创建会话/发消息必须选完成资料（否则 422 `DOCUMENT_REQUIRED`/`DOCUMENT_NOT_READY`）；`api_enabled=true` → 403 `GUEST_API_FORBIDDEN`；普通对话仅管理员。
- 归属：访客会话 `owner_key=SHA-256(session_tag)`；管理员 `admin:{admin_id}`；跨归属 404；会话列表仅非空归属会话。
- 隐私同意：`/api/public/context` 返回 `consent_required`；所有访问者持 `la_session_tag`；外接模型调用前校验 `privacy_consents` 存在当前 `PRIVACY_NOTICE_VERSION` 记录，否则 403 `CONSENT_REQUIRED`。
- 密码：Argon2id（或 bcrypt）加盐哈希；Token 32 字节 urlsafe 随机；DB 仅存 SHA-256 哈希；不记录 Token 原文。

**服务层与业务模块**（`app/services/`）
| 服务 | 职责 | 对应 FR/API |
|------|------|-------------|
| `auth_service` | 登录校验、Token 签发/吊销、会话清理、失败审计 | FR-002/A3；API-01–03 |
| `privacy_service` | 上下文、隐私同意、首次告知、访问上报写日志、留存清理 | 11.4；API-04–06 |
| `document_service` + `parse_service` + `chunk_service` | 上传校验/存储、异步解析（PyMuPDF/python-pptx/LibreOffice/MD）、切片、失败码、重试幂等、软删除与快照 | FR-010–015；API-15–19 |
| `embedding_service` | `HashingEmbedding`（256 维）默认 + 可选外部 embedding；写入 `chunks.embedding/embedding_model` | CL-34 |
| `knowledge_service` | 归一化、抽取任务（异步、失败不阻断）、题目知识点补建（source='question'）、跨资料聚合/掌握度/等级/薄弱点计算 | CL/归一化/FR-024–028；API-30 |
| `chat_service` | 会话创建/锁定、历史列表、RAG 检索（严格限定 selected_document_id）、SSE 编排、引用校验、上下文最近 10 轮、无命中/低置信/注入/降级、四版本、反馈 | FR-004–009/036–042；API-09–13/50 |
| `paper_service` | 创建试卷（题型数量默认/自定义校验）、异步出题、输出结构校验、降题/0 题失败、重新生成、列表/详情 | FR-016–018；API-20–23 |
| `exam_service` + `grading_service` | 进入考试（唯一进行中实例）、DTO 防答案泄露、提交/放弃/超时/幂等、客观+简答判卷公式、失败重试、结果与历史 | FR-019–023；API-24–29 |
| `progress_service` | 5 卡片、知识点聚合列表、薄弱点、笔记 upsert；指标口径函数与单测 | FR-024–028；API-30–33 |
| `report_service` | 日期范围校验、四类学习行为判定、异步生成（AI 建议+模板）、md/pdf 渲染、失败降级、预览/下载、版本 | FR-029–032；API-34–39 |
| `access_log_service` + `ip` | 访问日志写入（失败不阻断）、IP 采集/脱敏/加密、筛选、90 天清理 | FR-033–035/A10；API-06/40 |
| `model_config_service` | 配置 CRUD、Key 加密/write-only、连通性测试、激活门禁、境外禁用、切换版本、审计 | FR-043；API-41–46 |
| `ai_log_service` + `audit_service` | 四版本日志、AI 日志查询、审计写入/查询/CSV 导出 | FR-042/11.2；API-47–49 |
| `export_service` | 勾选 include 校验、流式 ZIP、PII 脱敏、manifest、原文件不改写、审计 | 11.4；API-51 |
| `pii_service` | `mask_pii(text)` 四类规则/占位符/命中计数；送模前、引用 excerpt、报告、导出文本路径调用 | CL PII 规则 |
| `task_service` + workers | `task_jobs` 幂等入队、async/sync 执行、重试、恢复、清理任务 | CL-35；NFR-003 |

**AI 网关（`app/ai/`）**：`OpenAICompatibleProvider`（`POST {base_url}/chat/completions`，httpx 异步、流式解析、timeout_s、usage）；`BuiltinFallbackProvider`（离线确定性：摘录回答/模板出题/要点判卷/模板报告）；`FakeGateway` 仅测试；统一 `AIGateway` 记录 `ai_call_logs`（四版本、latency、token、fallback、status、error_code）、PII 脱敏输入、注入检测、输出契约校验、引用有效性校验、连续失败熔断（3 次/5 分钟半开）、降级与接管上下文。Prompt 模板与 `prompt_version` 常量在 `prompts.py`。

**异步任务与 Worker**：`TaskDispatcher.enqueue(task_type, target, idempotency_key)` 创建 `task_jobs`（唯一幂等键，已有 pending/running 则复用/返回）；`TASK_RUN_MODE=async` 入 asyncio 队列由 lifespan Worker 消费（并发 2）；启动恢复 `pending`、超时 `running` 置 failed；`sync` 模式用于测试。任务：`parse_document`（解析+切片+出题前置）、`extract_knowledge`（解析完成后独立异步）、`generate_paper`、`grade_attempt`、`generate_report`、`cleanup_logs`（周期性：访问日志 90 天、AI 日志 180 天、超 24h 空会话）。所有任务用条件更新与幂等键防并发重复；失败记录 error_code/message，可手动重试。

**文件解析与报告生成**：见 research.md R-07/R-09；PDF 页数/加密/无文本/损坏原因码；PPTX/python-pptx、PPT/LibreOffice、MD UTF-8；切片 500–1000 字；`page_or_section` 规则；ReportLab + STSong-Light 生成 PDF、模板生成 MD；`PDF_RENDER_FAILED` 部分降级。

**安全与合规**：密码哈希、Token 哈希、Key/IP 加密 TypeDecorator、上传校验（扩展名+MIME+魔数+大小+页数+安全路径）、检索作用域强制 `document_id=selected_document_id AND completed AND deleted_at IS NULL`、Prompt 注入检测/拒答/审计、PII 脱敏链、IP 脱敏（IPv4/IPv6/代理头）、审计事件、敏感操作不记录原文。规则详见 spec。

**可观测与告警**：结构化 JSON 日志（时间、level、request_id、method/path、status、latency、actor、error_code）；AI 调用日志与 `token_usage`；任务队列堆积告警（pending ≥20 或最老 >5min）与访问日志写入失败告警；不记录 Token、Key、原始 IP、PII 原文。

---

## 数据层方案（SQLite + SQLAlchemy ORM）

- **ORM 模型**：22 张表对应 22 个 SQLAlchemy 2.0 模型（清单、字段类型、约束、索引、外键与 JSON 校验见 [data-model.md](./data-model.md)）；`AsyncSession` + `async_scoped_session` 由 FastAPI 依赖 `get_db` 提供；路由/服务不出现裸 SQL（仅 `select/update/delete/insert` ORM 表达式）。
- **CRUD 映射**：每个 ORM 模型由服务层通过 `AsyncSession.add()/get()/select()/update()/delete()` 完成增删改查；列表统一 `select(Model).where(...).order_by(...).offset().limit()` + `select(func.count())` 分页；关联加载用 `selectinload`/`lazy="selectin"`；状态更新用 ORM `update()` 条件表达式；路由/服务禁止执行 SQL 文本（仅 Alembic 迁移与连接 PRAGMA 例外）。
- **引擎与 PRAGMA**：`create_async_engine("sqlite+aiosqlite:///...")`；`connect` 事件设置 `PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`（基础设施级，非业务 SQL）；`DATABASE_URL` 为同步 URL 时转换为 async 驱动 URL 供应用使用。
- **迁移**：Alembic 初始迁移按 DDL 建 22 表、索引、CHECK、部分唯一索引；`alembic upgrade head` 在启动前/部署流程执行；测试对临时库执行同一迁移。迁移仅用 Alembic `op.*` API，不破坏“业务无裸 SQL”。
- **事务与并发**：同一业务动作一个短事务；状态流转条件更新 `UPDATE ... WHERE id=:id AND status=:expected` 并断言 `rowcount==1`（SQLAlchemy `update()` 表达式）；唯一约束/部分唯一索引兜底（`admin_sessions.token_hash`、`papers/attempts` 进行中、`model_configs.is_active`、`task_jobs.idempotency_key`、`(document_id, normalized_name)` 等）；长任务每步独立事务。
- **加密与 JSON 校验**：`EncryptedString` TypeDecorator（Fernet/AES-GCM，`enc:v1:` 前缀）用于 `api_key_encrypted`、`ip_encrypted`；DTO 永不输出密文；`JSON` 字段（citations/options/scoring_points/knowledge_points/ai_comment/summary_json/requested_type_counts/payload/detail/token_usage）写入前 Pydantic 校验、读取解析失败按错误处理。
- **软删除与快照**：资料软删除 `deleted_at`；显式清理 `chunks/notes/该资料 knowledge_points`；`paper_documents.source_deleted=1` 保留快照；历史评测/报告不级联删除。
- **Seed**：启动时若 `admin_accounts` 为空，使用 `ADMIN_USERNAME` + `ADMIN_INITIAL_PASSWORD`（加盐哈希）创建；不覆盖已存在账号；不提供注册。
- **聚合实现**：指标（掌握度/掌握份数/平均分/薄弱点等）在 `progress_service` 用 ORM 读取 `exam_attempts/question_answers/questions` 后在 Python 中归一化归组计算（不落库、不拼裸 SQL）；数据量 ≤200 资料可接受。
- **保留与清理**：`cleanup_logs` 执行 90 天访问日志、180 天 AI 日志、24h 空会话清理；审计日志保留 ≥180 天（默认不自动删）；删除资料后备份 7 天清理为 no-op（无备份时）。

---

## 前后端联调规则与数据交互格式

| 项 | 规则 |
|----|------|
| 基地址 | 统一 `/api`；开发 Vite 代理 `/api → http://127.0.0.1:8000`；生产 FastAPI 同源托管（或 Nginx 静态 + 反代 `/api`） |
| 数据格式 | JSON（`Content-Type: application/json; charset=utf-8`）；文件上传 `multipart/form-data`（字段 `file`）；SSE `text/event-stream`；下载/预览 `application/octet-stream`/`application/pdf`/`text/markdown`/`text/csv`/`application/zip` |
| 命名/时间 | JSON `snake_case`；DB/接口 UTC `YYYY-MM-DDTHH:MM:SS.sssZ`；前端用 `formatBeijing` 展示 Asia/Shanghai；日期范围 `YYYY-MM-DD` 含首尾按北京时间自然日 |
| 成功/分页 | 直接返回资源/数组/`{items,total,page,page_size}`；`page` 1 起、`page_size` 默认 20 最大 100 |
| 错误 | 统一信封 `{"error":{code,message,details,request_id}}`；前端 `ApiError` 映射为 toast/字段提示/页面状态；不展示堆栈/错误码原文（除 500 的 request_id） |
| 身份 | 管理员 `Authorization: Bearer <token>`（sessionStorage）；访客 cookie `la_session_tag`（HttpOnly）；公共接口忽略失效 Token；401 → 清 Token 跳登录带 `redirect`；403 → 提示无权限 |
| 幂等/重试 | 提交/放弃/重试/重新生成/进入考试按契约幂等 200 或 409；前端不自动重放写请求；`retry` 由用户显式点击 |
| SSE | `POST .../messages` + `Accept: text/event-stream`；事件 `citations/delta/done/error`；前端用 fetch ReadableStream 解析；非流式 JSON 同字段 |
| 轮询 | 解析/出题/判卷/报告：1s 起 ×1.5 退避上限 5s，终态停止；连续失败 3 次提示重试 |
| 上传/下载 | 上传前端预检（扩展名/大小/单文件）+ 服务端强制校验；预览/下载/导出用带 Bearer 的 fetch 取 Blob（不使用 URL Token） |
| 聊天/文档权限 | 访客仅学习页、仅完成资料、无普通对话/外接开关；管理员全部模块；所有管理接口服务端鉴权 |
| 隐私/同意 | App 启动先 `GET /api/public/context`；未同意不调业务/不上报 visit；同意后 `POST /api/public/consent`；外接模型调用需当前版本同意记录 |

## 静态资源处理逻辑

- **开发态**：Vite dev server（5173）提供前端与 HMR；`/api` 代理至 8000；无 CORS/跨域 Cookie 问题。
- **生产态**：`npm run build` 产出 `frontend/dist`（入口 `index.html` + `assets/*.[hash].{js,css}` + 字体/图标）；FastAPI 先注册 `/api` 路由与 `/docs` `/redoc` `/api/openapi.json`，再挂载 `StaticFiles(directory=dist/assets, html=False)` 到 `/assets`；对非 `/api` 的 GET 请求返回 `index.html`（SPA fallback），并：
  - `/api/*` 未匹配 → JSON 404 信封（不能回退 index.html）；
  - 非 GET 非 `/api` → 405/404；
  - `index.html` 设置 `Cache-Control: no-cache`；`/assets/*` 长缓存（文件名含 hash，`immutable`）；
  - 上传目录 `data/uploads` 与报告目录 `data/reports` 不挂静态；报告仅经 API 预览/下载（鉴权 + `Content-Disposition`）；
  - 安全头（可选，部署层统一）：`X-Content-Type-Options: nosniff`、`Referrer-Policy` 等由 Nginx/中间件配置。
- **Nginx 备选**：`/` 指向 `dist` 并 `try_files $uri $uri/ /index.html`；`/api/` 反代 FastAPI；`X-Forwarded-For` 仅在 `TRUST_PROXY_HEADERS=true` 时由后端信任。

## 测试与质量门禁

| 门禁 | 命令/标准 |
|------|-----------|
| 后端测试 | `pytest --cov=app --cov-fail-under=85`（单元 + 集成 + 契约）；临时 SQLite 执行 Alembic 迁移；`TASK_RUN_MODE=sync`；`FakeGateway`、`HashingEmbedding`、冻结时间 |
| 前端测试 | `vitest run --coverage`（阈值 85）；Vue Test Utils + mock fetch/SSE + fake timers；覆盖路由守卫/轮询/防抖/草稿/SSE/组件交互/可访问性 |
| 后端质量 | `ruff check app tests` + `black --check app tests` |
| 前端质量 | `npm run lint`（ESLint + Prettier）、`npm run type-check`（vue-tsc --noEmit） |
| 契约对齐 | 后端 OpenAPI 与 `contracts/api.md` 字段/错误码/枚举对照；前端 DTO fixture 与契约一致；GWT/EX/TC 编号映射（PRD TC-01–55） |
| AI 回归 | PRD 15.2 的 100 条 6 类样本 + 判卷专项（正确/部分/答非所问/空白各 ≥5）+ 报告专项（空数据/跨月/长文本各 ≥3）；任一「不可接受」命中即失败 |

测试夹具：后端 `tests/conftest.py` 提供临时库、迁移、管理员/访客客户端、会话 Cookie、FakeGateway、冻结时间；前端 `tests/setup.ts` 清理 storage、mock toast 与 storage 兼容层、全局 stubs。覆盖率不通过排除业务文件规避。

## 实施顺序建议（供 `/speckit.tasks` 拆分）

1. **基座（P1）**：仓库脚手架、配置/日志/错误信封/Request-ID/异常处理器/CORS、SQLAlchemy 引擎与 22 模型 + Alembic 初始迁移 + seed、鉴权（登录/me/logout/Token 校验）、公共上下文/隐私同意/访问上报、前端工程/路由守卫/API client/布局/登录页/隐私弹窗。
2. **资料库（P1）**：上传校验与存储、解析/切片/embedding 任务、资料列表/详情/重试/删除（软删除快照）、文件解析器与失败码；前端资料库页 + 上传/轮询。
3. **学习对话（P1）**：学习端下拉/chunk、会话创建/锁定/历史列表/详情、RAG 检索、AI 网关（外部+内置兜底）、SSE 回答、引用/无命中/注入/降级/反馈；前端学习页（下拉/开关/消息流/引用/历史/反馈）。
4. **测评闭环（P2）**：试卷创建（题型数量默认/自定义）、出题任务与结构校验/降题/失败、考试进入与 DTO 防泄露、提交/放弃/超时/幂等、判卷公式与重试、结果/历史；前端创建弹窗/列表/考试页/结果页。
5. **进度与笔记（P3）**：知识点归一化/抽取/题目补建/聚合、5 卡片/雷达/列表/薄弱点、笔记自动保存；前端进度页 + 笔记组件。
6. **报告、访问信息、模型配置与导出（P2/P3）**：报告异步生成/md/pdf/预览下载/重试；访问日志列表与脱敏；模型配置 CRUD/测试/激活/境外拦截；AI 日志/审计/CSV；导出 ZIP（勾选/脱敏/manifest）；清理任务；前端对应页面与导出弹窗。
7. **加固与验收**：可访问性、性能压测点、AI 评测集回归、覆盖率补齐、完整端到端按 quickstart.md 走查、文档与部署说明。

依赖提醒：`.ppt` 解析依赖 LibreOffice（可降级为失败提示）；外接模型为可插拔配置（默认内置兜底可完成全流程）；`hashing` embedding 为默认离线方案，可后续换外部 embedding。

## 风险与缓解（与设计相关）

| 风险 | 影响 | 缓解 |
|------|------|------|
| 解析质量（公式/双栏/图表 PDF） | 检索/出题错误 | 切片按段落/页定位；保留原文 excerpt 可回查；解析失败可重试；文档标注扫描件不支持；上线前用真实课程资料建解析测试集（PRD RK-01） |
| AI 幻觉/引用错位 | 误导学习 | 检索严格限定 selected_document_id；引用必须为命中切片；无命中明示；低置信标草稿；输出契约校验；评测集 100 条回归（RK-02） |
| 外部模型不可用/超时 | 学习中阻断 | 内置确定性兜底 + 熔断 + 接管上下文 + 明确恢复指引（EX-06） |
| SQLite 并发写锁 | 任务/请求失败 | WAL + busy_timeout + 短事务 + 条件更新 + 幂等键 + 单进程 Worker（RK-06） |
| PII/IP 泄露 | 合规风险 | TypeDecorator 加密、DTO 白名单、日志脱敏、PII 占位符、导出排除清单、审计与测试断言（SC-015） |
| 覆盖率达标压力 | 门禁失败 | 纯函数优先（指标/归一化/脱敏/判分）；FakeGateway/冻结时间/sync 任务降低集成测试成本；测试与功能同步交付 |

## Complexity Tracking

> 无宪法违规项，无需例外审批。本方案未引入额外项目/外部服务/Repository 抽象；复杂度来源于规格本身（22 表、51 API、4 状态机、AI 降级与合规），均与 PRD 需求一一对应。

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| （无） | — | — |
