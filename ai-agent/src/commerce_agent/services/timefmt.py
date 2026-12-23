"""时间与金额格式辅助。"""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso_utc(value: datetime) -> str:
    """ISO 8601 UTC，带 `Z`；有微秒时保留微秒以避免排序丢失精度。"""

    utc = value.astimezone(UTC)
    if utc.microsecond:
        return utc.isoformat(timespec="microseconds").replace("+00:00", "Z")
    return utc.isoformat(timespec="seconds").replace("+00:00", "Z")


def format_money(minor: int, currency: str) -> str:
    """供助手文案使用的稳定金额显示，不依赖浏览器 locale。"""

    digits = 0 if minor % 100 == 0 else 2
    amount = f"{minor / 100:,.{digits}f}"
    if currency == "CNY":
        return f"¥{amount}"
    if currency == "USD":
        return f"${amount}"
    return f"{currency} {amount}"
