"""Pembersihan hasil generate untuk menghemat ruang disk. Tidak pernah menyentuh model, pengaturan, atau API key."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


@dataclass
class ProjectUsage:
    name: str
    clips: int
    source: int
    other: int

    @property
    def total(self) -> int:
        return self.clips + self.source + self.other


def list_projects(data_dir: Path) -> list[Path]:
    return sorted(p.parent for p in (data_dir / "projects").glob("*/project.json"))


def usage(data_dir: Path) -> list[ProjectUsage]:
    out = []
    for proj in list_projects(data_dir):
        clips = dir_size(proj / "clips")
        source = sum(f.stat().st_size for f in proj.glob("source.*"))
        out.append(ProjectUsage(proj.name, clips, source, dir_size(proj) - clips - source))
    return out


def clean(data_dir: Path, mode: str) -> int:
    """Hapus sesuai mode dan kembalikan jumlah byte yang dibebaskan.

    clips : hapus hasil klip (video, subtitle, metadata) di semua proyek. Video sumber,
            transkrip, dan kandidat dipertahankan sehingga render-ulang tetap bisa dipakai.
    old   : hapus semua proyek kecuali yang terakhir.
    all   : hapus semua proyek, termasuk video sumber.
    """
    if mode not in ("clips", "old", "all"):
        raise ValueError(f"Mode tidak dikenal: {mode}")
    before = dir_size(data_dir)
    projects = list_projects(data_dir)
    if mode == "clips":
        for proj in projects:
            shutil.rmtree(proj / "clips", ignore_errors=True)
    elif mode == "old":
        for proj in projects[:-1]:
            shutil.rmtree(proj, ignore_errors=True)
    else:
        for proj in projects:
            shutil.rmtree(proj, ignore_errors=True)
    for tmp in ("bench.wav", "transcribe-test.wav", "kirim-ke-claude.zip"):
        (data_dir / tmp).unlink(missing_ok=True)
    return before - dir_size(data_dir)


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"
