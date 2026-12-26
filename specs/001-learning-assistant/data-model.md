# Phase 1 Data Model: 学习助手

**Feature**: `001-learning-assistant` | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md) | **Contract**: [contracts/api.md](./contracts/api.md)

> 真相来源：spec.md 的 `Contract Addendum · SQLite DDL`、枚举映射、指标口径与澄清记录。本文档给出 ORM 映射与约束说明，实现时以 SQLAlchemy 2.0 声明式模型为准（Alembic 迁移与 DDL 保持一致，禁止裸 SQL 业务操作）。

## 1. 枚举与取值（存储 / API 均用英文码）

| 枚举 | 取值 | 备注 |
|------|------|------|
| `DocumentStatus` | `parsing` / `completed` / `failed` | 资料解析状态；删除用 `deleted_at` 表达 |
| `PaperStatus` | `generating` / `generated` / `generation_failed` / `in_progress` / `grading` / `completed` | 试卷 6 态，单向流转 |
| `AttemptStatus` | `in_progress` / `grading` / `grading_failed` / `completed` | 作答状态；判卷失败为 `grading_failed` |
| `QuestionType` | `single_choice` / `true_false` / `short_answer` | 选择题固定 4 项选项 |
| `Difficulty` | `easy` / `medium` / `hard` | 展示：简单 / 中等 / 困难 |
| `Role` | `guest` / `admin` | 会话角色/访问模式 |
| `KnowledgeSource` | `extract` / `question` | 知识点来源（解析抽取 / 题目补建） |
| `ReportStatus` | `generating` / `generated` / `generation_failed` | 报告状态 |
| `TaskType` | `parse_document` / `extract_knowledge` / `generate_paper` / `grade_attempt` / `generate_report` / `cleanup_logs` | 后台任务类型 |
| `TaskStatus` | `pending` / `running` / `succeeded` / `failed` | 后台任务状态 |
| `ModelRegion` | `local` / `domestic` / `overseas` | 境外默认禁用（`ALLOW_OVERSEAS_MODEL=false`） |
| `ConnectivityStatus` | `unknown` / `ok` / `failed` | 模型连通性 |
| `FeedbackTarget` | `chat_message` / `question_answer` | 字段级反馈对象 |
| `AiLogTaskType` | `chat` / `knowledge_extract` / `paper_generate` / `grading` / `report_generate` / `embedding` | AI 调用日志任务分类 |
| `AiLogStatus` | `success` / `failed` | AI 调用状态 |
| 笔记保存状态（前端态，不落库） | `saving` / `saved` / `failed` | 中文：保存中 / 已自动保存 / 保存失败 |
| 知识点等级（派生，不落库） | `not_started` / `beginner` / `familiar` / `mastered` | 无测评记录=待学习；有记录且 0–59=入门；60–79=熟悉；80–100=掌握；薄弱=有记录且 <60 |

## 2. 实体关系

```text
admin_accounts 1──N admin_sessions
documents 1──N chunks
documents 1──N knowledge_points (按资料独立存储；展示层按 normalized_name 跨资料聚合)
documents 1──1 notes
documents 1──N paper_documents N──1 papers
papers 1──N questions
papers 1──N exam_attempts 1──N question_answers N──1 questions
chat_sessions 1──N chat_messages
papers (paper_documents) N──N documents
reports / access_logs / audit_logs / analytics_events：业务日志（独立或弱关联）
model_configs：当前生效 1 条（部分唯一索引）+ 历史
ai_call_logs 1──N feedback_records（逻辑 1—1，字段级允许多条）
privacy_consents / task_jobs：独立
```

## 3. 表定义（22 张；与 spec DDL 一致）

### 3.1 账号、会话与隐私

| 表 | 字段（类型/约束） | 索引/唯一 | 说明 |
|----|-------------------|-----------|------|
| `admin_accounts` | `id TEXT PK`；`username TEXT NOT NULL UNIQUE`；`password_hash TEXT NOT NULL`；`created_at DATETIME NOT NULL`；`last_login_at DATETIME` | UNIQUE(username) | 单管理员；加盐哈希（Argon2/bcrypt 由实现选定，推荐 Argon2id） |
| `admin_sessions` | `id TEXT PK`；`admin_id TEXT NOT NULL FK→admin_accounts ON DELETE CASCADE`；`token_hash TEXT NOT NULL UNIQUE`；`expires_at DATETIME NOT NULL`；`revoked_at DATETIME`；`created_at DATETIME NOT NULL` | UNIQUE(token_hash)；idx(expires_at) | Token 不透明随机值，DB 仅存 SHA-256；固定 24h 过期（`SESSION_TTL_HOURS`） |
| `privacy_consents` | `id INTEGER PK AUTOINCREMENT`；`session_tag TEXT`；`notice_version TEXT NOT NULL`；`consented_at DATETIME NOT NULL`；`ip_masked TEXT` | UNIQUE(session_tag, notice_version) | 记录显式同意（`la_session_tag` + 告知版本）；无原始 IP |

### 3.2 资料与知识点

| 表 | 字段（类型/约束） | 索引/唯一 | 说明 |
|----|-------------------|-----------|------|
| `documents` | `id TEXT PK`；`file_name TEXT NOT NULL`；`file_type TEXT NOT NULL CHECK IN (pdf,ppt,pptx,md)`；`size_bytes INTEGER NOT NULL CHECK >0`；`page_count INTEGER`；`storage_path TEXT NOT NULL`；`status TEXT NOT NULL CHECK IN (parsing,completed,failed)`；`fail_code TEXT`；`fail_reason TEXT`；`chunk_count INTEGER NOT NULL DEFAULT 0`；`knowledge_version TEXT`；`parsed_at DATETIME`；`deleted_at DATETIME`；`created_at DATETIME NOT NULL` | idx(status, created_at)；idx(deleted_at) | 软删除；`storage_path` 为相对 `UPLOAD_DIR` 的安全路径 `{doc_id}/{sanitized_name}` |
| `chunks` | `id TEXT PK`；`document_id TEXT NOT NULL FK→documents ON DELETE RESTRICT`；`content TEXT NOT NULL`；`page_or_section TEXT`；`chunk_index INTEGER NOT NULL`；`knowledge_version TEXT`；`embedding BLOB`；`embedding_model TEXT`；`created_at DATETIME NOT NULL` | UNIQUE(document_id, chunk_index)；idx(document_id) | `embedding` 为 float32 小端 256 维字节（hashing-v1 默认）；检索按 `document_id` + 资料完成过滤 |
| `knowledge_points` | `id TEXT PRIMARY KEY`；`document_id TEXT NOT NULL FK→documents ON DELETE RESTRICT`；`name TEXT NOT NULL`；`normalized_name TEXT NOT NULL`；`source TEXT NOT NULL DEFAULT 'extract' CHECK IN (extract,question)`；`created_at DATETIME NOT NULL` | UNIQUE(document_id, normalized_name)；idx(document_id)；idx(normalized_name) | 底层按资料独立；展示层按 `normalized_name` 聚合；`mastery/assessment_count` 不落库 |

**知识点归一化**：`normalized_name = normalize(name)`：Unicode NFKC → 去首尾空白 → 连续空白折为单个空格 → ASCII 字母小写 → 去除首尾中英文标点（`.,;:!?，。；：！？、`）。展示名取聚合组内最早创建记录 `name`（`created_at, id` 升序）。

### 3.3 对话

| 表 | 字段（类型/约束） | 索引/唯一 | 说明 |
|----|-------------------|-----------|------|
| `chat_sessions` | `id TEXT PK`；`role TEXT NOT NULL CHECK IN (guest,admin)`；`owner_key TEXT NOT NULL`；`selected_document_id TEXT FK→documents ON DELETE RESTRICT`（可空=普通对话，仅管理员）；`api_enabled INTEGER NOT NULL DEFAULT 0 CHECK IN (0,1)`；`created_at DATETIME NOT NULL`；`updated_at DATETIME NOT NULL` | idx(owner_key)；idx(created_at) | `selected_document_id` 创建后不可变；访客必须非空且 `api_enabled=0` |
| `chat_messages` | `id TEXT PK`；`session_id TEXT NOT NULL FK→chat_sessions ON DELETE CASCADE`；`question TEXT NOT NULL`；`answer TEXT`；`citations JSON`；`confidence REAL`；`model_version TEXT`；`prompt_version TEXT`；`knowledge_version TEXT`；`rule_version TEXT`；`fallback_used INTEGER NOT NULL DEFAULT 0 CHECK IN (0,1)`；`draft_flag INTEGER NOT NULL DEFAULT 0 CHECK IN (0,1)`；`ai_log_id INTEGER FK→ai_call_logs ON DELETE SET NULL`；`created_at DATETIME NOT NULL` | idx(session_id, created_at) | `citations` 元素：`{chunk_id, document_id, document_name, page_or_section, chunk_index, excerpt}`；会话历史列表仅 `message_count≥1` |

### 3.4 测评

| 表 | 字段（类型/约束） | 索引/唯一 | 说明 |
|----|-------------------|-----------|------|
| `papers` | `id TEXT PK`；`status TEXT NOT NULL CHECK IN (generating,generated,generation_failed,in_progress,grading,completed)`；`requested_question_count INTEGER NOT NULL CHECK BETWEEN 1 AND 50`；`requested_type_counts JSON NOT NULL`；`question_count INTEGER`；`score REAL CHECK NULL OR BETWEEN 0 AND 100`；`fail_code TEXT`；`fail_reason TEXT`；`created_at DATETIME NOT NULL`；`updated_at DATETIME NOT NULL` | idx(created_at)；idx(status) | `requested_type_counts={single_choice,true_false,short_answer}`，合计=requested_question_count；`question_count` 为实际生成数 |
| `paper_documents` | `paper_id TEXT NOT NULL FK→papers ON DELETE CASCADE`；`document_id TEXT NOT NULL FK→documents ON DELETE RESTRICT`；`source_file_name TEXT NOT NULL`；`source_deleted INTEGER NOT NULL DEFAULT 0` | PK(paper_id, document_id) | 资料删除时置 `source_deleted=1` 并保留文件名快照 |
| `questions` | `id TEXT PK`；`paper_id TEXT NOT NULL FK→papers ON DELETE CASCADE`；`order_index INTEGER NOT NULL`；`type TEXT NOT NULL CHECK IN (single_choice,true_false,short_answer)`；`difficulty TEXT NOT NULL CHECK IN (easy,medium,hard)`；`content TEXT NOT NULL`；`options JSON`；`standard_answer TEXT NOT NULL`；`scoring_points JSON`；`knowledge_points JSON`；`created_at DATETIME NOT NULL` | UNIQUE(paper_id, order_index) | JSON 结构见 §5；选择题 4 选项；判断题固定 true/false；简答 scoring_points≥1 |
| `exam_attempts` | `id TEXT PK`；`paper_id TEXT NOT NULL FK→papers ON DELETE RESTRICT`；`status TEXT NOT NULL CHECK IN (in_progress,grading,grading_failed,completed)`；`score REAL CHECK NULL OR BETWEEN 0 AND 100`；`correct_count INTEGER`；`wrong_count INTEGER`；`duration_ms INTEGER`；`timeout_flag INTEGER NOT NULL DEFAULT 0`；`abandoned INTEGER NOT NULL DEFAULT 0`；`grading_fail_code TEXT`；`grading_fail_reason TEXT`；`started_at DATETIME NOT NULL`；`submitted_at DATETIME`；`graded_at DATETIME`；`created_at DATETIME NOT NULL` | idx(paper_id, status)；UNIQUE(paper_id) WHERE status='in_progress' | 同一试卷仅 1 个进行中作答；重新考试新建 attempt 保留旧记录；2h 超时自动提交并置 `timeout_flag=1` |
| `question_answers` | `id TEXT PK`；`attempt_id TEXT NOT NULL FK→exam_attempts ON DELETE CASCADE`；`question_id TEXT NOT NULL FK→questions ON DELETE RESTRICT`；`user_answer TEXT`；`is_correct INTEGER`；`score REAL`；`max_score REAL NOT NULL`；`ai_comment JSON`；`graded_by TEXT CHECK IN (rule,ai)` | UNIQUE(attempt_id, question_id)；idx(attempt_id) | `user_answer=null` 视为未作答；`ai_comment` 见 §5；完成后不得为 null |

### 3.5 笔记、报告与日志

| 表 | 字段（类型/约束） | 索引/唯一 | 说明 |
|----|-------------------|-----------|------|
| `notes` | `document_id TEXT PK FK→documents ON DELETE RESTRICT`；`content TEXT NOT NULL DEFAULT ''`；`updated_at DATETIME NOT NULL` | PK(document_id) | 1—1 资料；自动保存 upsert（幂等）；删除资料时物理删除 |
| `reports` | `id TEXT PK`；`date_from TEXT NOT NULL`（YYYY-MM-DD）；`date_to TEXT NOT NULL`；`version INTEGER NOT NULL CHECK >=1`；`status TEXT NOT NULL CHECK IN (generating,generated,generation_failed)`；`summary_json JSON`；`md_path TEXT`；`pdf_path TEXT`；`fail_code TEXT`；`fail_reason TEXT`；`created_at DATETIME NOT NULL`；`completed_at DATETIME` | UNIQUE(date_from, date_to, version)；idx(created_at) | `summary_json` 结构见 spec 报告生成口径；版本号对同一日期对递增 |
| `access_logs` | `id INTEGER PK AUTOINCREMENT`；`ip_encrypted TEXT NOT NULL`；`ip_masked TEXT NOT NULL`；`access_time DATETIME NOT NULL`；`path TEXT NOT NULL`；`mode TEXT NOT NULL CHECK IN (guest,admin)`；`user_agent_hash TEXT`；`session_tag TEXT`；`created_at DATETIME NOT NULL` | idx(access_time)；idx(mode, access_time) | 仅页面访问上报；原始 IP 加密、仅密文；脱敏展示；90 天清理并写审计 |
| `model_configs` | `id TEXT PK`；`provider TEXT NOT NULL`；`region TEXT NOT NULL CHECK IN (local,domestic,overseas)`；`base_url TEXT NOT NULL`；`model_name TEXT NOT NULL`；`api_key_encrypted TEXT NOT NULL`；`timeout_s INTEGER NOT NULL DEFAULT 30 CHECK >0`；`enabled INTEGER NOT NULL DEFAULT 1`；`connectivity_status TEXT NOT NULL DEFAULT 'unknown'`；`connectivity_checked_at DATETIME`；`is_active INTEGER NOT NULL DEFAULT 0`；`created_at DATETIME NOT NULL`；`updated_at DATETIME NOT NULL` | UNIQUE(is_active) WHERE is_active=1 | 密钥加密、接口永不回显；激活需连通性=ok；境外默认 403 拦截；切换只影响新调用 |
| `ai_call_logs` | `id INTEGER PK AUTOINCREMENT`；`task_type TEXT NOT NULL CHECK IN (chat,knowledge_extract,paper_generate,grading,report_generate,embedding)`；`input_ref TEXT`；`output_ref TEXT`；`model_version TEXT NOT NULL`；`prompt_version TEXT NOT NULL`；`knowledge_version TEXT`；`rule_version TEXT NOT NULL`；`latency_ms INTEGER`；`token_usage JSON`；`fallback_used INTEGER NOT NULL DEFAULT 0`；`status TEXT NOT NULL DEFAULT 'success' CHECK IN (success,failed)`；`error_code TEXT`；`created_at DATETIME NOT NULL` | idx(created_at)；idx(task_type, model_version, created_at) | 四版本必填；不存原文；180 天清理 |
| `feedback_records` | `id INTEGER PK AUTOINCREMENT`；`ai_log_id INTEGER FK→ai_call_logs ON DELETE SET NULL`；`target_type TEXT NOT NULL CHECK IN (chat_message,question_answer)`；`target_id TEXT NOT NULL`；`field_name TEXT NOT NULL`；`reason TEXT`；`corrected_value TEXT`；`created_at DATETIME NOT NULL` | idx(target_type, target_id) | 字段级反馈；同目标同字段多条时取最新一条生效 |
| `audit_logs` | `id INTEGER PK AUTOINCREMENT`；`event_type TEXT NOT NULL`；`actor TEXT NOT NULL`；`target TEXT`；`detail JSON`；`request_id TEXT`；`created_at DATETIME NOT NULL` | idx(event_type, created_at) | 登录/资料删除/模型配置变更/日志清理/越权/导出/注入拦截等；只追加；留存 ≥180 天（默认不自动删除） |
| `task_jobs` | `id TEXT PK`；`task_type TEXT NOT NULL CHECK IN (parse_document,extract_knowledge,generate_paper,grade_attempt,generate_report,cleanup_logs)`；`target_type TEXT NOT NULL`；`target_id TEXT NOT NULL`；`idempotency_key TEXT NOT NULL UNIQUE`；`status TEXT NOT NULL CHECK IN (pending,running,succeeded,failed)`；`attempts INTEGER NOT NULL DEFAULT 0`；`max_attempts INTEGER NOT NULL DEFAULT 2`；`payload JSON`；`error_code TEXT`；`error_message TEXT`；`available_at DATETIME`；`started_at DATETIME`；`finished_at DATETIME`；`created_at DATETIME NOT NULL` | UNIQUE(idempotency_key)；idx(status, available_at) | 幂等键：`parse:{doc_id}` / `extract:{doc_id}` / `generate:{paper_id}` / `grade:{attempt_id}` / `report:{report_id}` / `cleanup:{date}`；同一幂等键同时仅 1 个 pending/running；失败自动重试 1 次，可手动重试 |
| `analytics_events` | `id INTEGER PK AUTOINCREMENT`；`event_name TEXT NOT NULL`；`payload JSON`；`created_at DATETIME NOT NULL` | idx(event_name, created_at) | 按 NFR-010 采集，payload 不含原始 IP |

## 4. 外键与删除策略

- 外键默认 `ON DELETE RESTRICT`；仅以下显式 CASCADE：`admin_sessions.admin_id`、`chat_messages.session_id`、`paper_documents.paper_id`、`questions.paper_id`、`question_answers.attempt_id`。
- **资料删除**：`documents.deleted_at` 软删除；取消进行中解析任务；`chunks`、`notes`、该资料 `knowledge_points` 物理删除；`paper_documents.source_deleted=1` 保留 `source_file_name`；历史试卷/作答/报告/AI 日志/审计不级联删除；既有 `chat_messages` 引用保留但展示「来源资料已删除」；列表/下拉/可选资料/进度统计/掌握度聚合过滤 `deleted_at IS NOT NULL`；删除写审计。
- **AI 日志与反馈**：`feedback_records.ai_log_id` 可空（`ON DELETE SET NULL`），按 `target_type+target_id` 定位。
- **模型配置**：`is_active` 部分唯一索引保证最多 1 条生效；切换不修改历史记录四版本。

## 5. 题目 / 作答 JSON 结构与校验

```json
{
  "single_choice": {
    "options": [{"key": "A", "text": "..."}, {"key": "B", "text": "..."}, {"key": "C", "text": "..."}, {"key": "D", "text": "..."}],
    "standard_answer": "A",
    "scoring_points": null,
    "user_answer": "A"
  },
  "true_false": {
    "options": [{"key": "true", "text": "正确"}, {"key": "false", "text": "错误"}],
    "standard_answer": "true",
    "scoring_points": null,
    "user_answer": "false"
  },
  "short_answer": {
    "options": null,
    "standard_answer": "参考答案文本",
    "scoring_points": [{"point": "要点 1", "weight": 1}, {"point": "要点 2", "weight": 1}],
    "user_answer": "用户自由文本"
  },
  "ai_comment": {
    "score": 8.3,
    "max_score": 10.0,
    "correct_points": ["..."],
    "weak_points": ["..."],
    "improvement": "...",
    "point_hits": [{"point": "要点 1", "hit": true}, {"point": "要点 2", "hit": false}]
  }
}
```

**校验规则（Pydantic）**：

- `single_choice`：`options` 恰 4 项，key 互异且为 A/B/C/D；`standard_answer` ∈ {A,B,C,D}；`user_answer` 为 `null` 或 ∈ {A,B,C,D}；`scoring_points=null`。
- `true_false`：`options` 固定两项 `true/false`；`standard_answer`/`user_answer` 为 `"true"|"false"|null`。
- `short_answer`：`options=null`；`standard_answer` 非空文本；`scoring_points` 至少 1 项，每项 `{point:非空字符串, weight:1}`；`user_answer` 为 `null` 或文本。
- `ai_comment`：字段完整；`point_hits` 与 `scoring_points` 的要点集合/顺序一致（简答题）；`score ∈ [0, max_score]`；客观题 `point_hits=[]`；判卷完成后 `ai_comment` 非 null。
- 判分：客观题精确匹配得满分/0 分；简答 `score = max_score × 命中要点数 ÷ 要点总数`（等权，`weight` 固定 1 不参与加权）；每题满分 `100/N`；总分=各题得分之和四舍五入 1 位小数；知识点得分率=关联题得分和 ÷ 关联题满分和（一题多知识点分别计入）。
- 结构化异常：出题缺字段/选项非 4 项→`OUTPUT_INVALID`（生成失败）；判卷 `point_hits` 不匹配等→`GRADING_OUTPUT_INVALID`（`grading_failed`）。

## 6. 状态机（数据库约束 + 服务层强制）

**资料解析**

| 当前 | 事件 | 目标 | 约束 |
|------|------|------|------|
| （无） | 上传成功 | `parsing` | 单文件；创建唯一解析任务 |
| `parsing` | 解析成功（文本提取+切片入库） | `completed` | 可进入学习下拉/测评；知识点抽取独立异步（失败不影响完成） |
| `parsing` | 解析失败/超时 | `failed` | `fail_code`+原因；提供重试/删除 |
| `failed` | 重试 | `parsing` | 幂等：同资料同时仅 1 个进行中解析任务 |
| 任意 | 确认删除 | 软删除（`deleted_at`） | 取消进行中任务；保留试卷/报告快照 |

**试卷 / 作答**

| 当前 | 事件 | 目标 | 约束 |
|------|------|------|------|
| （无） | 创建试卷 | `generating` | 立即落库，后台异步出题 |
| `generating` | 出题成功 | `generated` | `question_count` 实际题数；题目结构校验通过 |
| `generating` | 出题失败 | `generation_failed` | 展示原因；可重新生成（新建试卷记录） |
| `generated`/`completed` | 进入考试 | `in_progress` | 已有 `in_progress` 作答则返回现有 attempt；否则新建 |
| `in_progress` | 放弃并确认 | `completed` | `score=0`、`abandoned=1`；保留已作答快照 |
| `in_progress` | 提交 / 2h 超时 | `grading` | 幂等键=attempt_id；超时置 `timeout_flag=1` |
| `grading` | 判卷成功 | `completed` | 写分数/对错数/耗时/逐题点评 |
| `grading` | 判卷失败 | `grading_failed` | 保留客观题得分；可 `regrade`；不置 0 |
| `grading_failed` | 重试判卷 | `grading` | 条件更新防并发 |
| `completed` | 重新考试 | `in_progress` | 新 attempt，旧记录保留；paper 状态回 `in_progress` |

**报告**：`generating` → `generated` / `generation_failed`（`fail_code` 含 `PDF_RENDER_FAILED` 时 md 仍可下载；`retry` 仅 `generation_failed`，同记录重置 `generating`）。

**任务**：`pending` → `running` → `succeeded` / `failed`；`failed` 可手动重置入队；同一幂等键同时只允许 1 个 `pending/running`。

所有状态检查使用条件更新 `UPDATE table SET status=:new ... WHERE id=:id AND status=:expected` 并校验 `rowcount==1`（SQLAlchemy `update()` 语句，不写裸 SQL）；失败抛领域异常 → 409 `INVALID_STATE`。

## 7. 派生指标口径

- **掌握度（单知识点）**：按 `normalized_name` 跨资料聚合；从包含该知识点的非放弃且 `completed` 作答中取最近 3 次，按最近 50%/上一次 30%/再上一次 20% 加权 ×100；不足 3 次按实际次数归一化；未包含该知识点的测评不计入分母；无测评记录为 0。
- **掌握份数**：未删除且 `completed`、至少含 1 个知识点、全部知识点均有测评记录且掌握度 ≥80 的资料数。
- **学习次数**：全部非空会话（访客+管理员）按 `session_id` 去重计数。
- **平均分**：对范围（进度页=全量；报告=日期范围内）已完成的非放弃作答，按试卷取最近一次分数后算术平均，四舍五入 1 位；无记录 `null`（显示「--」）。
- **薄弱点个数**：有测评记录且掌握度 <60 的归一化知识点去重数（不含已删除资料）。
- **正确率**：答对题数 ÷ 已作答的客观题与可判简答题总数（未作答不计入分母）。
- **作答耗时**：`started_at` 到提交/放弃/自动提交的服务端毫秒差。
- **等级**：无测评记录=待学习；有记录且 0–59=入门；60–79=熟悉；80–100=掌握。

聚合实现：服务层用 ORM 查询相关 `exam_attempts` + `question_answers` + `questions`（JSON `knowledge_points` 在 Python 归一化后归组）计算，结果不落库；个人规模（≤200 文档）可接受，禁止在聚合中拼裸 SQL。

## 8. 数据生命周期与合规

| 数据 | 留存 / 清理 | 删除触发 |
|------|-------------|----------|
| 资料 / 切片 / 知识点 / 笔记 | 保留至管理员删除 | 软删除资料；chunks/notes/本资料知识点物理删除；7 天内完成备份清理（`BACKUP_PURGE_DAYS`；无备份则 no-op） |
| 访问日志 | 90 天（`ACCESS_LOG_RETENTION_DAYS`） | `cleanup_logs` 按 `access_time` 删除并写审计 `access_log_cleanup` |
| AI 调用日志 | 180 天（`AI_LOG_RETENTION_DAYS`） | `cleanup_logs` 删除 |
| 审计日志 | ≥180 天，默认不自动删除 | 仅人工/后续合规流程；导出 CSV |
| 空会话 | 创建 24h 且无消息 | `cleanup_logs` 清理（不影响统计与历史列表） |
| 隐私同意记录 | 随留存策略保留 | 用于报告 `consent_required` 校验 |

- `api_key_encrypted`、`ip_encrypted` 由 `EncryptedString`（Fernet/AES-GCM，`ENCRYPTION_KEY`，密文前缀 `enc:v1:`）自动加解密；DTO 永不返回密文/明文 Key；响应仅 `has_api_key` 与 `ip_masked`。
- PII 脱敏在读取后的模型调用/展示/导出路径执行（`mask_pii` 纯函数），库内原文不变；日志只记命中类别与数量。
- 原始 IP 仅 `ip_encrypted`；`ip_masked` 按 IPv4/IPv6 规则；`TRUST_PROXY_HEADERS=false` 默认取 TCP 直连 IP。
- 审计事件：登录成功/失败、资料删除、模型配置新增/更新/激活/停用、访问日志清理、越权拦截、Prompt 注入拦截、数据导出（含 include 列表）。

## 9. SQLAlchemy 模型约定

- `DeclarativeBase` + `Mapped[...]`/`mapped_column`；`UUID → String(36)`（`default=lambda: str(uuid4())`）；时间 `DateTime(timezone=True)` 统一 UTC；枚举 `Enum(EnumClass, native_enum=False, validate_strings=True)` + `CheckConstraint`；`JSON` 字段写入前 Pydantic 校验；`relationship(..., back_populates=..., lazy="selectin")`。
- `EncryptedString` `TypeDecorator` 用于 `model_configs.api_key_encrypted`、`access_logs.ip_encrypted`；连接事件设置 SQLite PRAGMA（`foreign_keys`、`journal_mode=WAL`、`busy_timeout=5000`）。
- 索引/唯一/检查约束在 `__table_args__` 声明；部分唯一索引：`uq_model_configs_active`（`is_active=1`）、`uq_attempts_paper_in_progress`（`status='in_progress'`）。
- 模型类清单（22）：`AdminAccount`、`AdminSession`、`PrivacyConsent`、`Document`、`Chunk`、`KnowledgePoint`、`ChatSession`、`ChatMessage`、`Paper`、`PaperDocument`、`Question`、`ExamAttempt`、`QuestionAnswer`、`Note`、`Report`、`AccessLog`、`ModelConfig`、`AiCallLog`、`FeedbackRecord`、`AuditLog`、`TaskJob`、`AnalyticsEvent`。
- 无 Repository 抽象层（避免过度设计）：路由只做校验与编排，服务层直接使用 `AsyncSession` ORM 查询/写入；同一业务动作一个事务，状态流转条件更新。
