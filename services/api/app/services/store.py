from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any, Optional
from uuid import uuid4

from openpyxl import load_workbook

from app.core.config import settings
from app.models.schemas import FileSchemaField, TaskStatus


@dataclass
class SessionRecord:
    session_id: str
    created_at: datetime
    messages: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class FileRecord:
    file_id: str
    filename: str
    media_type: str
    stored_path: str
    schema: list[FileSchemaField]
    row_count_hint: Optional[int]


@dataclass
class TaskRecord:
    task_id: str
    session_id: str
    question: str
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
    state: dict[str, Any] = field(default_factory=dict)
    answer: Optional[str] = None
    error: Optional[str] = None


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._sessions: dict[str, SessionRecord] = {}
        self._files: dict[str, FileRecord] = {}
        self._tasks: dict[str, TaskRecord] = {}
        Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._files.clear()
            self._tasks.clear()

    def create_session(self) -> SessionRecord:
        record = SessionRecord(session_id=str(uuid4()), created_at=datetime.utcnow())
        with self._lock:
            self._sessions[record.session_id] = record
        return record

    def get_session(self, session_id: str) -> Optional[SessionRecord]:
        return self._sessions.get(session_id)

    def append_message(self, session_id: str, role: str, content: str) -> None:
        session = self._sessions[session_id]
        session.messages.append(
            {"role": role, "content": content, "created_at": datetime.utcnow().isoformat()}
        )

    def create_task(self, session_id: str, question: str) -> TaskRecord:
        record = TaskRecord(
            task_id=str(uuid4()),
            session_id=session_id,
            question=question,
            status=TaskStatus.queued,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        with self._lock:
            self._tasks[record.task_id] = record
        return record

    def get_task(self, task_id: str) -> Optional[TaskRecord]:
        return self._tasks.get(task_id)

    def update_task(
        self,
        task_id: str,
        *,
        status: Optional[TaskStatus] = None,
        state: Optional[dict[str, Any]] = None,
        answer: Optional[str] = None,
        error: Optional[str] = None,
    ) -> TaskRecord:
        task = self._tasks[task_id]
        if status is not None:
            task.status = status
        if state is not None:
            task.state = state
        if answer is not None:
            task.answer = answer
        if error is not None:
            task.error = error
        task.updated_at = datetime.utcnow()
        return task

    def save_upload(self, filename: str, media_type: str, content: bytes) -> FileRecord:
        file_id = str(uuid4())
        stored_path = Path(settings.upload_dir) / f"{file_id}-{filename}"
        stored_path.write_bytes(content)
        schema, row_count_hint = infer_schema(stored_path, media_type)
        record = FileRecord(
            file_id=file_id,
            filename=filename,
            media_type=media_type,
            stored_path=str(stored_path),
            schema=schema,
            row_count_hint=row_count_hint,
        )
        with self._lock:
            self._files[file_id] = record
        return record

    def get_file(self, file_id: str) -> Optional[FileRecord]:
        return self._files.get(file_id)

    def resolve_files(self, file_refs: list[str]) -> list[FileRecord]:
        return [self._files[file_id] for file_id in file_refs if file_id in self._files]


def infer_schema(path: Path, media_type: str) -> tuple[list[FileSchemaField], Optional[int]]:
    if media_type.endswith("csv") or path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            sample_rows: list[dict[str, Any]] = []
            for _, row in zip(range(3), reader):
                sample_rows.append(row)
            fields = [
                FileSchemaField(
                    name=name,
                    sample_values=[str(row.get(name, "")) for row in sample_rows if row.get(name)],
                )
                for name in (reader.fieldnames or [])
            ]
        row_count = sum(1 for _ in path.open("r", encoding="utf-8-sig")) - 1
        return fields, max(row_count, 0)

    workbook = load_workbook(path, read_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True, max_row=4))
    headers = [str(item) for item in rows[0] if item is not None] if rows else []
    fields = []
    for index, name in enumerate(headers):
        samples = []
        for row in rows[1:]:
            if index < len(row) and row[index] is not None:
                samples.append(str(row[index]))
        fields.append(FileSchemaField(name=name, sample_values=samples))
    return fields, sheet.max_row - 1 if sheet.max_row else None


store = InMemoryStore()
