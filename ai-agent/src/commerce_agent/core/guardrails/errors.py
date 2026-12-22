"""护栏与策略组件的稳定错误类型。"""

from __future__ import annotations


class GuardrailError(Exception):
    """安全护栏拒绝时抛出；`code` 是稳定、机器可读的拒绝原因。"""

    def __init__(
        self,
        code: str,
        detail: str = "内容未通过安全策略。",
        *,
        fields: tuple[str, ...] = (),
    ) -> None:
        self.code = code
        self.detail = detail
        self.fields = fields
        super().__init__(detail)
