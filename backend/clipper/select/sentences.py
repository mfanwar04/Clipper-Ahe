"""Memecah transkrip menjadi kalimat bernomor dan menyelaraskan batas klip ke batas kalimat."""
from __future__ import annotations

import bisect

from ..models import Sentence, Transcript, Word

END_PUNCT = (".", "?", "!", "…")
SOFT_PUNCT = (",", ";", ":")


def build_sentences(transcript: Transcript, max_seconds: float = 15.0,
                    pause_seconds: float = 0.8) -> list[Sentence]:
    words = transcript.words
    if not words:
        # cadangan: pakai segmen apa adanya
        return [Sentence(index=i, start=s.start, end=s.end, text=s.text)
                for i, s in enumerate(transcript.segments) if s.text]

    sentences: list[Sentence] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            sentences.append(Sentence(
                index=len(sentences), start=current[0].start, end=current[-1].end,
                text=" ".join(w.text for w in current).strip(),
            ))
            current.clear()

    for i, word in enumerate(words):
        if current:
            gap = word.start - current[-1].end
            span = word.end - current[0].start
            prev = current[-1].text
            if prev.endswith(END_PUNCT) or gap >= pause_seconds:
                flush()
            elif span > max_seconds and prev.endswith(SOFT_PUNCT):
                flush()
            elif span > max_seconds * 1.6:
                flush()
        current.append(word)
    flush()
    return sentences


def format_for_llm(sentences: list[Sentence]) -> str:
    return "\n".join(f"[{s.index}] {fmt_time(s.start)} {s.text}" for s in sentences)


def fmt_time(t: float) -> str:
    t = max(t, 0)
    m, s = divmod(int(t), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_time(text: str) -> float:
    """'12:30' -> 750.0, '1:02:03' -> 3723.0, '95' -> 95.0, '12.30' -> 750.0"""
    text = text.strip()
    if ":" not in text and text.count(".") == 1 and len(text.split(".")[1]) == 2:
        text = text.replace(".", ":")  # format "12.30" yang umum diketik
    parts = [float(p) for p in text.split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def snap_range(sentences: list[Sentence], start: float, end: float) -> tuple[int, int]:
    """Indeks kalimat pertama dan terakhir yang paling pas untuk rentang waktu bebas."""
    if not sentences:
        raise ValueError("Transkrip kosong.")
    starts = [s.start for s in sentences]
    # kalimat yang sedang berjalan saat `start` -> mulai dari awal kalimat itu
    i = max(bisect.bisect_right(starts, start + 0.25) - 1, 0)
    if sentences[i].end < start and i + 1 < len(sentences):
        i += 1
    j = max(bisect.bisect_right(starts, end - 0.25) - 1, i)
    return i, j
