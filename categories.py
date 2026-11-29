"""Single source of truth for expense categories.

All ledger writers, OCR/ASR drafts, the NiceGUI dialog and statistics share
this vocabulary. Unknown or legacy labels are normalized to ``其他``.
"""

from __future__ import annotations

STANDARD_CATEGORIES = (
    "餐饮",
    "交通",
    "购物",
    "娱乐",
    "学习",
    "医疗",
    "生活",
    "其他",
)

CATEGORY_COLORS = {
    "餐饮": "#E78B4B",
    "交通": "#5576D9",
    "购物": "#D46484",
    "娱乐": "#8E88C4",
    "学习": "#4E7662",
    "医疗": "#D96747",
    "生活": "#B08D57",
    "其他": "#858A82",
}

CATEGORY_ALIASES = {
    "美食": "餐饮",
    "饮食": "餐饮",
    "食品": "餐饮",
    "饭": "餐饮",
    "出行": "交通",
    "交通费": "交通",
    "高铁": "交通",
    "服饰": "购物",
    "网购": "购物",
    "超市": "购物",
    "休闲": "娱乐",
    "文娱": "娱乐",
    "教育": "学习",
    "书籍": "学习",
    "书": "学习",
    "教材": "学习",
    "医药": "医疗",
    "健康": "医疗",
    "医院": "医疗",
    "居住": "生活",
    "房租": "生活",
    "水电": "生活",
    "日用品": "生活",
    "生活用品": "生活",
}


def normalize_category(category: object) -> str:
    """Return a standard category label; unknown values become ``其他``."""
    if not isinstance(category, str):
        return "其他"
    value = category.strip()
    if value in STANDARD_CATEGORIES:
        return value
    return CATEGORY_ALIASES.get(value, "其他")


__all__ = [
    "STANDARD_CATEGORIES",
    "CATEGORY_COLORS",
    "CATEGORY_ALIASES",
    "normalize_category",
]
