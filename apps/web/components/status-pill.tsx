import { TaskStatus } from "@/lib/types";

const LABELS: Record<TaskStatus, string> = {
  idle: "待命",
  queued: "排队中",
  running: "分析中",
  needs_input: "等你补信息",
  succeeded: "已完成",
  failed: "翻车了"
};

export function StatusPill({ status }: { status: TaskStatus }) {
  return <span className={`pill ${status}`}>{LABELS[status]}</span>;
}

