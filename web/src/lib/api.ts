import { getToken } from "./session";

/** An answer the API refused. `status` is what to branch on, never the text. */
export class ApiError extends Error {
  // Declared rather than a constructor parameter property: the tsconfig sets
  // erasableSyntaxOnly, which rules that shorthand out.
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }

  /** 404 on an artifact means "not generated yet", which is not a failure. */
  get isMissing(): boolean {
    return this.status === 404;
  }

  get isUnauthorized(): boolean {
    return this.status === 401 || this.status === 403;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  // FormData sets its own multipart boundary, so only JSON is declared here.
  if (init.body && typeof init.body === "string") {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch {
    // fetch only rejects when the request never arrived.
    throw new ApiError(0, "Cannot reach the API. Is the server running?");
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  const body = text ? safeParse(text) : null;

  if (!response.ok) {
    // Every handler answers {"detail": "<sentence>"}; fall back to the status
    // so an unexpected shape still says something useful.
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `The request failed (${response.status}).`;
    throw new ApiError(response.status, detail);
  }
  return body as T;
}

function safeParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function json(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

function upload(file: File): RequestInit {
  const form = new FormData();
  form.append("file", file);
  return { method: "POST", body: form };
}

// --- what the API answers with -------------------------------------------

export type SourceType =
  | "pdf"
  | "image"
  | "audio"
  | "video"
  | "text"
  | "docx"
  | "pptx"
  | "web";

export interface NewWorkspace {
  id: string;
  name: string;
  created_at: string;
  access_token: string;
}

export interface WorkspaceDetails {
  id: string;
  name: string;
  created_at: string;
  suggested_questions: string[];
}

export interface Source {
  id: string;
  filename: string;
  source_type: SourceType;
  created_at: string;
}

export interface SourceReference {
  source_id: string;
  filename: string;
  chunk_id: string;
  text: string;
  start_time?: number | null;
  end_time?: number | null;
}

export interface RagAnswer {
  answer: string;
  sources: SourceReference[];
}

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  sources: SourceReference[];
  created_at: string;
}

export interface Attachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
}

export type ArtifactType = "quiz" | "mind_map";
export type Difficulty = "beginner" | "intermediate" | "advanced";

export interface Outcome {
  artifact_id: string | null;
  error: string | null;
}

export interface Artifact<T> {
  id: string;
  title: string;
  created_at: string;
  content: T;
}

export interface QuizQuestion {
  question: string;
  options: string[];
  /** Copied verbatim from one of `options`, so grading is a string match. */
  correct_answer: string;
  explanation: string;
  source_ids: string[];
}

export interface QuizContent {
  title: string;
  questions: QuizQuestion[];
}

export interface MindMapContent {
  mermaid: string;
}

// --- the calls ------------------------------------------------------------

export const api = {
  health: () => request<{ status: string }>("/health"),

  createWorkspace: (name: string) =>
    request<NewWorkspace>("/workspaces", json({ name })),
  currentWorkspace: () => request<WorkspaceDetails>("/workspaces/current"),
  renameWorkspace: (name: string) =>
    request<WorkspaceDetails>("/workspaces/current", {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),

  listSources: () => request<Source[]>("/sources"),
  uploadSource: (file: File) =>
    request<Source>("/sources/upload", upload(file)),
  addUrl: (url: string) => request<Source>("/sources/url", json({ url })),

  ask: (question: string) => request<RagAnswer>("/chat", json({ question })),
  chatHistory: () => request<{ messages: ChatMessage[] }>("/chat/history"),

  generate: (body: {
    artifact_types: ArtifactType[];
    difficulty: Difficulty;
    question_count: number;
  }) => request<{ results: Record<string, Outcome> }>("/generate", json(body)),

  quiz: () => request<Artifact<QuizContent>>("/quiz"),
  mindMap: () => request<Artifact<MindMapContent>>("/mind-map"),

  listAttachments: () => request<Attachment[]>("/attachments"),
  uploadAttachment: (file: File) =>
    request<Attachment>("/attachments", upload(file)),
  deleteAttachment: (id: string) =>
    request<void>(`/attachments/${id}`, { method: "DELETE" }),
  downloadAttachment: (id: string) =>
    request<{ url: string; expires_in: number }>(`/attachments/${id}/download`),
};
