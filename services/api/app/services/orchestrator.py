import asyncio
from typing import Any

from app.graph.workflow import run_agent
from app.models.schemas import TaskStatus
from app.services.store import store


def launch_task(task_id: str, session_id: str, question: str, file_refs: list[str]) -> None:
    asyncio.create_task(process_task(task_id, session_id, question, file_refs))


async def process_task(task_id: str, session_id: str, question: str, file_refs: list[str]) -> None:
    task = store.update_task(task_id, status=TaskStatus.running)
    store.append_message(session_id, "user", question)
    try:
        final_state = await run_agent(
            {
                "session_id": session_id,
                "task_id": task_id,
                "query": question,
                "file_refs": file_refs,
            }
        )
        status = resolve_status(final_state)
        answer = final_state.get("final_answer")
        store.update_task(task_id, status=status, state=dict(final_state), answer=answer)
        if answer:
            store.append_message(session_id, "assistant", answer)
    except Exception as exc:
        store.update_task(task_id, status=TaskStatus.failed, error=str(exc), state=task.state)


def resolve_status(state: dict[str, Any]) -> TaskStatus:
    if state.get("missing_info"):
        return TaskStatus.needs_input
    execution = state.get("execution_result", {})
    validation = state.get("validation_report", {})
    if execution and not execution.get("success", False):
        return TaskStatus.failed
    if validation and not validation.get("passed", True):
        return TaskStatus.failed
    return TaskStatus.succeeded

