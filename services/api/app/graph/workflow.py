from __future__ import annotations

from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.config import settings
from app.models.schemas import MethodCandidate, RunRequest
from app.services.llm_client import LLMError, chat_json
from app.services.r_runner_client import execute_r_code
from app.services.retriever import retriever
from app.services.store import FileRecord, store
from app.services.validator import validate_execution_result, validate_r_code


class AgentState(TypedDict, total=False):
    session_id: str
    task_id: str
    query: str
    file_refs: list[str]
    intent: str
    missing_info: list[str]
    retrieval_hits: list[dict[str, Any]]
    method_candidates: list[dict[str, Any]]
    analysis_plan: str
    r_code: str
    execution_result: dict[str, Any]
    validation_report: dict[str, Any]
    final_answer: str


def detect_intent(state: AgentState) -> AgentState:
    query = state["query"]
    file_refs = state.get("file_refs", [])
    built_in_dataset = "mtcars" in query.lower()
    missing_info: list[str] = []

    if not file_refs and not built_in_dataset:
        missing_info.append("还没有可分析的数据文件。请上传 `csv/xlsx`，或明确说明使用 `mtcars` 这类内置数据集。")

    if any(keyword in query for keyword in ["回归", "预测", "relationship", "regression"]):
        intent = "regression_analysis"
    elif any(keyword in query for keyword in ["差异", "比较", "均值", "t 检验", "anova"]):
        intent = "group_comparison"
    elif any(keyword in query for keyword in ["相关", "correlation"]):
        intent = "correlation_analysis"
    else:
        intent = "descriptive_analysis"

    return {"intent": intent, "missing_info": missing_info}


def retrieve_knowledge(state: AgentState) -> AgentState:
    if state.get("missing_info"):
        return {"retrieval_hits": []}
    hits = retriever.search(state["query"], top_k=3)
    return {"retrieval_hits": [hit.model_dump() for hit in hits]}


def rank_methods(state: AgentState) -> AgentState:
    if state.get("missing_info"):
        return {"method_candidates": []}

    intent = state["intent"]
    candidates_map = {
        "regression_analysis": [
            MethodCandidate(
                name="线性回归",
                rationale="适合连续型因变量，并可解释自变量对结果的方向与幅度。",
                not_suitable_when="因变量是类别变量，或关系明显非线性且无法转换。",
            ),
            MethodCandidate(
                name="多元线性回归",
                rationale="适合同时考察多个自变量的联合影响，并控制混杂因素。",
                not_suitable_when="样本量过小或自变量之间存在严重多重共线性。",
            ),
        ],
        "group_comparison": [
            MethodCandidate(
                name="独立样本 t 检验",
                rationale="适合比较两个独立组的均值差异。",
                not_suitable_when="样本不独立，或数据分布/方差假设明显不满足。",
            ),
            MethodCandidate(
                name="单因素方差分析",
                rationale="适合比较三个及以上组的均值差异。",
                not_suitable_when="只有两个组，或者样本量过小导致检验不稳。",
            ),
        ],
        "correlation_analysis": [
            MethodCandidate(
                name="Pearson 相关",
                rationale="适合衡量两个连续变量之间的线性相关程度。",
                not_suitable_when="变量明显偏态、存在离群值或关系非线性。",
            )
        ],
        "descriptive_analysis": [
            MethodCandidate(
                name="描述性统计 + 可视化",
                rationale="适合作为任何分析任务的起点，先理解分布与缺失情况。",
                not_suitable_when="用户已经明确需要因果推断或正式假设检验。",
            )
        ],
    }
    candidates = candidates_map[intent]
    return {"method_candidates": [candidate.model_dump() for candidate in candidates]}


async def plan_analysis(state: AgentState) -> AgentState:
    if state.get("missing_info"):
        prompt = "当前信息不足，先引导用户补充数据来源、变量说明和分析目标。"
        return {"analysis_plan": prompt}

    method = state["method_candidates"][0]["name"]
    hits = state.get("retrieval_hits", [])
    evidence_line = hits[0]["title"] if hits else "知识库证据"
    plan = f"先完成数据读取和结构检查，再使用 `{method}` 进行分析，最后结合 `{evidence_line}` 给出解释。"
    if settings.llm_enabled:
        try:
            llm_result = await chat_json(
                system_prompt=(
                    "你是中文统计顾问。请根据用户问题、候选方法和证据，输出简洁可执行的分析计划。"
                    "只返回 JSON，字段为 analysis_plan。"
                ),
                user_prompt=build_plan_prompt(state),
            )
            if llm_result and llm_result.get("analysis_plan"):
                plan = str(llm_result["analysis_plan"]).strip()
        except (LLMError, Exception):
            pass
    return {"analysis_plan": plan}


async def generate_r_code(state: AgentState) -> AgentState:
    if state.get("missing_info"):
        return {"r_code": ""}

    file_refs = state.get("file_refs", [])
    files = store.resolve_files(file_refs)
    code = build_r_script(state["intent"], files, state["query"])
    if settings.llm_enabled:
        try:
            llm_result = await chat_json(
                system_prompt=(
                    "你是严谨的 R 统计分析助手。请只返回 JSON，字段为 r_code。"
                    "生成可直接运行的 R 代码，不要输出 Markdown，不要使用 system/download.file/socket。"
                    "优先生成名为 summary_df 的 data.frame 以便后续展示。"
                ),
                user_prompt=build_r_code_prompt(state, files),
            )
            llm_code = (llm_result or {}).get("r_code", "")
            if isinstance(llm_code, str) and llm_code.strip():
                code = sanitize_r_code(llm_code)
        except (LLMError, Exception):
            pass
    return {"r_code": code}


async def execute_code(state: AgentState) -> AgentState:
    if state.get("missing_info") or not state.get("r_code"):
        return {"execution_result": {}}

    packages = ["stats", "utils", "datasets"]
    if any(record.media_type.endswith("sheet") or record.filename.endswith(".xlsx") for record in store.resolve_files(state.get("file_refs", []))):
        packages.append("readxl")

    run_request = RunRequest(
        code=state["r_code"],
        data_refs=state.get("file_refs", []),
        packages=[package for package in packages if package in settings.allowed_r_packages],
        timeout_sec=settings.default_timeout_sec,
    )
    run_result = await execute_r_code(run_request)
    return {"execution_result": run_result.model_dump()}


def validate(state: AgentState) -> AgentState:
    if state.get("missing_info"):
        report = {"passed": True, "issues": [], "warnings": []}
        return {"validation_report": report}

    code_report = validate_r_code(state.get("r_code", ""))
    execution = state.get("execution_result") or {}
    answer = build_answer_text(state)
    from app.models.schemas import RunResponse

    execution_report = validate_execution_result(RunResponse(**execution), answer)
    passed = code_report.passed and execution_report.passed
    return {
        "validation_report": {
            "passed": passed,
            "issues": code_report.issues + execution_report.issues,
            "warnings": code_report.warnings + execution_report.warnings,
        }
    }


async def finalize(state: AgentState) -> AgentState:
    answer = build_answer_text(state)
    if settings.llm_enabled and not state.get("missing_info"):
        try:
            llm_result = await chat_json(
                system_prompt=(
                    "你是中文数据分析顾问。请基于执行结果和证据，生成简洁、专业、可追溯的最终回答。"
                    "只返回 JSON，字段为 final_answer。"
                ),
                user_prompt=build_answer_prompt(state),
                temperature=0.1,
            )
            llm_answer = (llm_result or {}).get("final_answer", "")
            if isinstance(llm_answer, str) and llm_answer.strip():
                answer = llm_answer.strip()
        except (LLMError, Exception):
            pass
    return {"final_answer": answer}


def build_r_script(intent: str, files: list[FileRecord], query: str) -> str:
    if files:
        file = files[0]
        path = Path(file.stored_path).as_posix()
        if file.filename.lower().endswith(".xlsx"):
            load_line = f'data <- readxl::read_excel("{path}")'
        else:
            load_line = f'data <- read.csv("{path}", stringsAsFactors = FALSE)'
    else:
        load_line = "data <- mtcars"

    body_map = {
        "regression_analysis": """
model <- lm(mpg ~ wt + hp, data = data)
summary_df <- as.data.frame(summary(model)$coefficients)
print(summary(model))
""",
        "group_comparison": """
if (!("am" %in% names(data))) stop("数据集中缺少分组变量 am")
t_test <- t.test(mpg ~ am, data = data)
print(t_test)
""",
        "correlation_analysis": """
cor_result <- cor.test(data[[1]], data[[2]])
print(cor_result)
""",
        "descriptive_analysis": """
print(summary(data))
""",
    }
    return f"""set.seed(123)
{load_line}
cat("Query: {query}\\n")
cat("Rows:", nrow(data), "Cols:", ncol(data), "\\n")
{body_map[intent]}
"""


def build_answer_text(state: AgentState) -> str:
    if state.get("missing_info"):
        missing = "\n".join(f"- {item}" for item in state["missing_info"])
        return f"为了避免统计方法乱飞，我先补一个关键前提：\n{missing}"

    methods = state.get("method_candidates", [])
    hits = state.get("retrieval_hits", [])
    execution = state.get("execution_result", {})
    validation = state.get("validation_report", {})

    method_line = methods[0]["name"] if methods else "描述性统计"
    evidence_lines = "\n".join(
        f"- {hit['title']} / {hit['section']}：{hit['snippet']}" for hit in hits[:2]
    )
    summary = execution.get("stdout", "执行完成，但暂无 stdout 摘要。").strip()
    issues = validation.get("issues", [])

    answer = [
        f"推荐方法：`{method_line}`。",
        f"分析计划：{state.get('analysis_plan', '')}",
        "证据依据：",
        evidence_lines or "- 当前未命中知识片段。",
        "执行摘要：",
        summary,
    ]
    if issues:
        answer.extend(["需要关注的问题：", "\n".join(f"- {item}" for item in issues)])
    return "\n".join(answer)


def build_plan_prompt(state: AgentState) -> str:
    methods = "\n".join(
        f"- {item['name']}: {item['rationale']} / 不适合：{item['not_suitable_when']}"
        for item in state.get("method_candidates", [])
    )
    hits = "\n".join(
        f"- {item['title']} / {item['section']}: {item['snippet']}"
        for item in state.get("retrieval_hits", [])
    )
    return (
        f"用户问题：{state['query']}\n"
        f"识别意图：{state['intent']}\n"
        f"候选方法：\n{methods}\n"
        f"证据：\n{hits}\n"
        "请输出一个 2-3 句、适合向用户解释的分析计划。"
    )


def build_r_code_prompt(state: AgentState, files: list[FileRecord]) -> str:
    if files:
        file = files[0]
        source = f"用户上传文件：{file.filename}，路径：{Path(file.stored_path).as_posix()}"
    else:
        source = "请直接使用 R 内置数据集 mtcars。"
    methods = "\n".join(f"- {item['name']}: {item['rationale']}" for item in state.get("method_candidates", []))
    return (
        f"用户问题：{state['query']}\n"
        f"分析意图：{state['intent']}\n"
        f"建议方法：\n{methods}\n"
        f"分析计划：{state.get('analysis_plan', '')}\n"
        f"数据来源：{source}\n"
        f"允许使用的 R 包：{', '.join(settings.allowed_r_packages)}\n"
        "要求：\n"
        "1. 返回完整可运行的 R 代码。\n"
        "2. 代码必须包含 set.seed(123)。\n"
        "3. 打印关键模型摘要。\n"
        "4. 若有系数、统计量或检验结果，请整理成 summary_df 数据框。\n"
        "5. 不要使用危险系统调用或联网操作。\n"
    )


def build_answer_prompt(state: AgentState) -> str:
    execution = state.get("execution_result", {})
    hits = "\n".join(
        f"- {item['title']} / {item['section']}: {item['snippet']}"
        for item in state.get("retrieval_hits", [])
    )
    methods = "\n".join(
        f"- {item['name']}: {item['rationale']}" for item in state.get("method_candidates", [])
    )
    return (
        f"用户问题：{state['query']}\n"
        f"分析计划：{state.get('analysis_plan', '')}\n"
        f"方法候选：\n{methods}\n"
        f"证据命中：\n{hits}\n"
        f"执行 stdout：\n{execution.get('stdout', '')}\n"
        f"执行 stderr：\n{execution.get('stderr', '')}\n"
        f"校验结果：{state.get('validation_report', {})}\n"
        "请输出一段中文最终回答，包含：推荐方法、为什么适合、执行结果摘要、一个谨慎提醒。"
    )


def sanitize_r_code(code: str) -> str:
    cleaned = code.strip()
    cleaned = cleaned.replace("```r", "").replace("```R", "").replace("```", "").strip()
    return cleaned


graph = StateGraph(AgentState)
graph.add_node("detect_intent", detect_intent)
graph.add_node("retrieve_knowledge", retrieve_knowledge)
graph.add_node("rank_methods", rank_methods)
graph.add_node("plan_analysis", plan_analysis)
graph.add_node("generate_r_code", generate_r_code)
graph.add_node("execute_code", execute_code)
graph.add_node("validate", validate)
graph.add_node("finalize", finalize)

graph.add_edge(START, "detect_intent")
graph.add_edge("detect_intent", "retrieve_knowledge")
graph.add_edge("retrieve_knowledge", "rank_methods")
graph.add_edge("rank_methods", "plan_analysis")
graph.add_edge("plan_analysis", "generate_r_code")
graph.add_edge("generate_r_code", "execute_code")
graph.add_edge("execute_code", "validate")
graph.add_edge("validate", "finalize")
graph.add_edge("finalize", END)

compiled_graph = graph.compile()


async def run_agent(initial_state: AgentState) -> AgentState:
    return await compiled_graph.ainvoke(initial_state)
