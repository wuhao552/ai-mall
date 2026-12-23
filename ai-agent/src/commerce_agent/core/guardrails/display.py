"""展示块、URL 白名单和展示载荷校验。"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from typing import Any
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from commerce_agent.core.guardrails.errors import GuardrailError

ALLOWED_UI_BLOCK_TYPES = frozenset(
    {
        "product_cards",
        "product_comparison",
        "shopping_plan",
        "order_summary",
        "checkout_handoff",
        "store_policy",
        "cart_snapshot",
        "change_preview",
        "analytics_summary",
        "inventory_summary",
    }
)
_URL_KEY_NAMES = frozenset(
    {"url", "uri", "href", "link", "deeplink", "imageurl", "thumbnailurl", "checkouturl"}
)
_URL_FORBIDDEN_CHARS = re.compile(r"[\x00-\x20\x7f\"'<>\\]")
_MAX_URL_LENGTH = 2048


class UiBlockEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_type: str = Field(alias="blockType")
    payload: dict[str, Any]

    @field_validator("block_type")
    @classmethod
    def _validate_block_type(cls, value: str) -> str:
        if value not in ALLOWED_UI_BLOCK_TYPES:
            raise ValueError("不支持的 UI blockType。")
        return value


def _error_fields(exc: ValidationError) -> tuple[str, ...]:
    return tuple(".".join(str(part) for part in error.get("loc", ())) for error in exc.errors())


def _normalized_key(value: object) -> str:
    return str(value).lower().replace("_", "").replace("-", "")


def _origin_from_value(value: str) -> str | None:
    try:
        parsed = urlsplit(value.strip())
        scheme = parsed.scheme.lower()
        if scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            return None
        _ = parsed.port
    except ValueError:
        return None
    return f"{scheme}://{parsed.netloc.lower()}"


def _allowed_origin_set(allowed_origins: Collection[str]) -> frozenset[str]:
    normalized: set[str] = set()
    for origin in allowed_origins:
        candidate = _origin_from_value(origin)
        if candidate is None:
            raise ValueError("allowed_origins 中存在非法或非 origin 的地址。")
        normalized.add(candidate)
    return frozenset(normalized)


def validate_display_url(value: str, *, allowed_origins: Collection[str] = ()) -> str:
    """验证只允许内部相对路径或明确白名单 origin 的 URL。"""

    if not isinstance(value, str):
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接必须是字符串。")
    url = value.strip()
    if not url or len(url) > _MAX_URL_LENGTH or _URL_FORBIDDEN_CHARS.search(url):
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接包含不允许的字符或长度。")
    if url.startswith("//"):
        raise GuardrailError("URL_NOT_ALLOWED", "不允许协议相对链接。")
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接格式无效。") from exc
    if parsed.scheme or parsed.netloc:
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise GuardrailError("URL_NOT_ALLOWED", "只允许 http/https 或内部路径。")
        if parsed.username or parsed.password:
            raise GuardrailError("URL_NOT_ALLOWED", "展示链接不能携带用户信息。")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise GuardrailError("URL_NOT_ALLOWED", "展示链接端口无效。") from exc
        origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        if origin not in _allowed_origin_set(allowed_origins):
            raise GuardrailError("URL_NOT_ALLOWED", "外部链接不在允许的 origin 白名单中。")
    elif not parsed.path.startswith("/"):
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接必须是内部绝对路径。")
    decoded_path = unquote(parsed.path)
    if "\\" in decoded_path or decoded_path.startswith("//"):
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接路径无效。")
    if any(segment in {".", ".."} for segment in decoded_path.split("/")):
        raise GuardrailError("URL_NOT_ALLOWED", "展示链接不能包含路径穿越。")
    for field in (decoded_path, unquote(parsed.query), unquote(parsed.fragment)):
        if "\x00" in field or "\\" in field:
            raise GuardrailError("URL_NOT_ALLOWED", "展示链接包含不允许的字符。")
    return url


def _validate_url_value(value: object, allowed_origins: Collection[str]) -> None:
    if value is None:
        return
    if isinstance(value, str):
        validate_display_url(value, allowed_origins=allowed_origins)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            if not isinstance(item, str):
                raise GuardrailError("URL_NOT_ALLOWED", "URL 列表只能包含字符串。")
            validate_display_url(item, allowed_origins=allowed_origins)
        return
    raise GuardrailError("URL_NOT_ALLOWED", "URL 字段必须是字符串或字符串数组。")


def _validate_url_fields(value: object, allowed_origins: Collection[str]) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            normalized = _normalized_key(key)
            if normalized in _URL_KEY_NAMES or normalized.endswith(("url", "urls")):
                _validate_url_value(item, allowed_origins)
            else:
                _validate_url_fields(item, allowed_origins)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_url_fields(item, allowed_origins)


def validate_ui_block(
    block: Mapping[str, Any] | UiBlockEnvelope,
    *,
    allowed_origins: Collection[str] = (),
    payload_model: type[BaseModel] | None = None,
) -> UiBlockEnvelope:
    """校验展示块信封、可选 payload schema、URL 白名单和未知字段。"""

    if isinstance(block, UiBlockEnvelope):
        envelope = block
    else:
        try:
            envelope = UiBlockEnvelope.model_validate(block)
        except (TypeError, ValueError):
            raise GuardrailError("UI_SCHEMA_INVALID", "展示块不符合 schema。") from None
    fields: tuple[str, ...] = ()
    if payload_model is not None:
        try:
            payload_model.model_validate(envelope.payload)
        except ValidationError as exc:
            fields = _error_fields(exc)
            raise GuardrailError(
                "UI_SCHEMA_INVALID",
                "展示 payload 不符合 schema。",
                fields=fields,
            ) from None
    _validate_url_fields(envelope.payload, allowed_origins)
    return envelope
