# 后端项目结构说明（backend）

本文档基于当前仓库 `backend/` 的实际代码整理，覆盖所有源码、配置、迁移与测试目录，并说明每个目录和文件在“学习助手”后端中的职责。

- 技术栈：Python 3.11+、FastAPI、SQLAlchemy 2.0（异步 ORM）、SQLite（`aiosqlite`）、Alembic、Pydantic v2 / pydantic-settings。
- 核心能力：资料上传与解析、知识点抽取、基于资料的 RAG 问答（支持访客与管理员、SSE/JSON）、自动出卷与判卷、学习进度与笔记、学习报告（Markdown/PDF）、访问/AI/审计日志、外接模型配置与隐私同意门控、数据导出与日志清理。
- 关联文档：产品需求与契约见仓库 `specs/001-learning-assistant/`，前端结构见 `docs/frontend-structure.md`。

## 1. 后端目录树（逐目录、逐文件注释）

```text
backend/
├── .env.example                         # 环境变量示例：数据库、上传/报告目录、加密密钥、管理员初始化账号、阈值、任务模式、合规开关等
├── alembic.ini                          # Alembic 迁移配置文件：脚本目录、数据库 URL 占位及日志配置
├── pyproject.toml                       # 项目元数据与依赖清单；pytest（asyncio 自动模式、tests 路径）、coverage（source=app、忽略 __init__.py）、ruff（行宽 100、规则 E/F/I/B）、black（行宽 100）
├── alembic/                             # 数据库迁移脚本目录
│   ├── env.py                           # Alembic 运行环境：从配置或 settings 读取数据库 URL，绑定 SQLAlchemy Base.metadata，执行离线/在线迁移
│   └── versions/
│       └── 0001_initial_schema.py       # 初始基线迁移：调用 Base.metadata.create_all 创建 22 张表；downgrade 执行 drop_all
├── app/                                 # FastAPI 应用源码
│   ├── __init__.py                      # 包标识文件（空）
│   ├── main.py                          # 应用装配与生命周期：启动日志/生产配置校验/init_db 迁移与管理员 seed；按 TASK_RUN_MODE 启动内置 asyncio worker；CORS、请求上下文中间件（X-Request-ID、la_session_tag Cookie）、统一错误信封处理器；挂载 /api 路由；托管 frontend/dist 静态资源与 SPA 回退
│   ├── routes.py                        # 全部 HTTP 接口（统一前缀 /api）：认证、公开上下文/同意/访问上报、学习只读接口、聊天会话与 SSE、资料与笔记、试卷与作答/判卷/结果、进度、报告预览下载、访问/AI/审计日志、模型配置、审计 CSV 与个人数据导出；声明字段级 response_model 并透传发起者 session_tag
│   ├── deps.py                          # 依赖注入与身份解析：Principal 数据类、request_id/客户端 IP/la_session_tag 获取；按 Bearer Token 解析管理员会话；get_public_principal（可匿名可管理员）、get_principal（自动识别身份）、get_current_admin（强制管理员）；actor_of 与分页参数
│   ├── api_schemas.py                   # 请求与响应 Pydantic 模型：StrictModel 输入校验（登录、同意、会话、提问、反馈、试卷、作答、笔记、报告、模型配置等）；ApiModel 输出模型、泛型 PageResponse[T] 及各资源字段级响应模型；保留历史 AnyObject 定义但路由已不再使用
│   ├── ai_engine.py                     # AI 引擎：外接模型熔断与半开恢复、发起者隐私同意校验（_has_ai_consent）、run_json_task 外部调用+内置兜底、PII 脱敏前调用；确定性 hashing Embedding、余弦/关键词检索、提示注入检测、引用生成、内置问答/出题/判卷/报告建议、OpenAI 兼容接口连通性测试与调用
│   ├── tasks.py                         # 进程内异步任务系统：TaskJob 入队（幂等键、payload 携带 consent_tag、失败重置）、任务分发（解析/知识抽取/出卷/判卷/报告/清理）、执行与重试、卡死任务恢复、队列积压告警、周期维护（超时作答自动提交）与 worker 循环
│   ├── services_analytics.py            # 埋点服务：record_event 向 analytics_events 追加分析事件（不落原始 IP/PII）
│   ├── services_admin.py                # 管理域服务：模型配置 CRUD/连通性测试/激活停用与境外模型拦截；访问/AI/审计日志查询（日期成对与合法性校验、模式/任务类型过滤）；审计 CSV 生成；个人数据 ZIP 导出（按类别、文本脱敏、资料原文件原样）；日志与空会话清理并写审计
│   ├── services_chat.py                 # 对话与公共日志服务：审计/访问日志/AI 调用日志写入；当前版本同意校验；owner_key 归属隔离；活跃模型配置读取；会话创建/列表/详情/修改；消息发送（提示注入拦截、文档范围检索、外接/内置降级、四版本与引用落库）；聊天/逐题反馈落库；预算告警检查
│   ├── services_documents.py            # 资料域服务：上传校验（扩展名/MIME/魔数/大小/页数/恶意内容扫描）、文件落盘与解析任务入队；PDF/PPTX/MD/PPT 文本抽取与切片、向量写入；知识点抽取任务；资料列表/详情/重试/软删除（级联 chunks、notes、knowledge_points）与审计相关处理
│   ├── services_papers.py               # 测评、进度、笔记与报告服务：试卷创建/列表/详情/重新生成及后台生成任务；作答开始/提交/放弃/超时自动提交/重判；规则判卷与简答 AI 判卷（四版本与降级）；结果页历史与逐题明细；笔记读写删；知识点掌握度聚合与进度概览；学习报告创建/异步生成（Markdown + ReportLab PDF）/列表/详情/重试/预览下载
│   ├── api/                             # API 分层预留目录
│   │   └── routes/__init__.py           # 预留子路由包（当前为空；现有路由集中在 app/routes.py）
│   ├── core/                            # 通用基础设施
│   │   ├── __init__.py                  # 包标识文件（空）
│   │   ├── config.py                    # pydantic-settings 配置类：数据库/目录/加密/管理员/会话与访客 Cookie/上传与解析/检索/考试超时/模型与熔断/嵌入与版本号/留存与清理/任务/预算/PII/ClamAV/CORS 等；提供异步 URL、扩展名集合、data 目录与生产环境必填校验
│   │   ├── encryption.py                # 对称加密工具：基于 ENCRYPTION_KEY 派生 Fernet 密钥；encrypt_str/decrypt_str（enc:v1: 前缀）与 EncryptedString TypeDecorator 用于 API Key、原始 IP 等字段
│   │   ├── enums.py                     # 全局枚举与错误映射：资料/试卷/作答/题型/难度/角色/报告/任务/模型区域/连通性状态/反馈目标/AI 任务类型/错误码，以及 ERROR_HTTP_MAP 与 ERROR_DEFAULT_MESSAGE
│   │   ├── exceptions.py                # DomainError 业务异常：根据错误码映射 HTTP 状态与默认中文提示，可携带 details
│   │   ├── logging.py                   # 日志与告警：基础日志配置、emit_alert 生成进程内告警记录并通知钩子（供测试与运行期观测）
│   │   ├── security.py                  # 安全工具：PBKDF2-SHA256 密码哈希与校验、不透明 Token 生成、Token SHA-256 存储、访客 UUID tag 生成、SHA-256 截断哈希
│   │   └── utils.py                     # 通用工具：UTC 时间与 ISO 字符串、北京时间自然日转 UTC 范围、知识点名称规范化、IP 脱敏、四类 PII 正则脱敏（身份证/手机号/邮箱/银行卡）、分页、余弦相似度、数值保留一位小数
│   ├── db/                              # 数据访问层
│   │   ├── __init__.py                  # 包标识文件（空）
│   │   ├── base.py                      # SQLAlchemy DeclarativeBase 与统一命名约定（索引/唯一/检查/外键/主键）
│   │   ├── models.py                    # 22 个 ORM 模型：AdminAccount、AdminSession、PrivacyConsent、Document、Chunk、KnowledgePoint、ChatSession、ChatMessage、Paper、PaperDocument、Question、ExamAttempt、QuestionAnswer、Note、Report、AccessLog、ModelConfig、AiCallLog、FeedbackRecord、AuditLog、TaskJob、AnalyticsEvent，含约束、索引与关系
│   │   ├── session.py                   # 异步引擎与会话工厂：创建 async engine、SQLite PRAGMA（外键/WAL/busy_timeout）、AsyncSessionLocal、get_session 依赖与 create_all 辅助
│   │   └── init_db.py                   # 初始化入口：创建上传/报告目录、执行 Alembic upgrade head、首次启动 seed 管理员账号
│   ├── middleware/__init__.py           # 预留中间件包（当前为空；请求上下文中间件实际写在 app/main.py）
│   ├── schemas/__init__.py              # 预留 Pydantic 模型包（当前为空；模型集中在 app/api_schemas.py）
│   ├── services/__init__.py             # 预留拆分服务包（当前为空；领域服务位于 app/services_*.py）
│   ├── utils/__init__.py                # 预留工具包（当前为空；通用工具位于 app/core/utils.py）
│   └── workers/__init__.py              # 预留独立 Worker 包（当前为空；任务执行逻辑位于 app/tasks.py）
└── tests/                               # 自动化测试目录
    ├── __init__.py                      # 测试包标识（空）
    ├── conftest.py                      # 测试夹具：初始化独立测试库/上传/报告目录与环境变量，逐测试清空重建数据库并 seed 管理员，提供 ASGI httpx 客户端
    ├── helpers.py                       # 测试公共助手：管理员登录头、访客同意、上传 Markdown、上传并解析、创建已同意会话、同步执行任务、快速搭建资料+试卷
    ├── eval/                            # AI 评测样例目录
    │   ├── fixtures/
    │   │   └── eval_cases.json          # 100 条 6 类 AI 质量评测样本夹具
    │   └── test_ai_eval_dataset.py      # 评测回归：验证 100 条样本结构与检索/问答/出题/判卷/报告建议质量阈值
    ├── integration/                     # 集成测试（HTTP + 数据库 + 后台任务）
    │   ├── test_acceptance_e2e.py       # 端到端验收：访客同意与超管登录后完整学习链路（上传→解析→问答→出卷→作答→判卷→进度→报告）
    │   ├── test_admin_ops.py            # 管理功能：模型配置 CRUD/连通性测试/激活与境外拦截；访问/AI/审计日志、清理与数据导出
    │   ├── test_auth_public.py          # 认证与公开接口：访客上下文/同意/访问上报/访问日志；管理员登录/me/登出/过期；公开接口忽略无效 Token
    │   ├── test_documents_chat.py       # 资料与对话：上传解析/学习片段/重试/删除；访客问答范围/引用/SSE/历史/资料锁定；管理员普通对话与反馈
    │   ├── test_extended.py             # 扩展边界：PDF/PPTX/长 Markdown 解析与失败重试；考试超时/重判/删除快照；外接模型同意/切换/更新/降级；试卷失败/重生成/报告重试；清理/空会话/日志筛选；跨资料进度聚合
    │   ├── test_migrations.py           # 迁移验证：对临时 SQLite 执行 Alembic upgrade 后 22 张表存在
    │   ├── test_papers_exams.py         # 测评闭环：试卷创建校验/重新生成；作答提交/判卷/结果/放弃/进度；笔记、报告与 PDF 生成
    │   ├── test_perf_smoke.py           # 性能冒烟：检索与内置出题/判分的耗时基线检查
    │   ├── test_phase15.py              # Phase 15 收敛：OpenAPI 响应 Schema；外接模型覆盖四类任务并脱敏记版本；熔断与 503 接管；低置信草稿与复核；超时扫描与埋点；多文件/恶意文件/PPT 页数限制；告警/清理/审计/预算
    │   ├── test_phase16.py              # Phase 16 收敛：日志筛选参数 422 校验；OpenAPI 字段级响应模型；按发起者绑定的外接模型同意门控；逐题反馈关联判卷日志与 corrected_value；报告失败埋点
    │   └── test_static_serving.py       # 静态资源与 SPA 回退；未知 /api 路径返回 404 统一错误信封
    └── unit/                            # 单元测试
        ├── test_core.py                 # 核心工具与算法：知识点规范化、IP/PII 脱敏、密码/Token/加密、时间与分页、Embedding/检索确定性、题型数量分配、内置出题校验、简答判分、提示注入、上传校验
        └── test_db_constraints.py       # 数据库约束：模型数量为 22、唯一约束与 CHECK 约束、活跃模型配置唯一部分索引
```

## 2. 分层结构与职责

### 2.1 应用入口与接口层

| 文件 | 主要内容与协作关系 |
| --- | --- |
| `app/main.py` | 创建 `FastAPI` 实例，配置 `lifespan`：`setup_logging()` → `settings.validate_production()` → `init_db()`（迁移 + seed 管理员）→ `TASK_RUN_MODE=async` 时启动 `worker_loop`。注册 CORS、请求上下文中间件（生成/透传 `X-Request-ID`，读取或下发 `la_session_tag` Cookie），把 `DomainError`、Pydantic 校验错误、Starlette HTTP 异常与未捕获异常统一包装成 `{"error":{"code","message","details","request_id"}}`。挂载 `app.routes.router`，并在存在 `frontend/dist` 时提供 `/assets` 静态文件与 SPA 回退。 |
| `app/routes.py` | 所有 HTTP 端点集中在 `prefix="/api"` 的 `APIRouter` 中，采用“路由薄、服务厚”的方式调用领域服务并声明字段级响应模型。聊天消息接口根据 `Accept: text/event-stream` 在 JSON 与 SSE 之间切换；报告预览/下载与导出返回文件流；上传接口限制单个 `file` part。路由会把 `principal.session_tag` 作为 `consent_tag` 传入会触发外接 AI 的后台任务。 |
| `app/deps.py` | 定义 `Principal(role, admin_id, username, session_tag, owner_key, token_hash)`。`_resolve_admin` 校验 Bearer Token（散列比对 `AdminSession`、未撤销、未过期、账号存在）；`get_public_principal` 允许访客/管理员，`get_principal` 用于聊天（自动识别身份），`get_current_admin` 强制管理员接口；还提供客户端 IP 解析、请求 ID、`actor_of` 与分页参数。 |
| `app/api_schemas.py` | 输入侧 `StrictModel` 使用严格字段约束（长度、范围、白名单、日期格式）；输出侧 `ApiModel` 与资源级模型（`DocumentResponse`、`ChatSessionResponse`、`ChatSendResponse`、`PaperResponse`、`AttemptViewResponse`、`ExamResultResponse`、`ProgressOverviewResponse`、`ReportResponse`、`AccessLogResponse`、`ModelConfigResponse`、`AiLogResponse`、`AuditLogResponse` 等）配合泛型 `PageResponse[T]`，使 OpenAPI 输出真实字段结构。 |
| `app/ai_engine.py` | 负责 AI 能力与降级：外接模型熔断器（失败计数、打开、5 分钟半开）、`_has_ai_consent` 按发起者 `session_tag` 校验当前告知版本、`run_json_task` 统一处理“外接调用/无同意审计并内置兜底/失败熔断兜底”、`external_chat` 调用 OpenAI 兼容 `/chat/completions`、连通性测试；离线能力包括确定性 hashing Embedding、向量/关键词检索、提示注入规则、引用生成、内置问答/出题/判卷/报告建议与输出结构校验。 |
| `app/tasks.py` | 任务队列基于 `TaskJob` 表：`enqueue_task` 用幂等键去重并可在重试时重置状态与更新 `payload`；`_execute_handler` 把 `payload.consent_tag` 传给解析/抽取/出卷/判卷/报告处理器；`run_job` 控制 running/succeeded/failed 与自动重试；`run_pending_jobs` 供测试同步执行；另有卡死恢复、积压告警、周期维护与后台 `worker_loop`。 |

### 2.2 核心基础层（`app/core/`）

| 文件 | 作用 |
| --- | --- |
| `core/config.py` | 集中管理所有运行配置（环境变量或 `.env`），包括路径、加密密钥、管理员初始化密码、会话/Cookie 时长、上传与安全限制、切片与检索参数、超时与熔断阈值、Embedding/版本号、日志留存、任务参数、预算与告警、PII 与 ClamAV 开关、CORS；并提供生产环境安全校验。 |
| `core/enums.py` | 定义数据库与 API 共用的枚举码及 `ErrorCode`；`ERROR_HTTP_MAP` 与 `ERROR_DEFAULT_MESSAGE` 决定异常响应码与中文提示。 |
| `core/exceptions.py` | `DomainError` 业务异常，服务层只需抛出错误码/消息/详情，由 `main.py` 统一映射为 HTTP 响应。 |
| `core/encryption.py` | 敏感字段加解密与 `EncryptedString` 类型装饰器，模型配置的 API Key 与访问日志的加密 IP 使用它落库。 |
| `core/security.py` | 管理员密码 PBKDF2 哈希校验、管理员 Token 生成与散列、访客会话标签生成、通用 SHA-256 哈希。 |
| `core/utils.py` | 时间（UTC、ISO、北京时间自然日）、知识点名规范化、IP 脱敏、四类 PII 脱敏、分页封装、余弦相似度等跨模块工具。 |
| `core/logging.py` | 日志初始化与告警事件内存记录，供运行期监控与测试断言使用。 |

### 2.3 数据层（`app/db/`）

| 文件 | 作用 |
| --- | --- |
| `db/base.py` | `DeclarativeBase` 基类与统一约束命名约定。 |
| `db/models.py` | 22 个 ORM 模型：管理员账号与会话、隐私同意、资料/切片/知识点、聊天会话/消息、试卷/试卷资料/题目、作答/作答答案、笔记、报告、访问日志、模型配置、AI 调用日志、反馈记录、审计日志、任务作业、分析埋点。包含外键、唯一约束、CHECK 约束、索引与关系定义。 |
| `db/session.py` | 创建异步引擎（将 `sqlite:///` 转为 `sqlite+aiosqlite:///`），对每条 SQLite 连接设置 `foreign_keys=ON`、WAL 与 `busy_timeout`，提供 `AsyncSessionLocal`、`get_session` 与 `create_all`。 |
| `db/init_db.py` | 创建数据目录、通过 Alembic 执行 `upgrade head`、在无管理员时按配置初始化管理员账号。 |

### 2.4 领域服务层（`app/services_*.py`）

| 文件 | 关键职责与主要函数 |
| --- | --- |
| `services_documents.py` | 上传安全校验（`validate_upload`：扩展名、MIME、魔数、大小、PDF/PPTX 页数、恶意内容与可选 ClamAV）；`create_document` 落盘并入队解析任务；`extract_pages` 使用 PyMuPDF 解析 PDF、python-pptx 解析 PPTX、LibreOffice 转换旧版 PPT、直接读取 Markdown；`_chunk_text` 按段落/句切分；`process_parse_document` 生成 `Chunk` 与向量并入队知识抽取；`process_extract_knowledge` 调 AI 抽取知识点（带发起者同意上下文）；`list_documents/get_document/serialize_document/retry_document/delete_document` 管理资料生命周期。 |
| `services_chat.py` | 公共日志与合规工具：`write_audit`、`write_access_log`、`has_current_consent`、`record_ai_log`、`check_budget_alert`；会话服务：`create_chat_session`（访客禁外接 API、必须选完成资料）、`list_chat_sessions`、`get_chat_session_detail`、`patch_chat_session`（资料锁定）；`send_message`（提示注入拦截、按会话锁定资料检索、外接/内置路由、引用与四版本落库、SSE 所需数据结构）；`create_feedback`。 |
| `services_papers.py` | 试卷：`create_paper`、`list_papers`、`paper_detail`、`regenerate_paper`、`process_generate_paper`（外部/内置出题与知识点回填）；作答：`start_attempt`、`exam_attempt_view`、`submit_attempt`、`abandon_attempt`、`timeout_attempt_if_needed`、`auto_submit_timed_out_attempts`、`process_grade_attempt`、`regrade_attempt`、`exam_result_view`；笔记：`note_view/upsert_note/delete_note`；进度：`_compute_knowledge_state`、`_average_score`、`progress_overview`；报告：`create_report`、`process_generate_report`、`list_reports`、`get_report`、`retry_report`、`report_file`、`render_markdown`、`render_pdf`、`serialize_report`。 |
| `services_admin.py` | 模型配置：列表/创建/更新/获取/测试/激活/停用与区域校验、序列化；日志查询：`list_access_logs`、`list_ai_logs`、`list_audit_logs`（日期成对、合法日历日、过滤与分页）与 `audit_csv`（UTF-8 BOM）；数据导出：`parse_export_include`、`build_export_zip`；清理：`cleanup_logs`（按留存期删除访问/AI 日志与空会话并写审计）。 |
| `services_analytics.py` | 仅包含 `record_event`，统一写入 `analytics_events` 埋点事件。 |

### 2.5 路由清单（`app/routes.py`）

| 分组 | 端点 |
| --- | --- |
| 认证 | `POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/logout` |
| 公开 | `GET /api/public/context`、`POST /api/public/consent`、`POST /api/public/visit` |
| 学习只读 | `GET /api/learning/documents`、`GET /api/learning/documents/{doc_id}/chunks/{chunk_id}` |
| 对话 | `POST/GET /api/chat/sessions`、`GET/PATCH /api/chat/sessions/{session_id}`、`POST /api/chat/sessions/{session_id}/messages`、`POST /api/chat/messages/{message_id}/feedback` |
| 资料与笔记 | `POST/GET /api/documents`、`GET /api/documents/{doc_id}`、`POST /api/documents/{doc_id}/retry`、`DELETE /api/documents/{doc_id}`、`GET/PUT/DELETE /api/documents/{doc_id}/note` |
| 试卷与作答 | `GET/POST /api/papers`、`GET /api/papers/{paper_id}`、`POST /api/papers/{paper_id}/regenerate`、`POST /api/papers/{paper_id}/attempts`、`GET /api/attempts/{attempt_id}`、`POST /api/attempts/{attempt_id}/submit`、`POST /api/attempts/{attempt_id}/abandon`、`POST /api/attempts/{attempt_id}/regrade`、`GET /api/attempts/{attempt_id}/result`、`POST /api/attempts/{attempt_id}/questions/{question_id}/feedback` |
| 进度与报告 | `GET /api/progress/overview`、`GET/POST /api/reports`、`GET /api/reports/{report_id}`、`POST /api/reports/{report_id}/retry`、`GET /api/reports/{report_id}/preview`、`GET /api/reports/{report_id}/download` |
| 日志与管理 | `GET /api/access-logs`、`GET/POST /api/model-configs`、`PUT /api/model-configs/{config_id}`、`POST /api/model-configs/{config_id}/test|activate|deactivate`、`GET /api/ai-logs`、`GET /api/audit-logs`、`GET /api/audit-logs/export`、`GET /api/export/my-data` |

### 2.6 关键业务链路

1. **身份与权限**：首次请求由中间件生成或读取 `la_session_tag` Cookie；访客可使用学习页与对话；管理员通过 Bearer Token 访问管理接口。聊天会话以 `owner_key`（访客为 tag 哈希，管理员为 `admin:{id}`）隔离。
2. **资料上传与解析**：管理员上传文件 → `validate_upload` 安全校验 → 保存原文件 → 入队 `parse_document`（`payload` 携带发起者 `consent_tag`）→ 解析文本、切片、生成确定性向量、写入 `Chunk` → 入队 `extract_knowledge`（继续传递 `consent_tag`）→ 调外接或内置模型抽取知识点。
3. **RAG 对话**：创建会话时锁定资料（或管理员普通对话）；发消息时先做提示注入检测，按会话资料检索 Top-K 片段；管理员开启外接 API 时先按当前请求的 `session_tag` 校验隐私同意，未同意返回 `CONSENT_REQUIRED`；外接失败或熔断时走内置兜底；结果写入 `ChatMessage` 与 `AiCallLog`（四版本、耗时、降级标记），接口支持 JSON 或 SSE。
4. **后台 AI 任务的隐私同意门控**：上传、生成试卷、提交/重考判卷、生成/重试报告等入口都会把发起者 `principal.session_tag` 写入任务 `payload.consent_tag`；`tasks.py` 取出后传给处理器，最终传给 `run_json_task`。`_has_ai_consent` 只校验该 `session_tag` 的当前版本同意记录；缺失时不调用外接模型，写入 `AI_EXTERNAL_BLOCKED_NO_CONSENT` 审计并返回内置兜底结果；没有发起者上下文的维护任务同样按未同意处理。
5. **测评闭环**：创建试卷后异步出题；作答提交后规则判定客观题、AI/兜底判简答题并计算得分；支持超时自动提交、放弃（0 分）、判卷失败重判；结果页返回逐题点评与同试卷历史；错题知识点用于进度聚合与薄弱点计算。
6. **报告闭环**：按北京时间自然日创建报告并异步汇总学习行为，生成 Markdown 与 PDF（失败时保留可下载 Markdown）；失败可重试；生成/失败均写 `report_generate` 埋点。
7. **管理与合规**：模型配置密钥加密存储、不返回前端；境外模型默认禁用；访问日志保存加密 IP 与脱敏展示字段；日志查询支持日期/模式/任务类型/事件类型过滤；审计日志可导出 CSV；个人数据可打包 ZIP（文本脱敏、原文件原样）；周期清理过期日志与空会话。

## 3. 测试目录说明

测试采用 pytest + pytest-asyncio（`asyncio_mode=auto`），使用独立 SQLite 文件（`backend/data/test_learning_assistant.db`）、独立上传/报告目录与固定的测试环境变量，每个测试前重建表并重置熔断器与告警状态。

| 测试文件 | 覆盖内容 |
| --- | --- |
| `tests/conftest.py` | 测试环境变量、数据库/目录清理、逐测试重建数据库与 seed 管理员、ASGI 测试客户端、熔断与告警重置。 |
| `tests/helpers.py` | 管理员登录头、访客同意、Markdown 上传、上传并解析、创建已同意会话、任务同步执行、资料+试卷初始化。 |
| `tests/eval/fixtures/eval_cases.json` | 100 条 6 类 AI 评测样本。 |
| `tests/eval/test_ai_eval_dataset.py` | 样本完整性、检索/问答/出题/判卷/报告建议质量阈值回归。 |
| `tests/unit/test_core.py` | 核心工具、脱敏、加密、Embedding/检索、出题与判分、提示注入、上传校验等单元测试。 |
| `tests/unit/test_db_constraints.py` | 22 个模型数量、唯一/检查约束、活跃模型配置唯一性。 |
| `tests/integration/test_migrations.py` | Alembic 基线迁移建表结果。 |
| `tests/integration/test_auth_public.py` | 访客上下文/同意/访问日志、管理员登录态与过期、公开接口 Token 容错。 |
| `tests/integration/test_documents_chat.py` | 资料上传解析、学习片段、重试删除；访客问答检索范围/引用/SSE/历史/资料锁；管理员普通对话与反馈。 |
| `tests/integration/test_papers_exams.py` | 试卷创建/校验/重生成；作答提交/判卷/结果/放弃/进度；笔记、报告与 PDF。 |
| `tests/integration/test_admin_ops.py` | 模型配置 CRUD/测试/激活/境外拦截；访问/AI/审计日志、清理与导出。 |
| `tests/integration/test_extended.py` | PDF/PPTX/长 Markdown 解析、超时/重判/删除快照、外接模型切换与降级、失败重试、清理、跨资料进度等边界。 |
| `tests/integration/test_phase15.py` | OpenAPI Schema、外接模型四类任务与脱敏、熔断与 503 接管、低置信草稿、超时扫描与埋点、上传安全、告警/清理/预算。 |
| `tests/integration/test_phase16.py` | 日志筛选 422 校验、字段级响应模型、按发起者绑定的同意门控、逐题反馈关联判卷日志与纠正值、报告失败埋点。 |
| `tests/integration/test_acceptance_e2e.py` | 从上传到报告的完整学习链路验收。 |
| `tests/integration/test_perf_smoke.py` | 检索与生成性能冒烟。 |
| `tests/integration/test_static_serving.py` | 生产静态资源托管与 SPA 回退、未知 API 404。 |

## 4. 运行期目录与忽略项

以下目录/文件由运行或工具生成，已在 `.gitignore` 中忽略，不属于源码：

- `backend/.venv/`：Python 虚拟环境。
- `backend/data/`：默认 SQLite 数据库（`learning_assistant.db`）、上传文件（`uploads/`）、报告输出（`reports/`）；测试使用其中的 `test_learning_assistant.db`、`test_uploads/`、`test_reports/`。
- `backend/__pycache__/`、`backend/.pytest_cache/`、`backend/.cache/`、`backend/.coverage`：Python 缓存、pytest/black 缓存与覆盖率产物。
- `backend/.env`：本地真实环境配置（仅 `.env.example` 入库）。

## 5. 依赖与质量配置

- 运行依赖（`pyproject.toml`）：FastAPI、Uvicorn、SQLAlchemy asyncio、aiosqlite、Pydantic / pydantic-settings、httpx、python-multipart、cryptography、PyMuPDF、python-pptx、reportlab、Alembic。
- 开发依赖：pytest、pytest-asyncio、pytest-cov、ruff、black。
- 覆盖与检查：`pytest --cov=app --cov-fail-under=85`；`ruff check`（规则 E/F/I/B，行宽 100）；`black --check`（行宽 100）；测试数据库与主库隔离，迁移测试验证 Alembic 基线。
