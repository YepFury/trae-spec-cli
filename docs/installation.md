# 学习助手安装文档（Ubuntu + Docker）

本文档说明在 **Ubuntu 远程服务器且只安装了 Docker** 的前提下，安装与构建“学习助手”前后端项目需要准备哪些依赖、依赖安装在哪里，以及首次安装与验收步骤。

- 目标系统：Ubuntu 22.04 / 24.04 LTS（x86_64，推荐）。
- 部署形态：Docker 容器部署；**宿主机只需 Docker Engine**（推荐补充 Docker Compose v2 插件）。
- 核心原则：宿主机不需要安装 Python、Node.js、npm、SQLite、MySQL、Redis、Nginx 等；前后端构建依赖与运行时依赖均在 Docker 构建阶段/容器镜像内安装。
- 相关文档：完整部署、更新、备份、HTTPS 与排障见 `docs/deployment.md`；后端结构见 `docs/backend-structure.md`，前端结构见 `docs/frontend-structure.md`。

> 说明：仓库已内置方案 B 正式部署所需的 `.dockerignore`、`Dockerfile.backend`、`Dockerfile.frontend`、`deploy/nginx.conf`、`docker-compose.split.yml`、`docker-compose.deploy.yml` 以及 `.github/workflows/release.yml`。正式路径由 GitHub Actions 构建镜像推送到 GHCR，服务器使用 `docker-compose.deploy.yml` 拉取运行，无需在宿主机安装或构建依赖。

## 1. 需要安装的依赖总览

| 依赖 | 使用阶段 | 是否必须 | 安装位置 | 说明 |
| --- | --- | --- | --- | --- |
| Docker Engine | 构建与运行 | **必须** | 宿主机（已安装） | 提供镜像构建、容器运行、数据卷能力 |
| Docker Compose v2 插件 | 编排/启停 | 推荐 | 宿主机 | 命令为 `docker compose`；若缺失可安装插件或改用 `docker run` |
| `git` | 拉取代码（可选） | 可选 | 宿主机 | 无 git 时可用 `scp`/压缩包上传源码 |
| `curl` / `openssl` / `tar` / `unzip` | 验收、生成密钥、打包上传 | 可选 | 宿主机 | Ubuntu 通常自带；`openssl` 用于生成 `ENCRYPTION_KEY` |
| Node.js 20 LTS + npm 10 | 前端构建阶段 | 构建必须 | 前端构建镜像内（`node:20-bookworm-slim`） | 仅构建 `frontend/dist` 时使用；生产运行不需要 Node |
| 前端 npm 包（含 devDependencies） | 前端构建阶段 | 构建必须 | 前端构建镜像内 | 通过 `npm ci` 按 `frontend/package-lock.json` 安装；含 Vue/Vite/TypeScript/vue-tsc 等 |
| Python 3.11+（推荐 3.12）与 pip | 后端运行 | **必须** | 后端镜像内（`python:3.12-slim`） | 运行 FastAPI、迁移与后台任务 |
| Python 运行依赖（13 项） | 后端运行 | **必须** | 后端镜像内 | 从 `backend/pyproject.toml` 读取安装，见第 3.2 节 |
| SQLite + `aiosqlite` | 数据存储 | **必须** | 后端进程内/文件 | 默认数据库文件 `./data/learning_assistant.db`，无需数据库服务进程 |
| LibreOffice（`libreoffice-impress`） | 解析旧版 `.ppt` | 可选 | 后端镜像内 | 仅当需要上传/解析 `.ppt` 时安装；否则 `.ppt` 解析会返回 `PARSE_FAILED` |
| 中文字体（`fonts-noto-cjk`） | PDF 报告渲染兜底 | 可选 | 后端镜像内 | 代码默认使用 ReportLab 内置 `STSong-Light` CID 字体；若遇到中文 PDF 显示异常再安装系统字体 |
| ClamAV（`clamav`） | 上传病毒扫描 | 可选 | 后端镜像内 | 默认关闭；启用需更新病毒库并设置 `CLAMAV_ENABLED=true` |
| Nginx / Caddy | 反向代理与 HTTPS | 可选 | 独立 Docker 容器 | 不需要安装在宿主机；用于 80/443 接入、TLS 与前后端分离静态托管 |
| 开发测试依赖（pytest/pytest-cov/ruff/black、Vitest 等） | 开发与 CI | 生产不需要 | 开发机/CI | 不要打进生产镜像 |

**结论：远程服务器只有 Docker 时，不需要额外安装 Python、Node.js、npm、SQLite、数据库服务；若 `docker compose version` 不可用，安装 Compose 插件或直接使用 `docker run`；其余依赖都在镜像构建阶段安装。**

## 2. 宿主机准备（Ubuntu）

### 2.1 检查 Docker 与 Compose

```bash
docker --version
sudo systemctl status docker --no-pager
docker run --rm hello-world

# 检查 Compose v2 插件（推荐）
docker compose version
```

- 若 `docker compose version` 正常输出版本，后续可直接使用 `docker compose`。
- 若提示 `docker: 'compose' is not a docker command`，按 Docker 安装来源选择安装方式：

```bash
# 情况 A：Docker Engine 通过 Docker 官方 apt 仓库安装
sudo apt-get update
sudo apt-get install -y docker-compose-plugin

# 情况 B：Docker 来自 Ubuntu 官方仓库的 docker.io 包
sudo apt-get update
sudo apt-get install -y docker-compose-v2
```

安装后再次执行 `docker compose version` 验证。若服务器无法联网安装插件，可使用 `docs/deployment.md` 中的 `docker build` + `docker run` 方式，不需要 Compose。

### 2.2 可选宿主机工具

只在需要对应操作时安装；不影响应用运行：

```bash
# 拉取代码、下载依赖、生成密钥、上传/解压
sudo apt-get update
sudo apt-get install -y git curl openssl tar gzip
```

### 2.3 Docker 权限（可选）

```bash
# 将当前用户加入 docker 组，之后无需每次 sudo（需重新登录生效）
sudo usermod -aG docker "$USER"
newgrp docker
```

### 2.4 端口与目录

- 直接访问后端/一体化服务：放行 `8000/tcp`（或仅本机监听 + 反向代理）。
- 使用 Nginx/Caddy 反向代理 + HTTPS：放行 `80/tcp`、`443/tcp`，不要对外暴露 `8000`。
- 如果启用了 `ufw`：

```bash
sudo ufw allow OpenSSH
sudo ufw allow 8000/tcp     # 仅直接暴露方案需要
# 或
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw status
```

- 准备部署目录（示例 `/opt/learning-assistant`）：

```bash
sudo mkdir -p /opt/learning-assistant
sudo chown -R "$USER":"$USER" /opt/learning-assistant
cd /opt/learning-assistant
```

## 3. 前后端依赖详细清单

### 3.1 前端构建依赖（仅在构建镜像内安装）

前端生产产物是静态文件（`frontend/dist`），运行时不依赖 Node.js。构建阶段在 `node:20-bookworm-slim` 镜像中执行：

```bash
npm ci --no-audit --no-fund
npm run build   # 实际执行：vue-tsc --noEmit && vite build
```

依赖来自 `frontend/package.json` / `frontend/package-lock.json`：

| 分类 | 包 | 用途 |
| --- | --- | --- |
| 运行依赖（打包进产物） | `vue` | Vue 3 框架（Composition API / `<script setup>`） |
| 运行依赖 | `vue-router` | 前端路由与管理员路由守卫 |
| 运行依赖 | `pinia` | 状态管理 |
| 构建依赖 | `vite`、`@vitejs/plugin-vue` | 开发服务器与生产构建、Vue SFC 编译 |
| 构建依赖 | `typescript`、`vue-tsc`、`@types/node` | TypeScript 类型检查（`npm run build` 前置校验） |
| 质量/测试依赖（仅开发/CI） | `vitest`、`@vitest/coverage-v8`、`@vue/test-utils`、`jsdom` | 单元/组件测试与覆盖率 |
| 质量/测试依赖（仅开发/CI） | `eslint`、`@eslint/js`、`eslint-plugin-vue`、`@vue/eslint-config-typescript`、`eslint-config-prettier`、`prettier` | 代码检查与格式化 |

注意事项：

- 镜像构建不能跳过 devDependencies：`npm run build` 需要 `vue-tsc`、`vite`、`typescript` 等开发依赖，因此构建阶段不要设置 `NODE_ENV=production`。
- `frontend/package-lock.json` 已包含 Linux x64 的构建二进制包（如 `@esbuild/linux-x64`、`@rollup/rollup-linux-x64-gnu`），使用 `node:20-bookworm-slim`（glibc）可直接 `npm ci`。
- 前端环境变量 `VITE_API_BASE_URL` 在**构建时**注入（默认 `/api`）。采用“后端托管前端静态文件”或“Nginx 同源代理 `/api`”时保持默认 `/api` 即可。
- 如果服务器直接访问 npm 官方源较慢，可在构建阶段通过 npm 镜像/代理解决，或在本机构建镜像后导出传输（见 `docs/deployment.md`）。

### 3.2 后端运行依赖（安装在后端镜像内）

后端镜像基于 `python:3.12-slim`（要求 Python ≥3.11），启动时通过 `pip` 安装 `backend/pyproject.toml` 中的运行依赖（**不安装 dev 依赖**）：

```bash
# 从 pyproject.toml 提取运行依赖并安装（Python 3.12 自带 tomllib）
python -c "import tomllib; d=tomllib.load(open('pyproject.toml','rb')); print('\n'.join(d['project']['dependencies']))" > /tmp/requirements.txt
pip install --no-cache-dir --upgrade pip
pip install --no-cache-dir -r /tmp/requirements.txt
```

依赖清单与作用：

| 包 | 作用 |
| --- | --- |
| `fastapi>=0.115,<1.0` | Web 框架、请求校验、统一错误处理、OpenAPI 文档 |
| `uvicorn[standard]>=0.30` | ASGI 生产服务器（容器内启动 `uvicorn app.main:app`） |
| `sqlalchemy[asyncio]>=2.0.30` | 异步 ORM 与数据模型映射 |
| `aiosqlite>=0.20` | SQLite 异步驱动（数据库为本地文件，无需独立数据库服务） |
| `pydantic>=2.8`、`pydantic-settings>=2.4` | 请求/响应模型校验、环境变量配置加载 |
| `httpx>=0.27` | 外接 OpenAI 兼容模型 API 调用与连通性测试 |
| `python-multipart>=0.0.9` | 资料上传 `multipart/form-data` 解析 |
| `cryptography>=42` | Fernet 加密（模型 API Key、访问日志原始 IP） |
| `PyMuPDF>=1.24` | PDF 文本解析与页数检查 |
| `python-pptx>=1.0` | PPTX 文本解析与页数检查 |
| `reportlab>=4.2` | 学习报告 PDF 渲染 |
| `alembic>=1.13` | 数据库迁移（启动时自动执行 `upgrade head`） |

系统库说明：

- 以上包在 Python 3.12 x86_64 均有预编译 wheel，**默认不需要**在镜像内安装 `gcc`/`build-essential`、Node、Java 等。
- 若目标架构（如 ARM64）导致个别包需要从源码编译，需要临时在镜像内安装 `build-essential` 与相关头文件；x86_64 推荐架构无需处理。
- 后端启动命令固定为单进程：`uvicorn app.main:app --host 0.0.0.0 --port 8000`（不要加 `--workers`，原因见第 6 节与部署文档）。
- 健康检查可使用 `/api/public/context`（返回 200 JSON），无需额外安装 `curl`，镜像内可用 Python `urllib` 或 `curl`（若安装了 curl）。

### 3.3 数据存储依赖

| 依赖 | 说明 |
| --- | --- |
| SQLite 文件 | 默认 `./data/learning_assistant.db`（相对后端工作目录），启动时由 Alembic 创建/升级 22 张表；容器需持久化挂载 `/app/backend/data` |
| 上传资料目录 | `./data/uploads/{doc_id}/...`，由后端保存上传原文件 |
| 报告目录 | `./data/reports/{report_id}/...`，保存生成的 Markdown/PDF 报告 |
| 后台任务 | 进程内 asyncio Worker（`TASK_RUN_MODE=async`），依赖数据库 `task_jobs` 表，无 Redis/MQ |
| 外接大模型 API | 可选；默认无外接模型时使用内置兜底模型，无需任何外部网络依赖；配置外接模型需服务器能访问对应 Base URL |
| 嵌入模型 | 默认内置确定性 hashing embedding（离线、维度 256），无需额外模型服务 |

### 3.4 可选依赖（按功能开启）

| 功能 | 需要的依赖 | 安装位置 | 配置/说明 |
| --- | --- | --- | --- |
| 解析旧版 `.ppt` | `libreoffice-impress`（提供 `soffice` 命令） | 后端镜像内 | 不安装时 `.ppt` 上传解析会失败（`PARSE_FAILED`），`.ppt` 以外的 `.pptx/.pdf/.md` 不受影响 |
| 中文字体兜底（PDF 报告） | `fonts-noto-cjk` | 后端镜像内 | 后端默认使用 ReportLab 内置 `STSong-Light` CID 字体；若部署环境 PDF 中文显示异常再安装 |
| 上传病毒扫描 | `clamav`（`clamscan`）及病毒库 | 后端镜像内 | 设置 `CLAMAV_ENABLED=true`、`CLAMAV_PATH=clamscan`；需保证 `/var/lib/clamav` 病毒库可更新 |
| HTTPS | Caddy 或 Nginx 容器 | 独立容器 | 仅需 Docker；同时将 `COOKIE_SECURE=true`、代理场景设置 `TRUST_PROXY_HEADERS=true` |

可选依赖在后端镜像中的安装示例（按需取消注释）：

```dockerfile
# 旧版 .ppt 支持（体积较大，按需启用）
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-impress fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# ClamAV 支持（按需启用；首次使用前需更新病毒库）
RUN apt-get update \
    && apt-get install -y --no-install-recommends clamav \
    && rm -rf /var/lib/apt/lists/*
```

## 4. 获取项目代码与准备部署配置

正式方案 B（GHCR 镜像拉取）在服务器上只需要部署编排文件、`.env` 与 `data/`；源码构建备选方案需要完整仓库目录。仓库目录布局：

```text
/opt/learning-assistant/
├── backend/                 # 后端源码（GHCR 拉取路径下无需上传到服务器）
├── frontend/                # 前端源码（GHCR 拉取路径下无需上传到服务器）
├── specs/                   # 规格与契约
├── docs/                    # 文档
├── deploy/nginx.conf        # 前端 Nginx 配置（已打入前端镜像；源码构建时需要）
├── Dockerfile.backend       # 后端运行镜像（GitHub Actions 构建使用）
├── Dockerfile.frontend      # 前端构建 + Nginx 镜像（GitHub Actions 构建使用）
├── docker-compose.deploy.yml # 正式部署：拉取 GHCR 镜像
├── docker-compose.split.yml  # 备选：服务器源码构建
├── .dockerignore            # 构建上下文排除规则
├── .github/workflows/release.yml # GitHub Actions 构建并推送镜像
├── .env                     # 生产环境变量（不入库）
└── data/                    # 运行期持久化数据：数据库、上传资料、报告
```

获取代码的两种方式：

```bash
# 方式 A：服务器可访问 Git 仓库且安装了 git
cd /opt/learning-assistant
git clone <仓库地址> .

# 方式 B：本地打包上传（服务器无 git 时）
# 本地执行：tar --exclude='.git' --exclude='node_modules' --exclude='.venv' -czf app.tar.gz .
# 上传：scp app.tar.gz user@<服务器IP>:/opt/learning-assistant/
# 服务器执行：tar -xzf app.tar.gz && rm app.tar.gz
```

正式 GHCR 拉取路径下，服务器仅需将 `docker-compose.deploy.yml`、`.env` 放到部署目录并创建 `data/`；`docker-compose.deploy.yml` 默认拉取 `ghcr.io/yepfury/trae-spec-cli-*` 镜像（可用 `GHCR_OWNER` 覆盖）。源码构建路径则使用完整仓库与 `docker-compose.split.yml`。GitHub 侧 Actions 与 GHCR 配置见 `docs/deployment.md` 第 5.5 节。

## 5. 生产环境变量安装配置

在 `/opt/learning-assistant/.env` 写入以下配置（`chmod 600 .env`）。生产环境（`APP_ENV=production`）会强制校验 `ENCRYPTION_KEY` 与 `ADMIN_INITIAL_PASSWORD` 不能是开发默认值，否则启动失败。

```dotenv
APP_ENV=production
DATABASE_URL=sqlite:///./data/learning_assistant.db
UPLOAD_DIR=./data/uploads
REPORT_DIR=./data/reports

# 用 openssl rand -base64 48 生成；不要使用开发默认值，丢失后已加密的 API Key/IP 将无法解密
ENCRYPTION_KEY=请替换为足够强的随机密钥
ADMIN_USERNAME=admin
ADMIN_INITIAL_PASSWORD=请替换为强密码

SESSION_TTL_HOURS=24
GUEST_TAG_TTL_HOURS=24
# 启用 HTTPS 后设为 true
COOKIE_SECURE=false
# 仅在可信反向代理后设为 true（用于读取 X-Forwarded-For/真实 IP）
TRUST_PROXY_HEADERS=false

MAX_UPLOAD_SIZE_MB=50
MAX_PDF_PAGES=300
ALLOWED_EXTENSIONS=.pdf,.ppt,.pptx,.md
CHUNK_SIZE_MIN=500
CHUNK_SIZE_MAX=1000
RETRIEVAL_TOP_K=5
CHAT_HISTORY_TURNS=10
PARSE_TIMEOUT_SECONDS=600
EXAM_TIMEOUT_HOURS=2

MODEL_TIMEOUT_SECONDS=30
MODEL_FAILURE_THRESHOLD=3
MODEL_CIRCUIT_RESET_MINUTES=5
BUILTIN_FALLBACK_ENABLED=true
ALLOW_OVERSEAS_MODEL=false
LOW_CONFIDENCE_THRESHOLD=0.6

EMBEDDING_PROVIDER=hashing
EMBEDDING_MODEL=hashing-v1
EMBEDDING_DIM=256
PROMPT_VERSION=prompt-v1
RULE_VERSION=rules-v1
PRIVACY_NOTICE_VERSION=2026-12-25-v1

ACCESS_LOG_RETENTION_DAYS=90
AI_LOG_RETENTION_DAYS=180
AUDIT_LOG_RETENTION_DAYS=180
BACKUP_PURGE_DAYS=7
CLEANUP_INTERVAL_MINUTES=60

TASK_RUN_MODE=async
TASK_MAX_ATTEMPTS=2
TASK_STUCK_MINUTES=10
TASK_QUEUE_ALERT_THRESHOLD=20

MONTHLY_BUDGET_ALERT_USD=0
PII_MASKING_ENABLED=true
CLAMAV_ENABLED=false
CLAMAV_PATH=clamscan

# 与浏览器访问地址一致；同源部署（后端托管静态或 Nginx 同源代理）时按公网域名填写
CORS_ORIGINS=http://localhost:5173
# 前端构建期变量，默认 /api，同源部署保持默认
VITE_API_BASE_URL=/api
```

关键说明：

- `ENCRYPTION_KEY`：用于加密模型 API Key 与访问日志原始 IP；生成命令：`openssl rand -base64 48`。**一旦有数据后不可随意更换**，否则旧密文无法解密。
- `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD`：只在首次启动、`admin_accounts` 为空时用于创建管理员；之后修改环境变量不会覆盖已有账号密码。
- `APP_ENV=production` 时，若 `ENCRYPTION_KEY` 仍为 `dev-only-encryption-key-change-me` 或 `ADMIN_INITIAL_PASSWORD` 仍为 `ChangeMe123!`，应用会拒绝启动。
- 使用 HTTPS 反向代理后，将 `COOKIE_SECURE=true`；只有当代理可信时再设置 `TRUST_PROXY_HEADERS=true`，避免伪造 `X-Forwarded-For`。
- 不在 `.env` 中写入任何外接模型 API Key；模型配置通过管理员界面录入并由后端加密存储。
- 其他运维参数（模型调用超时、熔断阈值、日志留存、任务重试等）按实际需要调整，详情见 `docs/backend-structure.md` 的配置说明。

## 6. 首次安装启动与验证（方案 B）

以下命令在部署目录（`/opt/learning-assistant`）执行。**正式路径**是从 GitHub Container Registry 拉取已构建的前后端镜像，服务器无需 Node.js/Python/npm，也无需本地构建：

```bash
cd /opt/learning-assistant

# 1. 准备持久化数据目录（容器内默认以 root 运行，可写）
mkdir -p data

# 2. 校验 .env（确保是生产强密钥/强密码）
chmod 600 .env

# 3. 从 GHCR 拉取指定版本镜像（私有包需先 docker login ghcr.io）
export IMAGE_TAG=v1.0.0
docker compose -f docker-compose.deploy.yml pull

# 4. 启动（后台运行；首次启动自动执行 Alembic 迁移并 seed 管理员）
docker compose -f docker-compose.deploy.yml up -d

# 5. 查看状态与日志
docker compose -f docker-compose.deploy.yml ps
docker compose -f docker-compose.deploy.yml logs -f --tail=100 backend
```

> 备用路径（服务器可访问 Docker Hub/npm/PyPI 且希望从源码构建时）：使用仓库中的 `docker compose -f docker-compose.split.yml build` 与 `up -d`，依赖安装过程同样在容器构建阶段完成。

启动过程会依次执行：

1. 加载 `.env` 配置并做生产环境校验；
2. 创建 `data/uploads` 与 `data/reports`；
3. 执行 `alembic upgrade head`（22 张表基线迁移）；
4. 管理员表为空时用 `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD` 创建管理员；
5. 当 `TASK_RUN_MODE=async` 时启动进程内 asyncio Worker。

验证安装是否成功（方案 B 通过前端 Nginx 80 端口同源代理 `/api`）：

```bash
# 前端页面
curl -fsS -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1/

# 通过 Nginx 代理访问后端上下文接口（健康检查）
curl -fsS http://127.0.0.1/api/public/context
```

浏览器访问 `http://<服务器公网IP或域名>/`（如已配置 HTTPS 则使用 `https://<你的域名>/`）：

1. 首次访问弹出隐私告知，点击“我知道了”完成当前版本同意；
2. 点击“管理员登录”，使用 `.env` 中的管理员账号密码登录；
3. 进入“模型配置”可配置外接模型（可选；默认无外接模型时使用内置兜底）；
4. 上传一份 Markdown/PDF 资料，等待解析完成后在学习页提问，验证整条链路。

## 7. 安装验收清单

- [ ] `docker compose -f docker-compose.deploy.yml ps` 显示 `backend` 为 `healthy`、`frontend` 为 `running`；
- [ ] `GET /api/public/context` 返回包含 `privacy.notice_version`、`consent_required` 的 JSON；
- [ ] 首页可打开并展示隐私告知弹窗；
- [ ] 管理员可登录并看到资料库、测评、进度、报告、访问信息、模型配置导航；
- [ ] 上传 Markdown/PDF 后解析为“完成”，学习页可基于该资料问答并显示引用；
- [ ] 文件持久化：`/opt/learning-assistant/data/` 下存在 `learning_assistant.db`、`uploads/`、`reports/`；
- [ ] 重启容器（`docker compose -f docker-compose.deploy.yml restart backend`）后数据仍在，管理员无需重新初始化；
- [ ] （可选）配置外接模型后，连通性测试通过；未完成隐私同意时不会调用外接模型。

## 8. 常见安装问题

| 现象 | 原因与处理 |
| --- | --- |
| 执行 `docker compose` 提示不是命令 | 未安装 Compose v2 插件；按第 2.1 节安装 `docker-compose-plugin` 或 `docker-compose-v2`，或使用 `docker build`/`docker run` |
| 构建镜像拉取基础镜像或 `npm ci`/`pip install` 超时 | 服务器网络无法访问 Docker Hub/npm/PyPI；配置国内镜像源，或在本机构建镜像后 `docker save` → 上传 → `docker load`（见部署文档） |
| 启动日志报 `ENCRYPTION_KEY must be set in production` / `ADMIN_INITIAL_PASSWORD must be set in production` | `APP_ENV=production` 仍使用默认开发密钥/密码；修改 `.env` 为强随机值与强密码后重启 |
| 启动报数据库/迁移错误 | 检查 `./data` 目录权限与磁盘空间；确认 `backend/alembic.ini` 与 `backend/alembic/` 已被复制进镜像 |
| 上传 `.ppt` 解析失败 `PARSE_FAILED` | 未安装 LibreOffice；在后端镜像中加入 `libreoffice-impress` 并重新构建（`.pptx/.pdf/.md` 不受影响） |
| PDF 报告中文显示异常 | 默认使用 ReportLab 内置 `STSong-Light`；如仍有问题，在后端镜像安装 `fonts-noto-cjk` 后重建 |
| 上传超过 50MB 或请求体报 413 | 后端限制由 `MAX_UPLOAD_SIZE_MB` 控制（默认 50）；Nginx 方案还需设置 `client_max_body_size 60m` |
| 外接模型调用被拦截（审计 `AI_EXTERNAL_BLOCKED_NO_CONSENT`） | 需由任务发起者先完成当前版本隐私告知同意；后台任务只认发起者 `la_session_tag` 的同意记录 |
| 数据库 locked 或任务重复执行 | 只运行一个后端容器与单进程 Uvicorn（不要 `--workers` 多进程、不要横向扩容多副本）；确认 SQLite 使用 WAL（应用已自动设置） |
| 容器健康检查失败 | `docker compose -f docker-compose.deploy.yml logs --tail=200 backend` 查看启动异常；确认 `.env` 可读、`data/` 可写 |
| GHCR 拉取镜像 401/403 | 私有镜像包未登录或 PAT 缺少 `read:packages`；执行 `docker login ghcr.io`，或将镜像包可见性设为 Public |
