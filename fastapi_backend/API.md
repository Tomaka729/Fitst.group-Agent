# AI 智能记账助手 API 接口文档

## 1. 项目基本信息

- 项目名称：个人记账与消费分析 AI 助手
- 后端框架：FastAPI
- Python 版本：3.12（推荐）
- 后端大语言模型：通义千问 Qwen-Plus（可选）
- 后端端口：8001
- 本地接口地址：http://127.0.0.1:8001
- Swagger 文档：http://127.0.0.1:8001/docs
- OpenAPI 文档：http://127.0.0.1:8001/openapi.json
- 账单存储：SQLite `finance.db`，通过 `repository.py` 访问；路径可用 `FINANCE_DB_PATH` 覆盖
- 统计聚合：优先调用 pybind11 C++ 扩展 `cpp_stats`，未编译时自动回退纯 Python
- OCR/ASR：`OCR/ocr.py` 已挂到本后端的 `/ocr/recognize` 与 `/ocr/transcribe` 接口

### 启动方式

```bash
python -m pip install -r requirements.txt
python setup.py build_ext --inplace       # 可选：C++ 统计扩展
cd fastapi_backend
uvicorn main:app --host 127.0.0.1 --port 8001
```

一键启动前后端双进程（推荐）：`python run_all.py`；容器内由 `run_all.py` 自动启动。

密钥可选：不配置 `DASHSCOPE_API_KEY` 时，基础 CRUD、统计、`/query`、`/api/stats` 完全离线可用；`/llm/recognize` 与 `/llm/query` 自动降级为 `source=local-rule` 的本地规则解析（**不调用 AI**）；OCR/ASR 接口返回 `NO_KEY` 结构化错误。只有在**已配置 Key 但云服务调用失败**时才返回 502。

### 前端统计契约接口

`GET /api/stats?period=month&anchor=2026-11-21` 返回与前端 `demo_data.get_stats()` 一致的字段（`range_label`、`total`、`count`、`average`、`categories`、`trend_labels`、`trend`、`previous_trend` 等），供 NiceGUI 分析台直接渲染。前端通过 `BACKEND_USE_STATS=1` 启用。

## 2. 接口返回规范

主要业务接口使用以下字段：

- `success`：操作是否成功
- `message`：操作结果提示
- `data`：业务数据

为兼容原有接口，部分接口仍保留 `record`、`bill`、`answer`、`detail`、`source` 等字段。OCR 草稿接口使用 `ok` / `error` 字段。

## 3. HTTP 状态码说明

| 状态码 | 含义 |
|---|---|
| 200 | 请求正常处理（含 OCR 无 Key 的结构化降级） |
| 400 | 消费数据不合法 |
| 404 | 资源不存在 |
| 409 | 发现疑似重复账单 |
| 422 | 请求参数校验失败 |
| 502 | 已配置 Key 但大模型服务调用异常 |
| 413 | 上传文件超过限制（图片 8MB / 音频 20MB） |
| 503 | OCR 模块未随部署提供 |
| 500 | 服务器内部错误 |

## 4. 基础账单接口

| 请求方式 | 接口路径 | 功能 |
|---|---|---|
| GET | `/` | 后端首页 |
| POST | `/add` | 添加普通账单（写入 SQLite） |
| GET | `/records` | 获取账单列表 |
| PUT | `/records/{record_id}` | 修改账单 |
| DELETE | `/records/{record_id}` | 删除账单 |
| POST | `/add/text` | 基础文本记账（本地规则，无需 AI） |
| POST | `/query` | 基础消费查询（本地规则，无需 AI） |

### 4.1 普通账单新增

- 请求方式：POST
- 接口路径：`/add`
- Content-Type：`application/json`

请求示例：

```json
{
  "item": "午餐",
  "money": 25
}
```

可选查询参数：

- `expense_date=2026-11-28`：指定消费日期，查重与入库使用同一日期。
- `category_override=餐饮`：覆盖自动分类结果。
- `force=true`：确认疑似重复后强制继续保存。

## 5. OCR/ASR 识别与账单确认

完整流程已经闭环：前端上传 → 后端调用 OCR/ASR 模块 → 返回草稿 → 前端弹窗可修正 → 用户确认 → `/ocr/confirm` 写入 SQLite。

### 5.1 识别接口

| 请求方式 | 接口路径 | 上传方式 | 功能 |
|---|---|---|---|
| POST | `/ocr/recognize` | multipart `file=<图片>` | 小票 / 支付截图识别 |
| POST | `/ocr/transcribe` | multipart `file=<音频>` | 语音转写并结构化 |

草稿返回示例（无 Key 时）：

```json
{
  "ok": false,
  "source": "image",
  "error": {"code": "NO_KEY", "message": "服务端未配置有效的 DASHSCOPE_API_KEY"}
}
```

有 Key 时的成功草稿字段：`amount`、`occurred_on`、`category`、`merchant`、`note`、`confidence`、`raw`。金额支持 `¥1,028.50元` 这类字符串并归一为正数；类别统一归一化到八类标准体系；浏览器 MIME（如 `image/jpg`、`audio/mp3`）在上传前自动标准化。模型配置见 `OCR/.env.example`（`qwen3-vl-plus` / `qwen3-asr-flash` / `qwen-plus`）。

注意：密钥只保存在服务端，不暴露给浏览器。

### 5.2 账单确认与保存

- 请求方式：POST
- 接口路径：`/ocr/confirm`
- Content-Type：`application/json`

请求示例：

```json
{
  "item": "学校食堂午餐",
  "money": 25.0,
  "category": "餐饮",
  "date": "2026-11-28"
}
```

字段说明：

| 字段 | 类型 | 说明 |
|---|---|---|
| `item` | string | 消费项目或商家及消费说明 |
| `money` | number | 最终确认的消费金额，必须大于 0 |
| `category` | string | 消费类别，自动归一化到八类标准体系 |
| `date` | string | ISO 日期，格式为 `YYYY-MM-DD`，不能晚于今天 |

可选查询参数：`force=false`（默认，重复时 409）/ `force=true`（强制保存）。前端确认框命中 409 后会自动勾选「仍要保存」，再次点击即可强制入库。`/add` 与 `/add/text` 也支持同名 `force` 参数。

## 6. 智能记账与查账接口

### 6.1 自然语言智能记账

- 请求方式：POST
- 接口路径：`/llm/recognize`
- Content-Type：`application/json`
- 使用模型：通义千问 Qwen-Plus（配置 Key 时）

请求示例：`{"text": "昨天打车花了三十二块钱"}`

- 有 Key：模型提取项目、金额、类别、日期，只返回草稿，不直接入库。
- 无 Key：返回 `source=local-rule` 的本地规则解析结果（支持「午饭 25，和同事 AA」这类裸数字话术），同样不入库。
- 用户确认后再调用 `/add` 或 `/ocr/confirm` 入库。

### 6.2 自然语言查账

- 请求方式：POST
- 接口路径：`/llm/query`
- Content-Type：`application/json`

请求示例：`{"text": "这个月交通消费了多少钱"}`

功能说明：

- 有 Key：模型只输出结构化条件（`start_date`、`end_date`、`category`、`metric`），**金额、笔数、排行全部由本地计算**，模型不碰数字。
- 无 Key：用本地规则解析时间范围、口语类别别名与 total/count/average/top_category 四种口径，响应带 `source=local-rule`。
- 支持「我上个月吃饭花了多少？」「这个月哪类花得最多？」等示例问法。
- 返回 `query`、`count`、`result`、`answer`。

### 6.3 异常处理

空白输入校验、连接异常、超时、密钥错误、频率限制、JSON 解析异常均有友好文案；**仅当配置了 Key 且调用失败**才返回 502。无 Key 场景不会产生任何外部请求。

## 7. 消费统计接口

| 请求方式 | 接口路径 | 功能 |
|---|---|---|
| GET | `/api/stats` | 前端工作台契约统计（日/周/月/年，含环比） |
| GET | `/statistics` | 消费总体统计 |
| GET | `/statistics/category` | 按消费类别统计 |
| GET | `/statistics/time` | 按时间统计 |

`/api/stats` 参数：`period=day|week|month|year`、`anchor=YYYY-MM-DD`（可选）。分类聚合走 `database_manager.sum_by_category()`，C++ 扩展已编译时由 pybind11 计算。

标准八类：餐饮、交通、购物、娱乐、学习、医疗、生活、其他。类别、别名与配色集中在根目录 `categories.py`，OCR、前端确认框、后端入库与统计共用同一份定义。

`/statistics/time` 返回 `today`、`week`、`month`。所有统计都基于 SQLite 中已确认的账单，重启后数据保留。

## 8. 当前版本边界与后续整合

- 账单、统计、查账、OCR/ASR 识别链路已在同一后端闭环，并由 `run_all.py` / Docker 一键启动。
- 无 Key 时全部功能可用（OCR/ASR 给出明确降级提示），真实 AI 解析质量需在配置 Key 后单独验证。
- 类别体系已统一到 `categories.py` 的八类标准；未知标签与 `教育/居住` 等别名在写入、OCR 输出和查询时均归一化。
- 默认统计时间粒度来自账单入库日期；未显式提供时分时按 12:00 归入时段桶。
- 应用无鉴权，不要直接暴露到公网。
