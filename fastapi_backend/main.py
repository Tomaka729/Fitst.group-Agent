
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


from response_service import success_response, error_response


from duplicate_service import find_duplicate


from validation_service import validate_expense, validate_expense_date



from category_service import normalize_category, STANDARD_CATEGORIES



from llm_service import parse_bill, validate_query, get_llm_error_message

from llm_service import parse_query as llm_parse_query




import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, File, UploadFile

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import repository  # SQLite 持久化层
import database_manager as db  # 共享的聚合入口（优先 C++ 扩展）

# OCR/ASR 是独立模块，按需导入；缺失时相关接口返回明确错误而不是让服务起不来
try:
    from OCR import ocr as ocr_module
except Exception:  # pragma: no cover - 取决于部署时是否携带 OCR 目录
    ocr_module = None

repository.ensure_db()

app = FastAPI()

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc):
    detail = exc.detail

    if isinstance(detail, dict):
        message = detail.get("message", "操作失败")
        data = detail
    else:
        message = str(detail)
        data = None

    response = error_response(message, data)
    response["detail"] = detail

    return JSONResponse(
        status_code=exc.status_code,
        content=response,
        headers=exc.headers
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc):
    errors = jsonable_encoder(exc.errors())

    response = error_response(
        "请求参数校验失败",
        errors
    )

    response["detail"] = errors

    return JSONResponse(
        status_code=422,
        content=response
    )



@app.get("/")
def home():
    return{"message":"AI智能记账助手后端启动成功！"}
from pydantic import BaseModel


def classify_expense(item: str) -> str:
    """根据消费项目自动判断类别"""
    item = item.lower()

    if any(word in item for word in ["饭", "餐", "奶茶", "咖啡", "外卖"]):
        return "餐饮"

    elif any(word in item for word in ["打车", "地铁", "公交", "出租车", "高铁"]):
        return "交通"

    elif any(word in item for word in ["教材", "课本", "学费", "课程", "文具"]):
        return "学习"

    elif any(word in item for word in ["买药", "医院", "挂号", "体检", "诊所"]):
        return "医疗"

    elif any(word in item for word in ["房租", "水费", "电费", "话费", "纸巾", "洗衣液"]):
        return "生活"

    elif any(word in item for word in ["衣服", "鞋", "购物", "超市"]):
        return "购物"

    elif any(word in item for word in ["电影", "游戏", "唱歌"]):
        return "娱乐"

    else:
        return "其他"


class Record(BaseModel):
    item: str
    money: float

@app.post("/add")
def add_record(
    record: Record,
    force: bool = False,
    expense_date: str | None = None,
    category_override: str | None = None,
):
        error = validate_expense(record.item, record.money)

        if error is not None:
            raise HTTPException(
                status_code=400,
                detail=error
            )

        record_date = expense_date or date.today().isoformat()
        date_error = validate_expense_date(record_date)
        if date_error is not None:
            raise HTTPException(status_code=400, detail=date_error)

        duplicate = find_duplicate(
            repository.list_records(),
            record.item,
            record.money,
            record_date
        )

        if duplicate is not None and not force:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "发现疑似重复账单，请确认是否继续保存",
                    "duplicate": duplicate
                }
            )

        category = normalize_category(category_override or classify_expense(record.item))

        new_record = repository.add_record(
            record.item, record.money, category, record_date
        )

        response = success_response("添加成功", new_record)
        response["record"] = new_record

        return response


# 账单数据统一存放于 SQLite（finance.db），由 repository 层访问。
# 保留 records() 辅助函数以兼容原有查询逻辑的读取方式。
def records() -> list[dict]:
    return repository.list_records()

@app.get("/records")
def get_records():
    return {
        "message": "查询成功",
        "records": records()
    }

from fastapi import HTTPException

@app.delete("/records/{record_id}")
def delete_record(record_id: int):
    if not repository.delete_record(record_id):
        raise HTTPException(
            status_code=404,
            detail="没有找到这笔账单"
        )

    response = success_response(
        "删除成功",
        {"deleted_id": record_id}
    )
    response["deleted_id"] = record_id
    return response


@app.put("/records/{record_id}")
def update_record(record_id: int, updated: Record):
    error = validate_expense(updated.item, updated.money)
    if error is not None:
        raise HTTPException(status_code=400, detail=error)

    category = classify_expense(updated.item)
    record = repository.update_record(record_id, updated.item, updated.money, category)
    if record is None:
        raise HTTPException(status_code=404, detail="没有找到这笔账单")

    response = success_response("修改成功", record)
    response["record"] = record
    return response

@app.get("/statistics")
def get_statistics():
    rows = records()
    total = sum(record["money"] for record in rows)

    return {
        "total_money": round(total, 2),
        "record_count": len(rows)
    }

@app.get("/statistics/category")
def category_statistics():
    result = {}
    for record in records():
        category = record.get("category", "其他")
        result[category] = result.get(category, 0) + record["money"]
    return {key: round(value, 2) for key, value in result.items()}

@app.get("/statistics/time")
def time_statistics():
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    today_total = 0
    week_total = 0
    month_total = 0

    for record in records():
        if "date" not in record:
            continue
        record_date = date.fromisoformat(record["date"])
        money = record["money"]

        if record_date == today:
            today_total += money
        if week_start <= record_date <= today:
            week_total += money
        if month_start <= record_date <= today:
            month_total += money

    return {
        "today": round(today_total, 2),
        "week": round(week_total, 2),
        "month": round(month_total, 2)
    }
class TextRecord(BaseModel):
    text: str


def parse_expense(text: str):
    """从自然语言中提取金额与项目。

    优先匹配带单位（元/块/块钱）的金额；也支持需求示例中的裸数字，
    如「午饭 25，和同事 AA」。日期数字（如 11月1号）会被跳过。
    """
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:块钱|块|元|圆)", text)
    if match is None:
        match = re.search(r"(?<![\d年月日号])(\d+(?:\.\d{1,2})?)(?![\d年月日号])", text)

    if match is None:
        raise HTTPException(
            status_code=400,
            detail="未识别到消费金额"
        )

    money = float(match.group(1))

    item = text[:match.start()]
    item = re.sub(
        r"今天|昨天|大前天|前天|今日|昨日|上午|下午|中午|晚上|"
        r"花了|花费|花|消费了|消费|支出",
        "",
        item,
    )
    item = item.strip(" ，,。.、；;：:")
    if not item:
        item = "消费"

    category = classify_expense(item)

    return {
        "item": item,
        "money": money,
        "category": category
    }


@app.post("/add/text")
def add_text_record(request: TextRecord, force: bool = False):
    data = parse_expense(request.text)
    expense_date = parse_date(request.text)

    record = Record(
        item=data["item"],
        money=data["money"]
    )

    # 用解析出的真实日期查重并入库，避免“今天午餐25”误拦截“昨天午餐25”
    result = add_record(
        record,
        force=force,
        expense_date=expense_date,
        category_override=data["category"],
    )
    result["record"]["date"] = expense_date

    return result



QUERY_CATEGORY_ALIASES = (
    (("吃饭", "美食", "饮食", "食品", "餐饮", "饭"), "餐饮"),
    (("打车", "地铁", "公交", "出行", "交通", "高铁"), "交通"),
    (("购物", "买东西", "网购", "超市", "衣服", "鞋"), "购物"),
    (("娱乐", "电影", "游戏", "唱歌"), "娱乐"),
    (("学习", "教育", "教材", "课本", "书"), "学习"),
    (("医疗", "买药", "医院", "体检"), "医疗"),
    (("生活", "房租", "水电", "话费"), "生活"),
)


def parse_query(text: str):
    """把中文问题解析为结构化条件：时间范围、类别、统计方式。"""
    today = date.today()
    period = "all"
    start = None
    end = None

    if "上个月" in text or "上月" in text:
        period = "month"
        this_month = today.replace(day=1)
        prev_end = this_month - timedelta(days=1)
        start = prev_end.replace(day=1)
        end = prev_end
    elif "上周" in text:
        period = "week"
        this_week = today - timedelta(days=today.weekday())
        start = this_week - timedelta(days=7)
        end = this_week - timedelta(days=1)
    elif "今天" in text or "今日" in text:
        period = "today"
    elif "昨天" in text or "昨日" in text:
        period = "yesterday"
    elif "大前天" in text:
        period = "three_days_ago"
    elif "前天" in text:
        period = "day_before_yesterday"
    elif "本周" in text or "这周" in text:
        period = "week"
    elif "本月" in text or "这个月" in text:
        period = "month"

    # 为每个时间表达补上明确起止日期，保证过滤与自然语言答复口径一致
    if start is None and end is None:
        if period == "today":
            start = end = today
        elif period == "yesterday":
            start = end = today - timedelta(days=1)
        elif period == "day_before_yesterday":
            start = end = today - timedelta(days=2)
        elif period == "three_days_ago":
            start = end = today - timedelta(days=3)
        elif period == "week":
            start = today - timedelta(days=today.weekday())
            end = today
        elif period == "month":
            start = today.replace(day=1)
            end = today

    category = None
    for keywords, name in QUERY_CATEGORY_ALIASES:
        if any(word in text for word in keywords):
            category = name
            break

    if any(word in text for word in ("哪类", "哪个类别", "什么类别", "最多", "最高")):
        metric = "top_category"
    elif any(word in text for word in ("几笔", "多少笔", "笔数")):
        metric = "count"
    elif "平均" in text:
        metric = "average"
    else:
        metric = "total"

    return {
        "period": period,
        "category": category,
        "metric": metric,
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
    }


@app.post("/query")
def query_records(request: TextRecord):
    conditions = parse_query(request.text)

    period = conditions["period"]
    category = conditions["category"]
    metric = conditions["metric"]
    start = conditions.get("start_date")
    end = conditions.get("end_date")

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    filtered_records = []

    for record in records():
        if category and record.get("category") != category:
            continue

        if "date" not in record:
            continue
        record_date = date.fromisoformat(record["date"])

        if start and end:
            if not (date.fromisoformat(start) <= record_date <= date.fromisoformat(end)):
                continue
        elif period == "today" and record_date != today:
            continue
        elif period == "yesterday" and record_date != today - timedelta(days=1):
            continue
        elif period == "day_before_yesterday" and record_date != today - timedelta(days=2):
            continue
        elif period == "week" and not (week_start <= record_date <= today):
            continue
        elif period == "month" and not (month_start <= record_date <= today):
            continue

        filtered_records.append(record)

    total = sum(r["money"] for r in filtered_records)
    result = calculate_query_result(filtered_records, metric)
    answer = generate_query_answer(conditions, result, len(filtered_records))

    return {
        "question": request.text,
        "period": period,
        "category": category,
        "metric": metric,
        "total_money": round(total, 2),
        "record_count": len(filtered_records),
        "result": result,
        "answer": answer,
        "records": filtered_records
    }

def parse_date(text: str):
    today = date.today()

    if "大前天" in text:
        return (today - timedelta(days=3)).isoformat()
    elif "前天" in text:
        return (today - timedelta(days=2)).isoformat()

    elif "昨天" in text:
        return (today - timedelta(days=1)).isoformat()

    else:
        return today.isoformat()

class OCRConfirmRecord(BaseModel):
    item: str
    money: float
    category: str
    date: date

@app.post("/ocr/confirm")

def confirm_ocr_bill(record: OCRConfirmRecord, force: bool = False):


    error = validate_expense(record.item, record.money)

    if error is not None:
        raise HTTPException(
            status_code=400,
            detail=error
        )


    date_error = validate_expense_date(record.date)

    if date_error is not None:
        raise HTTPException(
            status_code=400,
            detail=date_error
        )


    duplicate = find_duplicate(
        records(),
        record.item,
        record.money,
        record.date.isoformat()
    )

    if duplicate is not None and not force:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "发现疑似重复账单，请确认是否继续保存",
                "duplicate": duplicate
            }
        )

    new_record = repository.add_record(
        record.item,
        record.money,
        normalize_category(record.category),
        record.date.isoformat(),
    )

    response = success_response("OCR账单确认成功", new_record)
    response["record"] = new_record
    return response


# ---------------------------------------------------------------------------
# OCR / ASR HTTP 入口：前端上传 → 识别草稿 → 用户确认 → /ocr/confirm 入库
# 未配置 DashScope Key 时，OCR 模块自身返回 NO_KEY 错误，不产生任何 AI 调用。
# ---------------------------------------------------------------------------
def _ocr_ready() -> bool:
    if ocr_module is None:
        raise HTTPException(status_code=503, detail="OCR 模块未随部署提供（缺少 OCR/ocr.py）")
    return True


def _check_upload_size(request: Request, kind: str) -> None:
    """Reject oversized uploads before reading the whole body into memory."""
    limit = 9 * 1024 * 1024 if kind == "image" else 21 * 1024 * 1024
    raw = request.headers.get("content-length")
    if raw and raw.isdigit() and int(raw) > limit:
        label = "图片" if kind == "image" else "音频"
        raise HTTPException(status_code=413, detail=f"{label}超过上传限制，请先压缩")


@app.post("/ocr/recognize")
async def ocr_recognize(request: Request, file: UploadFile = File(...)):
    """上传小票/支付截图，返回可修正的识别草稿。"""
    _ocr_ready()
    _check_upload_size(request, "image")
    data = await file.read()
    result = ocr_module.recognize(data, mime=file.content_type or "image/jpeg")
    return result


@app.post("/ocr/transcribe")
async def ocr_transcribe(request: Request, file: UploadFile = File(...)):
    """上传语音，返回转写并结构化后的记账草稿。"""
    _ocr_ready()
    _check_upload_size(request, "audio")
    data = await file.read()
    result = ocr_module.transcribe(data, mime=file.content_type or "audio/wav")
    return result




def _llm_available() -> bool:
    """是否配置了可用的 DashScope Key（无 Key 时走本地规则，不发起 AI 调用）。"""
    key = os.getenv("DASHSCOPE_API_KEY", "").strip()
    return key.startswith("sk-") and len(key) > 12


@app.post("/llm/recognize")
def recognize_llm(record: TextRecord):
    if not record.text.strip():
        raise HTTPException(
            status_code=400,
            detail="消费描述不能为空"
        )

    if not _llm_available():
        # 离线降级：用本地规则解析，链路仍可用于测试与无 Key 演示
        parsed = parse_expense(record.text)
        bill = {
            "item": parsed["item"],
            "money": parsed["money"],
            "category": parsed["category"],
            "date": parse_date(record.text),
        }
        response = success_response("本地规则解析成功（未启用 AI）", bill)
        response["bill"] = bill
        response["source"] = "local-rule"
        return response

    try:
        result = parse_bill(record.text)

    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=get_llm_error_message(e)
        )

    if result["success"]:
        response = success_response(
            result["message"],
            result["bill"]
        )
    else:
        response = error_response(
            result["message"],
            result.get("bill")
        )

    response["bill"] = result.get("bill")

    return response




def filter_query_records(query):
    result = []

    start = query.get("start_date")
    end = query.get("end_date")
    category = query.get("category")

    for record in records():
        record_date = record.get("date")

        if start is not None:
            if not record_date:
                continue

            if not start <= str(record_date) <= end:
                continue

        if category is not None:
            if record.get("category") != category:
                continue

        result.append(record)

    return result


def calculate_query_result(filtered_records, metric):
    total = sum(r["money"] for r in filtered_records)
    count = len(filtered_records)

    if metric == "total":
        return round(total, 2)

    if metric == "count":
        return count

    if metric == "average":
        return round(total / count, 2) if count else 0

    if metric == "top_category":
        category_totals = {}

        for record in filtered_records:
            category = record["category"]
            category_totals[category] = (
                category_totals.get(category, 0)
                + record["money"]
            )

        if not category_totals:
            return None

        top = max(category_totals, key=category_totals.get)

        return {
            "category": top,
            "money": round(category_totals[top], 2)
        }

    return None

def build_query_response(query, source: str):
    """结构化条件 → 本地计算 → 自然语言答复（数字不交给模型）。"""
    error = validate_query(query)
    if error is not None:
        return {"success": False, "message": error}

    category = query.get("category")
    if category is not None:
        normalized = normalize_category(category)
        if normalized == "其他" and category.strip() != "其他":
            return {"success": False, "message": "无法识别查询的消费类别"}
        query["category"] = normalized

    filtered_records = filter_query_records(query)
    result = calculate_query_result(filtered_records, query["metric"])
    answer = generate_query_answer(query, result, len(filtered_records))

    data = {
        "query": query,
        "count": len(filtered_records),
        "result": result,
        "answer": answer,
    }
    response = success_response("查询成功", data)
    response.update(data)
    response["source"] = source
    return response


@app.post("/llm/query")
def query_llm(record: TextRecord):
    if not record.text.strip():
        raise HTTPException(status_code=400, detail="查询内容不能为空")

    if not _llm_available():
        # 离线降级：本地规则解析时间/类别/口径，金额依然由本地聚合计算
        return build_query_response(parse_query(record.text), "local-rule")

    try:
        query = llm_parse_query(record.text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=get_llm_error_message(e))

    return build_query_response(query, "llm")


def generate_query_answer(query, result, count):
    metric = query["metric"]
    category = query.get("category") or "全部"

    start = query.get("start_date")
    end = query.get("end_date")

    if start and end:
        period = f"{start}至{end}"
    else:
        period = "全部历史期间"

    if count == 0:
        return f"您在{period}没有符合条件的消费记录。"

    if metric == "total":
        return (
            f"您在{period}共有{count}笔"
            f"{category}消费，累计支出{result:.2f}元。"
        )

    if metric == "count":
        return f"您在{period}共有{count}笔{category}消费。"

    if metric == "average":
        return (
            f"您在{period}的{category}消费"
            f"平均每笔为{result:.2f}元。"
        )

    if metric == "top_category":
        return (
            f"您在{period}消费最多的类别是"
            f"{result['category']}，"
            f"累计支出{result['money']:.2f}元。"
        )

    return "暂时无法生成查询回答。"


# ---------------------------------------------------------------------------
# 前端统计契约接口：/api/stats
# NiceGUI 工作台需要的字段与 demo_data.get_stats() 保持一致，
# 数据来自 FastAPI 的 records（而不是前端内存演示数据）。
# ---------------------------------------------------------------------------
UI_CATEGORY_COLORS = {
    "餐饮": "#E78B4B",
    "交通": "#5576D9",
    "购物": "#D46484",
    "娱乐": "#8E88C4",
    "学习": "#4E7662",
    "医疗": "#D96747",
    "生活": "#B08D57",
    "其他": "#858A82",
}


def _stats_bounds(anchor, period):
    if period == "day":
        return anchor, anchor + timedelta(days=1)
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=7)
    if period == "month":
        start = anchor.replace(day=1)
        end = date(start.year + 1, 1, 1) if start.month == 12 else date(start.year, start.month + 1, 1)
        return start, end
    if period == "year":
        return date(anchor.year, 1, 1), date(anchor.year + 1, 1, 1)
    raise HTTPException(status_code=400, detail="未知统计周期")


def _stats_previous_bounds(start, period):
    if period == "day":
        return start - timedelta(days=1), start
    if period == "week":
        return start - timedelta(days=7), start
    if period == "month":
        return (
            date(start.year, start.month - 1, 1) if start.month > 1
            else date(start.year - 1, 12, 1),
            start,
        )
    return date(start.year - 1, 1, 1), date(start.year, 1, 1)


def _stats_bucket(period, start, rows):
    import calendar
    if period == "day":
        labels = [f"{h:02d}时" for h in range(0, 24, 3)]
        values = [0.0] * 8
        for row in rows:
            values[min(7, row[1].hour // 3)] += row[0]
    elif period == "week":
        labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        values = [0.0] * 7
        for row in rows:
            index = (row[1].date() - start).days
            if 0 <= index < 7:
                values[index] += row[0]
    elif period == "month":
        days = calendar.monthrange(start.year, start.month)[1]
        labels = [f"{d}日" for d in range(1, days + 1)]
        values = [0.0] * days
        for row in rows:
            index = row[1].day - 1
            if 0 <= index < days:
                values[index] += row[0]
    else:
        labels = [f"{m}月" for m in range(1, 13)]
        values = [0.0] * 12
        for row in rows:
            values[row[1].month - 1] += row[0]
    return labels, [round(v, 2) for v in values]


@app.get("/api/stats")
def api_stats(period: str = "month", anchor: str | None = None):
    """返回 NiceGUI 工作台可直接消费的统计对象（全部由本地 SQL 等价计算）。"""
    if period not in ("day", "week", "month", "year"):
        raise HTTPException(status_code=400, detail="未知统计周期")
    try:
        anchor_date = date.fromisoformat(anchor) if anchor else date.today()
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式错误")

    start, end = _stats_bounds(anchor_date, period)
    prev_start, prev_end = _stats_previous_bounds(start, period)

    def rows_between(begin, finish):
        result = []
        for record in records():
            raw = record.get("date")
            if not raw:
                continue
            try:
                moment = repository.as_datetime(record)
            except ValueError:
                continue
            day = moment.date()
            if begin <= day < finish:
                result.append((float(record["money"]), moment, record.get("category", "其他")))
        return result

    rows = rows_between(start, end)
    prev_rows = rows_between(prev_start, prev_end)
    total = round(sum(r[0] for r in rows), 2)
    prev_total = round(sum(r[0] for r in prev_rows), 2)

    # 分类聚合统一走 database_manager：C++ 扩展已编译时由 pybind11 计算，
    # 未编译则自动回退纯 Python，保证接口在任意部署形态下可用。
    category_totals = {name: 0.0 for name in UI_CATEGORY_COLORS}
    aggregated = db.sum_by_category(
        [row[2] if row[2] in category_totals else "其他" for row in rows],
        [row[0] for row in rows],
    )
    for name in category_totals:
        category_totals[name] = float(aggregated.get(name, 0.0))
    categories = [
        {
            "key": name,
            "label": name,
            "color": color,
            "amount": round(category_totals[name], 2),
            "share": round(category_totals[name] / total * 100, 1) if total else 0.0,
        }
        for name, color in UI_CATEGORY_COLORS.items()
    ]
    top = max(categories, key=lambda item: item["amount"])
    top_category = top if total > 0 else None

    labels, trend = _stats_bucket(period, start, rows)
    _, previous_full = _stats_bucket(period, prev_start, prev_rows)
    previous_trend = previous_full[: len(trend)]
    previous_trend += [0.0] * (len(trend) - len(previous_trend))

    change_pct = None
    direction = "none"
    if prev_total > 0:
        change = (total - prev_total) / prev_total * 100
        change_pct = round(change, 1)
        direction = "flat" if abs(change) < 0.05 else ("up" if change > 0 else "down")

    last = end - timedelta(days=1)
    if period == "day":
        range_label = f"{start.year}年{start.month}月{start.day}日"
    elif period == "week":
        range_label = f"{start.year}年{start.month}月{start.day}日 – {last.month}月{last.day}日"
    elif period == "month":
        range_label = f"{start.year}年{start.month}月"
    else:
        range_label = f"{start.year}年"

    active_days = max(0, (min(end, date.today() + timedelta(days=1)) - start).days)
    return {
        "range_label": range_label,
        "total": total,
        "count": len(rows),
        "average": round(total / active_days, 2) if active_days else 0.0,
        "change_direction": direction,
        "change_pct": change_pct,
        "previous_period_label": {"day": "前一日", "week": "上周", "month": "上月", "year": "去年"}[period],
        "top_category": top_category,
        "categories": categories,
        "trend_labels": labels,
        "trend": trend,
        "previous_trend": previous_trend,
    }
