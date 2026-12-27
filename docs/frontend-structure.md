# 前端项目结构说明（frontend）

本文档基于当前仓库 `frontend/` 的实际代码整理，覆盖所有配置、源码、样式与测试目录，并说明每个目录和文件在“学习助手”前端中的职责。

- 技术栈：Vue 3（Composition API + `<script setup>`）、TypeScript、Vite 6、Pinia、Vue Router 4、原生 CSS / SVG 图表、自研 `fetch` 客户端与 SSE 解析。
- 构建与测试：Vite（开发代理 `/api` 到 `http://127.0.0.1:8000`）、`vue-tsc` 类型检查、ESLint + Prettier、Vitest + Vue Test Utils + jsdom（覆盖率行阈值 85%）。
- 关联文档：后端结构见 `docs/backend-structure.md`，接口契约见 `specs/001-learning-assistant/contracts/frontend.md` 与 `contracts/api.md`。

## 1. 前端目录树（逐目录、逐文件注释）

```text
frontend/
├── .prettierrc.json                     # Prettier 规则：无分号、单引号、printWidth 100、尾随逗号 all
├── eslint.config.js                     # ESLint 扁平配置：忽略 dist/coverage/node_modules，启用 JS 推荐、Vue essential、TS 推荐与 Prettier 兼容规则
├── index.html                           # Vite 单页应用入口 HTML：中文语言声明、#app 挂载点、加载 /src/main.ts
├── package.json                         # 项目名、脚本（dev/build/preview/type-check/lint/format:check/test:unit/test:coverage）与依赖版本
├── package-lock.json                    # npm 依赖锁定文件（确保可复现安装）
├── tsconfig.json                        # TypeScript 配置：ES2022、Bundler 解析、strict、路径别名 @/* -> ./src/*、包含 src/tests/vite.config.ts、types 含 vitest/globals 与 node
├── vite.config.ts                       # Vite/Vitest 配置：Vue 插件、@ 别名、端口 5173 与 /api 代理、构建输出 dist；测试环境 jsdom、setup 文件、包含 tests/**/*.spec.ts、coverage v8（排除 main/types/views，lines 阈值 85）
├── src/                                 # 前端源码
│   ├── App.vue                          # 应用外壳：顶部导航（按管理员身份展示学习/资料库/测评/进度/报告/访问信息/模型配置）、导出数据与登录/退出入口；启动时 bootstrap 公开上下文与管理员态；监听路由/同意/初始化状态，在无需同意或同意后按路径去重上报 visit_page；挂载隐私告知弹窗、导出弹窗、ToastHost 与 RouterView
│   ├── main.ts                          # 应用启动：创建 Vue 实例与 Pinia、注册 Router、加载全局样式；注册 401 未授权处理器（清空登录态、提示并跳转登录页携带 redirect）
│   ├── vite-env.d.ts                    # Vite 客户端类型声明（/// <reference types="vite/client" />）
│   ├── api/                             # HTTP 与接口封装
│   │   ├── client.ts                    # 通用 fetch 客户端：API_BASE、ApiError、请求查询串构造、自动附带 Bearer Token、FormData/JSON 处理、JSON/blob/text 响应解析、统一错误信封解析、401 AUTH_SESSION_EXPIRED 回调、下载与 Content-Disposition 文件名解析
│   │   └── index.ts                     # 全部后端接口的函数封装（认证、公开上下文/同意/访问上报、学习文档与片段、聊天会话/消息/反馈、资料与笔记、试卷/作答/结果/反馈、进度、报告列表/创建/重试/预览下载、访问日志、模型配置、数据导出），以及 EXPORT_KEYS/EXPORT_DEFAULT 常量
│   ├── components/                      # 可复用 UI 组件
│   │   ├── common/
│   │   │   ├── ExportDialog.vue         # “导出我的数据”弹窗：按类别多选（默认资料/笔记/测评/报告）、阻止空选、调用 exportMyData 并提示结果
│   │   │   ├── PrivacyConsentDialog.vue # 隐私告知弹窗：当 appStore.consentRequired 时显示告知文本，点击“我知道了”调用 acceptConsent 并处理网络错误
│   │   │   ├── StatusTag.vue            # 状态徽标：按 kind（document/paper/report）把英文状态码映射为中文标签
│   │   │   └── ToastHost.vue            # 全局消息宿主：读取 useToastState 渲染 info/error Toast 列表
│   │   ├── documents/
│   │   │   └── NoteEditor.vue           # 资料笔记编辑器：接入 useNoteAutosave 自动保存/失败重试/草稿恢复；长内容默认折叠 8 行，支持滑杆调节与全部展开/收起
│   │   ├── learning/
│   │   │   ├── CitationList.vue         # 引用来源列表：展示资料名与页码/章节，点击按钮展开/收起引用摘录
│   │   │   └── FeedbackDialog.vue       # 通用反馈与纠错弹窗：选择错误字段、填写原因与可选修正答案，提交中/失败态处理，成功后关闭
│   │   ├── papers/
│   │   │   └── ResultDonut.vue          # 考试得分环形图（纯 SVG）：展示 0–100 分进度，带无障碍 aria-label 与隐藏文本
│   │   └── progress/
│   │       └── MasteryRadar.vue         # 知识点掌握度雷达图（纯 SVG）：按掌握度升序取前 12 个维度绘制，超出提示“仅展示掌握度最低的 12 个知识点”，附屏幕阅读器表格与空状态
│   ├── composables/                     # 组合式逻辑复用
│   │   ├── useExamDraft.ts              # 作答草稿：按 attemptId 在 localStorage 读写答案、初始化时恢复草稿、clear 清理
│   │   ├── useExamTimer.ts              # 考试倒计时：基于服务端 startedAt 与限制时长（默认 2 小时）计算已用/剩余/是否超时，1 秒刷新并在作用域销毁时停止
│   │   ├── useNoteAutosave.ts           # 笔记自动保存：初始化恢复本地草稿、监听内容变化写入草稿并防抖保存；保存失败保留草稿并标记 failed，支持手动重试与卸载时冲刷
│   │   ├── usePolling.ts                # 通用轮询：立即或延迟启动、按 1.5 倍退避到上限、连续失败达阈值后停止并给出错误提示、返回 polling/failures/errorMessage 与 start/stop
│   │   └── useSseChat.ts                # SSE 对话：解析累积 SSE 缓冲区、读取流式事件（citations/delta/done/error）、拼接流式文本、兼容 JSON 回退、网络/接口错误转换与中止支持
│   ├── router/
│   │   └── index.ts                     # 路由表与全局守卫：/ → /learning；公开路由（登录、学习）与管理员路由（资料库、测评、考试、结果、进度、报告、访问信息、模型配置）；未匹配回学习页；守卫拦截未登录管理员路由并带 redirect 跳登录页
│   ├── stores/                          # Pinia 状态管理
│   │   ├── accessLogs.ts                # 访问日志页状态：items/total/page/filters（日期与模式）与 load
│   │   ├── app.ts                       # 应用级状态：公开上下文 context、initialized、本地/服务端同意版本匹配、consentRequired 计算、bootstrap/acceptConsent/reportVisit
│   │   ├── auth.ts                      # 登录态：sessionStorage 中的管理员 Token、用户名/过期时间、isAdmin、login/logout/ensureLoaded/clear
│   │   ├── documents.ts                 # 资料库状态：items/total/page/uploading 与 load/upload/refreshOne/retry/remove
│   │   ├── exam.ts                      # 考试状态：当前 attempt、答案映射、result、submitting 与 start/loadAttempt/setAnswer/submit/abandon/loadResult/regrade
│   │   ├── learning.ts                  # 学习对话状态：可选资料、历史会话、当前会话、消息、选中资料、外接 API 开关、发送/流式文本、资料切换锁定提示；createSession/switchSession/onDocumentChange/send/patchApiEnabled
│   │   ├── modelConfigs.ts              # 模型配置状态：列表 items、测试中 id、load/create/update/test/activate/deactivate
│   │   ├── papers.ts                    # 试卷状态：items/total/page 与 load/create/regenerate/refreshOne/startExam
│   │   ├── progress.ts                  # 进度与笔记状态：进度概览 overview、按资料缓存的笔记 notes、loadOverview/loadNote/saveNote/removeNote
│   │   └── reports.ts                   # 报告状态：items/total/page 与 load/create/refreshOne/retry
│   ├── styles/                          # 全局样式
│   │   ├── base.css                     # 全局基础样式：页壳/头部/导航、卡片、按钮、表单控件、表格、徽标、Toast、弹窗、题目卡、聊天消息、引用、网格统计、sr-only 等
│   │   └── tokens.css                   # 设计变量：颜色（背景/文字/主色/危险/成功/警告/金色）、圆角、间距与字体栈
│   ├── types/                           # TypeScript 类型
│   │   ├── api.ts                       # 通用接口类型：PageResult<T>、ErrorEnvelope、Citation、Versions、SSE done 载荷
│   │   ├── enums.ts                     # 业务枚举与中文标签映射：角色、资料/试卷/作答/报告状态、题型、难度、知识点等级、笔记保存状态、模型区域
│   │   └── models.ts                    # 领域模型：公开上下文、学习资料、聊天会话/消息、资料、试卷/题目、作答、AI 点评、结果、进度、笔记、报告、访问日志、模型配置
│   ├── utils/                           # 工具函数
│   │   ├── copy.ts                      # 统一中文提示文案常量 COPY 与 CopyKey 类型
│   │   ├── datetime.ts                  # 时间工具：北京时间展示 formatBeijing、毫秒转分:秒 formatDuration、今日北京时间日期 todayBeijing
│   │   ├── storage.ts                   # 存储封装：STORAGE_KEYS（Token/隐私同意版本/考试草稿/笔记草稿/最近作答）与 sessionStorage/localStorage 安全读写删
│   │   └── toast.ts                     # 全局 Toast：响应式队列、3.5 秒自动移除、success/info/error 方法与状态读取
│   └── views/                           # 页面级组件
│       ├── AccessLogsView.vue           # 访问信息页：日期范围与模式筛选、脱敏访问日志表格展示
│       ├── DocumentsView.vue            # 资料库页：拖拽/选择单文件上传、客户端扩展名/大小/空文件校验、解析中轮询刷新、失败重试、删除确认
│       ├── ExamView.vue                 # 考试页：开始/恢复作答、单选/判断/简答作答、本地草稿保存与恢复、2 小时倒计时与超时自动提交、提交确认、放弃确认后跳结果页
│       ├── LearningView.vue             # 学习对话页：新建对话、资料选择（管理员可选普通对话）、管理员外接 API 开关、历史会话切换、SSE 流式问答与引用展示、引用原文查看（支持 ?chunk=docId:chunkId）、反馈弹窗；访客受限提示
│       ├── LoginView.vue                # 管理员登录页：账号密码提交、按 redirect 查询参数回跳、错误提示、访客入口链接
│       ├── ModelConfigView.vue          # 模型配置页：新增/编辑模型配置（API Key 编辑时留空表示保留）、区域选择、连通性测试、激活/停用与确认提示
│       ├── PapersView.vue               # 测评页：多选完成资料、题数 1–50 与题型数量自动分配/合计校验、创建与重新生成、生成中轮询、进入考试/查看结果
│       ├── ProgressView.vue             # 进度页：统计卡片、知识点雷达与列表、薄弱点建议、资料笔记编辑（加载/自动保存）
│       ├── ReportsView.vue              # 报告页：按北京时间选日期范围生成报告、生成中轮询、按状态预览/下载 MD/PDF、失败重试
│       └── ResultView.vue               # 考试结果页：判卷中 409 自动轮询、得分环形图/统计、逐题展开解析与 AI 点评、逐题反馈（提交 corrected_value）、历史测评记录、重新考试
└── tests/                               # 前端测试
    ├── setup.ts                         # Vitest 全局准备：localStorage/sessionStorage 兜底实现、用例后清理存储并恢复 mock
    ├── components/                      # 组件与页面测试
    │   ├── accessibility.spec.ts        # 可访问性契约：图表文本替代、引用按钮可访问、考试选项非颜色选中标识与 aria-selected
    │   ├── app-visit.spec.ts            # App 首屏访问上报（无需同意场景）；ResultView 传递 corrected_value 的接线断言
    │   ├── common-extra.spec.ts         # PrivacyConsentDialog 同意提交、ToastHost 渲染、ExportDialog 选择与导出关闭
    │   ├── components.spec.ts           # CitationList 展开、MasteryRadar 文本替代/超 12 截断/空态、ResultDonut 可访问分数、StatusTag 映射、ExportDialog 默认 4 项与空选拦截、NoteEditor 长内容滑杆与折叠
    │   ├── feedback-dialog.spec.ts      # FeedbackDialog 结构化反馈提交并关闭、失败错误提示
    │   ├── learning-view.spec.ts        # LearningView：访客无外接开关/普通对话、切换资料锁定输入、历史会话、引用原文与结构化反馈
    │   └── model-config.spec.ts         # ModelConfigView：编辑时不发送空 API Key；境外模型被拦截时展示后端错误
    ├── router/
    │   └── guards.spec.ts               # 路由守卫：访客访问管理员页重定向登录并带 redirect、访客可访问学习页、未知路由回学习页、管理员 Token 访问与已登录访问登录页重定向
    └── unit/                            # 单元与状态/接口测试
        ├── api-client.spec.ts           # fetch 客户端：Bearer Token 与 JSON 解析、错误信封与 401 处理器、网络错误包装、204 与文件名解析
        ├── api-index.spec.ts            # 接口封装路径与参数：认证/公开、学习/聊天、资料/试卷/作答、进度/报告/访问日志/模型配置/导出
        ├── composables.spec.ts          # usePolling 终态停止/退避/连续失败、useNoteAutosave 防抖/保存/清草稿/失败保留与恢复、useExamDraft 持久化、useExamTimer 倒计时、SSE 缓冲解析与流消费、useSseChat 请求
        ├── stores-extra.spec.ts         # documents CRUD、papers 创建/重生成/刷新/开考、exam 生命周期、progress/reports/accessLogs/modelConfigs 状态
        ├── stores.spec.ts               # auth 登录/加载/登出/失效清理、app bootstrap/consent/reportVisit、learning 建会话/发送/切换/锁定
        └── utils.spec.ts                # 北京时间与耗时格式化、存储读写删、Toast 自动移除
```

## 2. 启动、路由与渲染流程

1. `index.html` 加载 `src/main.ts`。
2. `main.ts` 创建 Vue 应用，安装 Pinia 与 Vue Router，引入 `styles/tokens.css`、`styles/base.css`，注册 401 处理器：
   - `api/client.ts` 收到 `401 + AUTH_SESSION_EXPIRED` 时回调处理器，清空 `authStore`，Toast 提示“会话已过期，请重新登录”，并携带当前完整路径跳转 `/login?redirect=...`。
3. 挂载 `App.vue`：`onMounted` 调用 `appStore.bootstrap()` 获取 `/api/public/context` 与本地隐私同意版本，并调用 `auth.ensureLoaded()` 校验已有管理员 Token。
4. `App.vue` 通过 `watch` 监听 `route.fullPath`、`appStore.consentRequired`、`appStore.initialized`：当初始化完成且不再需要同意时，取路径（去掉 query）去重后调用 `POST /api/public/visit` 上报 `visit_page`；同意弹窗确认后也会触发补报。
5. 路由守卫位于 `router/index.ts`：管理员页面要求 `auth.isAdmin`，否则重定向 `/login?redirect=...`；已登录访问 `/login` 重定向 `/learning`；未知路径回到 `/learning`。
6. 顶部导航根据 `auth.isAdmin` 显示：访客仅“学习”，管理员额外显示资料库、测评、进度、报告、访问信息、模型配置，以及“导出我的数据”和“退出登录”。

## 3. 页面（views）职责与交互

| 页面 | 路由 | 核心行为 |
| --- | --- | --- |
| `LoginView.vue` | `/login` | 管理员账号密码登录；成功后按 `redirect` 回跳（默认 `/learning`）；提示访客可免登录进入学习页。 |
| `LearningView.vue` | `/learning` | 加载完成资料与历史会话；新建会话时访客必须选资料、管理员可选“普通对话”；资料切换后提示锁定直到新建会话；管理员可切换“接入大模型 API”；发送问题走 `useSseChat` 流式渲染，收集 `citations/delta/done`；支持查看引用原文、提交消息反馈；访客隐藏外接开关且受限提示；支持 `?chunk=docId:chunkId` 直接打开引用原文弹窗。 |
| `DocumentsView.vue` | `/documents` | 单文件拖拽或选择上传；前端先校验扩展名、空文件与 50MB 上限；上传后列表轮询解析中资料，失败可重试，删除有确认提示。 |
| `PapersView.vue` | `/papers` | 选择至少一份完成资料；题数 1–50 变化时按 50%/30%/20% 自动分配题型数量，并要求题型合计等于总题数；创建试卷后对“生成中/判卷中”轮询刷新；支持重新生成；已生成/完成可进入考试；若本地记录过最近作答可查看结果。 |
| `ExamView.vue` | `/papers/:paperId/exam` | 调用 `exam.start` 开始或恢复作答；答案实时写入 localStorage 草稿；基于 `started_at` 显示 2 小时倒计时，超时自动提交；提交前确认；放弃后记 0 分并跳转结果页；卸载时清理定时器。 |
| `ResultView.vue` | `/papers/:paperId/result` | 通过 `?attempt=` 或当前 attempt 加载结果；若接口返回 409（仍在判卷）则每秒轮询；展示得分环形图、答对/答错/耗时、超时/放弃标识；逐题展开查看我的答案、正确答案、AI 点评；逐题反馈支持提交 `corrected_value`；展示同试卷历史记录；可重新考试。 |
| `ProgressView.vue` | `/progress` | 展示资料总数、掌握份数、学习次数、平均分、薄弱点数；用 `MasteryRadar` 展示知识点掌握度并列出全部知识点等级；展示薄弱点建议；选择资料后加载笔记并交给 `NoteEditor` 自动保存。 |
| `ReportsView.vue` | `/reports` | 默认日期为北京时间今天；选择起止日期创建报告；生成中轮询；生成成功可预览/下载 MD 与 PDF，PDF 失败但 MD 可用时仍可预览/下载 MD；失败可重试。 |
| `AccessLogsView.vue` | `/access-logs` | 按开始/结束日期与访问模式（访客/管理员）筛选访问日志；表格仅展示脱敏 IP、路径、模式、UA 哈希与前 8 位会话标识。 |
| `ModelConfigView.vue` | `/settings/model` | 新增或编辑外接模型配置（供应商、区域、Base URL、模型名、API Key、超时）；编辑时 API Key 留空表示保留原值；支持连通性测试、激活（确认只影响新调用）、停用；展示连通性状态与生效状态。 |

## 4. 状态管理（stores）说明

所有 Store 使用 Pinia Setup Store 写法（`defineStore(id, () => {...})`），只封装异步接口调用与页面共享状态，不直接操作 DOM。

| Store | 状态 | 主要动作 |
| --- | --- | --- |
| `app.ts` | `context`、`initialized`、`consentAccepted`、`consentRequired` | `bootstrap` 拉取公开上下文并比对本地隐私告知版本；`acceptConsent` 提交同意并记录版本；`reportVisit` 上报页面访问。 |
| `auth.ts` | `token`、`username`、`expiresAt`、`ready`、`isAdmin` | 从 sessionStorage 读取 Token；`login` 保存 Token；`ensureLoaded` 用 `/auth/me` 校验并清理失效 Token；`logout` 调用后端登出并清空；`clear` 清理本地态。 |
| `learning.ts` | 学习资料、会话列表、当前会话、消息、选中资料、外接开关、发送状态、流式文本、锁定提示 | 加载资料/历史、新建/切换会话、资料切换锁定判断、发送消息（支持外部传入流式函数）、切换外接 API 开关。 |
| `documents.ts` | 资料列表、总数、页码、上传中 | 加载、上传后刷新、单条刷新、重试、删除。 |
| `papers.ts` | 试卷列表、总数、页码 | 加载、创建、重新生成、单条刷新、开始考试。 |
| `exam.ts` | 当前 attempt、答案映射、结果、提交中 | 开始/恢复考试、加载作答、设置答案、提交、放弃、加载结果、重判。 |
| `progress.ts` | 进度概览、按资料笔记缓存 | 加载概览与笔记、保存/删除笔记。 |
| `reports.ts` | 报告列表、总数、页码 | 加载、创建、单条刷新、重试。 |
| `accessLogs.ts` | 列表、总数、页码、筛选条件 | 按筛选条件加载访问日志。 |
| `modelConfigs.ts` | 模型配置列表、测试中 id | 加载、创建、更新、测试、激活、停用。 |

## 5. 组合式函数（composables）说明

| 文件 | 用途与关键行为 |
| --- | --- |
| `usePolling.ts` | 轮询函数返回 `true` 表示任务完成即停止；失败计数达阈值后停止并设置 `errorMessage`；延迟按 1.5 倍退避至 `maxMs`；组件销毁自动停止。 |
| `useExamDraft.ts` | 以 `la_exam_attempt_{attemptId}` 为键读写考试草稿，初始化自动恢复并标记 `restored`。 |
| `useExamTimer.ts` | 基于 `startedAt` 和 `limitHours` 计算剩余时间与过期标志，每秒刷新，作用域销毁自动清理。 |
| `useNoteAutosave.ts` | 以 `la_note_draft_{docId}` 保存草稿，内容变化立即写草稿并 1.5 秒防抖保存；失败保留草稿并标记 `failed`，支持 `retry` 与卸载时 `flush`。 |
| `useSseChat.ts` | `parseSseBuffer` 解析 `event:`/`data:` 分帧；`consumeSseStream` 消费流事件；`useSseChat.send` 带 Bearer Token 请求消息接口，支持 SSE 与 JSON 回退，统一转换 `ApiError` 与网络错误。 |

## 6. API 层与类型约定

- `src/api/client.ts`：
  - `API_BASE` 取环境变量 `VITE_API_BASE_URL`，缺省为 `/api`（开发环境由 Vite 代理到后端 8000 端口）。
  - 每次请求自动读取 sessionStorage 中的 `la_admin_token` 并附带 `Authorization: Bearer ...`；支持 `skipAuth`（登录接口）。
  - 成功响应按 `responseType` 返回 JSON、文本或 Blob；204 返回 Blob；网络错误转为 `NETWORK_ERROR`。
  - 非 2xx 响应解析后端统一错误信封 `{"error":{"code","message","details","request_id"}}` 并抛出 `ApiError`；`401 + AUTH_SESSION_EXPIRED` 触发全局未授权处理器。
  - 提供 `downloadBlob` 与 `parseFilename` 处理报告下载。
- `src/api/index.ts`：按业务域导出接口函数；`visit` 吞掉错误避免阻塞业务；报告下载/预览通过 Blob 与临时 URL 实现；`EXPORT_KEYS` 与后端导出类别保持一致。
- `src/types/`：`api.ts` 放分页/错误信封/引用/四版本/SSE 载荷等通用类型；`enums.ts` 定义状态枚举及中文标签；`models.ts` 定义各页面/Store 使用的领域数据结构。

## 7. 样式与可访问性

- `styles/tokens.css` 定义颜色、圆角、间距与字体变量；`styles/base.css` 定义应用壳、导航、卡片、按钮、表单、表格、徽标、Toast、弹窗、题目卡、聊天气泡、引用、统计卡与 `.sr-only` 等基础类。
- 图表全部使用原生 SVG（`ResultDonut`、`MasteryRadar`），提供 `role="img"`/`aria-label` 与隐藏文本/表格替代。
- 交互控件补充 `aria-label`、`aria-selected`、`aria-expanded`、非颜色选中标记（✓）等，相关契约由 `tests/components/accessibility.spec.ts` 覆盖。

## 8. 测试目录说明

| 测试文件 | 覆盖内容 |
| --- | --- |
| `tests/setup.ts` | 提供内存版 localStorage/sessionStorage（jsdom 缺失时），每个用例后清理存储并恢复 mock。 |
| `tests/unit/api-client.spec.ts` | fetch 客户端 Token 注入、JSON/204/Blob/文本处理、错误信封、401 回调、网络错误与文件名解析。 |
| `tests/unit/api-index.spec.ts` | 所有 API 封装函数调用的路径、方法、查询参数与请求体。 |
| `tests/unit/utils.spec.ts` | 北京时间/耗时格式化、存储读写删、Toast 自动移除。 |
| `tests/unit/composables.spec.ts` | 轮询、笔记自动保存、考试草稿、考试计时、SSE 解析与流式聊天。 |
| `tests/unit/stores.spec.ts` | auth/app/learning 状态逻辑（登录、过期清理、同意、访问上报、会话与锁定）。 |
| `tests/unit/stores-extra.spec.ts` | documents/papers/exam/progress/reports/accessLogs/modelConfigs 状态逻辑。 |
| `tests/router/guards.spec.ts` | 路由守卫与重定向规则。 |
| `tests/components/components.spec.ts` | CitationList、MasteryRadar、ResultDonut、StatusTag、ExportDialog、NoteEditor 渲染与交互。 |
| `tests/components/common-extra.spec.ts` | PrivacyConsentDialog、ToastHost、ExportDialog 行为。 |
| `tests/components/feedback-dialog.spec.ts` | FeedbackDialog 提交与失败处理。 |
| `tests/components/learning-view.spec.ts` | 学习页访客限制、资料切换锁定、历史会话、引用原文查看与反馈。 |
| `tests/components/model-config.spec.ts` | 模型配置编辑不发送空 API Key、境外拦截错误展示。 |
| `tests/components/accessibility.spec.ts` | 图表文本替代、引用按钮可访问性、考试选项非颜色选中态与 aria 属性。 |
| `tests/components/app-visit.spec.ts` | App 首屏访问上报；ResultView 反馈 corrected_value 传递。 |

## 9. 构建、依赖与运行期目录

- 脚本（`package.json`）：`npm run dev`（Vite 开发服务器）、`npm run build`（`vue-tsc --noEmit` + `vite build`）、`npm run preview`、`npm run type-check`、`npm run lint`、`npm run format:check`、`npm run test:unit`、`npm run test:coverage`。
- 运行依赖：`vue`、`vue-router`、`pinia`；开发依赖包括 Vite、Vue 插件、TypeScript、vue-tsc、ESLint/Vue/Prettier、Vitest、`@vue/test-utils`、jsdom、`@vitest/coverage-v8`、`@types/node`。
- 开发代理：`vite.config.ts` 将 `/api` 代理到 `http://127.0.0.1:8000`，开发端口 5173。
- 运行时/生成目录（均被 `.gitignore` 忽略，不纳入版本库）：
  - `frontend/node_modules/`：npm 依赖。
  - `frontend/dist/`：生产构建产物（后端 `main.py` 会托管其中的静态资源与 `index.html`）。
  - `frontend/coverage/`：Vitest 覆盖率输出。
- 测试配置：Vitest 使用 jsdom 环境、`tests/setup.ts`、包含 `tests/**/*.spec.ts`；覆盖率统计 `src/**/*.{ts,vue}`，排除 `src/main.ts`、`src/types/**`、`src/views/**`，行覆盖率阈值 85%。
