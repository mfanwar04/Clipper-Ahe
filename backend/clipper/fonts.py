"""Daftar font yang dibawa app (issue #126): nama di pengaturan -> file, nama keluarga untuk ASS, lisensi.

Semua file ada di `assets/fonts/` (OFL, Luckiest Guy Apache 2.0; file lisensi di sebelahnya), jadi jalan di
laptop mana pun tanpa pemasangan. `FONT_NAMES` dipakai pengaturan, ASS (`subtitles/ass.py`), Remotion
(`subtitles/motion.py`) dan web app (`GET /api/fonts`).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("clipper.fonts")

FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
DEFAULT = "Poppins"


@dataclass(frozen=True)
class Font:
    name: str          # nilai di pengaturan (subtitle.font / hook.font)
    family: str        # nama keluarga di file (Fontname di ASS dan nama @font-face)
    file: str          # file di assets/fonts yang dipakai ASS dan pratinjau web
    kind: str          # sans | condensed | display | rounded (pengelompokan di daftar)
    license: str
    remotion_file: str = ""   # file untuk Remotion bila beda dengan `file`
    bold: int | None = None   # Bold di ASS: None = ikut pengaturan "tebal", 0 = jangan (satu bobot saja), -1 = paksa
    fit: float = 1.0          # pengali ukuran judul agar selebar Anton (font lama = 1,0: ukuran sudah disetel pengguna)

    @property
    def path(self) -> Path:
        return FONTS_DIR / self.file

    @property
    def remotion(self) -> str:
        return self.remotion_file or self.file


# `fit` font baru = lebar "KENAPA ORANG SUKSES SELALU BANGUN PAGI HARI" Anton / lebar font itu (dibulatkan);
# tes membandingkannya dengan pengukuran Pillow
FONTS: list[Font] = [
    Font("Poppins", "Poppins", "Poppins-Bold.ttf", "sans", "OFL", remotion_file="Poppins-ExtraBold.ttf"),
    Font("Poppins ExtraBold", "Poppins ExtraBold", "Poppins-ExtraBold.ttf", "sans", "OFL", bold=0),
    Font("Poppins Black", "Poppins Black", "Poppins-Black.ttf", "sans", "OFL", bold=0),
    Font("Anton", "Anton", "Anton-Regular.ttf", "condensed", "OFL"),
    Font("Bebas Neue", "Bebas Neue", "BebasNeue-Regular.ttf", "condensed", "OFL"),
    Font("Barlow Condensed", "Barlow Condensed", "BarlowCondensed-Bold.ttf", "condensed", "OFL", bold=-1, fit=1.0),
    Font("Barlow Condensed ExtraBold", "Barlow Condensed ExtraBold", "BarlowCondensed-ExtraBold.ttf",
         "condensed", "OFL", bold=0, fit=0.99),
    Font("Archivo Black", "Archivo Black", "ArchivoBlack-Regular.ttf", "sans", "OFL", bold=0, fit=0.61),
    Font("Passion One", "Passion One", "PassionOne-Bold.ttf", "display", "OFL", bold=-1, fit=0.88),
    Font("Passion One Black", "Passion One Black", "PassionOne-Black.ttf", "display", "OFL", bold=0, fit=0.8),
    Font("Lilita One", "Lilita One", "LilitaOne-Regular.ttf", "rounded", "OFL", bold=0, fit=0.8),
    Font("Titan One", "Titan One", "TitanOne-Regular.ttf", "rounded", "OFL", bold=0, fit=0.69),
    Font("Luckiest Guy", "Luckiest Guy", "LuckiestGuy-Regular.ttf", "display", "Apache 2.0", bold=0, fit=0.81),
    Font("Bangers", "Bangers", "Bangers-Regular.ttf", "display", "OFL", bold=0, fit=1.1),
]
FONT_NAMES = [f.name for f in FONTS]
_BY_NAME = {f.name.lower(): f for f in FONTS}


def get(name: str) -> Font:
    """Font menurut nama di pengaturan (huruf besar/kecil bebas); nama tak dikenal = Poppins, dicatat di log."""
    found = _BY_NAME.get((name or "").strip().lower())
    if found is None:
        log.warning("Font %r tidak dikenal, dipakai %s", name, DEFAULT)
        return _BY_NAME[DEFAULT.lower()]
    return found


def known(name: str) -> bool:
    return (name or "").strip().lower() in _BY_NAME


def ass_bold(name: str, bold_setting: bool) -> int:
    """Nilai Bold untuk ASS (-1 = tebal, 0 = tidak)."""
    f = get(name)
    if f.bold is not None:
        return f.bold
    return -1 if bold_setting else 0


def title_size(name: str, size: float) -> float:
    """Ukuran judul setelah disesuaikan lebar font (Anton = acuan)."""
    return size * get(name).fit


def listing() -> list[dict]:
    """Untuk web app: nama, keluarga huruf, URL file, kelompok, lisensi."""
    return [{"name": f.name, "family": f.family, "file": f.file, "kind": f.kind, "license": f.license}
            for f in FONTS]
