// Panggilan ke server Clipper Hebat (backend/clipper/server/app.py). Semua di laptop ini sendiri.
import { getLang, t } from "./i18n";

export interface ProjectSummary {
  id: string;
  name: string;
  preset?: string; // preset gaya video proyek ini ("" = pengaturan umum), issue #72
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
  music_credit?: string | null; // lagu CC BY: baris kredit untuk caption (#116)
  loudness?: unknown;
  version?: number | null; // versi render yang sedang dipakai (issue #35)
  parts?: RenderPart[] | null; // bagian kamera render ini (issue #37)
}

// kamera per bagian (issue #37); "center" hanya hasil (tanpa wajah), tidak bisa dipilih
export type CameraMode = "auto" | "track" | "switch" | "stack" | "fit";
export interface RenderPart { kind: "teaser" | "main"; start: number; end: number; mode: string; choice: CameraMode; note: string }
export interface CameraChoice { kind: "teaser" | "main"; start: number; end: number; mode: CameraMode }

// kode ringkasan perubahan dibanding versi sebelumnya (clipper/versions.py)
export type VersionChange = "first" | "same" | "range" | "title" | "teaser" | "camera" | "look" | "music";

export interface ClipVersion {
  version: number;
  file: string;
  url: string;
  rendered: number; // epoch detik
  size: number;
  duration?: number | null;
  changes: VersionChange[];
  active: boolean;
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
  camera: CameraChoice[]; // kosong = semua otomatis
  music?: string; // musik latar: "" otomatis (bergiliran), "none" tanpa, atau id lagu
  render: ClipRender | null;
  versions: ClipVersion[]; // terbaru dulu; kosong = belum dirender
}

export interface Preset { id: string; name: string; description: string; builtin: boolean; hook: Record<string, any>; subtitle: Record<string, any> }
export interface PresetList { presets: Preset[]; active: string }

// musik latar (issue #111)
export interface MusicTrack { id: string; name: string; builtin: boolean; duration: number; author: string; source: string; license: string; mood: string; in_rotation: boolean }
export interface MusicSettings { enabled: boolean; volume: number; ducking: boolean; start: "all" | "main"; tracks: string[] }
export interface OnlineMusic { id: string; title: string; creator: string; license: string; duration: number; source: string; page: string; preview: string; isrc: boolean }
export interface MusicLibrary { tracks: MusicTrack[]; settings: MusicSettings; auto?: Record<string, { id: string; name: string } | null> }

export interface ProjectDetail extends ProjectSummary {
  candidates: Clip[];
}

export interface Word { start: number; end: number; text: string; prob?: number; orig?: string }
export interface Segment { start: number; end: number; text: string; words: Word[] }
export interface Transcript { language: string; duration: number; segments: Segment[]; rev: string; doubt_below: number }
export type WordEdit = [number, string]; // [indeks kata di seluruh transkrip, teks baru]; "" = buang kata

/** Usulan AI untuk satu tempat (lihat clipper/transcribe/correct.py suggest_fixes). */
export interface Suggestion {
  id: number; line: number; start: number; i: number; n: number;
  wrong: string; right: string; reason: string; context: string; edits: WordEdit[];
}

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

export interface SettingChange { section: string; key: string; current: unknown; recommended: unknown }
export interface WhisperTrial { model: string; device: string; compute: string; ok: boolean; error?: string; speed?: number; run_s?: number; audio_s?: number; load_s?: number }
export interface RenderTrial { encoder: string; ok: boolean; error?: string; seconds?: number; speed?: number }
export interface SystemResult {
  when: number;
  duration_s: number;
  scan: Record<string, any>; // bentuknya mengikuti clipper/sysbench.py scan()
  sample: "project" | "tts" | null;
  whisper: WhisperTrial[];
  render: RenderTrial[];
  recommended: Record<string, Record<string, unknown>>;
  issues: string[];
  applied: SettingChange[];
}
export interface HardwareChange { what: "cpu" | "gpu" | "ram"; before: string; now: string }
export interface SystemStatus { result: SystemResult | null; changes: SettingChange[]; job: Job | null; auto_start: boolean; notes: string; hardware_changed: HardwareChange[] }
export interface GalleryItem { engine: "ass" | "remotion"; template: string; ready: boolean; image: string; video: string }
export interface Gallery { key: string; aspect: string; has_project: boolean; remotion_available: boolean; items: GalleryItem[]; job: Job | null }
export interface TitleCard { name: string; image: string; video: string }
export interface TitleGallery { has_project: boolean; aspect: string; style: TitleCard[]; in: TitleCard[]; out: TitleCard[] }
export interface FontInfo { name: string; family: string; file: string; kind: string; license: string }
export interface RemotionStatus { installed: boolean; node: string | null; node_version: string | null; needs_update: boolean; project: boolean; job: Job | null; last: Job | null }
export interface YtdlpStatus { version: string | null; job: Job | null; last: Job | null }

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
    // server menulis pesan galat dalam bahasa tampilan yang dipilih
    const headers: Record<string, string> = { "X-Clipper-Lang": getLang() };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    res = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, t("Server Clipper Hebat tidak menjawab. Pastikan jendela buka-clipper masih terbuka.",
      "The Clipper Hebat server is not responding. Make sure the buka-clipper window is still open."));
  }
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    let msg = data?.detail ?? `${t("Gagal", "Failed")} (${res.status})`;
    if (Array.isArray(msg)) msg = msg.map((d: any) => d.msg ?? String(d)).join("; ");
    throw new ApiError(res.status, String(msg));
  }
  return data as T;
}

export interface UsageTotal {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  audio_seconds: number;
  usd: number;
  idr: number;
  unpriced: number;
}

export interface UsageCall {
  time: string;
  project: string;
  kind: string;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  audio_seconds: number;
  seconds: number;
  usd: number | null;
  rate: number;
  rate_date: string | null;
  idr: number | null;
  ok: boolean;
}

export interface ExchangeRate {
  rate: number;
  date: string | null;    // tanggal kurs menurut sumbernya
  fetched: string | null; // tanggal app mengambilnya
  source: string;         // "default" = perkiraan bawaan app
  error?: boolean;        // gagal mengambil (offline); kurs lama tetap
}

export interface PriceRow {
  model: string;
  input?: number;  // USD per 1 juta token
  output?: number;
  minute?: number; // USD per menit audio (transkripsi)
  changed: boolean;
  builtin: boolean;
}

export interface UsageReport {
  month: string;
  total: UsageTotal;
  months: (UsageTotal & { month: string })[];
  projects: (UsageTotal & { project: string })[];
  kinds: (UsageTotal & { kind: string })[];
  calls: UsageCall[];
  rate: ExchangeRate;
  prices: PriceRow[];
  project_names: Record<string, string>;
  models: { llm: string; provider: string };
}

export interface Release {
  tag: string;         // vX.Y.Z atau vX.Y.Z-beta.N
  name: string;
  beta: boolean;       // pre-release: hanya di saluran beta
  notes: string;       // "Apa yang baru" (teks rilis GitHub)
  date: string;        // YYYY-MM-DD
  installed?: boolean;
  newer?: boolean;
}

export interface UpdateStatus {
  current: { mode: "git" | "zip"; version: string | null; exact: boolean; branch: string | null; dirty: boolean; commit: string | null };
  channel: "stable" | "beta";
  releases: Release[];
  update: Release | null;    // versi baru di saluran ini
  notify: boolean;           // versi baru ini belum pernah diberitahukan (sekali per versi, #42)
  previous: Release | null;  // untuk "Kembali ke versi sebelumnya"
  checked: string | null;
  check_error: string | null;
  blocked: string[];         // "dirty" | "no_uv"
  last: { from: string | null; to: string; ok: boolean; error: string | null; time: string; libraries: boolean } | null;
  busy: number;              // pekerjaan antrian yang belum selesai
  can_restart: boolean;      // server dijalankan lewat buka-clipper (bisa menutup dirinya untuk update)
}

const P = (pid: string) => `/api/projects/${encodeURIComponent(pid)}`;

/** Hasil "Laporkan masalah" (clipper/report.py): zip di data/laporan/. */
export interface ReportInfo { name: string; size: number; files: string[]; project: string; folder: string; created: number }

export type DataLocationInfo = {
  path: string; source: "env" | "pointer" | "default"; builtin: string; is_builtin: boolean;
  bytes: number; files: number; free: number | null; can_restart: boolean; busy: number;
};
export type DataCheck = {
  dest: string; problems: string[]; messages: string[]; bytes: number; free: number | null; same_drive: boolean;
  reset?: boolean; path?: string;
};

export const api = {
  projects: () => call<ProjectSummary[]>("GET", "/api/projects"),
  project: (pid: string) => call<ProjectDetail>("GET", P(pid)),
  transcript: (pid: string) => call<Transcript>("GET", `${P(pid)}/transcript`),
  sourceUrl: (p: { id: string; source_file: string }) => `${P(p.id)}/files/${p.source_file || "source.mp4"}`,
  newProject: (source: string, name = "") => call<Job>("POST", "/api/projects", { source, name, transcribe: true }),
  pickFile: () => call<{ path: string }>("POST", "/api/system/pick-file", {}),
  openFolder: (pid: string) => call<{ opened: string }>("POST", `${P(pid)}/open-folder`),
  editClip: (pid: string, cid: string, patch: Partial<Clip>) => call<Clip>("PATCH", `${P(pid)}/clips/${cid}`, patch),
  removeInfo: (pid: string) => call<{ bytes: number; rendered: number; folder: string; archive: string; busy: boolean }>("GET", `${P(pid)}/remove-info`),
  setProjectPreset: (pid: string, preset: string) => call<ProjectSummary>("PUT", `${P(pid)}/preset`, { preset }),
  presets: () => call<PresetList>("GET", "/api/presets"),
  savePreset: (name: string) => call<PresetList>("POST", "/api/presets", { name }),
  deletePreset: (id: string) => call<PresetList>("DELETE", `/api/presets/${encodeURIComponent(id)}`),
  applyPreset: (id: string) => call<PresetList & { settings: Settings }>("POST", `/api/presets/${encodeURIComponent(id)}/apply`),
  removeProject: (pid: string, files: boolean) => call<{ mode: "list" | "files"; bytes: number; rendered: number; moved_to: string }>("DELETE", `${P(pid)}?files=${files}`),
  removeClip: (pid: string, cid: string) => call<{ removed: string }>("DELETE", `${P(pid)}/clips/${cid}`),
  transcribe: (pid: string) => call<Job>("POST", `${P(pid)}/transcribe`),
  editWords: (pid: string, rev: string, edits: WordEdit[]) =>
    call<Transcript & { changed: number }>("POST", `${P(pid)}/transcript/edits`, { rev, edits }),
  replaceAll: (pid: string, rev: string, find: string, replace: string) =>
    call<Transcript & { replaced: number }>("POST", `${P(pid)}/transcript/replace`, { rev, find, replace }),
  suggestFixes: (pid: string) => call<Job>("POST", `${P(pid)}/transcript/suggest`),
  select: (pid: string, body: { mode: "auto" | "guided"; hint?: string; start?: string; end?: string }) =>
    call<Job>("POST", `${P(pid)}/select`, body),
  manual: (pid: string, start: string, end: string) => call<Job>("POST", `${P(pid)}/manual`, { start, end }),
  requests: (pid: string, text: string) => call<Job>("POST", `${P(pid)}/requests`, { text }),
  checkRequests: (text: string, duration?: number) => call<RequestCheck>("POST", "/api/requests/check", { text, duration }),
  snap: (pid: string, start: number, end: number, kind: "clip" | "teaser" = "clip", edge: "start" | "end" | "both" = "both") =>
    call<{ start: number; end: number }>("POST", `${P(pid)}/snap`, { start, end, kind, edge }),
  waveform: (pid: string, start: number, end: number) =>
    call<{ start: number; step: number; peaks: number[] }>("GET", `${P(pid)}/waveform?start=${start.toFixed(2)}&end=${end.toFixed(2)}`),
  rehook: (pid: string, clip: string, title = false) => call<Job>("POST", `${P(pid)}/clips/${clip}/rehook`, { title }),
  render: (pid: string, clips: string[] = []) => call<Job>("POST", `${P(pid)}/render`, { clips }),
  useVersion: (pid: string, clip: string, n: number, deleteOthers = false) =>
    call<{ clip: Clip; removed: number[] }>("POST", `${P(pid)}/clips/${clip}/versions/${n}/use`, { delete_others: deleteOthers }),
  jobs: () => call<Job[]>("GET", "/api/jobs"),
  cancelJob: (id: string) => call<Job>("POST", `/api/jobs/${id}/cancel`),
  retryJob: (id: string) => call<Job>("POST", `/api/jobs/${id}/retry`),
  settings: () => call<Settings>("GET", "/api/settings"),
  saveSettings: (patch: Settings) => call<Settings>("PATCH", "/api/settings", patch),
  music: (project = "") => call<MusicLibrary>("GET", `/api/music${project ? `?project=${encodeURIComponent(project)}` : ""}`),
  pickMusic: () => call<MusicLibrary & { picked: boolean; track?: MusicTrack }>("POST", "/api/music/pick"),
  deleteMusic: (id: string) => call<MusicLibrary>("DELETE", `/api/music?id=${encodeURIComponent(id)}`),
  searchMusic: (q: string, page = 1, full = false) =>
    call<{ page: number; pages: number; total: number; results: OnlineMusic[] }>("GET", `/api/music/online?q=${encodeURIComponent(q)}&page=${page}&full=${full}`),
  addOnlineMusic: (id: string, project = "") => call<MusicLibrary & { picked: boolean; track?: MusicTrack }>("POST", "/api/music/online", { id, project }),
  musicUrl: (id: string) => `/api/music/file?id=${encodeURIComponent(id)}`,
  pickLogo: () => call<{ picked: boolean; settings: Settings }>("POST", "/api/brand/logo/pick"),
  deleteLogo: () => call<Settings>("DELETE", "/api/brand/logo"),
  previewVideo: () => call<{ url: string }>("POST", "/api/preview/look-video"),
  logoUrl: (v: string | number) => `/api/brand/logo?v=${encodeURIComponent(String(v))}`,
  system: () => call<SystemStatus>("GET", "/api/system"),
  startBenchmark: (apply = false) => call<Job>("POST", "/api/system/benchmark", { apply }),
  hardwareOk: () => call<{ ok: boolean }>("POST", "/api/system/hardware-ok"),
  ytdlp: () => call<YtdlpStatus>("GET", "/api/system/ytdlp"),
  updateYtdlp: () => call<Job>("POST", "/api/system/ytdlp", {}),
  gallery: () => call<Gallery>("GET", "/api/gallery"),
  titleGallery: () => call<TitleGallery>("GET", "/api/gallery/title"),
  makeRemotionGallery: () => call<Job>("POST", "/api/gallery/remotion", {}),
  fonts: () => call<{ fonts: FontInfo[] }>("GET", "/api/fonts"),
  remotion: () => call<RemotionStatus>("GET", "/api/system/remotion"),
  setupRemotion: () => call<Job>("POST", "/api/system/remotion", {}),
  makeReport: (body: { description: string; project_id: string; job_id: string; include_transcript: boolean }) =>
    call<ReportInfo>("POST", "/api/report", body),
  revealReport: (name: string) => call<{ ok: boolean }>("POST", `/api/report/${encodeURIComponent(name)}/reveal`),
  reportUrl: (name: string) => `/api/report/${encodeURIComponent(name)}`,
  openGithubReport: () => call<{ url: string }>("POST", "/api/report-github"),
  notifyTest: (ok: boolean) => call<{ popup: boolean; sound: boolean; error: string }>("POST", "/api/system/notify-test", { ok }),
  usage: (month = "") => call<UsageReport>("GET", `/api/usage?month=${encodeURIComponent(month)}`),
  usageCsvUrl: (month = "") => `/api/usage.csv?month=${encodeURIComponent(month)}`,
  health: () => call<{ app: string; version: string; release: string | null; window: boolean }>("GET", "/api/health"),
  dataLocation: () => call<DataLocationInfo>("GET", "/api/data/location"),
  dataPick: () => call<{ path: string; dest: string }>("POST", "/api/data/location/pick", {}),
  dataCheck: (body: { path?: string; reset?: boolean }) => call<DataCheck>("POST", "/api/data/location/check", body),
  dataMove: (body: { path?: string; reset?: boolean }) => call<{ dest: string; bytes: number; same_drive: boolean }>("POST", "/api/data/move", body),
  windowClose: (action: "background" | "quit") => call<{ ok: boolean }>("POST", "/api/window/close", { action }),
  updateStatus: (refresh = false, auto = false) => call<UpdateStatus>("GET", `/api/update${refresh ? "?refresh=true" : auto ? "?auto=true" : ""}`),
  updateNotified: (tag: string) => call<{ ok: boolean }>("POST", "/api/update/notified", { tag }),
  updateApply: (tag: string) => call<{ tag: string; from: string | null }>("POST", "/api/update/apply", { tag }),
  refreshRate: () => call<ExchangeRate>("POST", "/api/usage/rate"),
  applyBenchmark: () => call<{ applied: SettingChange[]; settings: Settings }>("POST", "/api/system/apply"),
};
