# 个人记账工作台

纯 Python 的 NiceGUI 工作台。界面、交互和图表配置全部写在 Python 里，不使用独立的 HTML / CSS / JavaScript 文件。

- 左侧：对话 / 分析台切换
- 对话页：消息显示 + 输入框；默认不自动回复
- 分析台：日 / 周 / 月 / 年统计、日期选择、柱状图、环形图、折线图
- 饼图直接显示分类和百分比；柱状图分类名称使用加粗大字号
- 默认使用 `demo_data.py` 的本地演示数据；可在 `backend.py` 接入真实后端

## 项目背景与需求

**1.确定统一使用的开发语言和数据库**
- 前端:NiceGUI
- 后端:FastAPI
- 数据库:SQLlite

**2.确定智能体赛道开发的项目和要实现的功能**

选题 *A：个人记账与消费分析 AI 助手*

1. *自然语言记账 + 小票 / 截图 OCR 录入*
   - 支持一句话记账，例如「午饭 25，和同事 AA」
   - 支持上传小票或支付截图，识别出金额、商户、时间
   - 识别结果允许用户确认或修正后再入库
2. *消费自动分类与统计*
   - 对每笔消费给出类别（餐饮、交通、购物等），类别体系自行设计
   - 按类别、按时间维度统计，结果可查询
3. *自然语言查账*
   - 例如「我上个月吃饭花了多少？」「这个月哪类花得最多？」
   - 需要真正解析时间范围与类别，而不是把问题原样丢给模型自由回答

## 运行

需要 Python 3.10+。先安装依赖：

```bash
python -m pip install -r requirements.txt
```

启动：

```bash
python app.py
```

默认地址为 <http://127.0.0.1:8080/>。不想自动打开浏览器时：

```bash
python app.py --no-open
```

也可以自定义监听地址和端口：

```bash
python app.py --host 127.0.0.1 --port 8090
```

## Docker

需要安装 Docker Desktop 或 Docker Engine。镜像默认使用 `Asia/Shanghai` 时区。

使用 Docker Compose 构建并启动：

```bash
docker compose up --build -d
```

然后访问 <http://127.0.0.1:8080/>。停止：

```bash
docker compose down
```

默认把宿主机 `8080` 映射到容器 `8080`。如果端口已被占用，可以通过 `APP_PORT` 修改宿主机端口：

```bash
# macOS / Linux
APP_PORT=8090 docker compose up --build -d

# Windows PowerShell
$env:APP_PORT="8090"; docker compose up --build -d
```

然后访问 <http://127.0.0.1:8090/>。

也可以直接使用 Docker：

```bash
docker build -t ledger-workbench .
docker run --rm --init -p 8080:8080 ledger-workbench
```

如果宿主机端口不同：

```bash
docker run --rm --init -p 8090:8080 ledger-workbench
```

构建时也可以覆盖时区：

```bash
docker build --build-arg TZ=Asia/Shanghai -t ledger-workbench .
```

当前数据在内存中生成，容器重启后会恢复演示数据，不需要额外挂载数据卷。

### 💾 数据库持久化与 Docker 部署

在上面的 Docker 构建过程中，为了支持真实的记账业务，我们引入了 SQLite 数据库作为数据存储层。使用 Docker 部署时，请注意以下关于数据库持久化的配置：

#### 1. 容器内环境配置
- 构建镜像时，`schema.sql`（建表语句）已经被打包进容器中。
- 应用启动时，后端服务（`backend.py`）会自动检测并执行 `schema.sql` 来初始化数据表。

#### 2. 数据持久化 (Volume)
**请注意**：Docker 容器是无状态的。如果不配置数据卷，每次重启或删除容器，您记录的账单数据将**全部丢失**并重置为演示状态。
为此，Dockerfile 中已声明了 `/app/data` 目录作为挂载点。使用 `docker compose` 或 `docker run` 启动时，请务必挂载该目录。

**使用 Docker Compose（推荐）：**
在 `docker-compose.yml` 中，已配置了本地目录挂载：
```yaml
services:
  ledger-app:
    build: .
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data  # 将宿主机的 ./data 目录挂载到容器的 /app/data

## GitHub Actions 自动构建镜像

仓库包含 [.github/workflows/docker-publish.yml](.github/workflows/docker-publish.yml)。推送到 `main` 或 `master` 分支、创建 `v*` 标签，或手动运行工作流时，会自动构建并发布多架构 Docker 镜像到 GitHub Container Registry：

```text
ghcr.io/<你的用户名>/<仓库名>:latest
```

推送后：

1. 打开 GitHub 仓库的 **Actions** 页面，运行或等待 **Docker image** 工作流完成。
2. 如果希望其他人无需登录即可拉取镜像，需要在仓库的 **Packages** 设置中把该镜像可见性设为 **Public**。
3. 使用者可以运行：

```bash
docker pull ghcr.io/<你的用户名>/<仓库名>:latest
docker run --rm --init -p 8080:8080 ghcr.io/<你的用户名>/<仓库名>:latest
```

镜像名统一转为小写。该应用没有登录鉴权，不要把带有真实数据的实例直接暴露到公网。

##  数据库设计与持久化

本项目默认使用 **SQLite** 作为轻量级数据存储方案，搭配后端 `FastAPI` 使用，保证数据的结构化持久化。数据库无需额外部署，会在首次运行时自动创建。

### 1. 数据库位置与初始化
- **存储路径**：默认生成在项目根目录的 `ledger.db` 文件中（已在 `.gitignore` 中排除，不会提交至仓库）。
- **自动建表**：项目启动时，后端会检测表是否存在，若不存在则自动执行建表语句。
- **重置数据**：如果需要清空所有数据恢复至初始状态，只需删除 `ledger.db` 文件并重启应用即可。若开启前端的 `demo_data.py` 演示模式，则不受数据库变动影响。

### 2. 核心数据表结构 (`records` 账单表)
以下为该应用核心账单记录表的设计，采用标准化的字段以支持前端的分类统计和自然语言查账：

| 字段名 | 数据类型 | 约束条件 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | 账单唯一标识符 |
| `amount` | REAL | NOT NULL | 消费金额 |
| `category` | VARCHAR(50) | NOT NULL | 消费类别（如：餐饮、交通、购物等） |
| `merchant` | VARCHAR(100) | NULL | 商户名称（OCR/LLM 识别提取） |
| `description` | TEXT | NULL | 备注说明（如：和同事 AA） |
| `record_date` | DATETIME | NOT NULL | 消费发生时间（默认当前时间） |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | 记录入库时间 |


## 接入后端

默认 `backend.py` 中的开关为 `False`，页面只读取本地演示数据，不发送网络请求。

需要接后端时，打开 [backend.py](backend.py)，替换文件开头的所有 `****`：

```python
USE_BACKEND_STATS = True
USE_BACKEND_CHAT = True

BASE_URL = "http://127.0.0.1:8000"
STATS_PATH = "/api/stats"
CHAT_PATH = "/api/chat"
```

然后按你的实际接口修改三部分：

1. **请求格式**：`build_stats_params()` 和 `build_chat_payload()`。
2. **响应格式**：`parse_stats_response()` 和 `parse_chat_response()`。
3. **鉴权头**：如需要，在 `HEADERS` 中配置 `Authorization` 等字段。

默认请求约定：

```text
GET  {BASE_URL}{STATS_PATH}?period=month&date=2026-11-21
POST {BASE_URL}{CHAT_PATH}
Body: {"message": "..."}
```

统计接口的返回字段说明写在 [backend.py](backend.py) 的 `parse_stats_response()` 注释中。接口可以返回数据对象本身，也可以返回 `{"data": {...}}`。聊天接口的回复字段支持 `reply`、`message`、`content`、`text`，或直接返回字符串。

可以单独启用统计或聊天：

```python
USE_BACKEND_STATS = True
USE_BACKEND_CHAT = False
```

- 统计开关打开：分析台通过后端获取数据。
- 聊天开关打开：发送消息后请求后端并显示回复。
- 两个开关都关闭：完全使用本地演示数据，聊天不自动回复。

`BACKEND_BASE_URL`、接口路径和请求/响应格式都集中在 `backend.py` 中，不需要改 `app.py`。

### 数据库接口与扩展说明

前端与数据库之间通过 FastAPI 的 RESTful 接口进行解耦交互。当你切换为真实后端时：

1. **连接配置**：修改 `backend.py` 中的 `BASE_URL`，实际请求会发送至你的 FastAPI 服务。该服务端应当连接真实的 SQLite 数据库。
2. **字段映射**：前端的统计图表（日/周/月统计）依赖于后端返回的 JSON 数据。需确保数据库中 `amount`、`category`、`record_date` 等字段的查询结果，能正确映射到 `backend.py` 中 `parse_stats_response()` 所解析的响应格式中。
3. **数据迁移**：如果后续需要从 SQLite 迁移至 MySQL 或 PostgreSQL，只需修改后端（FastAPI）的数据库连接驱动和 ORM 配置，前端无需改动。接口请求与响应格式保持一致即可。

## 文件说明

```text
.
├── app.py                              # NiceGUI 界面、导航、聊天、筛选和 ECharts 图表
├── demo_data.py                        # 演示账目数据与统计计算
├── backend.py                          # 后端地址、请求格式、响应解析模板
├── schema.sql                          # [新增] 数据库建表语句
├── requirements.txt                    # Python 依赖
├── Dockerfile                          # Docker 镜像定义
├── docker-compose.yml                  # Docker Compose 启动配置
├── .dockerignore
├── .gitignore
├── .github/workflows/docker-publish.yml # 自动构建并发布 GHCR 镜像
├── README.md
└── screenshots/
    ├── final-chat.png
    ├── final-analysis.png
    ├── mobile-chat.png
    └── mobile-analysis.png
```

## 界面行为

- **对话**：默认只显示用户消息；开启 `USE_BACKEND_CHAT` 后会请求后端 `CHAT_PATH` 并显示回复。
- **分析台**：
  - 在「日 / 周 / 月 / 年」之间切换统计粒度；
  - 使用日期选择器跳转，或通过左右按钮切换周期，点击「今天」回到当前周期；
  - 总支出、日均、笔数、主要分类随筛选更新；
  - 分类支出柱状图、支出结构环形图和消费趋势折线图同步刷新；
  - 饼图标签同时展示分类名称和百分比。

## 说明

- 当前默认是本地演示模式，没有启动后端服务，也不会自动调用外部接口。
- 所有本地账目为演示数据，刷新页面或重启应用后会重新生成。
- NiceGUI 会在浏览器中渲染页面，ECharts 静态资源由 NiceGUI 本地提供，不依赖外部图表 CDN。
- Docker 镜像包含 `backend.py`；如果在 Docker 中启用后端，请确保容器能访问对应的后端地址。
