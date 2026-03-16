import re

from app.models.schemas import RunResponse, ValidationReport

BLOCKED_PATTERNS = [
    r"\bsystem\s*\(",
    r"\bsystem2\s*\(",
    r"\bpipe\s*\(",
    r"\bsocketConnection\s*\(",
    r"\bdownload\.file\s*\(",
    r"readLines\s*\(\s*[\"']https?://",
    r"\bunlink\s*\(",
    r"\bfile\.remove\s*\(",
]


def validate_r_code(code: str) -> ValidationReport:
    issues = []
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, code, flags=re.IGNORECASE):
            issues.append(f"检测到危险调用：`{pattern}`")
    warnings = []
    if "set.seed" not in code:
        warnings.append("建议显式设置随机种子，以提升复现性。")
    return ValidationReport(passed=not issues, issues=issues, warnings=warnings)


def validate_execution_result(run_response: RunResponse, answer: str) -> ValidationReport:
    issues = []
    warnings = []
    if not run_response.success:
        issues.append("R 执行未成功完成。")
    if run_response.stderr.strip():
        warnings.append("执行日志中包含 stderr 输出，请人工复核。")
    if not answer.strip():
        issues.append("最终回答为空。")
    return ValidationReport(passed=not issues, issues=issues, warnings=warnings)

