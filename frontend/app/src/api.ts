// Panggilan ke server Clipper Hebat (backend/clipper/server/app.py). Semua di laptop ini sendiri.

export interface ProjectSummary {
  id: string;
  name: string;
  created: number;
  source_url: string;
  source_file: string;
  width: number;
  height: number;
  fps: number;
  duration: number;
  has_audio: boolean;
  has_transcript: boolean;
  source_exists: boolean;
  clips: number;
  rendered: number;
}

export interface ClipRender {
  file: string;
  url: string;
  updated: number;
  size: number;
  duration?: number | null;
  teaser_seconds?: number | null;
  encoder?: string | null;
  width?: number | null;
  height?: number | null;
  reframe?: string | null; // mis. "stack+switch" (mode kamera yang dipakai)
  shots?: number | null;    // jumlah bagian (teaser + klip utama)
  trims?: unknown;
  warnings?: string[] | null;
  loudness?: unknown;
}

export interface Clip {
  id: string;
  start: number;
  end: number;
  title: string;
  hook: string;
  score: number;
  reason: string;
  caption: string;
  hashtags: string[];
  source: string;
  teaser: [number, number][];
  hook_text: string;
  hook_type: string;
  hook_score: number;
  hook_note: string;
  render: ClipRender | null;
}

export interface ProjectDetail extends ProjectSummary {
  candidates: Clip[];
}

export interface Word { start: number; end: number; text: string }
export interface Segment { start: number; end: number; text: string; words: Word[] }
export interface Transcript { language: string; duration: number; segments: Segment[] }

export type JobStatus = "queued" | "running" | "done" | "failed" | "cancelled" | "interrupted";

export interface Job {
  id: string;
  kind: string;
  title: string;
  project_id: string;
  params: Record<string, unknown>;
  status: JobStatus;
  created: number;
  started: number | null;
  finished: number | null;
  error: string;
  result: Record<string, unknown>;
  progress: number | null;
  approx: boolean;
  step: string;
  elapsed: number | null;
  remaining: number | null;
  finish_at: string | null;
  text: string;
}

export interface RequestCheck {
  requests: { start: number; end: number; duration: number; title: string; name: string; line: number; notes: string[] }[];
  warnings: string[];
}

export type Settings = Record<string, any>; // bentuknya mengikuti clipper/config.py (Settings)

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Server Clipper Hebat tidak menjawab. Pastikan jendela buka-clipper masih terbuka.");
  }
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    let msg = data?.detail ?? `Gagal (${res.status})`;
    if (Array.isArray(msg)) msg = msg.map((d: any) => d.msg ?? String(d)).join("; ");
    throw new ApiError(res.status, String(msg));
  }
  return data as T;
}

const P = (pid: string) => `/api/projects/${encodeURIComponent(pid)}`;

export const api = {
  projects: () => call<ProjectSummary[]>("GET", "/api/projects"),
  project: (pid: string) => call<ProjectDetail>("GET", P(pid)),
  transcript: (pid: string) => call<Transcript>("GET", `${P(pid)}/transcript`),
  sourceUrl: (p: { id: string; source_file: string }) => `${P(p.id)}/files/${p.source_file || "source.mp4"}`,
  newProject: (source: string, name = "") => call<Job>("POST", "/api/projects", { source, name, transcribe: true }),
  pickFile: () => call<{ path: string }>("POST", "/api/system/pick-file", {}),
  openFolder: (pid: string) => call<{ opened: string }>("POST", `${P(pid)}/open-folder`),
  editClip: (pid: string, cid: string, patch: Partial<Clip>) => call<Clip>("PATCH", `${P(pid)}/clips/${cid}`, patch),
  removeClip: (pid: string, cid: string) => call<{ removed: string }>("DELETE", `${P(pid)}/clips/${cid}`),
  transcribe: (pid: string) => call<Job>("POST", `${P(pid)}/transcribe`),
  select: (pid: string, body: { mode: "auto" | "guided"; hint?: string; start?: string; end?: string }) =>
    call<Job>("POST", `${P(pid)}/select`, body),
  manual: (pid: string, start: string, end: string) => call<Job>("POST", `${P(pid)}/manual`, { start, end }),
  requests: (pid: string, text: string) => call<Job>("POST", `${P(pid)}/requests`, { text }),
  checkRequests: (text: string, duration?: number) => call<RequestCheck>("POST", "/api/requests/check", { text, duration }),
  render: (pid: string, clips: string[] = []) => call<Job>("POST", `${P(pid)}/render`, { clips }),
  jobs: () => call<Job[]>("GET", "/api/jobs"),
  cancelJob: (id: string) => call<Job>("POST", `/api/jobs/${id}/cancel`),
  retryJob: (id: string) => call<Job>("POST", `/api/jobs/${id}/retry`),
  settings: () => call<Settings>("GET", "/api/settings"),
  saveSettings: (patch: Settings) => call<Settings>("PATCH", "/api/settings", patch),
};
