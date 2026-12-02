"""Transkripsi audio menjadi teks dengan timestamp per kata."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..config import Settings
from ..media import extract_audio
from ..models import Transcript

ProgressFn = Callable[[float, str], None]


def transcribe(video: Path, work_dir: Path, settings: Settings,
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
    return transcribe_api(audio, key, model, base_url, language, progress)
