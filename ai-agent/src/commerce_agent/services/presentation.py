"""结构化展示块的服务端补全。

模型只提供实体 ID / 选中的变体；标题、价格、库存、图片、属性等一律从 Spring Boot
最新返回的数据补全，并在发出前交给 T-14 护栏校验。
"""

from __future__ import annotations

import json
from typing import Any

from commerce_agent.core.guardrails import require_grounded_values, sanitize_untrusted_text

_ATTRIBUTE_LABELS: dict[str, str] = {
    "brand": "品牌",
    "color": "颜色",
    "size": "尺寸",
    "material": "材质",
    "age": "适用年龄",
    "pieces": "片数",
    "count": "数量",
    "theme": "主题",
    "finishedSize": "成品尺寸",
    "pressureBar": "泵压（巴）",
    "steamWand": "蒸汽棒",
    "waterTankMl": "水箱（毫升）",
    "resolution": "分辨率",
    "autoFraming": "自动追踪",
    "microphone": "麦克风",
    "wirelessCharging": "无线充电",
    "colorTemperature": "色温",
    "cri": "显色指数",
    "removableCover": "可拆洗外套",
    "capacityGallon": "容量（加仑）",
    "includes": "包含",
}


def attribute_label(key: str) -> str:
    return _ATTRIBUTE_LABELS.get(key, key)


def attribute_value_text(value: Any) -> str:
    if isinstance(value, bool):
        return "有" if value else "无"
    if isinstance(value, (str, int, float)):
        return str(value)
    if value is None:
        return "未提供"
    if isinstance(value, list):
        return "、".join(attribute_value_text(item) for item in value)
    return json.dumps(value, ensure_ascii=False)


def safe_model_text(value: str | None, *, max_chars: int = 300) -> str | None:
    if value is None:
        return None
    cleaned = sanitize_untrusted_text(value, max_chars=max_chars).strip()
    return cleaned or None


def product_image_url(product: dict[str, Any]) -> str | None:
    images = product.get("images")
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, dict) and isinstance(first.get("url"), str) and first["url"]:
            return first["url"]
    return None


def choose_variant(product: dict[str, Any], variant_id: str | None = None) -> dict[str, Any] | None:
    variants = product.get("variants")
    if not isinstance(variants, list) or not variants:
        return None
    parsed = [variant for variant in variants if isinstance(variant, dict)]
    if variant_id is not None:
        for variant in parsed:
            if str(variant.get("id")) == str(variant_id):
                return variant
        return None
    for variant in parsed:
        if variant.get("available") is True:
            return variant
    return parsed[0]


def build_product_card(
    product: dict[str, Any],
    *,
    variant_id: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """用最新商品详情补全一张商品卡；模型只贡献选择与推荐理由文本。"""

    variant = choose_variant(product, variant_id)
    if variant is None:
        raise ValueError("商品没有可展示的规格。")
    card: dict[str, Any] = {
        "productId": str(product["id"]),
        "variantId": str(variant["id"]),
        "title": str(product.get("title") or "")[:500],
        "variantTitle": str(variant.get("title") or "")[:500],
        "imageUrl": product_image_url(product),
        "priceMinor": variant["priceMinor"],
        "currency": variant["currency"],
        "available": bool(variant.get("available")),
    }
    cleaned_reason = safe_model_text(reason, max_chars=200)
    if cleaned_reason:
        card["reason"] = cleaned_reason
    require_grounded_values(
        card,
        {
            "priceMinor": variant["priceMinor"],
            "currency": variant["currency"],
            "available": bool(variant.get("available")),
            "productId": str(product["id"]),
            "variantId": str(variant["id"]),
        },
        ("priceMinor", "currency", "available", "productId", "variantId"),
    )
    return card


def build_product_comparison(
    products: list[dict[str, Any]],
    variant_ids: list[str | None] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """对齐商品属性；缺失值用 None 表示，由前端显示“未提供”。"""

    if not products:
        return [], []
    chosen_ids = variant_ids or [None] * len(products)
    cards: list[dict[str, Any]] = []
    aligned: dict[str, list[str | None]] = {}
    for index, (product, variant_id) in enumerate(zip(products, chosen_ids, strict=False)):
        card = build_product_card(product, variant_id=variant_id)
        cards.append(card)
        variant = choose_variant(product, variant_id)
        merged: dict[str, Any] = {}
        for source in (
            product.get("attributes"),
            variant.get("attributes") if variant else None,
        ):
            if isinstance(source, dict):
                merged.update(source)
        for key, value in merged.items():
            row = aligned.setdefault(str(key), [None] * len(products))
            row[index] = attribute_value_text(value)
    attributes = [
        {"label": attribute_label(key), "values": values}
        for key, values in aligned.items()
        if any(value is not None for value in values)
    ][:12]
    return cards, attributes
