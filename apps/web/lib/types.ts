export type TaskStatus =
  | "idle"
  | "queued"
  | "running"
  | "needs_input"
  | "succeeded"
  | "failed";

export interface RetrievalHit {
  title: string;
  section: string;
  snippet: string;
  score: number;
}

export interface MethodCandidate {
  name: string;
  rationale: string;
  not_suitable_when: string;
}

export interface FileUploadResponse {
  file_id: string;
  filename: string;
  media_type: string;
  row_count_hint?: number | null;
  schema: Array<{
    name: string;
    sample_values: string[];
  }>;
}

export interface TaskResponse {
  task_id: string;
  session_id: string;
  status: Exclude<TaskStatus, "idle">;
  question: string;
  created_at: string;
  updated_at: string;
  answer?: string | null;
  error?: string | null;
  state: {
    retrieval_hits?: RetrievalHit[];
    method_candidates?: MethodCandidate[];
    r_code?: string;
    execution_result?: {
      stdout?: string;
      stderr?: string;
      metrics?: Record<string, string | number>;
      tables?: Array<{
        name: string;
        columns: string[];
        rows: Array<Record<string, string | number>>;
      }>;
    };
  };
}

