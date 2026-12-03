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


def brand_rule(settings: Settings) -> str:
    """Kalimat profil brand untuk prompt AI ("" bila nama brand dikosongkan).

    Hanya untuk ejaan dan mengenali sebutan brand; AI tidak boleh menyisipkan promosi."""
    b = settings.brand
    name = b.name.strip()
    if not name:
        return ""
    desc = f" ({b.description.strip()})" if b.description.strip() else ""
    return (f"\nVideo ini milik brand \"{name}\"{desc}. Bila brand disebut, tulis namanya persis \"{name}\". "
            "Jangan menyisipkan promosi atau menyebut brand bila pembicara tidak menyebutnya.")


def add_brand_hashtags(tags: list[str], settings: Settings) -> list[str]:
    """Hashtag brand ditambahkan di akhir, tanpa dobel (huruf besar/kecil diabaikan)."""
    out = list(tags)
    seen = {t.lower() for t in out}
    for t in settings.brand.hashtags:
        t = str(t).strip().replace(" ", "")
        if not t:
            continue
        t = t if t.startswith("#") else f"#{t}"
        if t.lower() not in seen:
            out.append(t)
            seen.add(t.lower())
    return out
