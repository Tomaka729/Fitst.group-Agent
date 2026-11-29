"""Backward-compatible wrapper around the shared category vocabulary."""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from categories import (  # noqa: E402
    CATEGORY_ALIASES,
    STANDARD_CATEGORIES,
    normalize_category,
)

__all__ = ["STANDARD_CATEGORIES", "CATEGORY_ALIASES", "normalize_category"]


if __name__ == "__main__":
    for value in ("美食", "出行", "教育", "居住", "餐饮", "未知类别", None):
        print(f"{value!r} -> {normalize_category(value)}")
