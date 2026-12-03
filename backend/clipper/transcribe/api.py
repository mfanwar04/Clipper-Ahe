"""Transkripsi lewat API yang kompatibel dengan OpenAI (OpenAI Whisper, Groq)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..media import ffmpeg_bin, probe_audio_duration, run
from ..models import Segment, Transcript, Word

# batas upload API sekitar 25 MB; potong per 20 menit (MP3 48 kbps ≈ 7 MB)
CHUNK_SECONDS = 20 * 60


def _split(audio: Path, duration: float) -> list[tuple[Path, float]]:
    if duration <= CHUNK_SECONDS + 60:
        return [(audio, 0.0)]
    chunks = []
    start = 0.0
    i = 0
    while start < duration:
        out = audio.with_name(f"{audio.stem}_part{i}{audio.suffix}")
        run([ffmpeg_bin(), "-y", "-v", "error", "-ss", f"{start}", "-t", f"{CHUNK_SECONDS}",
             "-i", str(audio), "-c", "copy", str(out)])
        chunks.append((out, start))
        start += CHUNK_SECONDS
        i += 1
    return chunks


def _as_dict(obj) -> dict:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return dict(obj)


def transcribe_api(audio: Path, api_key: str, model: str, base_url: str | None,
                   language: str | None,
                   progress: Callable[[float, str], None] | None = None,
                   settings=None, provider: str = "openai") -> Transcript:
    from openai import OpenAI

    from .. import usage

    client = OpenAI(api_key=api_key, base_url=base_url)
    duration = probe_audio_duration(audio)
    chunks = _split(audio, duration)
    segments: list[Segment] = []
    detected = ""
    for n, (path, offset) in enumerate(chunks):
        if progress:
            progress(n / len(chunks), "Transkripsi lewat API")
        kwargs = dict(
            model=model,
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"],
        )
        if language:
            kwargs["language"] = language
        with usage.timer() as took, open(path, "rb") as fh:
            resp = _as_dict(client.audio.transcriptions.create(file=fh, **kwargs))
        if settings is not None:  # ditagih per menit audio yang dikirim
            part = min(CHUNK_SECONDS, duration - offset) if len(chunks) > 1 else duration
            usage.record(settings, kind="transcribe", provider=provider, model=model,
                         audio_seconds=max(part, 0.0), seconds=took[0])
        detected = detected or (resp.get("language") or "")
        words = [
            Word(start=float(w["start"]) + offset, end=float(w["end"]) + offset,
                 text=str(w["word"]).strip())
            for w in (resp.get("words") or [])
            if str(w.get("word", "")).strip()
        ]
        raw_segments = resp.get("segments") or []
        if not raw_segments and words:
            raw_segments = [{"start": words[0].start - offset, "end": words[-1].end - offset,
                             "text": " ".join(w.text for w in words)}]
        wi = 0
        for s in raw_segments:
            s_start, s_end = float(s["start"]) + offset, float(s["end"]) + offset
            seg_words = []
            while wi < len(words) and words[wi].start < s_end:
                seg_words.append(words[wi])
                wi += 1
            segments.append(Segment(start=s_start, end=s_end, text=str(s["text"]).strip(),
                                    words=seg_words))
        if wi < len(words) and segments:  # sisa kata di ujung chunk
            segments[-1].words.extend(words[wi:])
    if progress:
        progress(1.0, "Transkripsi selesai")
    lang = _normalize_language(detected or (language or ""))
    return Transcript(language=lang, duration=duration, segments=segments)


def _normalize_language(lang: str) -> str:
    """API OpenAI mengembalikan nama bahasa ('indonesian'); seragamkan jadi kode ('id')."""
    mapping = {"indonesian": "id", "english": "en", "malay": "ms"}
    return mapping.get(lang.lower(), lang.lower())
