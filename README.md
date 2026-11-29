# 个人记账工作台

## 项目说明

本项目是**面向个人日常消费记录与分析的 AI 助手**。用户用一句话（如「午饭 25 元」）或拍一张小票截图即可完成记账，系统自动提取金额、归类并写入 SQLite 数据库；之后可用自然语言查账（如「这个月哪类花得最多」），并通过日 / 周 / 月 / 年图表查看消费结构。项目把「录入 — 统计 — 查询」串成一条闭环，重点解决传统记账软件填表繁琐、只记不汇总的痛点，适合希望低成本坚持记账、快速看清钱花在哪里的个人用户。

界面使用 NiceGUI 实现，交互与图表配置全部写在 Python 中，不使用独立的 HTML / CSS / JavaScript 文件。左侧提供「对话 / 分析台」切换：对话页支持文字记账与小票 / 语音上传，分析台提供分类统计与趋势图表。

## 功能清单与验证方式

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

**设计目标**（对应上面的功能清单）：交互尽量简单，用对话/截图代替表单；支持自然语言与小票截图两种录入；按时间维度统计并用图表展示；回答账单问题时**以数据库记录为准**，金额与分类由本地计算，避免模型凭印象作答。

### 验证方式

评审无需自行构造数据即可按下列步骤复现主流程：

1. **端到端启动**：`python run_all.py` 后访问 <http://127.0.0.1:8080/>（工作台）与 <http://127.0.0.1:8001/docs>（接口文档）；容器方式见下方「Docker」章节。两者均应返回 200。
2. **记账闭环**：在对话页输入「今天午饭 25」，确认写入后到分析台查看统计是否更新；或通过 `POST /add/text` 验证同一行为。
3. **统计与查账**：分析台切换日/周/月/年观察三类图表；对话页输入「上个月吃饭花了多少」「这个月哪类花得最多」，答案中的金额应与数据库聚合结果一致。
4. **OCR / 语音录入**：在页面上传 `expense_demo/demo_data/` 中的小票图片或语音，检查弹出的可编辑草稿；确认后经 `/ocr/confirm` 入库。未配置 Key 时会看到明确的降级提示。
5. **演示数据**：`python expense_demo/demo_data/import_demo_csv.py` 可把示例账单一次性导入账本（31 笔），详见同目录《演示数据使用说明.md》。
6. **自动化测试**：`python test_db.py`、`python test_stats.py`、`python fastapi_backend/test_llm_errors.py` 分别覆盖数据库、聚合与接口异常分支；完整方案与问题记录见 [项目文档.md](项目文档.md)。

## 技术栈与架构简述

| 层次 | 技术 | 职责 |
| :--- | :--- | :--- |
| 前端 | NiceGUI + ECharts | 单页工作台：对话、分析台、小票/语音上传与草稿确认 |
| 适配层 | `backend.py` | 前后端解耦：开关、请求构造、响应解析、MIME 归一化 |
| 后端 | FastAPI + Uvicorn（8001） | 16 个 REST 操作：CRUD、文字记账、查账、统计契约、OCR/ASR |
| 持久化 | SQLite + `repository.py` | `transactions` 表，`FINANCE_DB_PATH` 可覆盖，重启不丢数据 |
| 智能能力 | 通义千问 `qwen-plus` / `qwen3-vl-plus` / `qwen3-asr-flash` | 文本抽字段、小票识别、语音转写；仅输出结构化条件，金额由本地计算 |
| 统计加速 | pybind11 + C++（`statistics.cpp`） | 分类聚合优先 C++，未编译自动回退 Python |
| 部署 | Dockerfile + Compose | 全模块镜像、双端口、命名数据卷，由 `run_all.py` 启动 |

```
自然语言/上传 → backend.py → FastAPI(/add/text,/ocr/*,/llm/query)
                                   ↓
                            repository.py → SQLite transactions
                                   ↓
                     /api/stats（C++/Python 聚合）→ ECharts 图表
```

完整的数据流、模块职责与设计决策见 [项目文档.md](项目文档.md) 第一章。

## 运行

需要 Python 3.10+（推荐 3.12）。先安装依赖：

```bash
python -m pip install -r requirements.txt
```

**一键启动完整链路**（前端 8080 + 后端 8001，默认打开统计/聊天/OCR 三个开关）：

```bash
python setup.py build_ext --inplace   # 可选：编译 C++ 统计扩展；未编译时自动回退 Python
python run_all.py
```

工作台 <http://127.0.0.1:8080/>，接口文档 <http://127.0.0.1:8001/docs>。账本默认写入 `finance.db`（可用 `FINANCE_DB_PATH` 覆盖），重启不丢数据；初始化空账本用 `python db_init.py`（默认不注入演示数据）。

只想启动前端、零网络请求的纯演示模式：

```bash
python app.py                     # 默认 127.0.0.1:8080
python app.py --no-open --port 8090   # 不自动开浏览器 / 自定义端口
```

也可以自定义监听地址：`python app.py --host 127.0.0.1 --port 8090`。

## Docker

镜像包含**全部模块**（NiceGUI 前端、FastAPI 后端、SQLite 层、OCR/ASR、已编译的 C++ 扩展），由 `run_all.py` 同时启动两个端口；默认 `Asia/Shanghai` 时区。

```bash
docker compose up --build -d
# 工作台 http://127.0.0.1:8080/    接口文档 http://127.0.0.1:8001/docs
docker compose logs -f
docker compose down          # 停止；命名卷 ledger-data 会保留账本
docker compose down -v       # 连同账本数据一并清空
```

- **端口**：`8080` 为 NiceGUI 工作台，`8001` 为 FastAPI / OCR / ASR 接口。宿主机端口如需调整，直接改 `docker-compose.yml` 的 `ports` 映射即可。
- **数据持久化**：账本放在命名卷 `ledger-data`，映射到容器 `/app/data`（内含 `finance.db`），容器重建后数据仍在；不配置卷则重启会丢数据。
- **密钥**：在项目根目录 `.env` 中设置 `DASHSCOPE_API_KEY`，Compose 自动读取；文件不存在时以本地规则模式启动，不会报错。
- 构建时可覆盖时区：`docker build --build-arg TZ=Asia/Shanghai -t ledger-workbench .`。
- 受限网络（需代理 / pip 源慢）时可选构建参数，默认行为与普通网络一致：`docker build --build-arg BUILD_PROXY=http://host.docker.internal:51773 --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple -t ledger-workbench .`（端口按实际代理调整）。

也可直接使用 Docker：

```bash
docker run --rm --init -p 8080:8080 -p 8001:8001 \
  -v ledger-data:/app/data -e DASHSCOPE_API_KEY= ledger-workbench
```

该应用没有登录鉴权，不要把实例直接暴露到公网。

## 数据库设计与持久化

本项目默认使用 **SQLite** 作为轻量级数据存储方案，搭配后端 `FastAPI` 使用，保证数据的结构化持久化。所有账单问答**以数据库记录为准**，金额、笔数与排行均由本地 SQL / Python 聚合计算，模型只负责把自然语言解析成查询条件，不直接给出数字。

### 1. 数据库位置与初始化
- **存储路径**：默认在项目根目录生成 `finance.db`（已在 `.gitignore` 中排除，不会提交至仓库）；可用环境变量 `FINANCE_DB_PATH` 覆盖，容器内指向命名卷 `/app/data/finance.db`。
- **自动建表**：后端启动时经 `fastapi_backend/repository.py` 调用 `database_manager.init_db()` 建表，已存在则跳过。
- **手动初始化**：`python db_init.py` 建空账本；`python db_init.py --with-demo` 才插入旧演示记录。
- **重置数据**：删除 `finance.db` 后重启即可；前端 `demo_data.py` 的内存演示数据不受数据库变动影响。

### 2. 核心数据表结构

`transactions` 账单表（所有写入经 `repository.py` 落到此处，支持分类统计与自然语言查账）：

| 字段名 | 数据类型 | 约束条件 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | 账单唯一标识符 |
| `amount` | REAL | NOT NULL | 消费金额 |
| `category` | TEXT | NOT NULL | 消费类别（统一类别体系，如餐饮、交通、购物等） |
| `merchant` | TEXT | NULL | 商户名称（OCR / LLM 识别提取） |
| `trans_time` | TEXT | NOT NULL | 消费发生时间（如 `2026-11-29 12:00`） |
| `created_at` | TEXT | DEFAULT (datetime('now','localtime')) | 记录入库时间 |

另有 `budgets` 表（`category`、`month_limit`）用于预算设定；NL2SQL 接口仅放行 `SELECT` 并拦截写操作关键字。


## 接入后端

`run_all.py` 和 Docker 镜像已默认连通前后端。手动连接时，通过环境变量设置即可，无需改代码：

```bash
export BACKEND_BASE_URL=http://127.0.0.1:8001
export BACKEND_USE_STATS=1        # 分析台读取后端 /api/stats
export BACKEND_USE_CHAT=1         # 对话读取后端 /llm/query
export BACKEND_USE_OCR=1          # 启用小票 / 语音上传
python app.py
```

当前契约（已与 FastAPI 实际接口对齐）：

```text
GET  {BASE_URL}/api/stats?period=month&anchor=2026-11-21
POST {BASE_URL}/llm/query          Body: {"text": "..."}
POST {BASE_URL}/ocr/recognize      multipart: file=<小票图片>
POST {BASE_URL}/ocr/transcribe     multipart: file=<语音>
POST {BASE_URL}/ocr/confirm        Body: {"item","money","category","date"}
```

- 统计接口返回与 `demo_data.get_stats()` 相同的字段（`range_label`、`total`、`count`、`average`、`categories`、`trend_labels`、`trend`、`previous_trend`），前端可直接渲染三张图。
- 聊天接口优先读 `answer` 字段；**未配置 Key 时 `/llm/query` 返回 `source=local-rule`**，用本地规则解析时间/类别，金额仍由本地计算，不调用 AI。
- OCR/ASR 未配置 Key 时返回 `NO_KEY` 结构化错误，前端提示用户手工填写。
- 三个开关都关闭时，页面为纯本地演示模式，聊天不自动回复。

鉴权头在 `backend.py` 的 `HEADERS` 中配置；Base URL、接口路径与响应解析均集中在 `backend.py`，不需要改 `app.py`。详见 [API.md](fastapi_backend/API.md)。

### 数据库接口与扩展说明

前端与数据库之间通过 FastAPI 的 RESTful 接口解耦交互：

1. **连接配置**：前端请求发往 FastAPI 服务（默认 `8001`），后端经 `repository.py` 连接 SQLite；`FINANCE_DB_PATH` 控制数据库位置。
2. **字段映射**：统计图表依赖后端 `/api/stats` 返回的 JSON（字段见上），由 `backend.py` 的 `parse_stats_response()` 解析；数据库 `amount`/`category`/`trans_time` 字段在 `repository.py` 完成映射。
3. **数据迁移**：如需迁移至 MySQL / PostgreSQL，只需替换 `repository.py` 的数据访问实现，前端接口契约保持不变。

## 文件说明

```text
.
├── app.py                    # NiceGUI 界面、导航、聊天、上传确认框、ECharts 图表
├── demo_data.py              # 内存演示账目与统计计算（前端默认数据源）
├── backend.py                # 前后端适配层：开关、请求构造、响应解析、OCR 上传
├── categories.py             # 统一类别体系与别名归一化（OCR/前端/后端共用）
├── run_all.py                # 一键启动前后端双进程
├── requirements.txt          # 全项目统一依赖清单
├── Dockerfile                # 整合镜像（含 C++ 编译与双端口启动）
├── docker-compose.yml        # Compose 部署与命名数据卷
├── .dockerignore / .gitignore
├── fastapi_backend/
│   ├── main.py               # 全部 REST 接口、本地规则解析与计算
│   ├── repository.py         # SQLite 持久化层（records ↔ transactions 表）
│   ├── llm_service.py        # 通义千问结构化解析（需 DASHSCOPE_API_KEY）
│   ├── category_service.py / validation_service.py     # 类别归一与金额/日期校验
│   ├── duplicate_service.py / response_service.py      # 查重与统一响应
│   ├── API.md / openapi.json # 接口文档
│   └── .env.example          # 密钥模板
├── OCR/ocr.py                # 小票识别 / 语音转写模块（已挂到 HTTP 接口）
├── database_manager.py       # SQLite 账本、NL2SQL 拦截、预算预警、C++ 聚合入口
├── db_init.py                # 建表工具；默认空账本，--with-demo 才插入旧演示记录
├── test_db.py / test_stats.py / statistics.cpp / setup.py
├── expense_demo/demo_data/   # 早期演示素材（CSV/小票/语音）+ import_demo_csv.py 导入脚本 + 使用说明
├── README.md
└── 项目文档.md                # 方案设计 / 问题与解决 / 未完成部分
```

## 界面行为

- **对话**：默认显示本地演示提示；开启 `BACKEND_USE_CHAT=1` 后请求 `/llm/query` 并显示答复（有 Key 走 AI，无 Key 走本地规则）。
- **小票 / 语音录入**：上传后调用后端 OCR/ASR 接口，弹出可编辑草稿（项目、金额、类别、日期），确认后经 `/ocr/confirm` 写入 SQLite；命中重复可勾选「仍要保存」，无 Key 时给出明确提示。
- **分析台**：
  - 在「日 / 周 / 月 / 年」之间切换统计粒度；
  - 使用日期选择器跳转，或通过左右按钮切换周期，点击「今天」回到当前周期；
  - 总支出、日均、笔数、主要分类随筛选更新；
  - 分类支出柱状图、支出结构环形图和消费趋势折线图同步刷新；
  - 饼图标签同时展示分类名称和百分比；开启后端统计时数据来自真实账本。

## 说明

- 单独运行 `python app.py` 是本地演示模式，不启动后端、不调用外部接口；`run_all.py` / Docker 则默认连通整条链路。
- 本地演示账目（`demo_data.py`）在内存生成，刷新页面或重启应用后会重新生成；真实录入写入 `finance.db`，不会覆盖。
- NiceGUI 会在浏览器中渲染页面，ECharts 静态资源由 NiceGUI 本地提供，不依赖外部图表 CDN。
- 配置 Key 后视觉/语音识别才可用；未配置时相关接口返回 `NO_KEY`，文字记账、统计与查账不受影响。
- 完整方案设计、问题记录与未完成部分见 [项目文档.md](项目文档.md)。

## 团队分工

| 成员 | 主要职责 | 对应模块 / 提交 |
| :--- | :--- | :--- |
| cure-hataya | 项目总负责、整体方案与全链路整合、文档与演示数据 | `run_all.py`、`repository.py`、`categories.py`、`docker-compose.yml`，概念 Demo 与 README 合并 |
| Tomaka729 | 前端界面 | `app.py`、`demo_data.py`（NiceGUI 工作台与图表，PR #1） |
| ZZ315416 | OCR / ASR 识别模块 | `OCR/ocr.py`（图片与语音识别、结构化草稿） |
| Cyanova2 | SQLite 持久化、C++ 统计与部署配置 | `database_manager.py`、`statistics.cpp`、`schema.sql`、`Dockerfile`、README 修订 |
| zheng26-rgb | FastAPI 后端与接口文档 | `fastapi_backend/` 接口实现、`API.md` 初版 |

> 分工依据仓库 Git 提交历史归纳；后期全链路整合阶段各模块均有交叉修改。

## 后续规划

1. **多步查询**：针对跨时间段、多分类对比这类复合问题，把查询拆成多个步骤执行后再汇总结果。
2. **自定义分类**：允许在界面增删改分类规则，记录个人常用分类，提升录入后的分类准确度。
3. **拓展入口**：尝试接入微信小程序或即时通讯机器人，结合已有的语音转写能力，方便在消费现场快速记录。
4. **本地模型**：如对隐私和成本有要求，调研小参数模型在本地解析账单文本的可行性，作为云端接口之外的备选方案。
