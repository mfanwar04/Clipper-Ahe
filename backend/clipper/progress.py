"""Tampilan progres di jendela konsol: persen, waktu berjalan, sisa waktu, dan jam selesai (per detik).

Contoh baris:
  clip01 - render video:  45.2% | berjalan 00:12 | sisa ~00:15 | selesai ~13:05:12

- Baris diperbarui tiap detik oleh thread kecil, jadi "berjalan" tetap berdetak walau langkahnya
  belum melaporkan persen baru (mis. memuat model, menunggu AI).
- Langkah tanpa persen nyata (menunggu AI) memakai perkiraan dari durasi terakhir yang tersimpan
  di data/timings.json; persennya diberi tanda "~" dan berhenti di 95% sampai benar-benar selesai.
- `note(teks)` mencetak pesan di baris sendiri tanpa merusak baris progres.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

_lock = threading.RLock()
_active: "ConsoleProgress | None" = None


def fmt_dur(seconds: float) -> str:
    """00:07, 12:34, 1:02:03."""
    s = max(int(round(seconds)), 0)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_clock(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def remaining(frac: float | None, elapsed: float, since: tuple[float, float] | None = None) -> float | None:
    """Perkiraan sisa detik, atau None bila belum bisa dihitung (persen belum cukup bergerak).
    `since` = (detik_berjalan, persen) saat persen pertama kali bergerak (lihat eta_text)."""
    if frac is None:
        return None
    if frac >= 1.0:
        return 0.0
    t1, f1 = since if since is not None else (0.0, 0.0)
    moved, took = frac - f1, elapsed - t1
    if moved >= 0.02 and took >= 2.0:
        return took * (1 - frac) / moved
    return None


def eta_text(frac: float | None, elapsed: float, now: float | None = None, approx: bool = False,
             since: tuple[float, float] | None = None) -> str:
    """'45.2% | berjalan 00:12 | sisa ~00:15 | selesai ~13:05:12' (sisa belum tampil bila belum bisa dihitung).

    Hanya ASCII: konsol Windows (cmd) menampilkan karakter seperti tanda plus-minus sebagai "?".
    `since` = (detik_berjalan, persen) saat persen pertama kali bergerak; kecepatan dihitung dari situ
    supaya jeda persiapan di awal tidak membuat sisa waktu meledak."""
    now = time.time() if now is None else now
    parts = []
    if frac is not None:
        parts.append(f"{'~' if approx else ''}{frac * 100:5.1f}%")
    parts.append(f"berjalan {fmt_dur(elapsed)}")
    if frac is not None and frac >= 1.0:
        return " | ".join(parts)
    left = remaining(frac, elapsed, since)
    if left is not None:
        parts.append(f"sisa ~{fmt_dur(left)}")
        parts.append(f"selesai ~{fmt_clock(now + left)}")
    else:
        parts.append("sisa: menghitung...")
    return " | ".join(parts)


class ConsoleProgress:
    """Pemanggil progres `(frac, label)` untuk konsol. Label baru = langkah baru (jam mulai di-reset).
    Label "clip01 - tahap" : bagian setelah " - " hanya nama tahap; jam dan sisa waktu tetap untuk clip01."""

    def __init__(self, stream=None, tick: float = 1.0, indent: str = "  "):
        self.stream = stream or sys.stdout
        self.tick, self.indent = tick, indent
        self.label: str | None = None
        self.frac: float | None = None
        self.approx = False
        self.started = 0.0
        self.since: tuple[float, float] | None = None  # (detik, persen) saat persen mulai bergerak
        self._last_draw = 0.0
        self._width = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # --- dipakai pipeline ---------------------------------------------------------------------------
    def __call__(self, frac: float | None, label: str) -> None:
        global _active
        with _lock:
            _active = self
            new_step = self.label is None or label.split(" - ")[0] != self.label.split(" - ")[0]
            if new_step:
                if self.label is not None and self.frac is not None and self.frac < 1.0:
                    self._newline()  # langkah sebelumnya tidak sampai 100%: biarkan barisnya terlihat
                self.started, self.approx, self.since = time.time(), False, None
            self.label = label
            self.frac = None if frac is None else min(max(float(frac), 0.0), 1.0)
            if self.since is None and self.frac:
                self.since = (time.time() - self.started, self.frac)
            # gambar paling sering 4x per detik (baris tidak berkedip), selalu saat langkah baru/selesai
            if new_step or (self.frac or 0) >= 1.0 or time.time() - self._last_draw >= 0.25:
                self._draw()
            if self.frac is not None and self.frac >= 1.0:
                self._newline()
                self.label = None
            else:
                self._ensure_ticker()

    def approximate(self, frac: float, label: str) -> None:
        """Persen perkiraan (tanpa laporan nyata dari langkahnya), ditandai ~."""
        self(frac, label)
        with _lock:
            self.approx = frac < 1.0
            self._draw()

    def done(self) -> None:
        with _lock:
            if self.label is not None:
                self.frac = 1.0
                self.approx = False
                self._draw()
                self._newline()
                self.label = None
            self._stop.set()

    # --- internal ----------------------------------------------------------------------------------
    def _line(self) -> str:
        return f"{self.indent}{self.label}: " + eta_text(self.frac, time.time() - self.started,
                                                         approx=self.approx, since=self.since)

    def _draw(self) -> None:
        if self.label is None:
            return
        line = self._line()
        pad = max(self._width - len(line), 0)
        self.stream.write("\r" + line + " " * pad)
        self._last_draw = time.time()
        self.stream.flush()
        self._width = len(line)

    def _newline(self) -> None:
        self.stream.write("\n")
        self.stream.flush()
        self._width = 0

    def _ensure_ticker(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()

        def run() -> None:
            while not self._stop.wait(self.tick):
                with _lock:
                    if self.label is None:
                        return
                    self._draw()

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def note(self, text: str) -> None:
        with _lock:
            if self.label is not None:
                self.stream.write("\r" + " " * self._width + "\r")
            self.stream.write(text + "\n")
            self._width = 0
            self._draw()
            self.stream.flush()


def note(text: str) -> None:
    """Cetak pesan di baris sendiri; baris progres yang aktif digambar ulang di bawahnya."""
    with _lock:
        if _active is not None:
            _active.note(text)
        else:
            print(text, flush=True)


# --- durasi yang dipelajari (untuk langkah tanpa persen nyata) ------------------------------------
def _timings_path() -> Path:
    from .config import default_data_dir

    return default_data_dir() / "timings.json"


def learned(key: str, default: float) -> float:
    try:
        return float(json.loads(_timings_path().read_text(encoding="utf-8"))[key])
    except (OSError, ValueError, KeyError, TypeError):
        return default


def remember(key: str, value: float) -> None:
    path = _timings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        data = {}
    data[key] = round(value, 3)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


@contextmanager
def waiting(progress: ConsoleProgress, label: str, key: str, units: float = 1.0, default_per_unit: float = 60.0):
    """Langkah tanpa persen nyata (mis. menunggu AI). Perkiraan total = durasi per unit terakhir x units;
    persen ±, maksimal 95% sampai selesai. Durasi nyata disimpan untuk perkiraan berikutnya."""
    expected = max(learned(key, default_per_unit) * units, 1.0)
    t0 = time.time()
    stop = threading.Event()

    def run() -> None:
        while not stop.is_set():
            progress.approximate(min((time.time() - t0) / expected, 0.95), label)
            stop.wait(1.0)

    th = threading.Thread(target=run, daemon=True)
    th.start()
    ok = False
    try:
        yield
        ok = True
    finally:
        stop.set()
        th.join()
        if ok:
            progress(1.0, label)
            remember(key, (time.time() - t0) / max(units, 1e-6))
        else:
            progress.done()


class Overall:
    """Progres gabungan beberapa pekerjaan (mis. 10 klip), ditimbang dengan bobot (durasi klip)."""

    def __init__(self, weights: list[float], title: str = "Total"):
        self.weights = [max(w, 0.001) for w in weights]
        self.total = sum(self.weights)
        self.done_w = 0.0
        self.t0 = time.time()
        self.title = title

    def header(self, index: int, name: str) -> str:
        frac = self.done_w / self.total
        return (f"{self.title} {index + 1}/{len(self.weights)} ({name}) | "
                + eta_text(frac, time.time() - self.t0))

    def finish(self, index: int) -> None:
        self.done_w += self.weights[index]

    def summary(self) -> str:
        return f"{self.title}: {len(self.weights)} selesai dalam {fmt_dur(time.time() - self.t0)}"
