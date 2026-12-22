"""手动模型连通性检查。

该脚本会发起真实模型请求并产生费用，不属于自动化测试或 CI。
运行前请在 `ai-agent/.env`（或环境变量）中配置 LLM_* 参数。
"""

from __future__ import annotations

import asyncio

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from commerce_agent.core.config import Settings
from commerce_agent.core.llm import LLMError, build_llm_service


async def main() -> int:
    try:
        settings = Settings()
        service = build_llm_service(settings.llm_config())
    except ValidationError as exc:
        fields = sorted({str(error["loc"][0]) for error in exc.errors() if error.get("loc")})
        print("模型配置不完整，请检查字段：" + "、".join(fields))
        return 2
    except LLMError as exc:
        print(f"模型配置错误（{exc.code}）：{exc.message}")
        return 2

    print(f"provider={service.provider} model={service.model_name}")
    try:
        reply = await service.ainvoke(
            [
                SystemMessage(
                    content="你是用于服务连通性检查的助手，只回答用户要求的内容，不要调用工具。"
                ),
                HumanMessage(content="请仅回复两个字母：OK"),
            ]
        )
    except LLMError as exc:
        print(f"模型调用失败（{exc.code}）：{exc.message}")
        return 1

    text = getattr(reply, "text", "") or str(reply.content)
    print(f"assistant: {text.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
