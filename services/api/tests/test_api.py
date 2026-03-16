import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.store import store


@pytest.mark.asyncio
async def test_create_session_and_request_more_info() -> None:
    store.reset()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        session_resp = await client.post("/v1/sessions")
        session_id = session_resp.json()["session_id"]

        msg_resp = await client.post(
            f"/v1/sessions/{session_id}/messages",
            json={"content": "请帮我分析这份问卷数据的显著性差异", "file_refs": []},
        )
        task_id = msg_resp.json()["task_id"]

        for _ in range(40):
            task_resp = await client.get(f"/v1/tasks/{task_id}")
            if task_resp.json()["status"] not in {"queued", "running"}:
                break
            await asyncio.sleep(0.05)

    assert task_resp.json()["status"] == "needs_input"
    assert "还没有可分析的数据文件" in task_resp.json()["answer"]


@pytest.mark.asyncio
async def test_builtin_dataset_flow_succeeds() -> None:
    store.reset()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        session_resp = await client.post("/v1/sessions")
        session_id = session_resp.json()["session_id"]

        msg_resp = await client.post(
            f"/v1/sessions/{session_id}/messages",
            json={"content": "请使用 mtcars 做一个回归分析", "file_refs": []},
        )
        task_id = msg_resp.json()["task_id"]

        for _ in range(60):
            task_resp = await client.get(f"/v1/tasks/{task_id}")
            if task_resp.json()["status"] not in {"queued", "running"}:
                break
            await asyncio.sleep(0.05)

    assert task_resp.json()["status"] == "succeeded"
    assert "推荐方法" in task_resp.json()["answer"]
