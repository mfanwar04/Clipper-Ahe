"""Antrian pekerjaan web app: satu per satu, tersimpan di data/jobs.json.

- Pekerjaan berjalan di satu thread pekerja, berurutan (laptop tidak dibebani dua proses berat).
- Status: queued (menunggu) -> running -> done | failed | cancelled. Pekerjaan yang sedang berjalan
  saat app/laptop mati ditandai "interrupted" ketika app dibuka lagi, dan bisa dicoba lagi.
- Pekerjaan yang masih menunggu tetap ada setelah app dibuka lagi dan langsung dilanjutkan.
- Progres memakai format standar app: persen, waktu berjalan, sisa waktu, jam selesai (clipper.progress).
- Batal: pekerjaan yang menunggu langsung dibatalkan; yang berjalan berhenti di laporan progres
  berikutnya (render FFmpeg dihentikan; panggilan AI yang sedang jalan ditunggu sampai selesai).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from ..progress import eta_text, fmt_clock, fmt_dur, remaining

log = logging.getLogger(__name__)

Status = Literal["queued", "running", "done", "failed", "cancelled", "interrupted"]
FINISHED = ("done", "failed", "cancelled", "interrupted")
KEEP_FINISHED = 200  # riwayat pekerjaan selesai yang disimpan


class Cancelled(Exception):
    """Dilempar dari laporan progres bila pengguna menekan Batal."""


class Job(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    kind: str
    title: str = ""
    project_id: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    status: Status = "queued"
    created: float = Field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    error: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    # progres (persen keseluruhan pekerjaan, 0-1) dan langkah yang sedang dikerjakan
    progress: float | None = None
    approx: bool = False
    step: str = ""
    since: tuple[float, float] | None = None
    cancel_requested: bool = False

    def view(self, now: float | None = None) -> dict:
        """Bentuk untuk web app: ditambah teks progres standar dan angka-angkanya."""
        now = time.time() if now is None else now
        d = self.model_dump(exclude={"since"})
        if self.status == "running" and self.started:
            elapsed = now - self.started
            left = None if self.approx and self.progress is not None and self.progress >= 0.95 \
                else remaining(self.progress, elapsed, self.since)
            d.update(elapsed=round(elapsed, 1), remaining=None if left is None else round(left, 1),
                     finish_at=None if left is None else fmt_clock(now + left),
                     text=eta_text(self.progress, elapsed, now, self.approx, self.since))
        elif self.started and self.finished:
            d.update(elapsed=round(self.finished - self.started, 1), remaining=0.0, finish_at=None,
                     text=f"selesai dalam {fmt_dur(self.finished - self.started)}")
        else:
            d.update(elapsed=None, remaining=None, finish_at=None, text="")
        return d


class Reporter:
    """Laporan progres `(frac, label)` dari pipeline ke satu pekerjaan.

    Bisa dipakai di mana pun pipeline menerima `progress`, dan juga dengan `clipper.progress.waiting`
    (langkah AI tanpa persen nyata). `part(lo, hi)` membuat laporan untuk sebagian pekerjaan
    (mis. render klip ke-2 dari 4), sehingga persen dan sisa waktu berlaku untuk seluruh pekerjaan."""

    def __init__(self, queue: "JobQueue", job: Job, lo: float = 0.0, hi: float = 1.0):
        self.queue, self.job, self.lo, self.hi = queue, job, lo, hi

    def part(self, lo: float, hi: float) -> "Reporter":
        span = self.hi - self.lo
        return Reporter(self.queue, self.job, self.lo + lo * span, self.lo + hi * span)

    def _set(self, frac: float | None, label: str, approx: bool) -> None:
        job = self.job
        with self.queue.lock:
            if frac is not None:
                frac = min(max(float(frac), 0.0), 1.0)
                overall = self.lo + frac * (self.hi - self.lo)
                job.progress = max(overall, job.progress or 0.0)
                if job.since is None and job.progress > 0 and job.started:
                    job.since = (time.time() - job.started, job.progress)
            if label:
                job.step = label
            job.approx = approx and (frac or 0) < 1.0

    def __call__(self, frac: float | None, label: str = "") -> None:
        if self.job.cancel_requested:
            raise Cancelled()
        self._set(frac, label, approx=False)

    def check(self) -> None:
        """Untuk langkah yang menunggu proses lain (mis. tes benchmark): lempar Cancelled bila Batal ditekan."""
        if self.job.cancel_requested:
            raise Cancelled()

    def approximate(self, frac: float, label: str) -> None:
        # dipanggil dari thread penghitung waktu `waiting`: jangan melempar Cancelled di sana
        self._set(frac, label, approx=True)

    def done(self) -> None:
        pass


Handler = Callable[[Job, Reporter], dict | None]


class JobQueue:
    def __init__(self, path: Path, handlers: dict[str, Handler], autostart: bool = True,
                 on_finish: Callable[[Job], Any] | None = None):
        self.path = path
        self.handlers = handlers
        # dipanggil setelah pekerjaan berakhir (notifikasi Windows + bunyi); galatnya tidak memengaruhi antrian
        self.on_finish = on_finish
        self.lock = threading.RLock()
        self._wake = threading.Condition(self.lock)
        self._stop = False
        self.jobs: list[Job] = self._load()
        self._thread: threading.Thread | None = None
        if autostart:
            self.start()

    # --- penyimpanan -------------------------------------------------------------------------------
    def _load(self) -> list[Job]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            jobs = [Job.model_validate(j) for j in raw]
        except (OSError, ValueError) as exc:
            log.warning("jobs.json tidak terbaca, antrian dimulai kosong: %s", exc)
            return []
        for j in jobs:
            if j.status == "running":  # app/laptop mati di tengah jalan
                j.status, j.finished = "interrupted", time.time()
                j.error = j.error or "Terputus: app ditutup atau laptop mati saat pekerjaan berjalan."
            j.cancel_requested = False
        return jobs

    def _save(self) -> None:
        with self.lock:
            finished = [j for j in self.jobs if j.status in FINISHED]
            drop = {j.id for j in finished[:-KEEP_FINISHED]} if len(finished) > KEEP_FINISHED else set()
            self.jobs = [j for j in self.jobs if j.id not in drop]
            data = [j.model_dump(exclude={"since"}) for j in self.jobs]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # --- dipakai API -------------------------------------------------------------------------------
    def submit(self, kind: str, title: str = "", project_id: str = "", params: dict | None = None) -> Job:
        if kind not in self.handlers:
            raise ValueError(f"Jenis pekerjaan tidak dikenal: {kind}")
        job = Job(kind=kind, title=title or kind, project_id=project_id, params=params or {})
        with self.lock:
            self.jobs.append(job)
            self._save()
            self._wake.notify_all()
        return job

    def get(self, job_id: str) -> Job | None:
        with self.lock:
            return next((j for j in self.jobs if j.id == job_id), None)

    def snapshot(self) -> list[dict]:
        with self.lock:
            now = time.time()
            return [j.view(now) for j in self.jobs]

    def view(self, job_id: str) -> dict | None:
        with self.lock:
            job = self.get(job_id)
            return job.view() if job else None

    def cancel(self, job_id: str) -> Job | None:
        with self.lock:
            job = self.get(job_id)
            if job is None:
                return None
            if job.status == "queued":
                job.status, job.finished = "cancelled", time.time()
                self._save()
            elif job.status == "running":
                job.cancel_requested = True
                job.step = "Membatalkan..."
            return job

    def retry(self, job_id: str) -> Job | None:
        """Pekerjaan yang gagal/dibatalkan/terputus dijalankan lagi (masuk ke akhir antrian)."""
        with self.lock:
            job = self.get(job_id)
            if job is None or job.status not in ("failed", "cancelled", "interrupted"):
                return job
            self.jobs.remove(job)
            job.status, job.error, job.result = "queued", "", {}
            job.started = job.finished = job.progress = job.since = None
            job.step, job.approx, job.cancel_requested = "", False, False
            job.created = time.time()
            self.jobs.append(job)
            self._save()
            self._wake.notify_all()
            return job

    # --- pekerja -----------------------------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop = False
        self._thread = threading.Thread(target=self._worker, name="clipper-jobs", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        with self.lock:
            self._stop = True
            self._wake.notify_all()
        if self._thread:
            self._thread.join(timeout)

    def wait_idle(self, timeout: float = 10.0) -> bool:
        """Untuk tes: tunggu sampai tidak ada pekerjaan yang menunggu/berjalan."""
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if not any(j.status in ("queued", "running") for j in self.jobs):
                    return True
            time.sleep(0.02)
        return False

    def _next(self) -> Job | None:
        return next((j for j in self.jobs if j.status == "queued"), None)

    def _worker(self) -> None:
        while True:
            with self.lock:
                while not self._stop and self._next() is None:
                    self._wake.wait(1.0)
                if self._stop:
                    return
                job = self._next()
                job.status, job.started, job.progress, job.since = "running", time.time(), 0.0, None
                self._save()
            self._run(job)

    def _run(self, job: Job) -> None:
        status, error, result = "done", "", {}
        log.info("Pekerjaan %s mulai: %s [%s] proyek=%s", job.id, job.title, job.kind, job.project_id or "-")
        try:
            result = self.handlers[job.kind](job, Reporter(self, job)) or {}
            if job.cancel_requested:
                status = "cancelled"
        except Cancelled:
            status = "cancelled"
        except Exception as exc:  # noqa: BLE001 - pesan apa pun ditampilkan ke pengguna
            status, error = "failed", str(exc) or exc.__class__.__name__
            log.error("Pekerjaan %s (%s) gagal:\n%s", job.id, job.kind, traceback.format_exc())
        with self.lock:
            job.status, job.error, job.result = status, error, result
            job.finished = time.time()
            if status == "done":
                job.progress, job.approx = 1.0, False
            job.cancel_requested = False
            self._save()
        log.info("Pekerjaan %s %s dalam %.0f dtk", job.id, status, job.finished - (job.started or job.finished))
        if self.on_finish:
            try:
                self.on_finish(job)
            except Exception:  # noqa: BLE001
                log.warning("Notifikasi pekerjaan %s gagal:\n%s", job.id, traceback.format_exc())
