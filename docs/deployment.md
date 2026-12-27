# 学习助手部署文档（远程 Ubuntu 服务器 + Docker）

本文档说明如何把“学习助手”前端与后端部署到远程 Ubuntu 服务器。目标服务器只安装了 Docker，本文所有生产依赖（Python、Node.js、npm、系统库等）都在 Docker 镜像构建阶段安装，不依赖宿主机环境。

- 相关文档：安装依赖清单与首次安装说明见 `docs/installation.md`；前后端结构见 `docs/backend-structure.md`、`docs/frontend-structure.md`。
- 适用部署方式：
  - **正式部署路径：方案 B（前后端分离）+ GitHub Actions 构建镜像推送 GHCR + 服务器拉取镜像**：仓库已内置 `.github/workflows/release.yml`、`Dockerfile.backend`、`Dockerfile.frontend`、`deploy/nginx.conf`、`docker-compose.deploy.yml`（拉取 GHCR 镜像）与 `docker-compose.split.yml`（源码构建备选）；详见第 1.3 节与第 5.5 节。
  - **方案 A（备选，一体化单容器）**：多阶段镜像在前端阶段构建 `frontend/dist`，在后端运行镜像中由 FastAPI 直接托管前端静态资源与 SPA 回退，只需一个容器、一个数据卷、一个端口；对应 `Dockerfile`/`docker-compose.yml` 未内置，按第 3.2、3.3 节创建。
  - **方案 B 源码构建（备选）**：服务器使用 `docker-compose.split.yml` 在本地构建前后端镜像，适合服务器可访问 npm/PyPI 且需要从源码直接构建的场景。
- 重要约束：当前后端使用 **SQLite 文件库 + 进程内 asyncio Worker**，必须保持**单后端容器、单 Uvicorn 进程（不要 `--workers`）**，不要横向扩容多个后端副本共享同一数据目录。

## 1. 部署架构

### 1.1 方案 A：一体化单容器（推荐）

```text
浏览器
  │
  ├── http(s)://<域名或IP>:8000 ─────────────────────────────┐
  │                                                          ▼
  │                                       ┌──────────────────────────────────────┐
  │                                       │  backend 容器（python:3.12-slim）    │
  │                                       │  uvicorn app.main:app（单进程）      │
  │                                       │  ├─ /api/*    业务 API / SSE / 文件  │
  │                                       │  ├─ /assets   前端构建静态资源        │
  │                                       │  ├─ /*        SPA 回退 index.html    │
  │                                       │  └─ 进程内 Worker（任务队列）         │
  │                                       └────────────────┬─────────────────────┘
  │                                                        │ bind mount
  │                                                        ▼
  │                                       ./data（宿主机目录绑定挂载到容器 /app/backend/data）：
  │                                       ./data/learning_assistant.db（SQLite）
  │                                       ./data/uploads/（上传资料原文件）
  │                                       ./data/reports/（报告 md/pdf）
  │
  └── 可选：在容器前增加 Caddy/Nginx 容器提供 HTTPS（80/443 → backend:8000）
```

代码依据：`backend/app/main.py` 会查找 `Path(__file__).resolve().parents[2] / "frontend" / "dist"`（在镜像中即 `/app/frontend/dist`），存在 `assets/` 时挂载 `/assets` 静态目录，并对非 `/api` 路径返回 `index.html`。

### 1.2 方案 B：前后端分离（Nginx 容器 + 后端容器）

```text
浏览器 → 前端 Nginx 容器 :80/:443
             ├─ /assets、/* → frontend/dist 静态资源与 SPA 回退
             └─ /api/* → 反向代理 → backend 容器 :8000（FastAPI + Worker）
                                         └─ 持久化卷 ./data → /app/backend/data
```

- 同源部署时不需要 CORS；若前端与后端使用不同域名/端口，需设置 `CORS_ORIGINS` 并在构建前端时传入完整 `VITE_API_BASE_URL`。
- Nginx 必须关闭 `/api` 代理缓冲以支持 SSE 流式回答，并放宽请求体大小与超时（见第 5 节）。

### 1.3 正式部署路径：GitHub Actions + GHCR + 方案 B

```text
开发者本地：git tag v1.0.0 && git push origin v1.0.0
        │
        ▼
GitHub Actions（.github/workflows/release.yml）
  ├─ 构建并推送后端镜像 → ghcr.io/<owner>/trae-spec-cli-backend:v1.0.0 / latest
  ├─ 构建并推送前端镜像 → ghcr.io/<owner>/trae-spec-cli-frontend:v1.0.0 / latest
  └─ 可选：发布源码归档 Release（备用）
        │
        ▼
远程 Ubuntu 服务器（仅需 Docker + Compose 插件）
  docker compose -f docker-compose.deploy.yml pull
  docker compose -f docker-compose.deploy.yml up -d
  ├─ frontend（Nginx）:80 → 静态资源 + /api 反向代理
  └─ backend（FastAPI + 进程内 Worker）:8000（仅容器网络暴露）→ ./data 持久化
```

GitHub 侧配置要点：

1. 仓库 `Settings → Actions → General → Workflow permissions` 选择 `Read and write permissions`，或确保 workflow 顶部的 `permissions: {contents: write, packages: write}` 生效。
2. 首次执行 Actions 后，进入 GitHub 个人页 `Packages` 可看到 `trae-spec-cli-backend`、`trae-spec-cli-frontend` 两个包。
   - 如设为 `Public`：服务器可直接 `docker pull`，无需登录；
   - 如保持私有：在 GitHub 创建 Classic PAT（勾选 `read:packages`），服务器执行 `echo "<PAT>" | docker login ghcr.io -u <GitHub用户名> --password-stdin`。
3. 镜像路径必须小写；workflow 会将 `github.repository_owner` 转为小写（本仓库为 `yepfury`），最终镜像地址为 `ghcr.io/yepfury/trae-spec-cli-backend:<tag>` 与 `ghcr.io/yepfury/trae-spec-cli-frontend:<tag>`。
4. 推送标签触发构建：
   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```
5. 服务器上可执行 `export COMPOSE_FILE=docker-compose.deploy.yml`（或将其写入 `~/.bashrc`），后续所有 `docker compose` 命令默认使用正式部署文件；否则请显式加上 `-f docker-compose.deploy.yml`。

## 2. 宿主机与依赖检查

服务器只安装 Docker 时的最小要求：

| 项目 | 要求/检查命令 | 说明 |
| --- | --- | --- |
| 操作系统 | Ubuntu 22.04 / 24.04 LTS（x86_64） | 需要能运行 Docker 与挂载数据目录 |
| Docker Engine | `docker --version`、`docker run --rm hello-world` | 已安装；构建需要拉取基础镜像与安装依赖的网络 |
| Docker Compose v2 | `docker compose version` | 推荐；若没有，安装 `docker-compose-plugin`/`docker-compose-v2` 或使用 `docker build` + `docker run`（见 4.5 节） |
| 宿主机 Python/Node | **不需要安装** | 仅在镜像构建阶段安装：前端 `node:20-bookworm-slim`、后端 `python:3.12-slim` |
| 持久化目录 | `mkdir -p /opt/learning-assistant/data` | 存放 SQLite、上传资料、报告 |
| 端口 | 方案 A 放行 `8000/tcp`；方案 B/HTTPS 放行 `80/tcp`、`443/tcp` | 建议仅通过 HTTPS 暴露公网；不要暴露 22 以外的管理端口 |
| 磁盘 | 预留源码/镜像/数据/备份空间 | 镜像与可选 LibreOffice/ClamAV 会占用数 GB；资料与报告持续增长 |
| 代码来源 | `git clone`，或本地 `tar` + `scp` 上传 | 服务器没有 git 时使用压缩包上传即可 |

依赖的详细安装说明（包括前端 `npm ci` 包、后端 `pyproject.toml` 13 项运行依赖、可选 LibreOffice/ClamAV/中文字体）见 `docs/installation.md` 第 1、3 节。

## 3. 准备部署文件

方案 B 正式部署所需文件已内置在仓库根目录：`.dockerignore`、`Dockerfile.backend`、`Dockerfile.frontend`、`deploy/nginx.conf`、`docker-compose.split.yml`、`docker-compose.deploy.yml`、`.github/workflows/release.yml`。以下 3.1~3.4 为配置说明与方案 A 备选配置；正式路径只需准备 `.env` 与 `data/`，无需再创建这些文件。

### 3.1 `.dockerignore`（仓库根目录）

用于缩小构建上下文并防止把本机虚拟环境、测试数据、密钥打入镜像：

```gitignore
.git
.gitignore
.github

docs
specs
.specify
.trae
*.log

# Python
backend/.venv
backend/.env
backend/data
backend/.cache
backend/.pytest_cache
backend/.coverage
backend/**/__pycache__
backend/**/*.pyc

# Node
frontend/node_modules
frontend/dist
frontend/coverage
```

> 注意：不要把 `backend/alembic.ini`、`backend/alembic/` 排除掉，后端启动时会执行 `alembic upgrade head`；也不要排除 `frontend/package-lock.json`。

### 3.2 方案 A 的 `Dockerfile`（仓库根目录）

多阶段构建：前端构建阶段安装 Node 20 与 npm 依赖生成 `dist`；后端运行阶段使用 Python 3.12 安装 `pyproject.toml` 运行依赖，并把 `dist` 放到 `/app/frontend/dist` 供 FastAPI 托管。

```dockerfile
# syntax=docker/dockerfile:1

# ---------- 阶段 1：前端构建（Node.js 20 + npm 依赖仅存在于此阶段） ----------
FROM node:20-bookworm-slim AS frontend-builder
WORKDIR /build/frontend

# 先复制锁文件以利用缓存；npm ci 会安装 devDependencies（vue-tsc/vite 等构建必需）
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# 前端 API 基础路径在构建期写入；同源部署保持 /api
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
# 执行 vue-tsc --noEmit && vite build，输出 /build/frontend/dist
RUN npm run build

# ---------- 阶段 2：后端运行镜像（Python 3.12 + 运行依赖） ----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app/backend

# 可选系统依赖：需要解析旧版 .ppt 时取消注释（镜像体积会明显增大）
# RUN apt-get update \
#     && apt-get install -y --no-install-recommends libreoffice-impress fonts-noto-cjk \
#     && rm -rf /var/lib/apt/lists/*

# 可选系统依赖：需要 ClamAV 上传扫描时取消注释（需另行更新病毒库）
# RUN apt-get update \
#     && apt-get install -y --no-install-recommends clamav \
#     && rm -rf /var/lib/apt/lists/*

# 从 pyproject.toml 读取运行依赖安装（不安装 pytest/ruff/black 等 dev 依赖）
COPY backend/pyproject.toml ./
RUN python -c "import tomllib; d=tomllib.load(open('pyproject.toml','rb')); print('\n'.join(d['project']['dependencies']))" > /tmp/requirements.txt \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt

# 复制后端源码、迁移脚本与配置
COPY backend/ ./

# 复制前端构建产物；backend/app/main.py 按 parents[2]/frontend/dist 查找（即 /app/frontend/dist）
COPY --from=frontend-builder /build/frontend/dist /app/frontend/dist

# 数据目录（运行时通过卷挂载持久化）
RUN mkdir -p /app/backend/data/uploads /app/backend/data/reports

EXPOSE 8000

# 健康检查：访问公开上下文接口，不依赖 curl
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/context', timeout=3)" || exit 1

# 单进程运行（SQLite + 进程内 Worker 场景不要使用 --workers 多进程）
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 3.3 `docker-compose.yml`（仓库根目录，方案 A）

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile
    image: learning-assistant:${IMAGE_TAG:-latest}
    container_name: learning-assistant
    restart: unless-stopped
    env_file:
      - .env
    environment:
      # 与容器内 WORKDIR /app/backend 对应；需与下方 volume 挂载目录保持一致
      DATABASE_URL: sqlite:///./data/learning_assistant.db
      UPLOAD_DIR: ./data/uploads
      REPORT_DIR: ./data/reports
    ports:
      # 若使用 Caddy/Nginx 反向代理，可改为 "127.0.0.1:8000:8000" 或删除 ports 仅 expose
      - "8000:8000"
    volumes:
      # 持久化 SQLite、上传资料与报告
      - ./data:/app/backend/data
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/context', timeout=3)"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 20s
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
```

### 3.4 生产环境 `.env`（项目根目录）

与 `docker-compose.yml` 同目录，示例见 `docs/installation.md` 第 5 节。生产最小关键项：

```dotenv
APP_ENV=production
DATABASE_URL=sqlite:///./data/learning_assistant.db
UPLOAD_DIR=./data/uploads
REPORT_DIR=./data/reports
ENCRYPTION_KEY=<openssl rand -base64 48 生成的强密钥>
ADMIN_USERNAME=admin
ADMIN_INITIAL_PASSWORD=<强密码>
COOKIE_SECURE=false          # 启用 HTTPS 后改为 true
TRUST_PROXY_HEADERS=false    # 位于可信反向代理后改为 true
ALLOW_OVERSEAS_MODEL=false
PII_MASKING_ENABLED=true
TASK_RUN_MODE=async
CORS_ORIGINS=https://learn.example.com
VITE_API_BASE_URL=/api
```

说明：

- `APP_ENV=production` 时，`ENCRYPTION_KEY` 不能是开发默认值 `dev-only-encryption-key-change-me`，`ADMIN_INITIAL_PASSWORD` 不能是 `ChangeMe123!`，否则启动直接失败。
- `ENCRYPTION_KEY` 用于加密模型 API Key 与访问日志原始 IP，有数据后不可随意更换；请安全备份。
- 管理员账号密码只在首次启动且 `admin_accounts` 为空时创建；之后修改环境变量不会覆盖已有账号。
- 完整配置项（上传限制、切片/检索、熔断、留存、任务、预算、ClamAV 等）见 `docs/installation.md` 第 5 节与 `backend/app/core/config.py`。

## 4. 方案 A 部署步骤（推荐）

### 4.1 上传代码

```bash
# 服务器安装 git 时
sudo mkdir -p /opt/learning-assistant && sudo chown -R "$USER":"$USER" /opt/learning-assistant
cd /opt/learning-assistant
git clone <仓库地址> .

# 或本地打包上传（服务器无 git 时）
# 本地：
# tar --exclude='.git' --exclude='node_modules' --exclude='.venv' --exclude='data' -czf learning-assistant-src.tar.gz .
# scp learning-assistant-src.tar.gz user@<服务器IP>:/opt/learning-assistant/
# 服务器：
# cd /opt/learning-assistant && tar -xzf learning-assistant-src.tar.gz && rm learning-assistant-src.tar.gz
```

### 4.2 创建部署配置与数据目录

在仓库根目录创建第 3 节的 `.dockerignore`、`Dockerfile`、`docker-compose.yml` 和 `.env`，然后：

```bash
cd /opt/learning-assistant
mkdir -p data
chmod 600 .env
```

### 4.3 构建镜像并启动

```bash
# 构建（首次会拉取 node:20-bookworm-slim 与 python:3.12-slim，并安装 npm/pip 依赖）
docker compose build

# 启动并后台运行
docker compose up -d

# 查看容器状态与健康检查
docker compose ps

# 查看启动日志（首次会执行 Alembic 迁移与管理员 seed）
docker compose logs -f --tail=200 backend
```

启动时后端会自动完成：

1. `settings.validate_production()` 校验生产敏感配置；
2. `init_db()` 创建上传/报告目录、执行 `alembic upgrade head`、首次 seed 管理员；
3. `TASK_RUN_MODE=async` 时启动进程内 Worker，恢复未完成的 pending 任务。

### 4.4 验证部署

```bash
# 1. 后端上下文接口（健康检查）
curl -fsS http://127.0.0.1:8000/api/public/context

# 2. 前端页面（方案 A 由后端托管 dist）
curl -fsS -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:8000/

# 3. OpenAPI 文档（浏览器访问）
# http://<服务器IP或域名>:8000/docs
```

浏览器打开 `http://<服务器IP>:8000/`：

1. 首次访问完成隐私告知“我知道了”；
2. 点击“管理员登录”，用 `.env` 中管理员账号登录；
3. 上传一份 Markdown/PDF 资料并等待解析完成；
4. 在学习页选择资料提问，确认回答与引用正常；
5. 可选：在“模型配置”新增外接模型，连通性测试通过后激活（注意合规：`ALLOW_OVERSEAS_MODEL=false` 默认禁用境外模型；后台任务需要发起者完成当前版本隐私同意）。

### 4.5 无 Compose 插件时使用纯 Docker 命令

```bash
cd /opt/learning-assistant
mkdir -p data

# 构建镜像
docker build -t learning-assistant:latest .

# 运行容器（--env-file 读取生产变量；数据目录挂载到 /app/backend/data）
docker run -d \
  --name learning-assistant \
  --restart unless-stopped \
  --env-file .env \
  -e DATABASE_URL=sqlite:///./data/learning_assistant.db \
  -e UPLOAD_DIR=./data/uploads \
  -e REPORT_DIR=./data/reports \
  -p 8000:8000 \
  -v "$(pwd)/data:/app/backend/data" \
  learning-assistant:latest

# 查看日志与状态
docker logs -f --tail=200 learning-assistant
docker ps --filter name=learning-assistant
```

### 4.6 本地构建 + 镜像传输（服务器无法访问外网依赖源时）

如果远程服务器不能访问 Docker Hub / npm / PyPI，可在本地开发机（有 Docker）构建镜像后导出传输：

```bash
# 本地：在仓库根目录构建并打包镜像
docker build -t learning-assistant:latest .
docker save learning-assistant:latest | gzip > learning-assistant-image.tar.gz

# 上传到服务器
scp learning-assistant-image.tar.gz user@<服务器IP>:/opt/learning-assistant/

# 服务器：导入镜像（仍只需 Docker，无需 Python/Node）
cd /opt/learning-assistant
gunzip -c learning-assistant-image.tar.gz | docker load
docker run -d --name learning-assistant --restart unless-stopped \
  --env-file .env -p 8000:8000 \
  -v "$(pwd)/data:/app/backend/data" learning-assistant:latest
```

这种方式下服务器只需 Docker 即可运行；后续更新也只需重新导出并 `docker load`。

### 4.7 可选：使用 Caddy 容器启用 HTTPS（80/443）

推荐公网访问时增加 HTTPS 反向代理（只需要额外运行一个 Caddy 容器，不在宿主机安装 Nginx）：

```yaml
# 在 docker-compose.yml 中追加 service（并可将 backend 的 ports 改为 "127.0.0.1:8000:8000"）
  caddy:
    image: caddy:2-alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      backend:
        condition: service_healthy

volumes:
  caddy_data:
  caddy_config:
```

`Caddyfile`：

```caddyfile
learn.example.com {
    reverse_proxy backend:8000
}
```

启用 HTTPS 后同步修改 `.env`：

```dotenv
COOKIE_SECURE=true
TRUST_PROXY_HEADERS=true
CORS_ORIGINS=https://learn.example.com
```

然后执行 `docker compose up -d --build`，并在防火墙仅放行 22/80/443（不要再把 8000 暴露到公网）。Caddy 默认支持 SSE 流式响应，不需要额外关闭代理缓冲。

## 5. 方案 B：前后端分离部署（Nginx 容器 + 后端容器）

适用于前端希望由 Nginx 独立托管/缓存、或已在网关层统一终止 HTTPS 的场景。宿主机依然只需要 Docker。对应文件已内置仓库：`Dockerfile.backend`、`Dockerfile.frontend`、`deploy/nginx.conf`、`docker-compose.split.yml`；正式 GHCR 拉取部署使用 `docker-compose.deploy.yml`（见 5.5 节）。

### 5.1 后端独立镜像 `Dockerfile.backend`

与方案 A 的后端阶段相同，但不需要构建前端：

```dockerfile
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app/backend

# 可选：libreoffice-impress / fonts-noto-cjk / clamav 按需在此安装

COPY backend/pyproject.toml ./
RUN python -c "import tomllib; d=tomllib.load(open('pyproject.toml','rb')); print('\n'.join(d['project']['dependencies']))" > /tmp/requirements.txt \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt

COPY backend/ ./
RUN mkdir -p /app/backend/data/uploads /app/backend/data/reports

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/context', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 5.2 前端镜像 `Dockerfile.frontend`

```dockerfile
# syntax=docker/dockerfile:1
FROM node:20-bookworm-slim AS build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /build/dist /usr/share/nginx/html
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

### 5.3 Nginx 配置 `deploy/nginx.conf`

关键点：SPA 路由回退 `index.html`；`/api` 反向代理到 `backend:8000`；关闭 `proxy_buffering` 支持 SSE 流式回答；`client_max_body_size` 大于后端 50MB 上传限制；设置 `X-Forwarded-*` 供后端审计/访问日志使用。

```nginx
server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    # 后端单文件上传上限 50MB，预留余量
    client_max_body_size 60m;

    # 静态资源长缓存（Vite 产物带内容哈希）
    location /assets/ {
        try_files $uri =404;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    # 聊天接口可能使用 SSE 流式返回：关闭缓冲、放宽超时
    location /api/chat/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }

    # 其余 API（含上传、报告下载、SSE 以外的 JSON 接口）
    location /api/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
    }

    # 可选：通过同域名访问后端 API 文档
    location = /docs {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
    }
    location = /redoc {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
    }

    # SPA history 路由回退
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### 5.4 分离方案 `docker-compose.split.yml`

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    image: learning-assistant-backend:${IMAGE_TAG:-local}
    restart: unless-stopped
    env_file:
      - .env
    environment:
      DATABASE_URL: sqlite:///./data/learning_assistant.db
      UPLOAD_DIR: ./data/uploads
      REPORT_DIR: ./data/reports
      # 位于 Nginx 反向代理后，使用 X-Forwarded-For 记录真实客户端 IP
      TRUST_PROXY_HEADERS: "true"
    expose:
      - "8000"
    volumes:
      - ./data:/app/backend/data
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/context', timeout=3)"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 20s
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"

  frontend:
    build:
      context: .
      dockerfile: Dockerfile.frontend
      args:
        VITE_API_BASE_URL: /api
    image: learning-assistant-frontend:${IMAGE_TAG:-local}
    restart: unless-stopped
    depends_on:
      backend:
        condition: service_healthy
    ports:
      - "80:80"
```

启动与验证：

```bash
cd /opt/learning-assistant
mkdir -p data
docker compose -f docker-compose.split.yml build
docker compose -f docker-compose.split.yml up -d
docker compose -f docker-compose.split.yml ps
curl -fsS -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1/
curl -fsS http://127.0.0.1/api/public/context
```

注意事项：

- 同源访问（浏览器访问 `http://<服务器>/`，前端请求 `/api` 由 Nginx 代理）不需要额外 CORS；若前端与后端分属不同域名，需要在前端构建时设置完整 `VITE_API_BASE_URL`，并在后端 `.env` 设置 `CORS_ORIGINS`。
- 启用 HTTPS 时在 Nginx 容器/前置 Caddy 层配置证书，并设置后端 `COOKIE_SECURE=true`。
- 正式部署路径直接拉取 GHCR 镜像，无需在服务器构建，见第 5.5 节。

### 5.5 正式发布路径：GitHub Actions 构建镜像 + GHCR 拉取部署

仓库已内置 `.github/workflows/release.yml`：推送 `v*` 标签（或手动 `workflow_dispatch`）时自动执行：

- 构建 `Dockerfile.backend` 并推送 `ghcr.io/<owner>/trae-spec-cli-backend:latest` 与版本标签；
- 构建 `Dockerfile.frontend`（`VITE_API_BASE_URL=/api`，镜像内置 `deploy/nginx.conf`）并推送 `ghcr.io/<owner>/trae-spec-cli-frontend:latest` 与版本标签；
- 标签触发时额外发布源码归档 Release（备用）。

GitHub 配置：

1. 仓库 `Settings → Actions → General → Workflow permissions` 设为 `Read and write permissions`（或依赖 workflow 顶部的 `permissions` 声明）。
2. 推送版本标签触发流水线：
   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```
3. 首次完成后在 GitHub 个人页 `Packages` 设置两个镜像包的可见性：`Public` 可匿名拉取；私有包需 Classic PAT（`read:packages`）登录 `ghcr.io`。
4. 服务器只需准备 `docker-compose.deploy.yml`、`.env`、`data/`，不需要源码、Node.js 或 Python。

```bash
cd /opt/learning-assistant
mkdir -p data

# 私有包登录（Public 包可跳过）
# echo "<PAT>" | docker login ghcr.io -u <GitHub用户名> --password-stdin

export IMAGE_TAG=v1.0.0
docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d
docker compose -f docker-compose.deploy.yml ps
curl -fsS http://127.0.0.1/api/public/context
```

- 镜像所有者可通过环境变量 `GHCR_OWNER` 覆盖（默认 `yepfury`）；版本标签通过 `IMAGE_TAG` 指定（默认 `latest`），生产建议固定版本标签。
- 镜像仓库地址可通过 `GHCR_REGISTRY` 覆盖（默认 `ghcr.io`）；如果服务器直连 GHCR 下载很慢，可在服务器 `.env` 中设置 `GHCR_REGISTRY=ghcr.nju.edu.cn` 等可访问的 GHCR 镜像代理（请自行评估代理可信度并核对镜像摘要），无需修改工作流或 Compose 文件。
- 如服务器无法直接访问 GHCR，可在可访问网络的环境 `docker pull` 后 `docker save`，上传到服务器 `docker load`。
- 可执行 `export COMPOSE_FILE=docker-compose.deploy.yml`（或写入 `~/.bashrc`），之后下文的 `docker compose` 命令可省略 `-f` 参数。

### 5.6 手动更新部署（GitHub Actions `workflow_dispatch`）

每次代码更新推送到 `main` 后，可在 GitHub 仓库 `Actions → build-and-package → Run workflow`（选择 `main` 分支）手动触发一次更新部署：

1. `images` 任务从当前提交重新构建前后端镜像并推送 GHCR（标签 `latest` 与 `sha-<短哈希>`）；
2. `deploy` 任务通过 SSH 登录远程服务器，同步 `docker-compose.deploy.yml`，拉取本次构建的镜像标签并执行 `docker compose up -d --wait` 完成重启与健康等待；
3. 标签推送（`v*`）仍只负责构建镜像和发布源码归档，不会自动部署服务器；部署由 `workflow_dispatch` 手动触发。

首次使用前在 GitHub 仓库 `Settings → Secrets and variables → Actions` 添加以下 Repository secrets：

| Secret | 说明 |
| --- | --- |
| `DEPLOY_HOST` | 远程服务器 IP 或域名 |
| `DEPLOY_USER` | SSH 用户名（需对部署目录有写权限，且可执行 `docker compose`，通常已加入 `docker` 组） |
| `DEPLOY_PORT` | SSH 端口（可选，未设置默认 `22`） |
| `DEPLOY_PATH` | 服务器部署目录，例如 `/opt/learning-assistant` |
| `DEPLOY_SSH_KEY` | SSH 私钥内容（对应公钥已加入服务器部署用户 `~/.ssh/authorized_keys`） |

服务器一次性准备（首次部署）：

- 创建 `$DEPLOY_PATH` 目录与 `data/`；
- 在 `$DEPLOY_PATH/.env` 写入生产配置（参考第 3.4 节与 `docs/installation.md` 第 5 节）；如服务器直连 GHCR 较慢，可追加 `GHCR_REGISTRY=ghcr.nju.edu.cn`；
- 若 GHCR 镜像包为私有，使用部署用户在服务器执行一次 `docker login ghcr.io`（PAT 需含 `read:packages` 权限），或将两个包设为 Public；
- 确认部署用户可执行 `docker compose version`，且 SSH 端口可从 GitHub Actions runner 访问。

完成后，日常更新只需推送代码到 `main`，再在 GitHub 界面手动运行 `build-and-package` 工作流即可完成“构建镜像 → 远程拉取 → 重启服务”。

## 6. 更新发布与回滚

### 6.1 发布更新（正式路径：拉取 GHCR 新镜像）

```bash
cd /opt/learning-assistant

# 1. 先备份数据（见第 7 节，强烈建议）
docker compose -f docker-compose.deploy.yml stop backend
tar -czf "backup-$(date +%Y%m%d-%H%M%S).tar.gz" data
docker compose -f docker-compose.deploy.yml start backend

# 2. 在本地打新版本标签并推送，等待 GitHub Actions 构建并推送镜像
#    git tag v1.0.1 && git push origin v1.0.1

# 3. 在服务器拉取新镜像并重启（无需 git pull 与本地构建）
export IMAGE_TAG=v1.0.1
docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d

# 4. 检查日志与健康状态
docker compose -f docker-compose.deploy.yml ps
docker compose -f docker-compose.deploy.yml logs --tail=200 backend
curl -fsS http://127.0.0.1/api/public/context
```

更新说明：

- 容器启动时自动执行 `alembic upgrade head`；迁移文件随代码一起进入镜像。升级前请备份 SQLite 数据目录。
- 正式路径只需 GitHub 构建新镜像、服务器拉取新标签；若使用**源码构建备选**（`docker-compose.split.yml`），则改为 `git pull` 后执行 `docker compose -f docker-compose.split.yml build && docker compose -f docker-compose.split.yml up -d`。
- 生产建议固定 `IMAGE_TAG=vX.Y.Z`，同时保留历史版本镜像标签，便于快速回滚。

### 6.2 回滚

```bash
cd /opt/learning-assistant

# 停止当前容器（不要加 -v；数据使用 ./data 绑定挂载，不会被删除）
docker compose -f docker-compose.deploy.yml down

# 正式路径：切回上一版本镜像标签并启动
export IMAGE_TAG=v1.0.0
docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d

# 源码构建备选路径：
# git checkout <上一版本 tag>
# docker compose -f docker-compose.split.yml build
# docker compose -f docker-compose.split.yml up -d
```

若新版本包含不兼容的数据库结构变更，还需要恢复第 7 节的 `data/` 备份后再启动旧版本；仅代码回滚且数据库兼容时无需恢复数据。

## 7. 数据持久化、备份与恢复

### 7.1 数据目录结构

容器内 `/app/backend/data` 与宿主机 `./data` 绑定挂载，实际包含：

```text
./data/
├── learning_assistant.db          # SQLite 主数据库（WAL 模式还会出现 -wal / -shm 文件）
├── uploads/{document_id}/...      # 上传的资料原文件
└── reports/{report_id}/...        # 生成的 Markdown / PDF 报告
```

### 7.2 备份

SQLite 与上传/报告文件需一起备份；为保证数据库一致性，建议先停止容器再打包（以下以正式部署文件 `docker-compose.deploy.yml` 为例，或先 `export COMPOSE_FILE=docker-compose.deploy.yml`）：

```bash
cd /opt/learning-assistant
docker compose -f docker-compose.deploy.yml stop backend
tar -czf "backup-$(date +%Y%m%d-%H%M%S).tar.gz" data
docker compose -f docker-compose.deploy.yml start backend
ls -lh backup-*.tar.gz
```

定时备份（示例，使用宿主机 cron，仅需系统自带 tar）：

```cron
# 每天 03:00 备份，保留最近 14 天（COMPOSE_FILE 也可显式写入 -f）
0 3 * * * cd /opt/learning-assistant && docker compose -f docker-compose.deploy.yml stop backend && tar -czf "backup-$(date +\%F).tar.gz" data && find . -maxdepth 1 -name 'backup-*.tar.gz' -mtime +14 -delete && docker compose -f docker-compose.deploy.yml start backend
```

### 7.3 恢复

```bash
cd /opt/learning-assistant
docker compose -f docker-compose.deploy.yml down
mv data "data-old-$(date +%Y%m%d-%H%M%S)"
mkdir -p data
tar -xzf backup-YYYYMMDD-HHMMSS.tar.gz   # 需确认压缩包内为 data/ 目录结构
docker compose -f docker-compose.deploy.yml up -d
docker compose -f docker-compose.deploy.yml logs --tail=100 backend
```

注意：`data/` 内包含加密密钥对应的密文（模型配置 API Key、访问日志加密 IP），恢复数据时需保证 `.env` 中 `ENCRYPTION_KEY` 与备份时一致，否则这些字段无法解密。

## 8. 运行监控与日常运维

| 操作 | 命令/说明 |
| --- | --- |
| 查看状态 | `docker compose -f docker-compose.deploy.yml ps`（健康检查状态为 `healthy`；设置 `COMPOSE_FILE` 后可省略 `-f`） |
| 查看日志 | `docker compose -f docker-compose.deploy.yml logs -f --tail=200 backend` |
| 健康检查接口 | `GET /api/public/context`（经 Nginx 访问 `http://<地址>/api/public/context`，返回 200 JSON 即正常） |
| 接口文档 | `http://<地址>/docs`（方案 B 经 Nginx 代理；OpenAPI JSON 为 `/api/openapi.json`） |
| 重启服务 | `docker compose -f docker-compose.deploy.yml restart backend` 或 `docker compose -f docker-compose.deploy.yml up -d` |
| 查看资源占用 | `docker stats learning-assistant`；关注磁盘 `df -h`（上传与报告会持续增长） |
| 日志轮转 | compose 已配置 json-file `max-size=10m`、`max-file=3`；应用内日志留存由 `ACCESS_LOG_RETENTION_DAYS` 等配置控制 |
| 单实例约束 | 不增加后端副本；不用 `--workers`；多个容器共享同一 `data/` 会导致 SQLite 锁竞争与任务重复执行 |
| 清理空会话/过期日志 | 后端提供 `cleanup_logs` 任务处理器（`TaskType.CLEANUP_LOGS`）；当前无管理界面触发入口，可通过任务机制或维护脚本扩展调用 |

## 9. 安全与合规部署检查清单

- [ ] `APP_ENV=production`，已替换强 `ENCRYPTION_KEY` 与强 `ADMIN_INITIAL_PASSWORD`（不能用开发默认值），`.env` 权限 `600`。
- [ ] `.env`、`backend/.env`、`data/`、备份文件不入 Git 仓库。
- [ ] 公网访问通过 HTTPS（Caddy/Nginx 容器）；启用后设置 `COOKIE_SECURE=true`，仅在可信代理后设置 `TRUST_PROXY_HEADERS=true`。
- [ ] 防火墙只开放必要端口（SSH、80/443；直连方案 8000 按需开放）；不向公网暴露 SQLite 文件与上传目录。
- [ ] Docker 镜像使用最小运行用户权限：容器默认 root 可运行，但建议限制宿主机目录权限与 Docker 访问权限（`docker` 组等同 root 权限）。
- [ ] 定期备份 `./data` 与 `.env`（尤其 `ENCRYPTION_KEY`），并验证恢复流程。
- [ ] 隐私与合规开关保持安全默认：`ALLOW_OVERSEAS_MODEL=false`、`PII_MASKING_ENABLED=true`；如需启用境外模型必须先完成合规确认。
- [ ] 外接模型调用要求当前版本隐私同意：后台任务的同意上下文来自任务发起者 `la_session_tag`，只认发起者本人当前版本同意记录；未同意时走内置兜底并写审计 `AI_EXTERNAL_BLOCKED_NO_CONSENT`。
- [ ] 模型 API Key 仅通过管理员界面录入，由后端加密存储（`enc:v1:`），接口不回显明文；日志/错误不包含密钥。
- [ ] 管理员初始密码仅首次 seed 生效；修改 `.env` 不会重置已有账号。如需重置，可使用后端 `app.core.security.hash_password` 生成新哈希更新 `admin_accounts.password_hash`（当前无界面重置入口）。
- [ ] 确认容器内 `/app/backend/data` 可写、磁盘空间充足；定期检查 `uploads`/`reports` 目录增长。
- [ ] 回归验证：上传 50MB 边界、非法文件类型、提示注入拦截、访客访问管理接口 403、未登录或 Token 过期 401。

## 10. 常见问题排查

| 现象 | 可能原因与处理 |
| --- | --- |
| `docker compose build` 卡住或依赖下载失败 | 服务器无法访问 Docker Hub/npm/PyPI；配置镜像源，或在本地构建后 `docker save`/`docker load`（4.6 节） |
| 启动后立即退出，日志提示 `ENCRYPTION_KEY must be set in production` | `APP_ENV=production` 仍使用默认开发密钥；修改 `.env` 为 `openssl rand -base64 48` 生成值 |
| 日志提示 `ADMIN_INITIAL_PASSWORD must be set in production` | 仍为默认 `ChangeMe123!`，必须在首次启动前改为强密码 |
| 浏览器访问 8000 打不开 | 防火墙/安全组未放行；容器未 healthy（`docker compose logs backend`）；端口被占用（`sudo ss -lntp | grep 8000`） |
| 前端页面能开但接口 404/404 错误信封 | 检查是否访问了正确前缀 `/api`；分离方案检查 Nginx `location /api/` 与 `proxy_pass http://backend:8000;`（不要误加路径） |
| 聊天回答不是流式/长时间无输出后 502 | 反向代理（Nginx）需关闭 `proxy_buffering` 并增大 `proxy_read_timeout`；Caddy 默认支持 SSE |
| 上传文件返回 413 | 后端限制由 `MAX_UPLOAD_SIZE_MB` 控制（默认 50）；Nginx 设置 `client_max_body_size 60m` |
| 上传 `.ppt` 解析失败 `PARSE_FAILED` | 运行镜像未安装 LibreOffice；在 `Dockerfile` 启用 `libreoffice-impress` 并重建（`.pptx/.pdf/.md` 不受影响） |
| PDF 报告中文显示异常 | 代码默认使用 ReportLab `STSong-Light` CID 字体；可启用 `fonts-noto-cjk` 安装后重建镜像 |
| 重启后数据丢失 | 未挂载 `./data:/app/backend/data`，或误用其他挂载路径；检查 `docker compose config` 与容器内 `.env` 的 `DATABASE_URL/UPLOAD_DIR/REPORT_DIR` 是否仍指向 `./data` |
| SQLite `database is locked` / 任务重复执行 | 启动了多个后端容器、使用 `--workers` 多进程，或多个服务共用同一 `data/`；恢复为单容器单进程 |
| 后台 AI 任务未使用外接模型，审计出现 `AI_EXTERNAL_BLOCKED_NO_CONSENT` | 任务发起者没有当前版本隐私同意记录（或维护任务无发起者标签）；由发起者在浏览器完成隐私告知同意后重试 |
| 外接模型调用失败但回答仍成功 | 正常降级：外接超时/失败/熔断时自动切换内置兜底并标注 `fallback_used=true`；检查“模型配置”中的 Base URL、API Key 与连通性测试 |
| 管理员密码忘记 | 无界面重置入口；用 `hash_password` 更新数据库 `admin_accounts.password_hash`，或备份后重建数据库重新 seed（会丢失数据，不推荐） |
| Docker 日志占用磁盘 | compose 已配置 `json-file` 轮转；确认使用了该 logging 配置并重启容器，同时检查宿主机其他容器日志 |
