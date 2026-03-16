"use client";

import { useEffect, useRef, useState } from "react";

import { StatusPill } from "@/components/status-pill";
import { FileUploadResponse, TaskResponse, TaskStatus } from "@/lib/types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

export function ChatShell() {
  const [sessionId, setSessionId] = useState<string>("");
  const [draft, setDraft] = useState<string>(
    "请使用 mtcars 做一个回归分析，并解释为什么选这个方法。"
  );
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content:
        "我是 Stats-R Agent。你可以问统计方法、上传 csv/xlsx，或者直接让我用 mtcars 开一把。"
    }
  ]);
  const [status, setStatus] = useState<TaskStatus>("idle");
  const [task, setTask] = useState<TaskResponse | null>(null);
  const [files, setFiles] = useState<FileUploadResponse[]>([]);
  const [error, setError] = useState<string>("");
  const pollingRef = useRef<number | null>(null);

  useEffect(() => {
    void createSession();

    return () => {
      if (pollingRef.current) {
        window.clearInterval(pollingRef.current);
      }
    };
  }, []);

  async function createSession() {
    try {
      const response = await fetch(`${API_BASE}/v1/sessions`, {
        method: "POST"
      });
      const data = (await response.json()) as { session_id: string };
      setSessionId(data.session_id);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "创建会话失败，请检查 API 是否已启动。"
      );
    }
  }

  async function handleFileUpload(fileList: FileList | null) {
    if (!fileList?.length) {
      return;
    }

    setError("");
    const nextFiles: FileUploadResponse[] = [];
    for (const file of Array.from(fileList)) {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch(`${API_BASE}/v1/files`, {
        method: "POST",
        body: formData
      });

      if (!response.ok) {
        const payload = (await response.json()) as { detail?: string };
        throw new Error(payload.detail ?? "文件上传失败。");
      }

      nextFiles.push((await response.json()) as FileUploadResponse);
    }
    setFiles((current) => [...current, ...nextFiles]);
  }

  async function submitMessage() {
    if (!draft.trim() || !sessionId) {
      return;
    }

    setError("");
    setStatus("queued");
    setMessages((current) => [...current, { role: "user", content: draft }]);

    const response = await fetch(`${API_BASE}/v1/sessions/${sessionId}/messages`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        content: draft,
        file_refs: files.map((file) => file.file_id)
      })
    });

    if (!response.ok) {
      const payload = (await response.json()) as { detail?: string };
      const message = payload.detail ?? "消息发送失败。";
      setError(message);
      setStatus("failed");
      return;
    }

    const payload = (await response.json()) as { task_id: string; status: TaskStatus };
    setDraft("");
    setStatus(payload.status);
    startPolling(payload.task_id);
  }

  function startPolling(taskId: string) {
    if (pollingRef.current) {
      window.clearInterval(pollingRef.current);
    }

    pollingRef.current = window.setInterval(async () => {
      const response = await fetch(`${API_BASE}/v1/tasks/${taskId}`);
      if (!response.ok) {
        setError("任务轮询失败。");
        setStatus("failed");
        return;
      }
      const nextTask = (await response.json()) as TaskResponse;
      setTask(nextTask);
      setStatus(nextTask.status);

      if (nextTask.status !== "running" && nextTask.status !== "queued") {
        setMessages((current) => {
          const last = current[current.length - 1];
          if (last?.role === "assistant" && last.content === nextTask.answer) {
            return current;
          }
          return [
            ...current,
            {
              role: "assistant",
              content:
                nextTask.answer ??
                nextTask.error ??
                "任务结束了，但我暂时没有组织出可读回答。"
            }
          ];
        });
        if (pollingRef.current) {
          window.clearInterval(pollingRef.current);
        }
      }
    }, 1000);
  }

  return (
    <main className="page-shell">
      <section className="hero">
        <div className="hero-card">
          <p className="eyebrow">Stats-R Agent / V1 Scaffold</p>
          <h1>把 R 分析流程做成一个能聊天、能跑代码、还能讲人话的工作台。</h1>
          <p>
            当前骨架已经接好了聊天、文件上传、方法推荐、证据检索、R
            代码生成与执行回传。你可以先用内置的 <code>mtcars</code>{" "}
            开测，也可以上传自己的 <code>csv/xlsx</code>。
          </p>
        </div>
      </section>

      <section className="workspace">
        <div className="panel chat-panel">
          <div className="chat-log">
            {messages.map((message, index) => (
              <article key={`${message.role}-${index}`} className={`bubble ${message.role}`}>
                <span className="bubble-label">
                  {message.role === "user" ? "你" : "Stats-R Agent"}
                </span>
                <div>{message.content}</div>
              </article>
            ))}
          </div>

          <div className="composer">
            <textarea
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="例如：请用 mtcars 做线性回归，并解释这个方法为什么适合。"
            />
            <div className="composer-row">
              <div className="file-row">
                <label className="upload-label">
                  上传 csv/xlsx
                  <input
                    type="file"
                    accept=".csv,.xlsx"
                    multiple
                    onChange={(event) => {
                      void handleFileUpload(event.target.files).catch((caughtError) => {
                        setError(
                          caughtError instanceof Error
                            ? caughtError.message
                            : "文件上传出了点岔子。"
                        );
                      });
                    }}
                  />
                </label>
                <button className="ghost" type="button" onClick={() => setFiles([])}>
                  清空文件
                </button>
              </div>

              <button className="primary" type="button" onClick={() => void submitMessage()}>
                发起分析
              </button>
            </div>
          </div>
        </div>

        <aside className="panel sidebar">
          <div className="card">
            <h3>任务状态</h3>
            <div className="pill-row">
              <StatusPill status={status} />
              {sessionId ? <span className="pill idle">会话 {sessionId.slice(0, 8)}</span> : null}
            </div>
            {error ? <p className="support-copy">{error}</p> : null}
          </div>

          <div className="card">
            <h3>已上传文件</h3>
            <div className="support-grid">
              {files.length === 0 ? (
                <p className="support-copy">暂时还没有文件，当前可直接测试 `mtcars`。</p>
              ) : (
                files.map((file) => (
                  <div key={file.file_id}>
                    <p className="method-name">{file.filename}</p>
                    <p className="support-copy">
                      {file.row_count_hint ?? "?"} 行，字段：
                      {file.schema.map((field) => field.name).join(" / ")}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="card">
            <h3>方法推荐</h3>
            {(task?.state.method_candidates ?? []).length === 0 ? (
              <p className="support-copy">提交问题后，这里会出现适合的方法与避坑提示。</p>
            ) : (
              task?.state.method_candidates?.map((candidate) => (
                <div className="method-item" key={candidate.name}>
                  <p className="method-name">{candidate.name}</p>
                  <p className="method-copy">{candidate.rationale}</p>
                  <p className="support-copy">不适合：{candidate.not_suitable_when}</p>
                </div>
              ))
            )}
          </div>

          <div className="card">
            <h3>证据卡片</h3>
            {(task?.state.retrieval_hits ?? []).length === 0 ? (
              <p className="support-copy">知识库命中片段会在这里展示，避免模型张口就来。</p>
            ) : (
              task?.state.retrieval_hits?.map((hit) => (
                <div className="evidence-item" key={`${hit.title}-${hit.section}`}>
                  <p className="evidence-title">
                    {hit.title} / {hit.section}
                  </p>
                  <p className="evidence-snippet">{hit.snippet}</p>
                </div>
              ))
            )}
          </div>

          <div className="card">
            <h3>R 代码</h3>
            <pre>{task?.state.r_code ?? "# 提交分析后，这里会显示生成的 R 代码"}</pre>
          </div>

          <div className="card">
            <h3>执行日志</h3>
            <pre>
              {task?.state.execution_result?.stdout ??
                "R Runner 返回的 stdout / stderr 会出现在这里。"}
              {task?.state.execution_result?.stderr
                ? `\n\n[stderr]\n${task.state.execution_result.stderr}`
                : ""}
            </pre>
          </div>
        </aside>
      </section>
    </main>
  );
}
