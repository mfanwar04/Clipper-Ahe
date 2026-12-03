"""Bantuan sistem untuk web app: jendela pilih-file Windows dan membuka folder di Explorer.

Browser tidak pernah memberi jalur file asli, jadi jendela pilih-file dibuka oleh server (laptop yang
sama). Jendela dijalankan di proses Python terpisah supaya Tk tidak bentrok dengan thread server, dan
selalu tampil di depan. Video tidak disalin lewat browser: instan walau file berukuran GB.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

VIDEO_TYPES = "*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mts *.ts *.wmv *.flv"

_PICK_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True); root.update()
path = filedialog.askopenfilename(parent=root, title=sys.argv[1],
    filetypes=[("Video", sys.argv[2]), ("Semua file", "*.*")], initialdir=sys.argv[3] or None)
root.destroy()
sys.stdout.write(path or "")
"""


def pick_video_file(initial_dir: str = "", title: str = "Pilih video") -> str:
    """Buka jendela pilih-file Windows dan kembalikan jalurnya ("" bila dibatalkan)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    out = subprocess.run([sys.executable, "-c", _PICK_SCRIPT, title, VIDEO_TYPES, initial_dir],
                         capture_output=True, text=True, encoding="utf-8", creationflags=flags, timeout=3600)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or "Jendela pilih file gagal dibuka.").strip().splitlines()[-1])
    path = out.stdout.strip()
    return str(Path(path)) if path else ""


def open_folder(path: Path) -> None:
    """Buka folder di Windows Explorer (hanya laptop ini)."""
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - folder proyek sendiri
    else:
        subprocess.Popen(["xdg-open", str(path)])
