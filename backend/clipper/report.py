"""Laporkan masalah: satu file ZIP kecil untuk pemilik app / Claude (issue #31).

Isi: keterangan pengguna, versi app, info laptop (hasil scan), pengaturan TANPA kunci API, riwayat antrian
(pesan galat), riwayat update, log harian beberapa hari terakhir, dan data satu proyek (project.json,
candidates.json, info render tiap klip; transkrip + subtitle hanya bila dipilih). Tidak pernah berisi
video/audio. Semua isi adalah teks dan diperiksa sebelum masuk zip: kunci API yang tersimpan (atau ada di
variabel lingkungan) diganti `***`, dan folder pengguna Windows (C:\\Users\\<nama>) diganti `%USERPROFILE%`,
karena laporan bug di GitHub repo ini terbuka untuk umum.

Juga: log harian `data/logs/clipper-YYYY-MM-DD.log` (galat pekerjaan beserta detail teknis), 14 hari.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from .config import Settings

log = logging.getLogger(__name__)

REPORTS_DIR = "laporan"
LOGS_DIR = "logs"
LOG_KEEP_DAYS = 14
LOG_DAYS_IN_REPORT = 3
JOBS_IN_REPORT = 30
MAX_FILE_BYTES = 20 * 1024 * 1024  # file teks sebesar ini (mis. reframe raksasa) dilewati
ISSUE_URL = "https://github.com/mfanwar04/Clipper-Ahe/issues/new?template=laporan-bug.yml"
TEXT_SUFFIXES = {".json", ".txt", ".ass", ".log", ".jsonl"}


# --- log harian ---------------------------------------------------------------------------------------
class DailyFileHandler(logging.Handler):
    """Menulis ke data/logs/clipper-<tanggal>.log; berganti file saat tanggal berganti."""

    def __init__(self, folder: Path):
        super().__init__(logging.INFO)
        self.folder = folder
        self._day = ""
        self._stream = None
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))

    def path_for(self, day: str) -> Path:
        return self.folder / f"clipper-{day}.log"

    def emit(self, record: logging.LogRecord) -> None:
        try:
            day = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d")
            with self.lock:
                if day != self._day or self._stream is None:
                    if self._stream:
                        self._stream.close()
                    self.folder.mkdir(parents=True, exist_ok=True)
                    self._stream = open(self.path_for(day), "a", encoding="utf-8")  # noqa: SIM115
                    self._day = day
                self._stream.write(self.format(record) + "\n")
                self._stream.flush()
        except Exception:  # noqa: BLE001 - log tidak boleh menggagalkan app
            self.handleError(record)

    def close(self) -> None:
        with self.lock:
            if self._stream:
                self._stream.close()
                self._stream = None
        super().close()


def prune_logs(folder: Path, keep_days: int = LOG_KEEP_DAYS, today: datetime | None = None) -> None:
    cutoff = ((today or datetime.now()) - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    for f in folder.glob("clipper-*.log"):
        if f.stem.removeprefix("clipper-") < cutoff:
            try:
                f.unlink()
            except OSError:
                pass


def setup_daily_log(data_dir: Path) -> DailyFileHandler | None:
    """Pasang log harian untuk logger `clipper` (INFO ke atas ke file; layar tidak berubah)."""
    folder = Path(data_dir) / LOGS_DIR
    root = logging.getLogger()
    for h in root.handlers:  # layar tetap seperti sebelumnya (WARNING, atau INFO dengan -v)
        if h.level == logging.NOTSET:
            h.setLevel(root.level)
    clipper = logging.getLogger("clipper")
    if any(isinstance(h, DailyFileHandler) for h in clipper.handlers):
        return None
    try:
        prune_logs(folder)
        handler = DailyFileHandler(folder)
    except Exception:  # noqa: BLE001
        return None
    clipper.addHandler(handler)
    if clipper.level == logging.NOTSET or clipper.level > logging.INFO:
        clipper.setLevel(logging.INFO)
    return handler


# --- penyamaran ---------------------------------------------------------------------------------------
def secrets(settings: Settings | None) -> list[str]:
    """Nilai rahasia yang tidak boleh ada di laporan: kunci API tersimpan + variabel lingkungan *_KEY/TOKEN."""
    found: set[str] = set()
    if settings is not None:
        found.update(v for v in settings.api_keys.model_dump().values() if isinstance(v, str))
    for k, v in os.environ.items():
        if any(w in k.upper() for w in ("API_KEY", "TOKEN", "SECRET", "PASSWORD")):
            found.add(v)
    return sorted((s for s in found if len(s.strip()) >= 8), key=len, reverse=True)


def home_variants() -> list[str]:
    home = os.path.expanduser("~")
    if not home or home in ("~", "/", "\\") or len(home) < 4:
        return []
    out = {home, home.replace("\\", "/"), home.replace("\\", "\\\\"), home.replace("/", "\\\\")}
    return sorted(out, key=len, reverse=True)


def redact(text: str, hidden: list[str], homes: list[str] | None = None) -> str:
    for s in hidden:
        text = text.replace(s, "***")
    for h in homes if homes is not None else home_variants():
        text = text.replace(h, "%USERPROFILE%")
    return text


# --- isi laporan --------------------------------------------------------------------------------------
def _settings_view(s: Settings) -> dict:
    d = s.model_dump(mode="json")
    d["api_keys"] = {k: ("(terisi)" if v else "") for k, v in s.api_keys.model_dump().items()}
    return d


def _recent_jobs(data_dir: Path) -> list[dict]:
    try:
        jobs = json.loads((data_dir / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    jobs = jobs[-JOBS_IN_REPORT:]
    for j in jobs:  # parameter bisa berisi teks permintaan tim / jalur video: cukup namanya
        j["params"] = sorted((j.get("params") or {}).keys())
    return jobs


def _project_files(project_path: Path, include_transcript: bool) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    names = ["project.json", "candidates.json", "labels.txt"]
    if include_transcript:
        names.append("transcript.json")
    for name in names:
        f = project_path / name
        if f.is_file():
            out.append((f, f"proyek/{name}"))
    diar = project_path / "diarization.json"
    if diar.is_file():
        out.append((diar, "proyek/diarization.json"))
    clips = project_path / "clips"
    if clips.is_dir():
        for f in sorted(clips.glob("*.json")):
            if not f.name.startswith("banding_"):
                out.append((f, f"proyek/clips/{f.name}"))
        if include_transcript:  # subtitle .ass berisi ucapan, sama seperti transkrip
            for f in sorted((clips / "_ass").glob("*.ass")):
                out.append((f, f"proyek/clips/_ass/{f.name}"))
    return out


def build_report(data_dir: Path, description: str = "", project_path: Path | None = None, job_id: str = "",
                 include_transcript: bool = False, out: Path | None = None,
                 app_root: Path | None = None) -> dict:
    """Buat zip laporan dan kembalikan {path, name, size, files, project}."""
    from . import updater

    data_dir = Path(data_dir)
    try:
        settings = Settings.load(data_dir)
    except Exception:  # noqa: BLE001 - pengaturan rusak justru perlu dilaporkan
        settings = None
    hidden, homes = secrets(settings), home_variants()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if out is None:
        out = data_dir / REPORTS_DIR / f"laporan-{stamp}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    files: list[str] = []
    skipped: list[str] = []

    try:
        version = updater.current_version(app_root or updater.APP_ROOT)
    except Exception as exc:  # noqa: BLE001
        version = {"version": None, "error": str(exc)}
    jobs = _recent_jobs(data_dir)
    job = next((j for j in jobs if j.get("id") == job_id), None) if job_id else None

    tmp = out.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        def add_text(arc: str, text: str) -> None:
            z.writestr(arc, redact(text, hidden, homes))
            files.append(arc)

        def add_file(src: Path, arc: str) -> None:
            if src.suffix.lower() not in TEXT_SUFFIXES:  # video/audio/gambar tidak pernah ikut
                skipped.append(arc)
                return
            try:
                if src.stat().st_size > MAX_FILE_BYTES:
                    skipped.append(arc)
                    return
                add_text(arc, src.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                skipped.append(arc)

        def add_json(arc: str, obj) -> None:
            add_text(arc, json.dumps(obj, indent=1, ensure_ascii=False))

        if settings is not None:
            add_json("pengaturan.json", _settings_view(settings))
        else:
            add_file(data_dir / "settings.json", "pengaturan-rusak.json")  # tetap disamarkan
        for name, arc in (("system.json", "laptop.json"), ("catatan-benchmark.txt", "catatan-benchmark.txt"),
                          ("update.json", "update.json")):
            if (data_dir / name).is_file():
                add_file(data_dir / name, arc)
        if jobs:
            add_json("antrian.json", jobs)
        logs = sorted((data_dir / LOGS_DIR).glob("clipper-*.log"))[-LOG_DAYS_IN_REPORT:]
        for f in logs:
            add_file(f, f"log/{f.name}")
        if project_path is not None:
            for src, arc in _project_files(Path(project_path), include_transcript):
                add_file(src, arc)

        lines = [
            "LAPORAN MASALAH - Clipper Hebat",
            f"Dibuat: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Versi app: {version.get('version') or '?'}"
            + (f" (cabang {version['branch']}, commit {version.get('commit')})" if version.get("branch") else ""),
            f"Windows: {platform.platform()}  Python {sys.version.split()[0]}",
            f"Proyek: {Path(project_path).name if project_path else '(tidak dipilih)'}",
            "",
            "Apa yang terjadi (ditulis pengguna):",
            (description.strip() or "(kosong)"),
        ]
        if job:
            lines += ["", f"Pekerjaan: {job.get('title')} [{job.get('kind')}, {job.get('status')}]",
                      f"Pesan galat: {job.get('error') or '-'}"]
        lines += ["", "Isi zip ini:", *[f"  {f}" for f in files + ["laporan.txt"]]]
        if skipped:
            lines += ["Dilewati (bukan teks/terlalu besar/tak terbaca):", *[f"  {f}" for f in skipped]]
        lines += ["", "Tanpa video/audio. Kunci API diganti *** dan folder pengguna Windows diganti %USERPROFILE%.",
                  "Transkrip dan subtitle: " + ("ikut." if include_transcript else "tidak ikut.")]
        add_text("laporan.txt", "\r\n".join(lines) + "\r\n")  # CRLF: rapi di Notepad
    os.replace(tmp, out)
    log.info("Laporan masalah dibuat: %s (%d file)", out.name, len(files))
    return {"path": str(out), "name": out.name, "size": out.stat().st_size, "files": files,
            "project": Path(project_path).name if project_path else "", "created": time.time()}
