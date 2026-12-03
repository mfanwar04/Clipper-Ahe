"""Editor klip (issue #36): menempelkan rentang ke batas kata dan memeriksa perubahan rentang/teaser.

Rentang klip dan potongan teaser diubah pengguna di web app; aturan yang sama dengan pemilihan AI:
- klip minimal MIN_CLIP detik dan berada di dalam video;
- potongan teaser tidak boleh dari DALAM klip (tidak ada kalimat yang terdengar dua kali) dan tidak
  boleh saling bertumpuk.
Tombol -0,5/+0,5 dtk sengaja tidak ditempelkan ke kata: itu kontrol halus pengguna.
"""
from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from .models import ClipCandidate, Word
from .select import PAD_END, PAD_START
from .select.sentences import fmt_time, pad_range

MIN_CLIP = 3.0     # detik; klip lebih pendek dari ini hampir pasti salah tarik
MIN_PIECE = 0.3    # detik; potongan teaser terpendek
SNAP_RANGE = 2.0   # detik; lebih jauh dari ini tidak ada kata yang ditempeli (mis. bagian musik)
TOLERANCE = 0.05   # detik; jeda tepi teaser dan klip boleh bersentuhan sedikit
TEASER_PAD = (0.05, 0.15)  # sama dengan potongan teaser dari AI (select/hooks.py)
MANUAL_NOTE = "teaser diatur manual di editor"
OFF_NOTE = "tanpa teaser: dimatikan pengguna"


class EditError(ValueError):
    """Perubahan ditolak; pesan dalam dua bahasa (server memilih sesuai bahasa tampilan)."""

    def __init__(self, id_text: str, en_text: str):
        super().__init__(id_text)
        self.id_text, self.en_text = id_text, en_text


def _nearest(values: list[float], t: float) -> float | None:
    best = min(values, key=lambda v: abs(v - t), default=None)
    return best if best is not None and abs(best - t) <= SNAP_RANGE else None


def snap(words: list[Word], start: float, end: float, kind: str = "clip",
         edge: str = "both") -> tuple[float, float]:
    """Tempelkan `start` ke awal kata terdekat dan `end` ke akhir kata terdekat, lalu beri jeda alami
    tanpa menyentuh kata tetangga (`pad_range`). `edge` = "start", "end" atau "both" (tepi lain tetap).
    `kind` = "clip" (jeda klip AI) atau "teaser" (jeda potongan teaser)."""
    head, tail = (PAD_START, PAD_END) if kind == "clip" else TEASER_PAD
    s = _nearest([w.start for w in words], start) if edge in ("start", "both") else None
    e = _nearest([w.end for w in words], end) if edge in ("end", "both") else None
    if s is not None and e is not None and e <= s:  # dua tepi menempel ke kata yang sama atau terbalik
        e = None
    ps, pe = pad_range(words, s if s is not None else start, e if e is not None else end, head, tail)
    return (ps if s is not None else round(start, 3)), (pe if e is not None else round(end, 3))


def words_text(words: list[Word], start: float, end: float) -> str:
    """Teks kata yang (sebagian besar) berada di dalam [start, end]."""
    return " ".join(w.text for w in words if start <= (w.start + w.end) / 2 <= end).strip()


def _piece(p: Any) -> tuple[float, float]:
    try:
        a, b = (float(x) for x in p)
    except (TypeError, ValueError):
        raise EditError("Potongan teaser harus berupa [awal, akhir].", "A teaser piece must be [start, end].")
    return round(a, 3), round(b, 3)


def _rounded(pieces) -> list[tuple[float, float]]:
    return [(round(float(a), 2), round(float(b), 2)) for a, b in pieces]


def apply_edit(clip: ClipCandidate, patch: dict[str, Any], duration: float,
               words: list[Word]) -> ClipCandidate:
    """Klip baru dengan `patch` diterapkan, setelah rentang dan teaser diperiksa. Tidak menyimpan."""
    data = clip.model_dump() | patch
    try:
        new = ClipCandidate.model_validate(data)
    except ValidationError as exc:
        bad = ", ".join(str(e["loc"][0]) for e in exc.errors() if e.get("loc"))
        raise EditError(f"Isian tidak valid: {bad}", f"Invalid value: {bad}")

    if "start" in patch or "end" in patch:
        new.start, new.end = round(new.start, 3), round(min(new.end, duration or new.end), 3)
        if new.start < 0:
            raise EditError("Awal klip tidak boleh sebelum awal video.", "The clip cannot start before the video.")
        if duration and new.start >= duration:
            raise EditError("Awal klip melewati akhir video.", "The clip starts after the end of the video.")
        if new.end - new.start < MIN_CLIP:
            raise EditError(f"Klip terlalu pendek (minimal {MIN_CLIP:g} detik).",
                            f"The clip is too short (at least {MIN_CLIP:g} seconds).")

    if "teaser" in patch:
        pieces = [_piece(p) for p in patch["teaser"] or []]
        for a, b in pieces:
            where = f"{fmt_time(a)}-{fmt_time(b)}"
            if b - a < MIN_PIECE:
                raise EditError(f"Potongan teaser {where} terlalu pendek.", f"Teaser piece {where} is too short.")
            if a < 0 or (duration and b > duration + TOLERANCE):
                raise EditError(f"Potongan teaser {where} di luar video.", f"Teaser piece {where} is outside the video.")
        new.teaser = [[a, b] for a, b in pieces]
    pieces = [(a, b) for a, b in new.teaser]
    for a, b in pieces:  # juga saat hanya rentang klip yang berubah: teaser lama bisa jadi di dalam klip
        if a < new.end - TOLERANCE and b > new.start + TOLERANCE:
            where = f"{fmt_time(a)}-{fmt_time(b)}"
            raise EditError(
                f"Potongan teaser {where} ada di dalam klip: kalimatnya akan terdengar dua kali. "
                "Ambil teaser dari luar klip.",
                f"Teaser piece {where} is inside the clip: it would be heard twice. Take the teaser from outside the clip.")
    ordered = sorted(pieces)
    for (a1, b1), (a2, b2) in zip(ordered, ordered[1:]):
        if a2 < b1 - TOLERANCE:
            raise EditError(f"Potongan teaser {fmt_time(a1)} dan {fmt_time(a2)} bertumpuk.",
                            f"Teaser pieces {fmt_time(a1)} and {fmt_time(a2)} overlap.")

    if "camera" in patch:  # kamera per bagian (#37); semua "auto" = tidak perlu disimpan
        cams = [c.model_copy(update={"start": round(c.start, 2), "end": round(c.end, 2)})
                for c in new.camera if c.end > c.start]
        new.camera = cams if any(c.mode != "auto" for c in cams) else []

    if "teaser" in patch and _rounded(new.teaser) != _rounded(clip.teaser):
        if new.teaser:
            new.hook_text = " ".join(words_text(words, a, b) for a, b in pieces).strip()
            new.hook_note, new.hook_type, new.hook_score = MANUAL_NOTE, "", 0
        else:
            new.hook_note = OFF_NOTE
    return new
