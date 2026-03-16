import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Stats-R Runner", version="0.1.0")

BLOCKED_PATTERNS = [
    r"\bsystem\s*\(",
    r"\bsystem2\s*\(",
    r"\bpipe\s*\(",
    r"\bsocketConnection\s*\(",
    r"\bdownload\.file\s*\(",
    r"\bunlink\s*\(",
]


class RunRequest(BaseModel):
    code: str
    data_refs: list[str] = Field(default_factory=list)
    packages: list[str] = Field(default_factory=list)
    timeout_sec: int = 30
    seed: int = 123


class RunArtifact(BaseModel):
    name: str
    kind: str
    uri: str


class TablePreview(BaseModel):
    name: str
    columns: list[str]
    rows: list[dict[str, Any]]


class RunResponse(BaseModel):
    success: bool
    stdout: str = ""
    stderr: str = ""
    artifacts: list[RunArtifact] = Field(default_factory=list)
    tables: list[TablePreview] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/internal/runs", response_model=RunResponse)
async def run_code(payload: RunRequest) -> RunResponse:
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, payload.code, flags=re.IGNORECASE):
            return RunResponse(
                success=False,
                stderr=f"Blocked dangerous pattern: {pattern}",
                metrics={"blocked": True},
            )

    if shutil.which("Rscript") is None:
        return RunResponse(success=False, stderr="Rscript not found", metrics={"blocked": False})

    with tempfile.TemporaryDirectory(prefix="statsr-") as tmpdir:
        workdir = Path(tmpdir)
        script_path = workdir / "analysis.R"
        output_path = workdir / "result.json"
        wrapped_code = build_wrapped_script(payload.code, output_path, payload.seed, payload.packages)
        script_path.write_text(wrapped_code, encoding="utf-8")

        try:
            process = subprocess.run(
                ["Rscript", str(script_path)],
                capture_output=True,
                text=True,
                cwd=workdir,
                timeout=payload.timeout_sec,
            )
        except subprocess.TimeoutExpired:
            return RunResponse(
                success=False,
                stderr=f"Execution timed out after {payload.timeout_sec} seconds",
                metrics={"timeout": True},
            )

        if process.returncode != 0:
            return RunResponse(
                success=False,
                stdout=process.stdout,
                stderr=process.stderr,
                metrics={"return_code": process.returncode},
            )

        result_payload = {}
        if output_path.exists():
            result_payload = json.loads(output_path.read_text(encoding="utf-8"))

        return RunResponse(
            success=True,
            stdout=process.stdout,
            stderr=process.stderr,
            tables=result_payload.get("tables", []),
            metrics=result_payload.get("metrics", {}),
        )


def build_wrapped_script(code: str, output_path: Path, seed: int, packages: list[str]) -> str:
    escaped_output = str(output_path).replace("\\", "/")
    package_vector = build_package_vector(packages)
    return f"""
suppressPackageStartupMessages({{
  if (!requireNamespace("jsonlite", quietly = TRUE)) {{
    stop("Package jsonlite is required")
  }}
}})
set.seed({seed})
output_path <- "{escaped_output}"
requested_packages <- c({package_vector})
for (pkg in requested_packages) {{
  if (!requireNamespace(pkg, quietly = TRUE)) {{
    stop(paste("Required package is not installed:", pkg))
  }}
  suppressPackageStartupMessages(library(pkg, character.only = TRUE))
}}
capture_preview <- function(obj, name = "preview") {{
  if (!is.data.frame(obj)) {{
    return(NULL)
  }}
  rows <- utils::head(obj, 5)
  list(
    name = name,
    columns = names(rows),
    rows = jsonlite::fromJSON(jsonlite::toJSON(rows, dataframe = "rows", auto_unbox = TRUE))
  )
}}
result <- list(
  tables = list(),
  metrics = list(timestamp = as.character(Sys.time()))
)
{code}
for (table_name in c("summary_df", "result_table", "anova_df", "cor_df", "tidy_df")) {{
  if (exists(table_name)) {{
    table_obj <- get(table_name)
    preview <- capture_preview(table_obj, table_name)
    if (!is.null(preview)) {{
      result$tables <- append(result$tables, list(preview))
    }}
  }}
}}
jsonlite::write_json(result, output_path, auto_unbox = TRUE, pretty = TRUE)
"""


def build_package_vector(packages: list[str]) -> str:
    cleaned = []
    for package in packages:
        normalized = package.strip()
        if normalized and normalized != "jsonlite":
            cleaned.append(f'"{normalized}"')
    cleaned.append('"jsonlite"')
    return ", ".join(cleaned)
