# API Contract: 学习助手后端接口（FastAPI）

**Feature**: `001-learning-assistant` | **Date**: 2026-12-26 | **来源**: spec.md 澄清定稿 | **数据模型**: [../data-model.md](../data-model.md)

> 本文档是前后端联调与后端集成测试的契约基线；运行期 OpenAPI 由 FastAPI Pydantic 模型自动生成（`/api/openapi.json`、Swagger `/docs`、ReDoc `/redoc`）。所有接口统一前缀 `/api`，JSON 字段 `snake_case`，时间输出 UTC ISO-8601 带 `Z`（如 `2026-12-26T08:00:00.000Z`），前端按 Asia/Shanghai 展示。

## 1. 通用约定

| 项 | 约定 |
|----|------|
| 认证 | 管理员接口 `Authorization: Bearer <token>`；Token 不透明、24h 固定有效期；访客接口无需 Token，携带失效 Token 的公共接口按访客处理 |
| 访客标识 | Cookie `la_session_tag`（UUID v4；HttpOnly；SameSite=Lax；24h；生产 Secure）；用于访客会话归属与隐私同意 |
| 请求 ID | 响应头 `X-Request-ID`；错误信封内 `request_id` 同值；可由客户端传入（≤64 安全字符），否则服务端生成 UUID |
| 成功响应 | 直接返回资源对象 / 数组 / `{items,total,page,page_size}`（不额外包 `data`）；文件/预览/导出返回文件流（不套 JSON 信封） |
| 分页 | 查询参数 `page`（默认 1，≥1）、`page_size`（默认 20，1–100，超限 422）；列表响应 `{items, total, page, page_size}` |
| 错误信封 | `{"error":{"code":"...","message":"...","details":[...],"request_id":"..."}}`；`message` 为面向用户中文摘要；不返回堆栈/密钥/原始 IP |
| 校验 | 全部路径/查询/请求体由 Pydantic 模型校验；额外禁止字段默认拒绝（`extra="forbid"`）；422 `VALIDATION_ERROR` 的 `details` 含字段级错误 |
| 幂等 | `submit`/`abandon`/`regrade`/`retry`/`regenerate`/`POST /papers/{id}/attempts` 按规格幂等或 409 规则（见 §4） |
| CORS | `CORS_ORIGINS` 白名单；`allow_credentials=True`；方法 `*`；请求头 `Authorization, Content-Type, Accept, X-Request-ID`；暴露 `X-Request-ID, Content-Disposition` |
| 静态与 SPA | 非 `/api` GET 路由生产回退 `index.html`；`/api/*` 未匹配返回 JSON 404 信封；详见 plan.md「静态资源处理」 |

## 2. 访问级别与 401/403

| 接口组 | 无凭证（访客） | 无效/过期/已注销 Token | 有效管理员 Token |
|--------|----------------|------------------------|------------------|
| `POST /api/auth/login` | 允许 | 允许 | 允许 |
| `/api/public/*`、`/api/learning/*` | 允许（按访客） | 允许（按访客，不返回 401） | 允许 |
| `/api/chat/*` | 允许（访客规则：必选完成资料、无外接 API） | 401 `AUTH_SESSION_EXPIRED` | 允许 |
| 其余管理接口（`/api/documents`、`/api/papers`、`/api/attempts`、`/api/progress`、`/api/reports`、`/api/access-logs`、`/api/model-configs`、`/api/ai-logs`、`/api/audit-logs`、`/api/export`） | 403 `AUTH_FORBIDDEN` | 401 `AUTH_SESSION_EXPIRED` | 允许 |

- 登录失败统一 401 `AUTH_INVALID_CREDENTIALS`（不区分账号不存在/密码错误）。
- 资源不存在或不属于当前身份 → 404 `RESOURCE_NOT_FOUND` / `SESSION_NOT_FOUND`（跨归属不泄露存在性）。
- 越权/403、Prompt 注入拦截、导出、模型配置变更等写审计日志。

## 3. 端点清单（API-01–API-51）

> 「访问」列：公开=访客与管理员均可；归属者=访客仅本人 `la_session_tag` 会话、管理员仅管理员会话；管理员=有效管理员 Token。

### 3.1 登录、公共、隐私与学习端

| 编号 | 方法与路径 | 访问 | 请求 / 响应要点 | 主要错误 |
|------|-----------|------|------------------|----------|
| API-01 | `POST /api/auth/login` | 公开 | req `{username, password}` → 200 `{token, expires_at, role:"admin"}` | 401 `AUTH_INVALID_CREDENTIALS`；422 |
| API-02 | `GET /api/auth/me` | 管理员 | → 200 `{username, role:"admin", expires_at}` | 401 `AUTH_SESSION_EXPIRED` |
| API-03 | `POST /api/auth/logout` | 管理员 | → 204（吊销当前 Token） | 401 |
| API-04 | `GET /api/public/context` | 公开 | → 200 `{mode:"guest"|"admin", privacy:{notice_version, consent_required, notice_text}, admin_login_enabled:true}` | — |
| API-05 | `POST /api/public/consent` | 公开 | req `{notice_version}` → 201 `{consented_at}`（按 `la_session_tag` 记录） | 422 `VALIDATION_ERROR`（版本不符） |
| API-06 | `POST /api/public/visit` | 公开 | req `{path}` → 204（写访问日志；写失败不阻断，不返回错误） | 422 |
| API-07 | `GET /api/learning/documents` | 公开 | → 200 `[{id, file_name, file_type}]`（未删除且 `completed`） | — |
| API-08 | `GET /api/learning/documents/{doc_id}/chunks/{chunk_id}` | 公开 | → 200 `{id, document_id, content, page_or_section, chunk_index}`（仅完成未删除资料） | 404 `RESOURCE_NOT_FOUND` |
| API-09 | `POST /api/chat/sessions` | 公开（访客受限） | req `{selected_document_id?, api_enabled?}` → 201 `{id, role, owner_key?, selected_document_id, selected_document_name, source_deleted:false, api_enabled, message_count:0, created_at, updated_at}` | 422 `DOCUMENT_REQUIRED` / `DOCUMENT_NOT_READY`；403 `GUEST_API_FORBIDDEN`；404 |
| API-10 | `GET /api/chat/sessions/{id}` | 归属者 | → 200 会话 + `messages[]`（含 `citations, confidence, versions, fallback_used, draft_flag, ai_log_id`） | 404 `SESSION_NOT_FOUND` |
| API-11 | `PATCH /api/chat/sessions/{id}` | 归属者（`api_enabled` 仅管理员） | req `{api_enabled}` → 200 会话；携带 `selected_document_id` → 409 | 409 `SESSION_DOCUMENT_LOCKED`；403 `GUEST_API_FORBIDDEN`；404 |
| API-12 | `POST /api/chat/sessions/{id}/messages` | 归属者 | req `{question, selected_document_id?}`（`question` 1–2000 字符）；`Accept: text/event-stream` → SSE，否则 JSON；`selected_document_id` 仅一致性校验 | 409 `SESSION_DOCUMENT_LOCKED`；422 `VALIDATION_ERROR` / `PROMPT_INJECTION_BLOCKED`；503 `AI_SERVICE_UNAVAILABLE`；404 |
| API-13 | `POST /api/chat/messages/{message_id}/feedback` | 归属者 | req `{field_name, reason?, corrected_value?}` → 201 反馈记录 | 404 |
| API-14 | `POST /api/attempts/{attempt_id}/questions/{question_id}/feedback` | 管理员 | req 同 API-13 → 201 | 404 |
| API-50 | `GET /api/chat/sessions?page&page_size` | 归属者 | → 200 分页 `items:[{id, selected_document_id, selected_document_name, source_deleted, api_enabled, message_count, created_at, updated_at}]`；仅 `message_count≥1` 的非空会话；按 `created_at` 倒序 | — |

### 3.2 资料库（管理员）

| 编号 | 方法与路径 | 访问 | 请求 / 响应要点 | 主要错误 |
|------|-----------|------|------------------|----------|
| API-15 | `POST /api/documents` | 管理员 | multipart `file`（单 part）→ 201 资料（`status="parsing"`） | 413 `FILE_TOO_LARGE`；422 `FILE_TYPE_NOT_ALLOWED` / `MULTI_FILE_NOT_ALLOWED` / `FILE_EMPTY` / `PAGE_LIMIT_EXCEEDED` |
| API-16 | `GET /api/documents?page&page_size` | 管理员 | → 200 分页资料（未删除；按 `created_at` 倒序） | 403/401 |
| API-17 | `GET /api/documents/{id}` | 管理员 | → 200 资料详情（状态/失败码与原因/基础字段） | 404 |
| API-18 | `POST /api/documents/{id}/retry` | 管理员 | → 202 资料 `parsing`；已在解析 → 200 当前状态（幂等） | 409 `INVALID_STATE`；404 |
| API-19 | `DELETE /api/documents/{id}` | 管理员 | → 204（软删除 + 快照保留 + 任务取消） | 404 |
| API-31 | `GET /api/documents/{id}/note` | 管理员 | → 200 `{content, updated_at}`（无笔记返回空字符串） | 404 |
| API-32 | `PUT /api/documents/{id}/note` | 管理员 | req `{content}` → 200 `{content, updated_at, save_status:"saved"}`（幂等 upsert） | 404；422 |
| API-33 | `DELETE /api/documents/{id}/note` | 管理员 | → 204 | 404 |

**上传校验矩阵**：管理员身份（否则 403）；`file` 单 part（否则 422 `MULTI_FILE_NOT_ALLOWED`）；扩展名小写 ∈ `.pdf/.ppt/.pptx/.md`；MIME 映射：`.pdf→application/pdf`、`.ppt→application/vnd.ms-powerpoint`、`.pptx→application/vnd.openxmlformats-officedocument.presentationml.presentation`、`.md→text/markdown|text/x-markdown|text/plain`；魔数：PDF `%PDF-`、PPTX `PK`、PPT OLE `D0CF11E0`、MD 可解码 UTF-8；0 字节→422 `FILE_EMPTY`；>50MB→413 `FILE_TOO_LARGE`；PDF 页数/PPT 幻灯片 >300→422 `PAGE_LIMIT_EXCEEDED`；存储 `UPLOAD_DIR/{doc_id}/{sanitized_name}`，拒绝路径穿越。

### 3.3 测评与考试（管理员）

| 编号 | 方法与路径 | 访问 | 请求 / 响应要点 | 主要错误 |
|------|-----------|------|------------------|----------|
| API-20 | `GET /api/papers?page&page_size` | 管理员 | → 200 分页（名称/资料数/题数/状态/分数/创建时间/失败原因；按 `created_at` 倒序） | 403/401 |
| API-21 | `POST /api/papers` | 管理员 | req `{document_ids[], question_count, type_counts?:{single_choice,true_false,short_answer}}`；`question_count` 1–50；`type_counts` 各项 ≥0 且和=question_count，省略时按 50/30/20 最大余数法（平局 选择>判断>简答）→ 201 `generating` | 422 `VALIDATION_ERROR` / `DOCUMENT_NOT_READY`；404 |
| API-22 | `GET /api/papers/{id}` | 管理员 | → 200 试卷详情（状态/失败码原因/分数/实际题数） | 404 |
| API-23 | `POST /api/papers/{id}/regenerate` | 管理员 | → 201 新试卷（`generating`，旧记录保留） | 409 `INVALID_STATE`；404 |
| API-24 | `POST /api/papers/{id}/attempts` | 管理员 | → 201 新 attempt 或 200 现有 `in_progress`（含题目，**不含** `standard_answer/scoring_points/ai_comment/is_correct`） | 409 `INVALID_STATE`；404 |
| API-25 | `GET /api/attempts/{id}` | 管理员 | → 200 attempt + 题目（答题中不泄露答案/评分要点/点评）；含服务端 `started_at` 与已保存答案（若有） | 404 |
| API-26 | `POST /api/attempts/{id}/submit` | 管理员 | req `{answers:[{question_id, user_answer}]}` → 200 `{attempt_id, status:"grading"}`；重复提交返回当前状态/同一结果（幂等） | 409 `INVALID_STATE`（已放弃/`grading_failed` 需 regrade）；404 |
| API-27 | `POST /api/attempts/{id}/abandon` | 管理员 | → 200 `{status:"completed", score:0, abandoned:true}`（幂等） | 409 `INVALID_STATE`（已提交非放弃）；404 |
| API-28 | `POST /api/attempts/{id}/regrade` | 管理员 | → 202（仅 `grading_failed`） | 409 `INVALID_STATE`；404 |
| API-29 | `GET /api/attempts/{id}/result` | 管理员 | → 200 `{score, correct_count, wrong_count, duration_ms, abandoned, timeout_flag, questions:[{...standard_answer, user_answer, is_correct, score, max_score, ai_comment}], history:[...]}`；history=当前试卷全部作答记录按提交时间倒序 | 409 `INVALID_STATE`（未完成）；404 |

**提交/放弃规则**：`submit` 幂等键=attempt_id；`in_progress`→`grading` 入队判卷；`grading`/`completed`（非放弃）重复提交返回 200 当前状态；`grading_failed`→409 指引 `regrade`；`abandoned`→409。`abandon` 仅 `in_progress` 可执行；已放弃幂等 200；已提交非放弃 409。页面挂起 2h 由服务端自动提交并置 `timeout_flag=true`。

### 3.4 进度、报告、访问日志、模型、日志、审计与导出（管理员）

| 编号 | 方法与路径 | 访问 | 请求 / 响应要点 | 主要错误 |
|------|-----------|------|------------------|----------|
| API-30 | `GET /api/progress/overview` | 管理员 | → 200 `{cards:{documents_total, mastered_documents, learning_count, average_score|null, weak_points_count}, knowledge_points:[{name, normalized_name, mastery, level, assessed:bool, document_names[]}], weak_points:[{name, document_names[], mastery, advice}], documents:[...]}`；知识点按聚合掌握度升序+名称 | 403/401 |
| API-34 | `GET /api/reports?page&page_size` | 管理员 | → 200 分页（标题/日期范围/生成时间/状态/格式/操作；按 `created_at` 倒序） | 403/401 |
| API-35 | `POST /api/reports` | 管理员 | req `{date_from, date_to}`（YYYY-MM-DD，含首尾，北京时间自然日）→ 201 `generating`；有学习行为=四类事件任一（详见 spec 报告生成口径） | 422 `VALIDATION_ERROR` / `NO_LEARNING_DATA` |
| API-36 | `GET /api/reports/{id}` | 管理员 | → 200 报告详情（状态/失败码原因/`summary_json`/版本） | 404 |
| API-37 | `POST /api/reports/{id}/retry` | 管理员 | → 202（仅 `generation_failed`，同记录重置 `generating`） | 409 `INVALID_STATE`；404 |
| API-38 | `GET /api/reports/{id}/preview?format=md\|pdf` | 管理员 | → 200 inline（`text/markdown` / `application/pdf`）；仅 `generated`；PDF 失败但 md 成功时 md 可访问 | 409 `INVALID_STATE`；422；404 |
| API-39 | `GET /api/reports/{id}/download?format=md\|pdf` | 管理员 | → 200 attachment，文件名 `学习报告_{YYYYMMDD}_{YYYYMMDD}_v{version}.{md|pdf}` | 409；422；404 |
| API-40 | `GET /api/access-logs?date_from&date_to&mode&page&page_size` | 管理员 | → 200 分页（仅脱敏 `ip_masked`、access_time、path、mode、user_agent_hash、session_tag 脱敏；按时间倒序） | 403/401 |
| API-41 | `GET /api/model-configs` | 管理员 | → 200 列表 `[{id, provider, region, base_url, model_name, timeout_s, enabled, connectivity_status, connectivity_checked_at, is_active, has_api_key}]`（无 Key） | 403/401 |
| API-42 | `POST /api/model-configs` | 管理员 | req `{provider, region, base_url, model_name, api_key, timeout_s?}` → 201（无 Key） | 422；403 `OVERSEAS_MODEL_BLOCKED` |
| API-43 | `PUT /api/model-configs/{id}` | 管理员 | 部分更新；`api_key` 省略表示保留 → 200（无 Key） | 422；404；403 `OVERSEAS_MODEL_BLOCKED` |
| API-44 | `POST /api/model-configs/{id}/test` | 管理员 | → 200 `{ok, latency_ms, error_code?}`（更新连通性状态） | 404 |
| API-45 | `POST /api/model-configs/{id}/activate` | 管理员 | → 200 配置（仅 `connectivity_status=ok` 且非境外禁用） | 409 `MODEL_NOT_VERIFIED`；403 `OVERSEAS_MODEL_BLOCKED`；404 |
| API-46 | `POST /api/model-configs/{id}/deactivate` | 管理员 | → 200 配置 | 404 |
| API-47 | `GET /api/ai-logs?task_type&model_version&date_from&date_to&page&page_size` | 管理员 | → 200 分页（四版本/耗时/token/fallback/status，无原文） | 403/401 |
| API-48 | `GET /api/audit-logs?event_type&date_from&date_to&page&page_size` | 管理员 | → 200 分页（按时间倒序） | 403/401 |
| API-49 | `GET /api/audit-logs/export?format=csv` | 管理员 | → 200 attachment CSV（UTF-8 BOM） | 422 |
| API-51 | `GET /api/export/my-data?include=documents,notes,assessments,reports[,chats,access_logs,ai_logs]` | 管理员 | → 200 attachment 流式 ZIP；`include` 7 键可选，默认前 4 项；ZIP 固定含 `manifest.json`；文本型派生文件 PII 占位符替换、原文件原样打包；始终排除密钥/原始 IP/已删除资料/访客会话/审计日志；写审计 `DATA_EXPORT` | 422 `VALIDATION_ERROR`（空/未知键）；401/403；无数据仍 200（仅 manifest 与空清单） |

**数据导出 ZIP 结构**（对应 API-51）：

```text
学习助手数据导出_{YYYYMMDDHHmmss}.zip
├── manifest.json                 # {exported_at, include:[...], counts:{...}, files:[...], pii_masked:true, original_files_unchanged:true}
├── documents/{doc_id}/{原文件名}   # include 含 documents；未删除资料原文件（不改写）
├── notes/{doc_id}.md + notes.json # include 含 notes（PII 占位符脱敏）
├── assessments.json              # include 含 assessments（试卷/作答/分数/逐题点评）
├── reports/{date_from}_{date_to}_v{n}.{md|pdf} + reports.json  # include 含 reports
├── chats.json                    # include 含 chats（仅管理员会话）
├── access_logs_masked.json       # include 含 access_logs（仅脱敏字段）
└── ai_logs.json                  # include 含 ai_logs（四版本/耗时/token/状态，无密钥）
```

**报告 `summary_json` 结构**：`{range:{date_from,date_to}, learned:{documents:[{id,file_name,uploaded_at}], chats:{session_count,message_count,session_ids[]}, assessments:{completed_count,average_score,attempt_ids[]}}, weak_points:[{name,document_names[],mastery}], suggestions[], sources:{document_ids[],session_ids[],attempt_ids[],knowledge_names[]}, generated_at}`。

## 4. 409 / 422 / 503 场景速查

| 错误码 | HTTP | 场景 |
|--------|------|------|
| `INVALID_STATE` | 409 | 对 `completed`/`parsing` 资料重试；非 `generation_failed`/`generated` 试卷重新生成；非 `generated`/`completed` 试卷进入考试；`grading_failed` 重复 submit；非 `in_progress` 的 abandon/regrade；非 `generation_failed` 报告重试；未生成报告的预览/下载（PDF 失败但 md 成功时的 md 除外） |
| `SESSION_DOCUMENT_LOCKED` | 409 | 修改/冲突会话 `selected_document_id` |
| `MODEL_NOT_VERIFIED` | 409 | 未通过连通性测试即激活模型 |
| `ALREADY_SUBMITTED`? | — | 不走独立错误码：重复 submit（grading/completed 非放弃）幂等 200；重复 abandon（已放弃）幂等 200；已有 `in_progress` attempt 再进入幂等 200 |
| `NO_LEARNING_DATA` | 422 | 报告日期范围内无四类学习行为事件 |
| `PROMPT_INJECTION_BLOCKED` | 422 | 提示注入/越权指令 |
| `VALIDATION_ERROR` | 422 | 参数校验失败、`type_counts` 合计≠题数或负数、`include` 空/未知 |
| `AI_SERVICE_UNAVAILABLE` | 503 | 外接模型与内置兜底均失败；`details={fallback_attempted, recovery_hint, continue_from}` |

## 5. 错误码目录

| 错误码 | HTTP | 用户文案 / 前端处理 | 审计 |
|--------|------|---------------------|------|
| `AUTH_INVALID_CREDENTIALS` | 401 | 账号或密码错误 | 登录失败审计 |
| `AUTH_SESSION_EXPIRED` | 401 | 清 Token → `/login?redirect=`，提示「会话已过期，请重新登录」 | — |
| `AUTH_FORBIDDEN` | 403 | 「请先以管理员身份登录」 | 越权审计 |
| `GUEST_API_FORBIDDEN` | 403 | 「访客仅支持已上传资料检索问答」 | 越权审计 |
| `CONSENT_REQUIRED` | 403 | 「请阅读并同意隐私告知后使用」 | — |
| `OVERSEAS_MODEL_BLOCKED` | 403 | 「合规确认前仅允许境内或本地模型」 | 审计 |
| `DOCUMENT_REQUIRED` | 422 | 「请选择一份资料」 | — |
| `DOCUMENT_NOT_READY` | 422 | 「请等待资料解析完成」 | — |
| `SESSION_DOCUMENT_LOCKED` | 409 | 「已切换资料，请新建对话」 | — |
| `VALIDATION_ERROR` | 422 | 字段级提示 | — |
| `FILE_TYPE_NOT_ALLOWED` | 422 | 「仅支持 PDF/PPT/Markdown」 | — |
| `FILE_TOO_LARGE` | 413 | 「文件超过 50MB 上限」 | — |
| `FILE_EMPTY` | 422 | 「文件内容为空」 | — |
| `MULTI_FILE_NOT_ALLOWED` | 422 | 「仅支持单文件上传」 | — |
| `PAGE_LIMIT_EXCEEDED` | 422 | 「文件超过 300 页上限」 | — |
| `NO_LEARNING_DATA` | 422 | 「该时间段暂无学习记录，请调整日期范围」 | — |
| `INVALID_STATE` | 409 | 按场景提示当前状态与可执行操作 | — |
| `MODEL_NOT_VERIFIED` | 409 | 「请先完成连通性测试」 | — |
| `PROMPT_INJECTION_BLOCKED` | 422 | 「无法处理该请求，请就学习资料提问」 | 安全审计 |
| `AI_SERVICE_UNAVAILABLE` | 503 | 保留输入 + 恢复指引 + 重试 | 告警 |
| `RESOURCE_NOT_FOUND` | 404 | 「资源不存在或已删除」 | — |
| `SESSION_NOT_FOUND` | 404 | 「会话不存在」 | — |
| `INTERNAL_ERROR` | 500 | 「系统异常，请稍后重试（request_id）」 | 错误日志 |

**非 HTTP 失败原因码**：解析 `PARSE_CORRUPTED` / `PARSE_ENCRYPTED` / `PARSE_NO_TEXT` / `PARSE_TIMEOUT` / `PARSE_FAILED`；出题 `INSUFFICIENT_CONTENT` / `AI_GENERATION_ERROR` / `MODEL_UNAVAILABLE` / `OUTPUT_INVALID`；判卷 `GRADING_TIMEOUT` / `GRADING_AI_ERROR` / `GRADING_OUTPUT_INVALID`；报告 `AI_REPORT_ERROR` / `MODEL_UNAVAILABLE` / `OUTPUT_INVALID` / `PDF_RENDER_FAILED`。

## 6. SSE 事件契约（API-12）

请求头 `Accept: text/event-stream`；响应 `Content-Type: text/event-stream; charset=utf-8`（`Cache-Control: no-cache`、`X-Accel-Buffering: no`）。格式：

```text
event: citations
data: {"citations":[{"chunk_id":"...","document_id":"...","document_name":"...","page_or_section":"p12","chunk_index":0,"excerpt":"..."}]}

event: delta
data: {"text":"增量文本"}

event: done
data: {"message_id":"...","confidence":0.82,"versions":{"model_version":"...","prompt_version":"prompt-v1","knowledge_version":"k-...","rule_version":"rules-v1"},"fallback_used":false,"draft_flag":false}

event: error
data: {"code":"AI_SERVICE_UNAVAILABLE","message":"...","retryable":true,"details":{"fallback_attempted":true,"recovery_hint":"...","continue_from":"..."}}
```

- 无命中仍正常流式返回：`citations:[]`，`delta` 输出「所选资料中未找到相关内容」，`done` 正常；不编造。
- 非流式（未带 `Accept: text/event-stream`）返回同字段 JSON：`{message_id, answer, citations, confidence, versions, fallback_used, draft_flag}`。
- SSE 中断：服务端在生成完成后落库完整消息；前端提示「响应中断，请刷新重试」，重新 GET 会话可看到完整回答。

## 7. 枚举展示映射

`single_choice/true_false/short_answer` → 选择/判断/简答；`easy/medium/hard` → 简单/中等/困难；`parsing/completed/failed` → 解析中/完成/失败；试卷 6 态 → 生成中/已生成/生成失败/答题中/判卷中/答题完成；作答状态 `grading_failed` → 判卷失败；报告 `generating/generated/generation_failed` → 生成中/已生成/生成失败；`guest/admin` → 访客/管理员；`local/domestic/overseas` → 本地/境内/境外；`extract/question` → 解析抽取/题目关联。完整表见 spec「枚举映射」。
