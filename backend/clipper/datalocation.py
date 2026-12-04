"""Di mana folder data berada (issue #88, bagian 2 dari #43). **Hanya pustaka standar**: dipakai juga oleh
pembaru dan pemindah data yang berjalan saat app tertutup.

Urutan: variabel `CLIPPER_DATA_DIR` (tes, percobaan) > penunjuk `lokasi-data.json` di folder app (ditulis
saat data dipindah lewat Pengaturan) > bawaan `<folder app>/data`. Penunjuk tidak ikut git dan tidak disentuh
update, jadi lokasi yang dipilih tetap dipakai setelah app diperbarui.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
POINTER = "lokasi-data.json"


def builtin_dir(root: Path = APP_ROOT) -> Path:
    return Path(root) / "data"


def pointer_file(root: Path = APP_ROOT) -> Path:
    return Path(root) / POINTER


def read_pointer(root: Path = APP_ROOT) -> Path | None:
    try:
        raw = json.loads(pointer_file(root).read_text(encoding="utf-8"))
        path = raw.get("data_dir") if isinstance(raw, dict) else None
        return Path(path) if path else None
    except (OSError, ValueError):
        return None


def write_pointer(root: Path, data_dir: Path | None) -> None:
    """Simpan lokasi baru; lokasi bawaan (atau None) = penunjuk dihapus."""
    p = pointer_file(root)
    if data_dir is None or same_path(data_dir, builtin_dir(root)):
        p.unlink(missing_ok=True)
        return
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"data_dir": str(Path(data_dir))}, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def source(root: Path = APP_ROOT) -> str:
    """'env' = CLIPPER_DATA_DIR, 'pointer' = dipindah lewat Pengaturan, 'default' = folder app/data."""
    if os.environ.get("CLIPPER_DATA_DIR"):
        return "env"
    return "pointer" if read_pointer(root) else "default"


def resolve(root: Path = APP_ROOT) -> Path:
    env = os.environ.get("CLIPPER_DATA_DIR")
    if env:
        return Path(env)
    return read_pointer(root) or builtin_dir(root)


def missing_text(root: Path = APP_ROOT) -> str:
    """Pesan bila data sudah dipindah tetapi foldernya tidak ada (mis. drive eksternal dicabut); '' = aman.
    Tanpa pemeriksaan ini app akan diam-diam mulai dengan data kosong."""
    if source(root) != "pointer":
        return ""
    target = read_pointer(root)
    if target is None or target.is_dir():
        return ""
    return (f"Folder data Clipper Hebat tidak ditemukan:\n{target}\n\n"
            "Data pernah dipindah ke sana. Bila itu drive eksternal atau flashdisk, colokkan lagi lalu buka app. "
            f"Bila data memang sudah tidak ada, hapus file {pointer_file(root)} supaya app memakai folder data bawaan.")


def same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def inside(child: Path, parent: Path) -> bool:
    c = os.path.normcase(os.path.abspath(child))
    p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
    return c.startswith(p + os.sep)
