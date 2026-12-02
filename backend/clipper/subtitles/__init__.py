"""Slot mesin subtitle. v1: ASS (libass via FFmpeg). v2 nanti: motion graphic (Remotion)."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..config import HookSettings, SubtitleStyle
from ..models import Word

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


class SubtitleEngine(Protocol):
    name: str

    def build(self, words: list[Word], duration: float, style: SubtitleStyle, hook_text: str,
              hook: HookSettings, out_w: int, out_h: int, out_path: Path,
              breaks: list[float] | tuple = (), hook_duration: float | None = None,
              obstacles: list | None = None) -> Path:
        """Tulis berkas subtitle untuk satu klip (waktu relatif terhadap awal klip)."""
        ...


def get_engine(name: str = "ass") -> SubtitleEngine:
    from .ass import AssEngine

    engines = {"ass": AssEngine()}
    if name not in engines:
        raise ValueError(f"Mesin subtitle tidak dikenal: {name}")
    return engines[name]


def words_in_range(words: list[Word], start: float, end: float) -> list[Word]:
    """Kata-kata di dalam klip, waktunya digeser relatif terhadap awal klip."""
    out = []
    for w in words:
        if w.end <= start or w.start >= end:
            continue
        out.append(Word(start=max(w.start - start, 0.0), end=min(w.end, end) - start, text=w.text))
    return out
