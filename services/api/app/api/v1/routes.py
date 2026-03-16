from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.schemas import (
    FileUploadResponse,
    MessageCreateRequest,
    MessageCreateResponse,
    SessionCreateResponse,
    TaskResponse,
)
from app.services.orchestrator import launch_task
from app.services.store import store

router = APIRouter()


@router.post("/sessions", response_model=SessionCreateResponse)
async def create_session() -> SessionCreateResponse:
    session = store.create_session()
    return SessionCreateResponse(session_id=session.session_id, created_at=session.created_at)


@router.post("/sessions/{session_id}/messages", response_model=MessageCreateResponse)
async def create_message(session_id: str, payload: MessageCreateRequest) -> MessageCreateResponse:
    session = store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在。")

    for file_id in payload.file_refs:
        if store.get_file(file_id) is None:
            raise HTTPException(status_code=400, detail=f"文件引用不存在：{file_id}")

    task = store.create_task(session_id=session_id, question=payload.content)
    launch_task(task.task_id, session_id, payload.content, payload.file_refs)
    return MessageCreateResponse(task_id=task.task_id, status=task.status)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str) -> TaskResponse:
    task = store.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在。")
    return TaskResponse(
        task_id=task.task_id,
        session_id=task.session_id,
        status=task.status,
        question=task.question,
        created_at=task.created_at,
        updated_at=task.updated_at,
        state=task.state,
        answer=task.answer,
        error=task.error,
    )


@router.post("/files", response_model=FileUploadResponse)
async def upload_file(file: UploadFile = File(...)) -> FileUploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空。")
    suffix = file.filename.lower().split(".")[-1]
    if suffix not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="当前只支持 csv/xlsx 文件。")

    content = await file.read()
    record = store.save_upload(file.filename, file.content_type or suffix, content)
    return FileUploadResponse(
        file_id=record.file_id,
        filename=record.filename,
        media_type=record.media_type,
        schema=record.schema,
        row_count_hint=record.row_count_hint,
    )

