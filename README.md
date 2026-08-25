# Glean 拾灵

自托管的 RSS 阅读器与个人知识管理工具。通过智能 RSS 聚合，帮助重度信息消费者高效管理阅读。

---

## ✨ 核心特性

- 📰 **RSS 订阅**：订阅与管理 RSS/Atom 源，支持 OPML 导入导出
- 📚 **智能阅读**：简洁阅读体验，支持内容过滤
- 🔖 **稍后阅读**：保存文章稍后阅读，支持自动清理
- 📁 **文件夹与标签**：多层级组织内容
- ⭐ **收藏系统**：收藏订阅文章或外部链接
- 🔧 **后台同步**：定时自动更新订阅源
- 🔒 **自托管**：Docker 部署，数据完全自有
- 🎨 **现代界面**：响应式暖色深色主题
- 👨‍💼 **管理后台**：用户管理与系统监控

---

## 📂 项目结构

```text
glean/
├── backend/                 # FastAPI 后端 + arq Worker
│   ├── apps/
│   │   ├── api/             # REST API
│   │   └── worker/          # 后台任务（拉源、清理等）
│   ├── packages/            # database / core / rss / vector
│   └── Dockerfile
├── frontend/                # React + TypeScript 前端
│   ├── apps/
│   │   ├── web/             # 用户端 Web
│   │   └── admin/           # 管理后台
│   └── packages/            # 共享 UI / API Client / 类型等
├── docker-compose.yml       # 一键编排（本地构建）
├── docker-compose.dev.yml   # 本地开发基建（PostgreSQL + Redis）
├── .env.example             # 环境变量示例
└── Makefile                 # 本地开发常用命令
```

---

## 🚀 启动指引

项目已 Docker 化，请确保已安装 [Docker Desktop](https://www.docker.com/products/docker-desktop/)。

### 1. 一键构建并启动

```bash
# 1. 切换至项目根目录
cd glean

# 2.（可选）复制环境变量并按需修改
cp .env.example .env

# 3. 一键编译与拉起服务（后台常驻）
docker compose up -d --build
```

首次构建会拉取基础镜像并编译前后端，耗时可能较长，请耐心等待。

### 2. 访问应用

构建完成后，在浏览器打开：

| 服务 | 地址 |
|------|------|
| Web 应用 | http://localhost |
| 管理后台 | http://localhost:3001 |
| API 健康检查 | http://localhost/api/health |

> 若本机 80 端口被占用，可在 `.env` 中修改 `WEB_PORT`（例如 `WEB_PORT=8080`），然后访问 `http://localhost:8080`。

### 3. 默认测试账号

系统首次启动会自动创建管理员：

- **用户名**: `admin`
- **密码**: `Admin123!`

也可在 Web 端自行注册普通用户账号进行体验。

### 4. 常用运维命令

```bash
# 查看服务状态
docker compose ps

# 查看日志
docker compose logs -f

# 停止服务（保留数据）
docker compose down

# 停止并删除数据卷（慎用）
docker compose down -v
```

---

## ⚙️ 配置说明

复制 `.env.example` 为 `.env` 后可调整：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `SECRET_KEY` | JWT 签名密钥 | 请在正式环境修改 |
| `POSTGRES_PASSWORD` | 数据库密码 | `glean` |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | 管理员账号 | `admin` / `Admin123!` |
| `WEB_PORT` | Web 端口 | `80` |
| `ADMIN_PORT` | 管理后台端口 | `3001` |
| `CREATE_ADMIN` | 启动时自动创建管理员 | `true` |

完整选项见 [.env.example](.env.example)。

---

## 🛠 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.11+ / FastAPI / SQLAlchemy 2.0 / arq |
| 前端 | React 18 / TypeScript / Vite / Tailwind CSS |
| 数据 | PostgreSQL 16 / Redis |
| 部署 | Docker Compose |

---

## 💻 本地开发（可选）

若需在容器外调试代码，可使用开发基建：

```bash
# 仅启动 PostgreSQL + Redis
docker compose -f docker-compose.dev.yml up -d

# 安装依赖并启动（需本机 Node / Python / uv / pnpm）
make setup
make db-upgrade
make dev-all
```

开发模式访问：

- Web: http://localhost:3000
- Admin: http://localhost:3001
- API Docs: http://localhost:8000/api/docs

---

本项目基于开源项目 Glean（拾灵）二次整理，适用于私有部署与二次开发。
