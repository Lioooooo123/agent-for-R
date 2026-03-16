from __future__ import annotations

import json
import re
from typing import Any, Optional

import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    pass


def _extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                chunks.append(item.get("text", ""))
        return "\n".join(chunks)
    return str(content)


def _extract_json_blob(text: str) -> dict[str, Any]:
    raw = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, flags=re.DOTALL)
    if fence_match:
        raw = fence_match.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise


async def chat_json(
    *,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> Optional[dict[str, Any]]:
    if not settings.llm_enabled:
        return None

    payload = {
        "model": settings.llm_model,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"

    async with httpx.AsyncClient(timeout=settings.llm_timeout_sec) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise LLMError("LLM 响应缺少 choices.message.content") from exc

    text = _extract_text_content(content)
    try:
        return _extract_json_blob(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM 返回内容不是合法 JSON：{text[:240]}") from exc
