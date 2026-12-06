"""Server web app Clipper Hebat (FastAPI). Hanya untuk laptop ini sendiri: 127.0.0.1, tanpa login.

Semua langkah berat (video baru, transkripsi, AI, render) masuk antrian satu per satu (jobs.py);
API mengembalikan pekerjaan itu dan web app menanyakan progresnya lewat /api/jobs.
Proyek lama (data/projects/<id>/) langsung terbuka tanpa diproses ulang.
"""
from __future__ import annotations

import json
import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from ..config import Settings, default_data_dir
from ..pipeline import Project
from ..select.sentences import parse_time
from .. import datalocation, datamove, notify, project_remove, report, sysbench, updater, usage
from . import system
from .handlers import make_handlers
from .i18n import parse_lang, reset_lang, set_lang, tr
from .jobs import JobQueue

APP_NAME = "Clipper Hebat"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# teaser [] = tanpa teaser; start/end/teaser diperiksa clipper.editor (teaser tidak boleh dari dalam klip)
EDITABLE_CLIP_FIELDS = {"title", "hook", "caption", "hashtags", "teaser", "start", "end", "camera", "music"}
WAVEFORM_MAX = 600.0  # detik; timeline editor hanya butuh klip +-15 dtk
STATIC_DIR = Path(__file__).parent / "static"  # hasil build frontend/app (npm run build)
LOGO_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


# --- bentuk permintaan --------------------------------------------------------------------------------
Seconds = float | str  # 754.2 atau "12:34" / "00:12:34"


def _sec(v: Seconds | None) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return parse_time(v)
    except ValueError:
        raise HTTPException(422, tr(f"Format waktu tidak dikenal: {v!r} (contoh 12:34 atau 00:12:34)",
                                   f"Unknown time format: {v!r} (e.g. 12:34 or 00:12:34)"))


class ImportBody(BaseModel):
    source: str = Field(description="Path file video di laptop ini, atau link YouTube")
    name: str = ""
    transcribe: bool = True


class SelectBody(BaseModel):
    mode: Literal["auto", "guided"] = "auto"
    hint: str = ""
    start: Seconds | None = None
    end: Seconds | None = None


class ManualBody(BaseModel):
    start: Seconds
    end: Seconds


class RequestsBody(BaseModel):
    text: str


class CheckRequestsBody(BaseModel):
    text: str
    duration: float | None = None


class WordEditsBody(BaseModel):
    rev: str = Field(description="rev transkrip yang dilihat pengguna (dari GET transcript)")
    edits: list[tuple[int, str]] = Field(description="[[indeks_kata, teks_baru], ...]; teks kosong = buang kata")


class ReplaceBody(BaseModel):
    rev: str
    find: str
    replace: str
    exact_case: bool = False


class PickBody(BaseModel):
    initial_dir: str = ""


class BenchmarkBody(BaseModel):
    # True = langsung terapkan pengaturan pilihan benchmark (dipakai saat app pertama dibuka)
    apply: bool = False


class NotifyTestBody(BaseModel):
    ok: bool = True  # True = contoh "selesai", False = contoh "gagal"


class UpdateApplyBody(BaseModel):
    tag: str  # rilis yang dipasang (lebih baru = update, lebih lama = kembali ke versi itu)


class DataMoveBody(BaseModel):
    path: str = ""  # folder pilihan pengguna (subfolder "Clipper Hebat data" ditambahkan)
    reset: bool = False  # kembali ke folder data bawaan (<folder app>/data)


class WindowCloseBody(BaseModel):
    action: Literal["background", "quit"]  # lanjut di latar (tray) / hentikan pekerjaan & tutup


class ReportBody(BaseModel):
    description: str = ""
    project_id: str = ""  # kosong = tanpa data proyek (atau proyek dari job_id)
    job_id: str = ""  # pekerjaan antrian yang gagal, bila laporan dibuat dari situ
    include_transcript: bool = False  # transkrip + subtitle berisi ucapan di video: hanya bila dipilih


class UseVersionBody(BaseModel):
    delete_others: bool = False  # "Pakai ini, hapus versi lain"


class SnapBody(BaseModel):
    start: float
    end: float
    kind: Literal["clip", "teaser"] = "clip"
    edge: Literal["start", "end", "both"] = "both"


class RehookBody(BaseModel):
    title: bool = False  # True = judul di video ikut dibuat ulang


class RenderBody(BaseModel):
    clips: list[str] = Field(default_factory=list, description="Kosong = semua klip")


# --- bantuan ------------------------------------------------------------------------------------------
def _mask(key: str) -> dict:
    return {"set": bool(key), "hint": f"...{key[-4:]}" if len(key) >= 8 else ""}


def _deep_merge(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _project_summary(p: Project) -> dict:
    clips_dir = p.clips_dir
    return {
        **p.info.model_dump(),
        "has_transcript": (p.path / "transcript.json").exists(),
        "source_exists": p.source.exists(),
        "clips": len(p.load_candidates()),
        "rendered": len(list(clips_dir.glob("*.mp4"))) if clips_dir.exists() else 0,
    }


def _reframe_parts(p: Project, cid: str) -> list[dict]:
    """Bagian kamera dari render lama yang belum mencatat `parts` di clips/<klip>.json (sebelum #37):
    diambil dari clips/<klip>.reframe.json render terakhir."""
    path = p.clips_dir / f"{cid}.reframe.json"
    try:
        parts = json.loads(path.read_text(encoding="utf-8")).get("parts") or []
    except (OSError, ValueError):
        return []
    return [{"kind": x.get("kind", "main"), "start": round(x.get("start", 0.0), 2), "end": round(x.get("end", 0.0), 2),
             "mode": x.get("mode", ""), "choice": x.get("choice", "auto"), "note": x.get("note", "")} for x in parts]


def _clip_view(p: Project, clip) -> dict:
    from .. import versions

    d = clip.model_dump()
    meta_path = p.clips_dir / f"{clip.id}.json"
    video = p.clips_dir / f"{clip.id}.mp4"
    d["render"] = None
    if video.exists():
        meta = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except ValueError:
                meta = {}
        d["render"] = {
            "file": f"clips/{video.name}",
            "url": f"/api/projects/{p.info.id}/files/clips/{video.name}",
            "updated": video.stat().st_mtime,
            "size": video.stat().st_size,
            **{k: meta.get(k) for k in ("duration", "teaser_seconds", "encoder", "width", "height",
                                        "reframe", "shots", "trims", "warnings", "loudness",
                                        "music_credit")},
            "version": versions.active(p.clips_dir, clip.id),
            "parts": meta.get("parts") or _reframe_parts(p, clip.id),
        }
    d["versions"] = [v | {"url": f"/api/projects/{p.info.id}/files/{v['file']}"}
                     for v in versions.list_versions(p.clips_dir, clip.id)]
    return d


# --- aplikasi -----------------------------------------------------------------------------------------
def create_app(data_dir: Path | None = None, queue: JobQueue | None = None) -> FastAPI:
    data = Path(data_dir) if data_dir else default_data_dir()
    jobs = queue or JobQueue(data / "jobs.json", make_handlers(data))
    if jobs.on_finish is None:  # notifikasi Windows + bunyi saat pekerjaan selesai/gagal
        jobs.on_finish = lambda job: notify.job_finished(job, Settings.load(data))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        jobs.stop()

    usage.refresh_rate_later(data)  # kurs USD->Rp hari ini, di belakang layar (gagal = kurs terakhir)
    try:
        if Settings.load(data).update.auto_check:
            updater.refresh_later(data)  # rilis baru di GitHub (juga tiap halaman app dibuka, #42)
    except Exception:  # noqa: BLE001 - pengaturan rusak tidak boleh mencegah app terbuka
        pass

    app = FastAPI(title=APP_NAME, version="0.2.0", lifespan=lifespan)
    app.state.data_dir, app.state.jobs = data, jobs
    # folder app yang diperbarui, dan cara menghentikan server untuk update (diisi `clipper serve`)
    app.state.app_root, app.state.request_exit = updater.APP_ROOT, None
    app.state.window = None  # jendela app (`clipper app`, clipper/desktop.py); None = server saja
    app.state.hardware = None  # ciri hardware, dibaca sekali saat pertama dibutuhkan (issue #41)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        """Hanya laptop ini: tolak Host/Origin selain localhost (melindungi dari situs lain yang mencoba
        memanggil server ini lewat browser, mis. DNS rebinding atau formulir tersembunyi)."""
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        origin = request.headers.get("origin")
        if host not in LOCAL_HOSTS or (origin and urlsplit(origin).hostname not in LOCAL_HOSTS):
            return JSONResponse({"detail": "Hanya bisa dibuka dari laptop ini. / Only available on this laptop."},
                                status_code=403)
        token = set_lang(parse_lang(request.headers.get("x-clipper-lang")))  # bahasa pesan galat
        try:
            return await call_next(request)
        finally:
            reset_lang(token)

    def open_project(pid: str) -> Project:
        if not re.fullmatch(r"[\w.-]+", pid):
            raise HTTPException(404, tr("Proyek tidak ditemukan.", "Project not found."))
        try:
            return Project.open(pid, data)
        except FileNotFoundError:
            raise HTTPException(404, tr("Proyek tidak ditemukan.", "Project not found."))

    def need_transcript(p: Project) -> None:
        if not (p.path / "transcript.json").exists():
            raise HTTPException(409, tr("Proyek ini belum punya transkrip. Jalankan transkripsi dulu.",
                                        "This project has no transcript yet. Run the transcription first."))

    def queued(job) -> JSONResponse:
        return JSONResponse(job.view(), status_code=202)

    # --- umum --------------------------------------------------------------------------------------
    @app.get("/api/health")
    def health() -> dict:
        return {"app": APP_NAME, "version": app.version, "data_dir": str(data),
                "release": updater.current_version(app.state.app_root)["version"],
                "window": app.state.window is not None}

    # --- jendela app (issue #86) -------------------------------------------------------------------
    def window_control():
        if app.state.window is None:
            raise HTTPException(409, tr("App ini dibuka tanpa jendela app (cara lama).",
                                        "This app was opened without the app window (old way)."))
        return app.state.window

    @app.post("/api/window/show")
    def window_show() -> dict:
        """App dibuka lagi saat sudah berjalan: munculkan jendela yang ada (juga dari tray)."""
        window_control().show()
        return {"ok": True}

    @app.post("/api/window/close")
    def window_close(body: WindowCloseBody) -> dict:
        """Jawaban pertanyaan saat jendela ditutup padahal antrian masih bekerja."""
        import threading

        control = window_control()
        if body.action == "background":
            control.hide()
        else:  # setelah jawaban ini terkirim: batalkan pekerjaan, tunggu sebentar, tutup
            threading.Thread(target=control.quit, daemon=True).start()
        return {"ok": True}

    # --- proyek ------------------------------------------------------------------------------------
    @app.get("/api/projects")
    def list_projects() -> list[dict]:
        found = sorted((data / "projects").glob("*/project.json"), reverse=True)
        out = []
        for f in found:
            try:
                out.append(_project_summary(Project(f.parent)))
            except ValueError:
                continue  # project.json rusak: lewati, jangan gagalkan seluruh daftar
        return out

    @app.post("/api/projects", status_code=202)
    def new_project(body: ImportBody):
        src = body.source.strip().strip('"')  # "Copy as path" di Windows memberi tanda kutip
        if not src.startswith(("http://", "https://")) and not Path(src).is_file():
            raise HTTPException(422, tr(f"File video tidak ditemukan: {src}", f"Video file not found: {src}"))
        label = body.name or (src if src.startswith("http") else Path(src).stem)
        return queued(jobs.submit("import", f"Video baru: {label}",
                                  params={"source": src, "name": body.name, "transcribe": body.transcribe}))

    @app.get("/api/projects/{pid}")
    def project_detail(pid: str) -> dict:
        p = open_project(pid)
        return {**_project_summary(p), "candidates": [_clip_view(p, c) for c in p.load_candidates()]}

    @app.get("/api/projects/{pid}/transcript")
    def project_transcript(pid: str) -> dict:
        p = open_project(pid)
        t = p.load_transcript()
        if t is None:
            raise HTTPException(404, tr("Transkrip belum ada.", "There is no transcript yet."))
        return transcript_view(t)

    def transcript_view(t) -> dict:
        from ..transcribe.correct import DOUBT_PROB, revision

        return {**t.model_dump(exclude_none=True), "rev": revision(t), "doubt_below": DOUBT_PROB}

    def editable_transcript(p: Project, rev: str):
        from ..transcribe.correct import revision

        if any(j["project_id"] == p.info.id and j["kind"] in ("transcribe", "import")
               and j["status"] in ("queued", "running") for j in jobs.snapshot()):
            raise HTTPException(409, tr("Transkripsi proyek ini sedang berjalan. Tunggu selesai dulu.",
                                        "This project is being transcribed. Wait until it finishes."))
        t = p.load_transcript()
        if t is None:
            raise HTTPException(404, tr("Transkrip belum ada.", "There is no transcript yet."))
        if rev != revision(t):
            raise HTTPException(409, tr("Transkrip sudah berubah sejak halaman dibuka. Muat ulang halaman lalu ulangi.",
                                        "The transcript has changed since this page was opened. Reload the page and try again."))
        return t

    @app.post("/api/projects/{pid}/transcript/edits")
    def transcript_edits(pid: str, body: WordEditsBody) -> dict:
        """Betulkan kata (waktu tiap kata tetap). Dipakai untuk klik-kata dan untuk usulan AI yang disetujui."""
        from ..transcribe.correct import apply_word_edits

        p = open_project(pid)
        t = editable_transcript(p, body.rev)
        try:
            changed = apply_word_edits(t, body.edits)
        except IndexError as exc:
            raise HTTPException(422, str(exc))
        if changed:
            p.save_transcript(t)
        return {**transcript_view(t), "changed": changed}

    @app.post("/api/projects/{pid}/transcript/replace")
    def transcript_replace(pid: str, body: ReplaceBody) -> dict:
        """Cari & ganti (boleh beberapa kata) di seluruh transkrip."""
        from ..transcribe.correct import replace_all

        if not body.find.strip():
            raise HTTPException(422, tr("Isi kata yang dicari.", "Enter the words to find."))
        p = open_project(pid)
        t = editable_transcript(p, body.rev)
        count = replace_all(t, body.find, body.replace, body.exact_case)
        if count:
            p.save_transcript(t)
        return {**transcript_view(t), "replaced": count}

    @app.post("/api/projects/{pid}/transcript/suggest", status_code=202)
    def transcript_suggest(pid: str):
        """AI mencari kata salah dengar. Hasilnya usulan (tidak mengubah transkrip sampai disetujui)."""
        p = open_project(pid)
        need_transcript(p)
        return queued(jobs.submit("fix_transcript", f"Koreksi transkrip (AI): {p.info.name}", pid))

    @app.get("/api/projects/{pid}/files/{rel:path}")
    def project_file(pid: str, rel: str):
        """Video sumber dan hasil klip (mendukung Range, jadi video bisa digeser/seek)."""
        p = open_project(pid)
        target = (p.path / rel).resolve()
        clips = p.clips_dir.resolve()
        allowed = (target.parent == p.path.resolve() and target.name.startswith("source.")) or \
                  (target.parent == clips and target.suffix == ".mp4") or \
                  (target.parent.parent == clips / "_versions" and re.fullmatch(r"v\d+\.mp4", target.name))
        if not allowed or not target.is_file():
            raise HTTPException(404, tr("File tidak ditemukan.", "File not found."))
        return FileResponse(target)

    @app.post("/api/projects/{pid}/clips/{cid}/versions/{n}/use")
    def use_version(pid: str, cid: str, n: int, body: UseVersionBody | None = None) -> dict:
        """Versi render `n` jadi yang dipakai (clips/<klip>.mp4); opsional hapus versi lainnya."""
        from .. import versions

        p = open_project(pid)
        clip = next((c for c in p.load_candidates() if c.id == cid), None)
        if clip is None:
            raise HTTPException(404, tr("Klip tidak ditemukan.", "Clip not found."))
        if any(j["project_id"] == pid and j["kind"] == "render" and j["status"] in ("queued", "running")
               for j in jobs.snapshot()):
            raise HTTPException(409, tr("Klip proyek ini sedang dirender. Tunggu selesai dulu.",
                                        "Clips of this project are being rendered. Wait until it finishes."))
        try:
            removed = versions.use(p.clips_dir, cid, n, bool(body and body.delete_others))
        except KeyError:
            raise HTTPException(404, tr(f"Versi v{n} tidak ada.", f"Version v{n} does not exist."))
        return {"clip": _clip_view(p, clip), "removed": removed}

    def clip_busy(pid: str, cid: str) -> None:
        """409 selama klip ini sedang dirender atau AI sedang mencarikan teasernya."""
        for j in jobs.snapshot():
            if j["project_id"] != pid or j["status"] not in ("queued", "running"):
                continue
            if j["kind"] == "render" and j["status"] == "running" and (not j["params"].get("clips") or cid in j["params"]["clips"]):
                raise HTTPException(409, tr(f"{cid} sedang dirender. Tunggu selesai dulu.", f"{cid} is being rendered. Wait until it finishes."))
            if j["kind"] == "rehook" and j["params"].get("clip") == cid:
                raise HTTPException(409, tr(f"AI sedang mencari teaser untuk {cid}. Tunggu selesai dulu.",
                                            f"AI is looking for a teaser for {cid}. Wait until it finishes."))

    @app.patch("/api/projects/{pid}/clips/{cid}")
    def edit_clip(pid: str, cid: str, patch: dict[str, Any]) -> dict:
        from ..editor import EditError, apply_edit

        p = open_project(pid)
        bad = set(patch) - EDITABLE_CLIP_FIELDS
        if bad:
            raise HTTPException(422, tr("Kolom tidak bisa diubah", "These fields cannot be changed") + f": {', '.join(sorted(bad))}")
        clips = p.load_candidates()
        clip = next((c for c in clips if c.id == cid), None)
        if clip is None:
            raise HTTPException(404, tr("Klip tidak ditemukan.", "Clip not found."))
        clip_busy(pid, cid)
        if "music" in patch:  # musik latar (#111): "" otomatis, "none" tanpa, atau id lagu di pustaka
            from .. import music as music_lib

            value = patch["music"]
            if not isinstance(value, str) or (value not in ("", music_lib.NONE)
                                              and music_lib.find(music_lib.library(data), value) is None):
                raise HTTPException(422, tr("Musik tidak ada di pustaka.", "This music is not in the library."))
        t = p.load_transcript() if {"teaser", "start", "end"} & set(patch) else None
        try:
            updated = apply_edit(clip, patch, p.info.duration, t.words if t else [])
        except EditError as exc:
            raise HTTPException(422, tr(exc.id_text, exc.en_text))
        clips[clips.index(clip)] = updated
        p.save_candidates(clips)
        return _clip_view(p, updated)

    @app.post("/api/projects/{pid}/snap")
    def snap_range(pid: str, body: SnapBody) -> dict:
        """Tempelkan tepi rentang ke batas kata terdekat (editor: setelah garis timeline dilepas)."""
        from ..editor import snap

        p = open_project(pid)
        need_transcript(p)
        t = p.load_transcript()
        start, end = snap(t.words, body.start, body.end, body.kind, body.edge)
        return {"start": start, "end": end}

    @app.get("/api/projects/{pid}/waveform")
    def project_waveform(pid: str, start: float, end: float) -> dict:
        """Gelombang suara video sumber untuk timeline editor (puncak per 0,1 dtk, 0-100)."""
        from ..media import waveform

        p = open_project(pid)
        if not p.source.exists():
            raise HTTPException(409, tr("Video sumber proyek ini sudah dihapus.", "This project's source video has been deleted."))
        start = max(start, 0.0)
        end = min(end, p.info.duration or end, start + WAVEFORM_MAX)
        if end <= start:
            raise HTTPException(422, tr("Rentang gelombang suara kosong.", "The waveform range is empty."))
        step = 0.1
        return {"start": start, "step": step, "peaks": waveform(p.source, start, end, step)}

    @app.post("/api/projects/{pid}/clips/{cid}/rehook", status_code=202)
    def start_rehook(pid: str, cid: str, body: RehookBody | None = None):
        p = open_project(pid)
        need_transcript(p)
        if not any(c.id == cid for c in p.load_candidates()):
            raise HTTPException(404, tr("Klip tidak ditemukan.", "Clip not found."))
        clip_busy(pid, cid)
        title = bool(body and body.title)
        name = "Judul & teaser baru (AI)" if title else "Teaser lain (AI)"
        return queued(jobs.submit("rehook", f"{name} {cid}: {p.info.name}", pid, {"clip": cid, "title": title}))

    @app.delete("/api/projects/{pid}/clips/{cid}")
    def remove_clip(pid: str, cid: str) -> dict:
        """Buang klip dari daftar kandidat (file hasil render tidak dihapus)."""
        p = open_project(pid)
        clips = p.load_candidates()
        keep = [c for c in clips if c.id != cid]
        if len(keep) == len(clips):
            raise HTTPException(404, tr("Klip tidak ditemukan.", "Clip not found."))
        p.save_candidates(keep)
        return {"removed": cid}

    # --- langkah berat (masuk antrian) --------------------------------------------------------------
    @app.post("/api/projects/{pid}/transcribe", status_code=202)
    def start_transcribe(pid: str):
        p = open_project(pid)
        if not p.source.exists():
            raise HTTPException(409, tr("Video sumber proyek ini sudah dihapus.", "This project's source video has been deleted."))
        return queued(jobs.submit("transcribe", f"Transkripsi: {p.info.name}", pid))

    @app.post("/api/projects/{pid}/select", status_code=202)
    def start_select(pid: str, body: SelectBody):
        p = open_project(pid)
        need_transcript(p)
        if body.mode == "guided" and not body.hint.strip():
            raise HTTPException(422, tr("Mode Arahan butuh arahan (contoh: cari bagian yang membahas biaya).",
                                        "Guided mode needs a brief (e.g. find the parts about costs)."))
        start, end = _sec(body.start), _sec(body.end)
        title = "Pilih klip (Arahan)" if body.mode == "guided" else "Pilih klip (Otomatis)"
        return queued(jobs.submit("select", f"{title}: {p.info.name}", pid,
                                  {"hint": body.hint if body.mode == "guided" else "",
                                   "start": start, "end": end}))

    @app.post("/api/projects/{pid}/manual", status_code=202)
    def start_manual(pid: str, body: ManualBody):
        p = open_project(pid)
        need_transcript(p)
        start, end = _sec(body.start), _sec(body.end)
        if end <= start:
            raise HTTPException(422, tr("Waktu selesai harus setelah waktu mulai.", "The end time must be after the start time."))
        return queued(jobs.submit("manual", f"Klip manual: {p.info.name}", pid, {"start": start, "end": end}))

    @app.post("/api/projects/{pid}/requests", status_code=202)
    def start_requests(pid: str, body: RequestsBody):
        from ..requests import parse_requests

        p = open_project(pid)
        need_transcript(p)
        reqs, _ = parse_requests(body.text, p.info.duration)
        if not reqs:
            raise HTTPException(422, tr("Tidak ada rentang waktu yang terbaca. Contoh baris rentang: 10.34 - 11.54",
                                        "No time range could be read. Example range line: 10.34 - 11.54"))
        return queued(jobs.submit("requests", f"Daftar permintaan ({len(reqs)} klip): {p.info.name}", pid,
                                  {"text": body.text}))

    @app.post("/api/projects/{pid}/render", status_code=202)
    def start_render(pid: str, body: RenderBody):
        p = open_project(pid)
        if not p.source.exists():
            raise HTTPException(409, tr("Video sumber proyek ini sudah dihapus, klip tidak bisa dirender.",
                                        "This project's source video has been deleted, so clips cannot be rendered."))
        ids = {c.id for c in p.load_candidates()}
        missing = [c for c in body.clips if c not in ids]
        if missing or not ids:
            raise HTTPException(404, tr("Klip tidak ditemukan", "Clip not found") + ": "
                                + (", ".join(missing) or tr("(belum ada klip)", "(no clips yet)")))
        what = ", ".join(body.clips) if body.clips else f"semua ({len(ids)} klip)"
        return queued(jobs.submit("render", f"Render {what}: {p.info.name}", pid, {"clips": body.clips}))

    # --- daftar permintaan: periksa dulu tanpa AI ----------------------------------------------------
    @app.post("/api/requests/check")
    def check_requests(body: CheckRequestsBody) -> dict:
        from ..requests import parse_requests

        reqs, warnings = parse_requests(body.text, body.duration)
        return {"requests": [{"start": r.start, "end": r.end, "duration": r.duration, "title": r.title,
                              "name": r.name, "line": r.line, "notes": r.notes} for r in reqs],
                "warnings": warnings}

    # --- antrian -----------------------------------------------------------------------------------
    @app.get("/api/jobs")
    def list_jobs() -> list[dict]:
        return jobs.snapshot()

    @app.get("/api/jobs/{job_id}")
    def job_detail(job_id: str) -> dict:
        v = jobs.view(job_id)
        if v is None:
            raise HTTPException(404, tr("Pekerjaan tidak ditemukan.", "Job not found."))
        return v

    @app.post("/api/jobs/{job_id}/cancel")
    def job_cancel(job_id: str) -> dict:
        if jobs.cancel(job_id) is None:
            raise HTTPException(404, tr("Pekerjaan tidak ditemukan.", "Job not found."))
        return jobs.view(job_id)

    @app.post("/api/jobs/{job_id}/retry")
    def job_retry(job_id: str) -> dict:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, tr("Pekerjaan tidak ditemukan.", "Job not found."))
        if job.status not in ("failed", "cancelled", "interrupted"):
            raise HTTPException(409, tr("Hanya pekerjaan yang gagal, dibatalkan, atau terputus yang bisa dicoba lagi.",
                                        "Only failed, cancelled or interrupted jobs can be tried again."))
        jobs.retry(job_id)
        return jobs.view(job_id)

    # --- pengaturan --------------------------------------------------------------------------------
    def settings_view(s: Settings) -> dict:
        d = s.model_dump()
        d["api_keys"] = {k: _mask(v) for k, v in s.api_keys.model_dump().items()}
        d["models"] = model_choices(s)
        d["model_prices"] = model_prices(s)
        return d

    def model_prices(s: Settings) -> dict[str, dict | None]:
        """Tarif model yang sedang dipilih per penyedia (juga model "Lainnya" yang diketik pengguna)."""
        from .. import usage

        table = usage.price_table(s)
        return {m: usage.find_price(m, table) for m in (s.llm.anthropic_model, s.llm.openai_model, s.llm.gemini_model)}

    def model_choices(s: Settings) -> dict[str, list[dict]]:
        """Pilihan model per penyedia untuk Pengaturan > AI, dengan tarif USD per 1 juta token."""
        from .. import usage
        from ..config import LLM_MODELS

        table = usage.price_table(s)
        out = {}
        for provider, models in LLM_MODELS.items():
            out[provider] = []
            for mid, label_id, label_en in models:
                p = usage.find_price(mid, table) or {}
                out[provider].append({"id": mid, "label": tr(label_id, label_en),
                                      "input": p.get("input"), "output": p.get("output")})
        return out

    @app.get("/api/settings")
    def get_settings() -> dict:
        return settings_view(Settings.load(data))

    @app.patch("/api/settings")
    def patch_settings(patch: dict[str, Any]) -> dict:
        """Ubah sebagian pengaturan. Kunci API: kirim teks untuk mengganti, "" untuk menghapus;
        kunci tidak pernah dikirim balik utuh."""
        current = Settings.load(data)
        patch = {k: v for k, v in patch.items() if k != "version"}
        keys = patch.pop("api_keys", None) or {}
        merged = _deep_merge(current.model_dump(), patch)
        rep = (patch.get("transcription") or {}).get("replacements")
        if isinstance(rep, dict):  # kamus dikirim utuh: kata yang dihapus pengguna harus ikut hilang
            merged["transcription"]["replacements"] = rep
        prices = (patch.get("usage") or {}).get("prices")
        if isinstance(prices, dict):  # harga dikirim utuh: "kembalikan ke bawaan" = model dihapus dari sini
            merged["usage"]["prices"] = prices
        for name, value in keys.items():
            if name in merged["api_keys"] and isinstance(value, str):
                merged["api_keys"][name] = value.strip()
        try:
            new = Settings.model_validate(merged)
        except ValueError as exc:
            raise HTTPException(422, tr("Pengaturan tidak valid", "Invalid setting") + f": {exc}")
        new.save(data)
        return settings_view(new)

    # --- preset gaya video (issue #72) -------------------------------------------------------------
    def presets_view(s: Settings) -> dict:
        from .. import presets

        return {"presets": presets.listing(s, tr("id", "en")), "active": presets.active_id(s)}

    @app.get("/api/presets")
    def list_presets() -> dict:
        return presets_view(Settings.load(data))

    @app.post("/api/presets")
    def save_preset(body: dict[str, Any]) -> dict:
        """Simpan pengaturan tampilan sekarang sebagai preset sendiri (nama sama = ditimpa)."""
        from .. import presets

        try:
            s = presets.save_user(Settings.load(data), str(body.get("name") or ""))
        except ValueError:
            raise HTTPException(422, tr("Isi nama preset.", "Enter a preset name."))
        s.save(data)
        return presets_view(s)

    @app.delete("/api/presets/{preset_id}")
    def delete_preset(preset_id: str) -> dict:
        from .. import presets

        if not preset_id.startswith(presets.USER_PREFIX):
            raise HTTPException(422, tr("Preset bawaan tidak bisa dihapus.", "Built-in presets cannot be deleted."))
        s = presets.delete_user(Settings.load(data), preset_id)
        s.save(data)
        return presets_view(s)

    @app.post("/api/presets/{preset_id}/apply")
    def apply_preset(preset_id: str) -> dict:
        """Salin nilai preset ke pengaturan umum."""
        from .. import presets

        s = Settings.load(data)
        p = presets.find(s, preset_id)
        if p is None:
            raise HTTPException(404, tr("Preset tidak ditemukan.", "Preset not found."))
        s = presets.apply(s, p)
        s.save(data)
        return {**presets_view(s), "settings": settings_view(s)}

    @app.put("/api/projects/{pid}/preset")
    def set_project_preset(pid: str, body: dict[str, Any]) -> dict:
        """Preset untuk render proyek ini; "" = ikut pengaturan umum. Berlaku untuk render berikutnya."""
        from .. import presets

        p = open_project(pid)
        preset_id = str(body.get("preset") or "")
        if preset_id and presets.find(Settings.load(data), preset_id) is None:
            raise HTTPException(404, tr("Preset tidak ditemukan.", "Preset not found."))
        p.set_preset(preset_id)
        return _project_summary(p)

    # --- pemakaian AI + kurs ------------------------------------------------------------------------
    def project_names() -> dict[str, str]:
        names = {}
        # proyek yang dihapus dari daftar tetap bernama di laporan pemakaian AI
        found = [*project_remove.archive_root(data).glob("*/project.json"), *(data / "projects").glob("*/project.json")]
        for f in found:
            try:
                names[f.parent.name] = Project(f.parent).info.name
            except ValueError:
                continue
        return names

    def check_month(month: str) -> str:
        if month and not re.fullmatch(r"\d{4}-\d{2}", month):
            raise HTTPException(422, tr("Bulan harus berbentuk YYYY-MM.", "Month must look like YYYY-MM."))
        return month

    @app.get("/api/usage")
    def usage_report(month: str = "") -> dict:
        """Pemakaian AI: total per bulan, lalu untuk `month` (kosong = semua) per proyek, per jenis, dan
        daftar panggilan; juga kurs dan daftar harga (bawaan + yang diubah pengguna)."""
        s = Settings.load(data)
        usage.refresh_rate_later(data)
        report = usage.summary(usage.load_rows(data), check_month(month))
        changed = s.usage.prices
        report["rate"] = usage.load_rate(data)
        report["prices"] = [{"model": m, **p, "changed": m in changed, "builtin": m in usage.PRICES}
                            for m, p in sorted(usage.price_table(s).items())]
        report["project_names"] = project_names()
        report["models"] = {"llm": getattr(s.llm, f"{s.llm.provider}_model"), "provider": s.llm.provider}
        return report

    @app.get("/api/usage.csv")
    def usage_csv(month: str = "") -> Response:
        month = check_month(month)
        rows = [r for r in usage.load_rows(data) if not month or str(r.get("time", "")).startswith(month)]
        name = f"pemakaian-ai-{month or 'semua'}.csv"
        return Response(usage.to_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/usage/rate")
    def usage_rate_refresh() -> dict:
        """Ambil kurs sekarang juga (tombol "Perbarui kurs"). Offline = kurs lama + `error`."""
        return usage.refresh_rate(data, force=True)

    # --- sistem (laptop ini) -----------------------------------------------------------------------
    @app.post("/api/system/pick-file")
    def pick_file(body: PickBody) -> dict:
        """Jendela pilih-file Windows (browser tidak memberi jalur file asli)."""
        try:
            return {"path": system.pick_video_file(body.initial_dir)}
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, tr(f"Jendela pilih file gagal dibuka: {exc}. Tempel jalur file sebagai gantinya.",
                                        f"The file picker could not open: {exc}. Paste the file path instead."))

    # --- profil brand: logo (watermark) -----------------------------------------------------------
    def save_logo(src: Path) -> dict:
        """Salin gambar ke data/brand/ (jalur tetap berlaku walau file asli dipindah) dan nyalakan logo."""
        if src.suffix.lower() not in LOGO_TYPES or not src.is_file():
            raise HTTPException(422, tr("Pilih gambar PNG, JPG, atau WEBP.", "Choose a PNG, JPG or WEBP image."))
        if src.stat().st_size > 20 * 1024 * 1024:
            raise HTTPException(422, tr("Gambar terlalu besar (maks 20 MB).", "The image is too large (20 MB max)."))
        folder = data / "brand"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"logo{src.suffix.lower()}"
        if src.resolve() != dest.resolve():
            shutil.copyfile(src, dest)
        for old in folder.glob("logo.*"):
            if old != dest:
                old.unlink(missing_ok=True)
        s = Settings.load(data)
        s.watermark.image_path = str(dest)
        s.watermark.enabled = True
        s.save(data)
        return settings_view(s)

    @app.post("/api/brand/logo/pick")
    def pick_logo() -> dict:
        """Jendela pilih-gambar Windows; batal = pengaturan tidak berubah (`picked: false`)."""
        try:
            path = system.pick_image_file(tr("Pilih logo", "Choose a logo"))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, tr(f"Jendela pilih file gagal dibuka: {exc}", f"The file picker could not open: {exc}"))
        if not path:
            return {"picked": False, "settings": settings_view(Settings.load(data))}
        return {"picked": True, "settings": save_logo(Path(path))}

    @app.get("/api/brand/logo")
    def get_logo():
        p = Settings.load(data).watermark.image_path
        if not p or not Path(p).is_file():
            raise HTTPException(404, tr("Belum ada logo.", "No logo yet."))
        return FileResponse(p, headers={"Cache-Control": "no-cache"})

    @app.delete("/api/brand/logo")
    def delete_logo() -> dict:
        s = Settings.load(data)
        p = Path(s.watermark.image_path) if s.watermark.image_path else None
        if p and (data / "brand").resolve() in p.resolve().parents:
            p.unlink(missing_ok=True)  # hanya salinan milik app; file asli pengguna tidak disentuh
        s.watermark.image_path = ""
        s.watermark.enabled = False
        s.save(data)
        return settings_view(s)

    # --- musik latar (issue #111) --------------------------------------------------------------------
    def music_view(project: str = "") -> dict:
        from .. import music as music_lib

        s = Settings.load(data)
        tracks = music_lib.library(data)
        pool = {t.id for t in music_lib.rotation(s, tracks)}
        out = {"tracks": [t.view() | {"in_rotation": t.id in pool} for t in tracks],
               "settings": s.music.model_dump()}
        if project:  # lagu otomatis tiap klip proyek ini (editor: "Otomatis: <lagu>")
            p = open_project(project)
            auto = {}
            for i, c in enumerate(p.load_candidates()):
                track, _ = music_lib.choose(c.model_copy(update={"music": ""}), i, s, tracks)
                auto[c.id] = None if track is None else {"id": track.id, "name": track.name}
            out["auto"] = auto
        return out

    @app.get("/api/music")
    def get_music(project: str = "") -> dict:
        return music_view(project)

    @app.post("/api/music/pick")
    def pick_music() -> dict:
        """Jendela pilih-musik Windows; lagu disalin ke data/music/. Batal = `picked: false`."""
        from .. import music as music_lib

        try:
            path = system.pick_audio_file(tr("Pilih musik", "Choose music"))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, tr(f"Jendela pilih file gagal dibuka: {exc}", f"The file picker could not open: {exc}"))
        if not path:
            return {"picked": False, **music_view()}
        try:
            track = music_lib.import_track(data, Path(path))
        except music_lib.MusicError as exc:
            raise HTTPException(422, tr(str(exc), exc.en))
        return {"picked": True, "track": track.view(), **music_view()}

    @app.get("/api/music/online")
    def search_music(q: str = "", page: int = 1, full: bool = False) -> dict:
        """Cari musik CC0 / CC BY di Openverse (#116)."""
        from .. import music_online

        try:
            return music_online.search(q, page, full)
        except music_online.OnlineError as exc:
            raise HTTPException(exc.status, tr(str(exc), exc.en))

    @app.post("/api/music/online")
    def add_online_music(body: dict) -> dict:
        """Unduh lagu Openverse ke pustaka; kembalian seperti /api/music/pick (`track` = lagu baru)."""
        from .. import music as music_lib, music_online

        try:
            track = music_online.add(data, str(body.get("id") or ""))
        except music_online.OnlineError as exc:
            raise HTTPException(exc.status, tr(str(exc), exc.en))
        except music_lib.MusicError as exc:
            raise HTTPException(422, tr(str(exc), exc.en))
        return {"picked": True, "track": track.view(), **music_view(str(body.get("project") or ""))}

    @app.delete("/api/music")
    def delete_music(id: str) -> dict:
        from .. import music as music_lib

        try:
            music_lib.delete_track(data, id)
        except music_lib.MusicError as exc:
            raise HTTPException(422, tr(str(exc), exc.en))
        s = Settings.load(data)
        if id in s.music.tracks:
            s.music.tracks = [x for x in s.music.tracks if x != id]
            s.save(data)
        return music_view()

    @app.get("/api/music/file")
    def music_file(id: str):
        from .. import music as music_lib

        track = music_lib.find(music_lib.library(data), id)
        if track is None:
            raise HTTPException(404, tr("Musik tidak ditemukan.", "Music not found."))
        return FileResponse(track.path)

    # --- pratinjau gaya (issue #66) -----------------------------------------------------------------
    @app.get("/api/preview/look.jpg")
    def preview_look(part: str = "title") -> Response:
        """Satu gambar dengan judul/subtitle sesuai pengaturan tersimpan (Pengaturan > Judul/Subtitle)."""
        import tempfile

        from ..preview import PreviewError, render_preview

        if part not in ("title", "subtitle"):
            raise HTTPException(422, tr("Bagian pratinjau tidak dikenal.", "Unknown preview part."))
        with tempfile.TemporaryDirectory() as tmp:
            try:
                out = render_preview(Settings.load(data), data, part, Path(tmp) / "look.jpg")  # type: ignore[arg-type]
            except PreviewError as exc:
                raise HTTPException(500, tr(f"Pratinjau gagal dibuat: {exc}", f"The preview could not be made: {exc}"))
            body = out.read_bytes()
        return Response(body, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/preview/look-video")
    def preview_look_video() -> dict:
        """Video pendek teaser -> transisi -> judul (issue #68) dengan pengaturan tersimpan; ±1-2 dtk."""
        from ..preview import PreviewError, render_preview_video

        out = data / "preview" / "look.mp4"
        try:
            render_preview_video(Settings.load(data), data, out)
        except PreviewError as exc:
            raise HTTPException(500, tr(f"Pratinjau gagal dibuat: {exc}", f"The preview could not be made: {exc}"))
        return {"url": f"/api/preview/look.mp4?v={int(out.stat().st_mtime * 1000)}"}

    @app.get("/api/fonts")
    def fonts_list() -> dict:
        """Font yang dibawa app (issue #126): untuk pemilih font di Pengaturan."""
        from .. import fonts as fontlist

        return {"fonts": fontlist.listing()}

    @app.get("/api/fonts/file/{name}")
    def fonts_file(name: str):
        from .. import fonts as fontlist

        found = next((f for f in fontlist.FONTS if f.file == name), None)
        if found is None or not found.path.is_file():
            raise HTTPException(404, tr("Font tidak ditemukan.", "Font not found."))
        return FileResponse(found.path, media_type="font/ttf", headers={"Cache-Control": "public, max-age=86400"})

    # --- galeri gaya subtitle (issue #127) ------------------------------------------------------------
    def gallery_state():
        from .. import gallery
        from ..preview import find_sample

        settings = Settings.load(data)
        sample = find_sample(data)
        return gallery, settings, sample, gallery.key(settings, sample)

    @app.get("/api/gallery")
    def gallery_list() -> dict:
        from ..subtitles import motion

        gallery, settings, sample, k = gallery_state()
        with jobs.lock:
            active = next((j for j in jobs.jobs if j.kind == "galeri" and j.status in ("queued", "running")), None)
            job = active.view() if active else None
        items = [{"engine": e, "template": t, "ready": e == "ass" or gallery.ready(data, e, t, k),
                  "image": f"/api/gallery/{e}/{t}.jpg?v={k}", "video": f"/api/gallery/{e}/{t}.mp4?v={k}"}
                 for e, names in gallery.ENGINES.items() for t in names]
        return {"key": k, "aspect": settings.export.aspect, "has_project": sample.source is not None,
                "remotion_available": motion.available(), "items": items, "job": job}

    def gallery_file(engine: str, template: str, ext: str):
        gallery, settings, sample, _ = gallery_state()
        if not gallery.valid(engine, template):
            raise HTTPException(404, tr("Gaya tidak dikenal.", "Unknown style."))
        k = gallery.key_for(engine, settings, sample)
        if not gallery.ready(data, engine, template, k):
            if engine == "remotion":
                raise HTTPException(404, tr("Contoh Remotion belum dibuat.", "The Remotion sample has not been made yet."))
            from ..preview import PreviewError

            try:
                if engine in gallery.TITLE_KINDS:
                    gallery.make_title(settings, data, sample, engine, template)
                else:
                    gallery.make_ass(settings, data, sample, template)
            except PreviewError as exc:
                raise HTTPException(500, tr(f"Contoh gaya gagal dibuat: {exc}", f"The style sample could not be made: {exc}"))
        img, vid = gallery.files(data, engine, template, k)
        if ext == "jpg":
            return FileResponse(img, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})
        return FileResponse(vid, media_type="video/mp4", headers={"Cache-Control": "no-cache"})

    @app.get("/api/gallery/title")
    def gallery_title_list() -> dict:
        """Kartu gaya dan animasi judul (issue #128); gambar dibuat saat diminta."""
        gallery, settings, sample, _ = gallery_state()
        out = {}
        for kind, (_field, names) in gallery.TITLE_KINDS.items():
            k = gallery.title_key(kind, settings, sample)
            out[kind.split("-", 1)[1]] = [{"name": n, "image": f"/api/gallery/{kind}/{n}.jpg?v={k}",
                                           "video": f"/api/gallery/{kind}/{n}.mp4?v={k}"} for n in names]
        return {"has_project": sample.source is not None, "aspect": settings.export.aspect, **out}

    @app.get("/api/gallery/{engine}/{template}.jpg")
    def gallery_image(engine: str, template: str):
        return gallery_file(engine, template, "jpg")

    @app.get("/api/gallery/{engine}/{template}.mp4")
    def gallery_video(engine: str, template: str):
        return gallery_file(engine, template, "mp4")

    @app.post("/api/gallery/remotion", status_code=202)
    def gallery_make_remotion():
        from ..subtitles import motion

        if not motion.available():
            raise HTTPException(409, tr("Remotion belum terpasang. Pasang dulu di bagian Mesin subtitle.",
                                        "Remotion is not set up yet. Set it up first under Subtitle engine."))
        with jobs.lock:
            active = next((j for j in jobs.jobs if j.kind == "galeri" and j.status in ("queued", "running")), None)
        return queued(active or jobs.submit("galeri", "Contoh gaya Remotion"))

    @app.get("/api/preview/sfx.wav")
    def preview_sfx(set: str = "classic") -> Response:  # noqa: A002 (nama parameter = query ?set=)
        """Contoh satu set efek suara (issue #70): swish, swish, whoosh, hit."""
        from .. import sfx

        if set not in sfx.SETS:
            raise HTTPException(422, tr("Set efek suara tidak dikenal.", "Unknown sound effect set."))
        volume = Settings.load(data).hook.sfx_volume
        return Response(sfx.demo_wav(set, volume), media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/api/preview/look.mp4")
    def preview_look_mp4():
        out = data / "preview" / "look.mp4"
        if not out.is_file():
            raise HTTPException(404, tr("Pratinjau belum dibuat.", "No preview yet."))
        return FileResponse(out, media_type="video/mp4", headers={"Cache-Control": "no-store"})

    def benchmark_jobs():
        return [j for j in jobs.jobs if j.kind == "benchmark"]

    @app.get("/api/system")
    def system_status() -> dict:
        """Hasil scan + benchmark terakhir, perbedaannya dengan pengaturan sekarang, dan apakah web app
        perlu memulainya otomatis (belum pernah dijalankan dan belum pernah ada di antrian)."""
        result = sysbench.load_result(data)
        with jobs.lock:
            bench = benchmark_jobs()
            active = next((j for j in bench if j.status in ("queued", "running")), None)
            job = active.view() if active else None
        diff = sysbench.changes(Settings.load(data), result["recommended"]) if result else []
        started = bool(sysbench.load_state(data).get("started"))
        hw = sysbench.pending_hardware_change(result, hardware_now(), data) if result and not job else []
        return {"result": result, "changes": diff, "job": job,
                "auto_start": result is None and not bench and not started,
                "notes": sysbench.notes(result, tr("id", "en")) if result else "",
                "hardware_changed": hw}

    def hardware_now() -> dict:
        """Ciri hardware laptop ini, dibaca sekali per jalannya server (hardware tidak berganti saat app jalan)."""
        if app.state.hardware is None:
            app.state.hardware = sysbench.current_fingerprint()
        return app.state.hardware

    @app.post("/api/system/hardware-ok")
    def hardware_ok() -> dict:
        """Pengguna memilih tidak menjalankan benchmark lagi untuk hardware ini: jangan tanya lagi."""
        sysbench.save_state(data, hardware_ok=hardware_now())
        return {"ok": True}

    @app.post("/api/system/benchmark", status_code=202)
    def start_benchmark(body: BenchmarkBody):
        with jobs.lock:
            active = next((j for j in benchmark_jobs() if j.status in ("queued", "running")), None)
        if active:
            return queued(active)
        sysbench.mark_started(data)
        return queued(jobs.submit("benchmark", "Scan sistem + benchmark", params={"apply": body.apply}))

    def ytdlp_jobs():
        return [j for j in jobs.jobs if j.kind == "ytdlp"]

    @app.get("/api/system/ytdlp")
    def ytdlp_status() -> dict:
        """Versi yt-dlp yang terpasang, pekerjaan update yang sedang jalan, dan hasil update terakhir."""
        from ..ytdlp import installed_version

        with jobs.lock:
            mine = ytdlp_jobs()
            active = next((j for j in mine if j.status in ("queued", "running")), None)
            last = next((j for j in reversed(mine) if j.status in ("done", "failed")), None)
            views = (active.view() if active else None, last.view() if last else None)
        return {"version": installed_version(), "job": views[0], "last": views[1]}

    @app.post("/api/system/ytdlp", status_code=202)
    def start_ytdlp_update():
        with jobs.lock:
            active = next((j for j in ytdlp_jobs() if j.status in ("queued", "running")), None)
        return queued(active or jobs.submit("ytdlp", "Update yt-dlp"))

    # --- subtitle Remotion (mesin motion graphics) ----------------------------------------------------
    @app.get("/api/system/remotion")
    def remotion_status() -> dict:
        from .. import remotion_setup

        with jobs.lock:
            mine = [j for j in jobs.jobs if j.kind == "remotion"]
            active = next((j for j in mine if j.status in ("queued", "running")), None)
            last = next((j for j in reversed(mine) if j.status in ("done", "failed")), None)
            views = (active.view() if active else None, last.view() if last else None)
        return {**remotion_setup.status(), "job": views[0], "last": views[1]}

    @app.post("/api/system/remotion", status_code=202)
    def start_remotion_setup():
        with jobs.lock:
            active = next((j for j in jobs.jobs if j.kind == "remotion" and j.status in ("queued", "running")), None)
        return queued(active or jobs.submit("remotion", "Pasang Remotion"))

    @app.post("/api/system/apply")
    def apply_benchmark() -> dict:
        result = sysbench.load_result(data)
        if not result:
            raise HTTPException(409, tr("Scan sistem belum pernah dijalankan.", "The system scan has not been run yet."))
        applied = sysbench.apply(result["recommended"], data)
        return {"applied": applied, "settings": settings_view(Settings.load(data))}

    @app.post("/api/system/notify-test")
    def notify_test(body: NotifyTestBody) -> dict:
        """Contoh notifikasi dengan pengaturan sekarang (pop-up dan/atau bunyi), untuk tombol di Pengaturan."""
        n = Settings.load(data).notify
        if not (n.popup or n.sound):
            raise HTTPException(409, tr("Pop-up dan bunyi notifikasi sedang dimatikan.",
                                        "Notification pop-ups and sounds are both turned off."))
        title = tr("Contoh: render selesai", "Example: render finished") if body.ok             else tr("Contoh: render gagal", "Example: render failed")
        text = tr("Begini notifikasi saat pekerjaan selesai atau gagal.",
                  "This is how you are told when a job finishes or fails.")
        sent = notify.send(title, text, ok=body.ok, popup=n.popup, sound=n.sound)
        if sent["error"] and not (sent["popup"] or sent["sound"]):
            raise HTTPException(500, tr(f"Notifikasi gagal: {sent['error']}", f"Notification failed: {sent['error']}"))
        return sent

    # --- update satu klik (clipper/updater.py) -----------------------------------------------------
    def busy_jobs() -> int:
        return sum(1 for j in jobs.snapshot() if j["status"] in ("queued", "running"))

    @app.get("/api/update")
    def update_status(refresh: bool = False, auto: bool = False) -> dict:
        """Versi terpasang, rilis di saluran yang dipilih, update yang tersedia, dan versi untuk kembali.
        `refresh` = periksa GitHub sekarang. `auto` = app baru dibuka: periksa bila `update.auto_check` aktif
        (paling sering tiap 10 menit). Tanpa keduanya: daftar terakhir."""
        s = Settings.load(data)
        st = updater.status(app.state.app_root, data, s.update.channel, refresh_now=refresh,
                            auto=auto and s.update.auto_check)
        st["notify"] = st["notify"] and s.update.auto_check
        st["busy"] = busy_jobs()
        st["can_restart"] = app.state.request_exit is not None
        return st

    @app.post("/api/update/notified")
    def update_notified(body: UpdateApplyBody) -> dict:
        updater.mark_notified(data, body.tag)
        return {"ok": True}

    @app.post("/api/update/apply", status_code=202)
    def update_apply(body: UpdateApplyBody) -> dict:
        """Mulai memasang satu rilis: jendela pembaru terbuka, server berhenti, lalu app dibuka lagi."""
        if updater.known_release(data, body.tag) is None:
            raise HTTPException(404, tr("Versi itu tidak ada di daftar rilis. Periksa update dulu.",
                                        "That version is not in the release list. Check for updates first."))
        st = updater.status(app.state.app_root, data, Settings.load(data).update.channel)
        if "dirty" in st["blocked"]:
            raise HTTPException(409, tr("Ada file app yang diubah tetapi belum di-commit (mode pengembang). "
                                        "Simpan atau buang perubahan itu dulu.",
                                        "Some app files have uncommitted changes (developer mode). "
                                        "Commit or discard them first."))
        if "no_uv" in st["blocked"]:
            raise HTTPException(409, tr("uv belum terpasang. Jalankan setup.bat sekali.",
                                        "uv is not installed. Run setup.bat once."))
        if busy_jobs():
            raise HTTPException(409, tr("Antrian masih berjalan. Tunggu selesai atau batalkan dulu, lalu update.",
                                        "The queue is still working. Wait for it to finish or cancel it, then update."))
        if app.state.request_exit is None:
            raise HTTPException(409, tr("Server ini tidak bisa menutup dirinya sendiri. Pakai update-app.bat.",
                                        "This server cannot close itself. Use update-app.bat instead."))
        import os
        import threading

        updater.spawn_apply(app.state.app_root, data, body.tag, os.getpid(),
                            app_window=app.state.window is not None)
        threading.Timer(0.5, app.state.request_exit).start()  # setelah jawaban ini terkirim
        return {"tag": body.tag, "from": st["current"]["version"]}

    # --- lokasi data (issue #88) ---------------------------------------------------------------------
    def move_target(body: DataMoveBody) -> Path:
        if body.reset:
            return datalocation.builtin_dir(app.state.app_root)
        if not body.path.strip():
            raise HTTPException(422, tr("Pilih folder tujuan dulu.", "Choose a destination folder first."))
        return datamove.target_for(body.path.strip().strip('"'))

    def move_check(body: DataMoveBody) -> dict:
        info = datamove.check(data, move_target(body))
        if datalocation.source(app.state.app_root) == "env":
            info["problems"] = ["env", *info["problems"]]
        info["messages"] = [tr(*datamove.PROBLEM_TEXT[p]) for p in info["problems"]]
        return info

    @app.get("/api/data/location")
    def data_location() -> dict:
        """Folder data sekarang, ukurannya, ruang kosong drive-nya, dan apakah bisa dipindah."""
        import shutil

        root = app.state.app_root
        try:
            free = shutil.disk_usage(data).free
        except OSError:
            free = None
        return {"path": str(data), "source": datalocation.source(root),
                "builtin": str(datalocation.builtin_dir(root)),
                "is_builtin": datalocation.same_path(data, datalocation.builtin_dir(root)),
                **datamove.scan(data), "free": free, "can_restart": app.state.request_exit is not None,
                "busy": busy_jobs()}

    @app.post("/api/data/location/pick")
    def data_location_pick() -> dict:
        try:
            path = system.pick_folder(tr("Pilih drive atau folder untuk data Clipper Hebat",
                                         "Choose a drive or folder for the Clipper Hebat data"))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, str(e))
        return {"path": path, "dest": str(datamove.target_for(path)) if path else ""}

    @app.post("/api/data/location/check")
    def data_location_check(body: DataMoveBody) -> dict:
        return move_check(body)

    @app.post("/api/data/move", status_code=202)
    def data_move(body: DataMoveBody) -> dict:
        """Tutup app, pindahkan data di jendela pemindah (progres), lalu buka app lagi."""
        info = move_check(body)
        if info["problems"]:
            raise HTTPException(422, info["messages"][0])
        if busy_jobs():
            raise HTTPException(409, tr("Antrian masih berjalan. Tunggu selesai atau batalkan dulu, lalu pindahkan data.",
                                        "The queue is still working. Wait for it to finish or cancel it, then move the data."))
        if app.state.request_exit is None:
            raise HTTPException(409, tr("Server ini tidak bisa menutup dirinya sendiri. Buka app lewat buka-clipper.bat.",
                                        "This server cannot close itself. Open the app with buka-clipper.bat."))
        import os
        import threading

        datamove.spawn_move(app.state.app_root, data, Path(info["dest"]), os.getpid(),
                            app_window=app.state.window is not None)
        threading.Timer(0.5, app.state.request_exit).start()  # setelah jawaban ini terkirim
        return {"dest": info["dest"], "bytes": info["bytes"], "same_drive": info["same_drive"]}

    # --- hapus proyek (issue #38) ---------------------------------------------------------------------
    def project_busy(pid: str) -> None:
        if any(j["project_id"] == pid and j["status"] in ("queued", "running") for j in jobs.snapshot()):
            raise HTTPException(409, tr("Proyek ini masih punya pekerjaan di antrian. Tunggu selesai atau batalkan dulu.",
                                        "This project still has work in the queue. Wait for it to finish or cancel it first."))

    @app.get("/api/projects/{pid}/remove-info")
    def remove_info(pid: str) -> dict:
        """Yang ditampilkan sebelum konfirmasi hapus: ukuran folder, klip jadi, apakah sedang sibuk."""
        p = open_project(pid)
        busy = any(j["project_id"] == pid and j["status"] in ("queued", "running") for j in jobs.snapshot())
        return {**project_remove.folder_info(p.path), "folder": str(p.path),
                "archive": str(project_remove.archive_root(data)), "busy": busy}

    @app.delete("/api/projects/{pid}")
    def remove_project(pid: str, files: bool = False) -> dict:
        """files=false: keluar dari daftar, folder dipindah ke data/projects-arsip. files=true: ke Recycle Bin."""
        p = open_project(pid)
        project_busy(pid)
        try:
            return project_remove.remove(p.path, data, files)
        except PermissionError:
            raise HTTPException(409, tr("Ada file proyek yang sedang dibuka (mis. video diputar). Tutup dulu lalu coba lagi.",
                                        "A project file is still open (e.g. a video playing). Close it and try again."))
        except OSError as exc:
            raise HTTPException(500, tr(f"Gagal menghapus proyek: {exc}", f"Could not delete the project: {exc}"))

    @app.post("/api/projects/{pid}/open-folder")
    def open_clips_folder(pid: str) -> dict:
        p = open_project(pid)
        folder = p.clips_dir if p.clips_dir.exists() else p.path
        system.open_folder(folder)
        return {"opened": str(folder)}

    # --- laporkan masalah (issue #31) ----------------------------------------------------------------
    @app.post("/api/report")
    def make_report(body: ReportBody) -> dict:
        pid = body.project_id
        if not pid and body.job_id:
            job = jobs.get(body.job_id)
            pid = job.project_id if job else ""
        project = open_project(pid) if pid else None
        info = report.build_report(data, body.description, project.path if project else None, body.job_id,
                                   body.include_transcript, app_root=app.state.app_root)
        return {k: v for k, v in info.items() if k != "path"} | {"folder": str(Path(info["path"]).parent)}

    def report_file(name: str) -> Path:
        f = data / report.REPORTS_DIR / name
        if not re.fullmatch(r"laporan-[\w-]+\.zip", name) or not f.is_file():
            raise HTTPException(404, tr("File laporan tidak ditemukan.", "Report file not found."))
        return f

    @app.post("/api/report/{name}/reveal")
    def reveal_report(name: str) -> dict:
        system.reveal_file(report_file(name))
        return {"ok": True}

    @app.get("/api/report/{name}")
    def download_report(name: str):
        return FileResponse(report_file(name), media_type="application/zip", filename=name)

    @app.post("/api/report-github")
    def report_github() -> dict:
        system.open_url(report.ISSUE_URL)
        return {"url": report.ISSUE_URL}

    # --- tampilan web (hasil build React) ----------------------------------------------------------
    def index_page():
        index = STATIC_DIR / "index.html"
        if not index.exists():
            return JSONResponse({"app": APP_NAME, "api": "/api", "docs": "/docs",
                                 "note": "Tampilan web belum dibangun: cd frontend/app && npm run build"})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    @app.get("/", include_in_schema=False)
    def root():
        return index_page()

    @app.get("/{rel:path}", include_in_schema=False)
    def static_or_page(rel: str):
        if rel.startswith("api/"):
            raise HTTPException(404, tr("Alamat API tidak dikenal.", "Unknown API address."))
        target = (STATIC_DIR / rel).resolve()
        if target.is_file() and STATIC_DIR.resolve() in target.parents:
            return FileResponse(target)
        if "." in rel.rsplit("/", 1)[-1]:
            return Response(status_code=404)
        return index_page()  # alamat halaman (mis. /proyek/abc) dilayani oleh React

    return app
