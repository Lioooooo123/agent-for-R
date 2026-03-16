# Stats-R Agent

一个面向中文场景的 R 语言智能数据分析 Agent 首版骨架，包含：

- `apps/web`：Next.js 聊天式前端
- `services/api`：FastAPI 主控服务，负责会话、任务、检索、Agent 编排
- `services/r-runner`：隔离式 R 执行服务
- `infra/postgres`：Postgres 初始化脚本
- `docs`：架构说明

## 已实现的首版能力

- 聊天会话创建与多轮消息提交
- 文件上传接口（`csv/xlsx`）与基础 schema 摘要
- 基于 LangGraph 的 Agent 工作流骨架
- 统计方法推荐、知识检索示例、R 代码生成与执行调用
- R 代码安全校验与执行结果二次校验
- 前端证据卡片、代码面板、执行日志、任务状态展示
- `docker-compose` 一键起本地开发环境

## 快速启动

1. 复制环境变量：

```bash
cp .env.example .env
```

2. 启动所有服务：

```bash
docker compose up --build
```

3. 打开：

- Web: `http://localhost:3000`
- API: `http://localhost:8000/docs`
- MinIO Console: `http://localhost:9001`

## 开发说明

- API 默认使用内存存储，便于快速验证交互链路。
- `PostgreSQL + pgvector`、`Redis`、`MinIO` 已加入编排，方便后续把内存实现替换为正式基础设施。
- 当本地未启动 R Runner 时，API 会在 `RUNNER_MOCK_ON_ERROR=true` 下返回模拟执行结果，方便前后端联调。
- 若要接入真实 LLM，请在 `.env` 中设置 `LLM_API_KEY` 与 `LLM_MODEL`；当前实现兼容 OpenAI 风格的 `/chat/completions` 接口。

更多设计细节见 [docs/architecture.md](/Users/lioooooo123/Desktop/R%20语言%20agent/docs/architecture.md)。
