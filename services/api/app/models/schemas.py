from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    queued = "queued"
    running = "running"
    needs_input = "needs_input"
    succeeded = "succeeded"
    failed = "failed"


class SessionCreateResponse(BaseModel):
    session_id: str
    created_at: datetime


class MessageCreateRequest(BaseModel):
    content: str = Field(min_length=2, max_length=5000)
    file_refs: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class MessageCreateResponse(BaseModel):
    task_id: str
    status: TaskStatus


class FileSchemaField(BaseModel):
    name: str
    sample_values: list[str] = Field(default_factory=list)


class FileUploadResponse(BaseModel):
    file_id: str
    filename: str
    media_type: str
    schema: list[FileSchemaField]
    row_count_hint: Optional[int] = None


class RetrievalHit(BaseModel):
    title: str
    section: str
    snippet: str
    score: float


class MethodCandidate(BaseModel):
    name: str
    rationale: str
    not_suitable_when: str


class RunArtifact(BaseModel):
    name: str
    kind: str
    uri: str


class TablePreview(BaseModel):
    name: str
    columns: list[str]
    rows: list[dict[str, Any]]


class RunRequest(BaseModel):
    code: str
    data_refs: list[str] = Field(default_factory=list)
    packages: list[str] = Field(default_factory=list)
    timeout_sec: int = 30
    seed: int = 123


class RunResponse(BaseModel):
    success: bool
    stdout: str = ""
    stderr: str = ""
    artifacts: list[RunArtifact] = Field(default_factory=list)
    tables: list[TablePreview] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class ValidationReport(BaseModel):
    passed: bool
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class TaskResponse(BaseModel):
    task_id: str
    session_id: str
    status: TaskStatus
    question: str
    created_at: datetime
    updated_at: datetime
    state: dict[str, Any] = Field(default_factory=dict)
    answer: Optional[str] = None
    error: Optional[str] = None
