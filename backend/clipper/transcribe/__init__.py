"""Transkripsi audio menjadi teks dengan timestamp per kata."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from ..config import Settings
from ..media import extract_audio
from ..models import Transcript

ProgressFn = Callable[[float, str], None]


def apply_replacements(transcript: Transcript, replacements: dict[str, str]) -> Transcript:
    """Ganti kata yang sering salah dengar (mis. nama brand). Cocok persis per kata utuh."""
    if not replacements:
        return transcript
    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(replacements, key=len, reverse=True)) + r")(?!\w)")

    def fix(text: str) -> str:
        return pattern.sub(lambda m: replacements[m.group(1)], text)

    for seg in transcript.segments:
        seg.text = fix(seg.text)
        for w in seg.words:
            w.text = fix(w.text)
    _fix_phrases(transcript, {k: v for k, v in replacements.items() if len(k.split()) > 1})
    return transcript


def _fix_phrases(transcript: Transcript, phrases: dict[str, str]) -> None:
    """Entri kamus beberapa kata (mis. "buka akhir" -> "buka Ahe") dicocokkan lintas kata; waktu kata tetap."""
    if not phrases:
        return
    from .correct import _rebuild, find_phrase, phrase_edits

    flat = [(si, w) for si, s in enumerate(transcript.segments) for w in s.words]
    words = [w for _, w in flat]
    touched: set[int] = set()
    for key in sorted(phrases, key=len, reverse=True):
        n = len(key.split())
        for at in find_phrase(words, key, exact_case=True):
            for i, text in phrase_edits(words, at, n, phrases[key]):
                words[i].text = text
                touched.add(flat[i][0])
    if touched:
        _rebuild(transcript, touched)


def transcribe(video: Path, work_dir: Path, settings: Settings,
               progress: ProgressFn | None = None) -> Transcript:
    return apply_replacements(_transcribe(video, work_dir, settings, progress),
                              settings.transcription.replacements)


def _transcribe(video: Path, work_dir: Path, settings: Settings,
                progress: ProgressFn | None = None) -> Transcript:
    cfg = settings.transcription
    language = cfg.language or None
    if cfg.engine == "local":
        from .local import transcribe_local

        audio = extract_audio(video, work_dir / "audio.wav")
        return transcribe_local(audio, cfg.local_model, cfg.device, language, progress,
                                cfg.compute_type)

    from .api import transcribe_api

    audio = extract_audio(video, work_dir / "audio.mp3", compressed=True)
    if cfg.engine == "openai":
        key, model, base_url = settings.api_key("openai"), cfg.openai_model, None
    else:
        key, model, base_url = settings.api_key("groq"), cfg.groq_model, "https://api.groq.com/openai/v1"
    if not key:
        raise RuntimeError(f"API key {cfg.engine} belum diisi di Pengaturan.")
    return transcribe_api(audio, key, model, base_url, language, progress, settings, cfg.engine)
