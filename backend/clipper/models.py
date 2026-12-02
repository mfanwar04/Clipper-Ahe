"""Struktur data inti yang dipakai di seluruh pipeline."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Word(BaseModel):
    start: float
    end: float
    text: str


class Segment(BaseModel):
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)


class Transcript(BaseModel):
    language: str = ""
    duration: float = 0.0
    segments: list[Segment] = Field(default_factory=list)

    @property
    def words(self) -> list[Word]:
        return [w for s in self.segments for w in s.words]


class Sentence(BaseModel):
    """Satu baris transkrip bernomor yang dikirim ke LLM."""

    index: int
    start: float
    end: float
    text: str


class ClipCandidate(BaseModel):
    id: str
    start: float
    end: float
    title: str = ""
    hook: str = ""
    score: int = 0
    reason: str = ""
    caption: str = ""
    hashtags: list[str] = Field(default_factory=list)
    source: str = "auto"  # auto | manual | guided
    # potongan "cold open": diputar di awal sebelum klip dimulai (waktu di video sumber)
    hook_start: float | None = None
    hook_end: float | None = None
    hook_text: str = ""    # kalimat yang diucapkan di cold open
    hook_type: str = ""    # claim | open_loop | emotion | pain_point | contrarian | number
    hook_score: float = 0  # skor "juri dingin" 1-10
    hook_note: str = ""    # catatan juri / alasan tanpa hook

    @property
    def has_spoken_hook(self) -> bool:
        return self.hook_start is not None and self.hook_end is not None and self.hook_end > self.hook_start

    @property
    def duration(self) -> float:
        return self.end - self.start
