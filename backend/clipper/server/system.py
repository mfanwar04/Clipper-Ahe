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
IMAGE_TYPES = "*.png *.jpg *.jpeg *.webp"  # logo/watermark (PNG transparan paling bagus)
AUDIO_TYPES = "*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.opus"  # musik latar (#111)

_PICK_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True); root.update()
path = filedialog.askopenfilename(parent=root, title=sys.argv[1],
    filetypes=[(sys.argv[4], sys.argv[2]), ("Semua file", "*.*")], initialdir=sys.argv[3] or None)
root.destroy()
sys.stdout.write(path or "")
"""


def pick_video_file(initial_dir: str = "", title: str = "Pilih video") -> str:
    """Buka jendela pilih-file Windows dan kembalikan jalurnya ("" bila dibatalkan)."""
    return _pick(title, VIDEO_TYPES, "Video", initial_dir)


_FOLDER_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True); root.update()
path = filedialog.askdirectory(parent=root, title=sys.argv[1], mustexist=True)
root.destroy()
sys.stdout.write(path or "")
"""


def pick_folder(title: str = "Pilih folder") -> str:
    """Jendela pilih-folder Windows; "" bila dibatalkan (pindah lokasi data, issue #88)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    out = subprocess.run([sys.executable, "-c", _FOLDER_SCRIPT, title], capture_output=True, text=True,
                         encoding="utf-8", creationflags=flags, timeout=3600)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or "Jendela pilih folder gagal dibuka.").strip().splitlines()[-1])
    path = out.stdout.strip()
    return str(Path(path)) if path else ""


def pick_image_file(title: str = "Pilih logo") -> str:
    return _pick(title, IMAGE_TYPES, "Gambar", "")


def pick_audio_file(title: str = "Pilih musik") -> str:
    return _pick(title, AUDIO_TYPES, "Musik", "")


def _pick(title: str, types: str, label: str, initial_dir: str) -> str:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    out = subprocess.run([sys.executable, "-c", _PICK_SCRIPT, title, types, initial_dir, label],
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


def reveal_file(path: Path) -> None:
    """Buka Explorer dengan file itu terpilih (mis. zip laporan, siap diseret ke WhatsApp/GitHub)."""
    if sys.platform == "win32":
        subprocess.Popen(["explorer", f"/select,{path}"])  # noqa: S603,S607
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


def open_url(url: str) -> None:
    """Buka alamat di browser bawaan Windows (tempat pengguna login GitHub)."""
    import webbrowser

    webbrowser.open(url)
