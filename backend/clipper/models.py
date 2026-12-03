"""Struktur data inti yang dipakai di seluruh pipeline."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Word(BaseModel):
    start: float
    end: float
    text: str
    prob: float | None = None  # keyakinan Whisper (0-1); None = tidak ada (API, transkrip lama, kata dibetulkan)
    orig: str | None = None    # teks asli Whisper bila kata ini dibetulkan pengguna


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
    source: str = "auto"  # auto | manual | guided | request
    # TEASER: potongan [awal, akhir] dari luar klip, diputar berurutan sebelum klip (waktu video sumber).
    # `hook` = JUDUL besar yang tampil setelah teaser.
    teaser: list[list[float]] = Field(default_factory=list)
    hook_text: str = ""    # isi ucapan teaser
    hook_type: str = ""    # claim | open_loop | emotion | pain_point | contrarian | number
    hook_score: float = 0  # skor "juri dingin" 1-10
    hook_note: str = ""    # catatan juri / alasan tanpa teaser

    @property
    def has_teaser(self) -> bool:
        return any(b > a for a, b in self.teaser)

    @property
    def teaser_duration(self) -> float:
        return sum(max(b - a, 0.0) for a, b in self.teaser)

    @property
    def duration(self) -> float:
        return self.end - self.start
