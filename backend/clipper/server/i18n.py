"""Bahasa pesan server untuk web app: Bahasa Indonesia (bawaan) atau English (UK).

Web app mengirim header `X-Clipper-Lang: id|en` pada setiap permintaan (bahasa tampilan yang dipilih);
middleware di app.py menyimpannya di sini selama permintaan itu. Pesan ditulis berdampingan:
`tr("teks Indonesia", "English (UK) text")`. CLI dan file .bat tetap berbahasa Indonesia.
Judul/langkah pekerjaan antrian tetap ditulis dalam bahasa Indonesia (tersimpan di jobs.json, juga dipakai
CLI) dan diterjemahkan oleh web app (frontend/app/src/i18n.ts, jobText).
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Literal

Lang = Literal["id", "en"]
_lang: ContextVar[Lang] = ContextVar("clipper_lang", default="id")


def parse_lang(header: str | None) -> Lang:
    return "en" if (header or "").strip().lower().startswith("en") else "id"


def set_lang(lang: Lang):
    return _lang.set(lang)


def reset_lang(token) -> None:
    _lang.reset(token)


def tr(id_text: str, en_text: str) -> str:
    return en_text if _lang.get() == "en" else id_text
