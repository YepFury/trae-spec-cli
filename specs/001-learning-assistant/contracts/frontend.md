# Frontend Contract: Vue 3 + TypeScript + Vite

**Feature**: `001-learning-assistant` | **Date**: 2026-12-26 | **API 契约**: [api.md](./api.md) | **Spec**: [../spec.md](../spec.md)

## 1. 工程与目录约定

```text
frontend/
├── index.html
├── package.json
├── vite.config.ts                 # /api proxy → http://127.0.0.1:8000；@ 别名；构建输出 dist
├── tsconfig.json / tsconfig.app.json / tsconfig.node.json
├── eslint.config.js / .prettierrc.json
├── src/
│   ├── main.ts / App.vue
│   ├── router/ (index.ts, guards.ts, routes.ts)
│   ├── stores/ (auth.ts, app.ts, learning.ts, documents.ts, papers.ts, exam.ts, progress.ts, reports.ts, accessLogs.ts, modelConfig.ts)
│   ├── api/ (client.ts, auth.ts, public.ts, learning.ts, chat.ts, documents.ts, papers.ts, exams.ts, progress.ts, reports.ts, accessLogs.ts, modelConfigs.ts, aiLogs.ts, audit.ts, export.ts)
│   ├── types/ (enums.ts, api.ts, models.ts, chat.ts, paper.ts, progress.ts, report.ts, export.ts)
│   ├── composables/ (usePolling.ts, useNoteAutosave.ts, useExamDraft.ts, useExamTimer.ts, useSseChat.ts, usePagination.ts, usePrivacyConsent.ts, useConfirm.ts)
│   ├── components/
│   │   ├── common/ (AppLayout.vue, RoleNav.vue, EmptyState.vue, ErrorState.vue, LoadingBlock.vue, StatusTag.vue, PaginationBar.vue, ConfirmDialogHost.vue, ExportDialog.vue)
│   │   ├── learning/ (SessionHistoryList.vue, DocumentSelect.vue, ApiSwitch.vue, ChatMessageList.vue, CitationList.vue, ChatComposer.vue, FeedbackDialog.vue)
│   │   ├── documents/ (UploadDropzone.vue, DocumentTable.vue, DocumentStatusCell.vue, NoteEditor.vue, NoteSlider.vue)
│   │   ├── papers/ (CreatePaperDialog.vue, PaperTable.vue, ExamQuestionCard.vue, ResultDonut.vue, ResultQuestionItem.vue)
│   │   ├── progress/ (StatCards.vue, MasteryRadar.vue, KnowledgeList.vue, WeakPointList.vue)
│   │   └── reports/ (ReportTable.vue, ReportCreateDialog.vue, ReportPreviewDialog.vue)
│   ├── views/ (LoginView.vue, LearningView.vue, DocumentsView.vue, PapersView.vue, ExamView.vue, ResultView.vue, ProgressView.vue, ReportsView.vue, AccessLogsView.vue, ModelConfigView.vue)
│   ├── styles/ (tokens.css, element-overrides.css, base.css)
│   └── utils/ (datetime.ts, format.ts, storage.ts, error.ts, copy.ts)
└── tests/ (setup.ts, unit/, components/, composables/, router/)
```

**组件规范（宪法原则 III 强制）**

- 所有 `.vue` 使用 `<script setup lang="ts">` + Composition API；禁止 Options API；禁止纯 `.js`/`.jsx` 组件。
- Props 用 `defineProps<Props>()` / `withDefaults`；事件用 `defineEmits<{ (e: 'save', payload: string): void }>()` 或类型字面量；禁止 `any`（必要时 `unknown` + 类型守卫）。
- 组件单一职责：`views/` 负责页面编排与路由参数，`components/` 负责展示/交互，`composables/` 负责可复用逻辑，`api/` 负责 HTTP，`stores/` 负责状态。
- 样式：`<style scoped>` + 设计 token（CSS 变量）；金色选中态 token（保证对比度 ≥4.5:1，并配勾选图标/`aria-selected`）；通用控件与 SVG 图表由原生 Vue 组件实现并统一使用 token（T220 对齐，不引入 Element Plus/ECharts）。

## 2. 路由与守卫

| 路由 | 视图（懒加载） | `meta.requiresAdmin` | 空态/异常/重定向 |
|------|----------------|----------------------|-------------------|
| `/login` | `LoginView` | false | 已登录访问 → `/learning`；登录失败展示「账号或密码错误」；成功后回跳 `redirect` 或 `/learning` |
| `/learning` | `LearningView`（默认） | false | 无完成资料空态「请先上传并等待资料解析完成」（访客提示联系管理员）；访客无普通对话/外接开关；历史会话切换，来源资料已删除时只读 |
| `/documents` | `DocumentsView` | true | 未登录/访客 → `/login?redirect=/documents`；空列表引导上传 |
| `/papers` | `PapersView` | true | 空列表引导创建；生成中轮询；失败原因+重新生成 |
| `/papers/:paperId/exam` | `ExamView` | true | 非 `in_progress` 按 API 结果跳转列表/结果页；本地草稿恢复；无题/加载失败态 |
| `/papers/:paperId/result` | `ResultView` | true | 未完成跳回 `/papers`；圆环 + 统计 + 逐题展开 + 当前试卷历史 |
| `/progress` | `ProgressView` | true | 5 卡片空态「--」/0；雷达/知识点/薄弱点；笔记编辑 |
| `/reports` | `ReportsView` | true | 空列表引导；日期范围生成弹窗；生成中轮询；md/pdf 预览下载；失败原因+重试 |
| `/access-logs` | `AccessLogsView` | true | 日期/模式筛选；空态；仅脱敏字段 |
| `/settings/model` | `ModelConfigView` | true | 配置/测试/激活/停用；密钥不回显；敏感操作二次确认 |
| `/:pathMatch(.*)*` | 重定向 `/learning` | — | 提示「页面不存在」 |

**守卫（`router/guards.ts`）**：`beforeEach` 检查 `meta.requiresAdmin`：无 Token → `/login?redirect=<fullPath>`；有 Token 但 `auth.user` 未加载 → 调 `auth.ensureLoaded()`（`GET /api/auth/me`），401 由 client 统一清 Token 并回登录；公开路由放行。导航栏由 `auth.isAdmin` 控制（访客仅「学习」）。404 重定向 `/learning`。

## 3. 全局 TS 类型（`src/types/`）

- `enums.ts`：与后端枚举一致的字符串字面量联合 + 中文展示映射常量：`DocumentStatus`、`PaperStatus`、`AttemptStatus`、`QuestionType`、`Difficulty`、`Role`、`ReportStatus`、`ModelRegion`、`ConnectivityStatus`、`KnowledgeLevel`、`NoteSaveStatus`。
- `api.ts`：`PageResult<T> = {items:T[]; total:number; page:number; page_size:number}`；`ErrorEnvelope = {error:{code:string; message:string; details:unknown[]; request_id:string}}`；`ApiError` 类（`code/httpStatus/message/details/requestId`）；`SseEventMap = {citations: CitationsPayload; delta:{text:string}; done: DonePayload; error: SseErrorPayload}`。
- `models.ts`：`DocumentDto`、`DocumentOption`、`ChatSessionDto`、`ChatMessageDto`、`Citation`、`PaperDto`、`PaperDetailDto`、`ExamAttemptDto`、`ExamQuestionDto`（答题中无答案字段）、`QuestionResultDto`、`ExamResultDto`、`ProgressOverviewDto`、`KnowledgePointView`、`WeakPointView`、`ReportDto`、`ReportSummary`、`AccessLogDto`、`ModelConfigDto`、`AiLogDto`、`AuditLogDto`、`PublicContextDto`、`ConsentPayload`。
- 所有接口请求/响应类型集中在 `api/*.ts` 导出；组件/store 禁止另行声明近似重复类型；DTO 字段与 `contracts/api.md` 同名（snake_case）。
- 复用常量：`copy.ts` 存放 spec「前端提示文案（强制一致）」全部文案键（`msg_upload_success` 等），页面不得硬编码同义文案。

## 4. 状态管理（Pinia setup store）

| Store | 关键 state | 关键 actions / getters | 对应接口 |
|-------|-----------|------------------------|----------|
| `auth` | `token`（sessionStorage `la_admin_token` 初始化）、`user`、`expiresAt`、`ready` | `login`、`logout`、`ensureLoaded`、`clear`；getter `isAdmin` | API-01/02/03 |
| `app` | `context`、`consentRequired`、`consentVersion`、`initialized` | `bootstrap`（API-04）、`consent`（API-05）、`reportVisit`（API-06） | API-04/05/06 |
| `learning` | `documents`（完成资料）、`sessions`（历史列表）、`currentSessionId`、`currentSession`、`messages`、`sending`、`streamingText`、`draftQuestion` | `loadDocuments`、`loadSessions`、`createSession`、`switchSession`、`sendQuestion`、`feedBack`、`handleLockedSwitch` | API-07/09/10/11/12/13/50 |
| `documents` | `items`、`page`、`total`、`uploading`、`polling` | `load`、`upload(file)`、`retry`、`remove`、`pollUntilTerminal` | API-15~19 |
| `papers` | `items`、`page`、`total`、`creating`、`polling` | `load`、`create({document_ids, question_count, type_counts})`、`regenerate`、`startExam` | API-20~24 |
| `exam` | `attempt`、`questions`、`answers`、`remainingMs`、`submitting` | `loadAttempt`、`choose`、`setShortAnswer`、`restoreDraft`、`submit`、`abandon`、`regrade`、`loadResult` | API-25~29 |
| `progress` | `overview`、`loading` | `loadOverview`、`loadNote(docId)`、`saveNote(docId, content)`、`deleteNote` | API-30~33 |
| `reports` | `items`、`page`、`total`、`polling` | `load`、`create(range)`、`poll`、`retry`、`previewUrl`、`downloadUrl` | API-34~39 |
| `accessLogs` | `items`、`page`、`total`、`filters` | `load`、`setFilters` | API-40 |
| `modelConfigs` | `items`、`testingId` | `load`、`create`、`update`、`test`、`activate`、`deactivate` | API-41~46 |

- 组件只调用 store action 或 composable，不直接 `fetch`（`api/` 模块除外）。
- 服务端数据不复制到本地 state 做双向绑定；编辑态（笔记、考试作答）使用本地 ref + 草稿，提交/保存后回写。
- 跨页面状态（如 `progress` 的笔记保存状态）保持 store 内单一来源。

## 5. API 客户端与联调约定

- `api/client.ts`：自研 `fetch` 封装：`request<T>(path, {method, query, body, headers, signal})`；自动附加 `Authorization: Bearer`（若有 Token）；自动设置 JSON 头（FormData 例外）；解析 2xx 返回 JSON 或 `Blob`（下载）；非 2xx 解析 `ErrorEnvelope` 抛 `ApiError`；网络错误抛 `ApiError{code:"NETWORK_ERROR"}`；统一读取响应头 `X-Request-ID`。
- 401 处理：`client` 触发注册的 `onUnauthorized` 回调（由 `main.ts` 绑定：清 `auth`、跳 `/login?redirect=<当前 fullPath>`、`ElMessage` 提示「会话已过期，请重新登录」）；公共接口不触发 401 跳转。
- SSE：`useSseChat` 使用 `fetch` + `ReadableStream` 解析 `event:/data:` 帧（不使用 `EventSource`，因为接口为 POST 且需 Bearer）；支持 `AbortController` 取消；`citations` 到达即渲染引用；`delta` 追加流式文本；`done` 后用返回值覆盖并落 store；`error` 按 `code/message/retryable/details` 展示并保留输入；连接中断保留已收文本为未完成态，提示「响应中断，请刷新重试」，`loadSession` 可恢复完整消息。
- 上传：`FormData` 字段名 `file`；前端预校验扩展名/大小（≤50MB、单文件）仅用于即时提示，服务端为准；上传成功提示「上传成功，正在解析」并轮询列表；多文件在选文件阶段提示「仅支持单文件上传」且不发送。
- 预览/下载：报告预览 `window.open`/新窗口打开 `GET /api/reports/{id}/preview?format=md|pdf`（需带 Token → 使用 `api` 获取 Blob URL 再打开，或 `<a href>` 通过带 Query Token？**不使用** URL Token；改为 `fetch` + `Blob` + `URL.createObjectURL` 新窗口/下载）；下载用 Blob + 临时 `<a download>`，文件名取 `Content-Disposition`；导出 ZIP 同理（流式 Blob）。
- 轮询 `usePolling`：初始延迟 1s，每次 ×1.5 退避，上限 5s；终态停止；连续 3 次失败保留当前数据并提示「加载失败，点击重试」；`onUnmounted` 自动停止。
- 时间与本地草稿：`utils/datetime.ts` 统一 `formatBeijing(iso)`；`storage.ts` 封装带前缀的 localStorage/sessionStorage（见 §6）。

## 6. 本地存储键（固定）

| 键 | 存储 | 写入方 | 说明 |
|----|------|--------|------|
| `la_admin_token` | sessionStorage | `auth` | 管理员 Bearer Token |
| `la_privacy_consent_version` | localStorage | `app` | 已同意告知版本（仅用于决定是否弹窗；服务端 `privacy_consents` 为准） |
| `la_exam_attempt_{attemptId}` | localStorage | `useExamDraft` | 考试作答草稿；提交/放弃/开始新考试后清除 |
| `la_note_draft_{documentId}` | localStorage | `useNoteAutosave` | 笔记未保存草稿；保存成功清除 |

## 7. 关键交互与组合式函数契约

| 模块 | 契约 |
|------|------|
| 学习页 | 顶部资料下拉（仅完成资料，单选）；访客隐藏普通对话选项与外接 API 开关；管理员可选「普通对话」；切换资料触发「已切换资料，请新建对话」并禁用输入框、高亮「新建对话」；历史会话列表（`GET /api/chat/sessions`）按 `created_at` 倒序，仅非空会话，切换后加载该会话并沿用其锁定资料/开关；`source_deleted=true` 时只读并提示「来源资料已删除，请新建对话」；消息流展示回答、引用列表（点击展开 excerpt + 查看原文 API-08）、草稿/来源不足标记、反馈入口 |
| 资料库页 | 单文件拖拽/点击；上传成功弹窗；列表列：文件名/类型/大小/状态/失败原因/操作；解析中/失败态轮询；删除二次确认文案「删除后不可恢复，已生成的试卷与报告将保留历史快照，确定删除？」；重试幂等 |
| 创建试卷弹窗 | 资料多选（仅完成）；题数 1–50；三个题型数量输入（选择/判断/简答），默认按 50/30/20 最大余数法预填（余数并列 选择>判断>简答）；任一项 <0 或合计≠题数时禁用提交并显示 `msg_type_counts_sum`；提交后列表立即插入「生成中」 |
| 考试页 | 每题卡片（题型/难度标签 + 题干 + 选项/文本框）；选择题 4 选项，选中项金色边框 + 勾选图标 + `aria-selected`，不得仅靠颜色；判断题「正确/错误」；简答多行文本；底部吸底「放弃」「提交」；放弃二次确认（`msg_abandon_confirm`）；草稿 localStorage 恢复；计时基于服务端 `started_at`（`useExamTimer`），本地倒计时到 0 自动提交；提交/放弃后清除草稿 |
| 结果页 | 圆环动画 0→分数（`ResultDonut`，附文本替代 `aria-label`/表格）；对/错题数与耗时（分:秒）；逐题展开正确答案/我的答案/AI 点评；下方当前试卷历史记录（时间倒序，放弃标注「放弃」且不计平均分）；判卷失败显示原因 + 「重试判卷」 |
| 进度页 | 5 卡片（空数据显示「--」/0 + 空态引导）；雷达图（≤12 维度；>12 取掌握度最低 12 个并提示，附文本替代）；知识点列表（掌握度升序+名称，进度条+等级标签）；薄弱知识点区；资料详情笔记：防抖 1500ms 自动保存 + 保存状态 + 本地草稿恢复（`msg_note_draft_restored`）；>8 行折叠 + 滑块（步长 1，范围 [8, 总行数]）+ 全部展开/收起 |
| 报告页 | 生成弹窗选择自定义日期范围（含首尾，北京时间）；无学习行为提示 `msg_no_learning` 禁止生成；生成中轮询；md/pdf 预览与下载；PDF 失败但 md 成功允许下载 md；失败重试 |
| 访问信息页 | 筛选日期范围/模式；表格仅展示脱敏 IP、时间、路径、模式、UA 哈希、会话标识；无原始 IP 字段 |
| 模型配置页 | 列表（不显示 Key，仅 `has_api_key`）；新增/编辑（Key 输入掩码，不写回显）；连通性测试结果；激活前需测试通过（否则提示「请先完成连通性测试」）；变更二次确认；境外区域启用提示被禁用 |
| 导出弹窗（全局管理员） | 右上角菜单「导出我的数据」；7 类多选，默认勾选资料原文件/笔记/测评记录/学习报告；未选禁用并提示 `msg_export_none`；导出流式下载 ZIP；界面注明排除项与 PII 脱敏说明 |
| 隐私告知 | App 启动调 API-04；`consent_required=true` 时显示不可关闭弹窗（含告知文案 + 「我知道了」）；点击确认调 API-05 后关闭并写入本地同意版本；未同意前不调用业务接口/不触发 visit；同意后调 API-06 上报当前页 |

**可访问性**：键盘可达（焦点顺序、按钮可 Enter/Space）；弹窗焦点陷阱与 `aria-modal`；颜色对比度 ≥4.5:1；选中态非仅颜色；图表附文本替代；表单错误与 `aria-describedby` 关联；加载态 `aria-busy`。

## 8. 前端测试契约

- 单元/组件测试（Vitest + Vue Test Utils + jsdom）：路由守卫（访客/管理员/过期 Token）；`api/client` 401/错误信封/分页/下载；`usePolling`（fake timers 退避/失败 3 次/卸载停止）；`useNoteAutosave`（1500ms 防抖/保存状态/失败重试/草稿恢复）；`useExamDraft`/`useExamTimer`（本地草稿、服务端计时、超时）；`useSseChat`（事件流解析、中断、错误、取消）；组件交互（资料下拉过滤、切换锁定提示、题型数量校验、考试选项金色+aria-selected、笔记滑块、雷达 12 维上限、导出弹窗至少选一项、模型 Key 不回显、隐私弹窗门控）。
- 覆盖率：`vitest run --coverage` 阈值 85；测试文件 `tests/**`，setup 在 `tests/setup.ts`（清理 storage、mock toast/兼容 storage、注册全局 stubs）。
- 所有 `copy.ts`/文案断言使用 spec 强制文案表；所有 DTO fixture 与 `contracts/api.md` 字段一致。
