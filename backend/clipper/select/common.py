"""Bagian bersama modul pemilihan klip."""
from __future__ import annotations

from ..config import Settings
from ..models import Transcript

LANG_NAMES = {"id": "Bahasa Indonesia", "en": "English"}


def language_rule(settings: Settings, transcript: Transcript, what: str) -> str:
    choice = settings.selection.metadata_language
    if choice == "auto":
        detected = LANG_NAMES.get(transcript.language, "")
        hint = f" (terdeteksi: {detected})" if detected else ""
        return f"Tulis {what} dalam bahasa yang sama dengan transkrip{hint}."
    return f"Tulis {what} dalam {LANG_NAMES[choice]}."
