from __future__ import annotations

import httpx

from app.core.config import settings
from app.models.schemas import RunRequest, RunResponse, TablePreview


async def execute_r_code(run_request: RunRequest) -> RunResponse:
    try:
        async with httpx.AsyncClient(timeout=run_request.timeout_sec + 5) as client:
            response = await client.post(
                f"{settings.runner_url}/internal/runs",
                json=run_request.model_dump(),
            )
            response.raise_for_status()
        return RunResponse(**response.json())
    except Exception as exc:
        if not settings.runner_mock_on_error:
            return RunResponse(success=False, stderr=str(exc))

        mock_row = {
            "metric": "runner_fallback",
            "value": "R Runner 未连接，已返回模拟结果用于联调",
        }
        return RunResponse(
            success=True,
            stdout="Mock execution completed.",
            stderr="",
            tables=[TablePreview(name="mock_summary", columns=["metric", "value"], rows=[mock_row])],
            metrics={"mode": "mock", "reason": str(exc)},
        )

