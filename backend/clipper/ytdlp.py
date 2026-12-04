"""Perbarui yt-dlp (pengunduh YouTube) ke versi terbaru: dipakai `update-ytdlp.bat` dan tombol di web app.

YouTube sering berubah, jadi yt-dlp sering perlu versi baru agar unduhan link tidak gagal. Hanya paket
yt-dlp yang dinaikkan (`--upgrade-package`): pustaka lain tidak disentuh, karena server app yang sedang
berjalan memakai sebagian file pustaka itu. yt-dlp sendiri murni Python, jadi aman diganti saat app jalan;
modul lamanya dibuang dari memori agar unduhan berikutnya memakai versi baru tanpa membuka ulang app."""
from __future__ import annotations

import subprocess
import sys
from typing import Callable

from .progress import waiting

TIMEOUT = 600
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # tanpa jendela konsol yang berkedip


class YtdlpError(RuntimeError):
    pass


def installed_version() -> str | None:
    """Versi yt-dlp yang terpasang di disk (bukan yang sudah dimuat di memori)."""
    proc = subprocess.run([sys.executable, "-c", "import yt_dlp.version as v; print(v.__version__)"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=_NO_WINDOW)
    out = proc.stdout.strip()
    return out.splitlines()[-1] if proc.returncode == 0 and out else None


def _forget_loaded() -> None:
    for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        del sys.modules[name]


def update(progress: Callable | None = None) -> dict:
    """`{"before", "after", "updated"}`; YtdlpError bila uv tidak ada atau pemasangan gagal."""
    from .install import uv_env
    from .updater import APP_ROOT, uv_exe

    uv = uv_exe()
    if not uv:
        raise YtdlpError("uv tidak ditemukan. Jalankan setup.bat dulu.")
    before = installed_version()
    cmd = [uv, "pip", "install", "--python", sys.executable, "--upgrade-package", "yt-dlp", "yt-dlp"]

    def run() -> subprocess.CompletedProcess:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=TIMEOUT, creationflags=_NO_WINDOW, env=uv_env(APP_ROOT))
        except subprocess.TimeoutExpired as exc:
            raise YtdlpError("Memperbarui yt-dlp terlalu lama (lebih dari 10 menit). "
                             "Periksa internet, lalu coba lagi.") from exc

    if progress is not None:
        with waiting(progress, "Memperbarui yt-dlp", "ytdlp_update_s", 1.0, 15.0):
            proc = run()
    else:
        proc = run()
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout or "").strip().splitlines()[-8:])
        raise YtdlpError("Gagal memperbarui yt-dlp (periksa internet):\n" + tail)
    _forget_loaded()
    after = installed_version()
    return {"before": before, "after": after, "updated": bool(after) and after != before}
