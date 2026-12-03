"""Hapus proyek (issue #38): dari daftar saja, atau sekalian file-nya (ke Recycle Bin).

- "Dari daftar saja": folder proyek dipindah utuh ke `data/projects-arsip/<id>`. Semua yang membaca
  `data/projects/*/project.json` (app, CLI) otomatis tidak melihatnya lagi; file (video sumber, klip
  hasil, transkrip) tetap ada di disk dan bisa dibuka lewat Explorer.
- "Sekalian file-nya": folder proyek dikirim ke Recycle Bin Windows (masih bisa dikembalikan). Bila
  Windows tidak bisa menaruhnya di Recycle Bin (mis. terlalu besar), Windows sendiri bertanya dulu
  sebelum menghapus permanen.

File asli pengguna di luar app tidak pernah disentuh: video dari disk sudah *disalin* ke folder proyek.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ARCHIVE_DIR = "projects-arsip"


def folder_info(path: Path) -> dict:
    """Ukuran folder proyek (file hard link dihitung sekali) + jumlah klip hasil render."""
    seen: set[tuple[int, int]] = set()
    total = 0
    for f in path.rglob("*"):
        try:
            st = f.lstat()
        except OSError:
            continue
        if not f.is_file():
            continue
        key = (st.st_dev, st.st_ino)
        if st.st_ino and key in seen:  # versi render = hard link ke file yang sama
            continue
        seen.add(key)
        total += st.st_size
    clips = path / "clips"
    rendered = len(list(clips.glob("*.mp4"))) if clips.exists() else 0
    return {"bytes": total, "rendered": rendered}


def archive_root(data_dir: Path) -> Path:
    return data_dir / ARCHIVE_DIR


def archive(path: Path, data_dir: Path) -> Path:
    """Pindahkan folder proyek ke arsip (keluar dari daftar app, file tetap ada)."""
    root = archive_root(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    dest = root / path.name
    n = 2
    while dest.exists():
        dest = root / f"{path.name}-{n}"
        n += 1
    os.replace(path, dest)  # satu volume: cepat, hard link versi render tetap utuh
    return dest


def recycle(path: Path) -> None:
    """Kirim folder ke Recycle Bin (Windows). Di luar Windows (tes di Linux) dihapus biasa."""
    if sys.platform != "win32":
        shutil.rmtree(path)
        return
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    FO_DELETE = 3
    FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400
    FOF_WANTNUKEWARNING = 0x4000  # tanya dulu bila ternyata harus dihapus permanen
    op = SHFILEOPSTRUCTW(wFunc=FO_DELETE, pFrom=str(path.resolve()) + "\0",
                         fFlags=FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI | FOF_WANTNUKEWARNING)
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if op.fAnyOperationsAborted:
        raise PermissionError("Penghapusan dibatalkan.")
    if rc != 0 or path.exists():
        raise OSError(f"Windows gagal memindahkan folder ke Recycle Bin (kode {rc}). "
                      "Mungkin ada file yang sedang dibuka (mis. video diputar di pemutar lain).")


def remove(path: Path, data_dir: Path, with_files: bool) -> dict:
    """Hapus proyek. Mengembalikan info untuk ditampilkan: mode, ukuran, tempat file sekarang."""
    info = folder_info(path)
    if with_files:
        recycle(path)
        return {**info, "mode": "files", "moved_to": ""}
    dest = archive(path, data_dir)
    return {**info, "mode": "list", "moved_to": str(dest)}
