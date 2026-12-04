"""Musik latar (issue #111): pustaka lagu, pilihan lagu per klip, dan kerasnya musik.

Pustaka = lagu bawaan (CC0, `clipper/assets/music/`, daftar di `music.json` di folder itu, dengan sumber dan
lisensi) + lagu yang diimpor pengguna (`data/music/`, daftar di `data/music/music.json`). Kerasnya tiap lagu
(LUFS) diukur sekali saat diimpor (bawaan: sudah tercatat), sehingga semua lagu terdengar sama keras.

Lagu per klip: `ClipCandidate.music` "" = otomatis = bergiliran dari lagu yang dipilih di pengaturan
(`MusicSettings.tracks`, kosong = semua) menurut urutan klip; "none" = tanpa musik; lainnya = id lagu itu
(berlaku juga saat musik latar di pengaturan dimatikan).
"""
from __future__ import annotations

import json
import math
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .models import ClipCandidate

ASSETS = Path(__file__).parent / "assets" / "music"
BUILTIN_PREFIX, USER_PREFIX = "bawaan:", "saya:"
NONE = "none"
EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}
MIN_SECONDS = 5.0
MEASURE_SECONDS = 600.0      # lagu panjang: cukup 10 menit pertama untuk mengukur kerasnya
DEFAULT_LUFS = -16.0         # bila pengukuran gagal
MAX_GAIN = 0.5               # volume 100 = musik 6 dB di bawah suara orang
FADE_IN, FADE_OUT = 1.0, 1.5


class MusicError(ValueError):
    def __init__(self, id_text: str, en_text: str):
        super().__init__(id_text)
        self.en = en_text


@dataclass
class Track:
    id: str
    name: str
    path: Path
    builtin: bool
    duration: float = 0.0
    lufs: float | None = None
    author: str = ""
    source: str = ""
    license: str = ""
    mood: str = ""
    extra: dict = field(default_factory=dict)

    def view(self) -> dict:
        return {"id": self.id, "name": self.name, "builtin": self.builtin, "duration": round(self.duration, 1),
                "author": self.author, "source": self.source, "license": self.license, "mood": self.mood}


def user_dir(data_dir: Path) -> Path:
    return data_dir / "music"


def _read_index(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("file")] if isinstance(data, list) else []


def _write_index(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _track(row: dict, folder: Path, prefix: str, builtin: bool) -> Track | None:
    path = folder / row["file"]
    if not path.is_file():
        return None
    return Track(id=prefix + row["file"], name=row.get("name") or path.stem, path=path, builtin=builtin,
                 duration=float(row.get("duration") or 0), lufs=row.get("lufs"), author=row.get("author", ""),
                 source=row.get("source", ""), license=row.get("license", ""), mood=row.get("mood", ""),
                 extra={"openverse": row["openverse"]} if row.get("openverse") else {})


def library(data_dir: Path, assets: Path | None = None) -> list[Track]:
    """Semua lagu yang ada: bawaan dulu, lalu yang diimpor (urutan impor)."""
    assets = ASSETS if assets is None else assets
    out = [t for row in _read_index(assets / "music.json") if (t := _track(row, assets, BUILTIN_PREFIX, True))]
    folder = user_dir(data_dir)
    out += [t for row in _read_index(folder / "music.json") if (t := _track(row, folder, USER_PREFIX, False))]
    return out


def find(tracks: list[Track], track_id: str) -> Track | None:
    return next((t for t in tracks if t.id == track_id), None)


def _safe_name(name: str) -> str:
    stem = re.sub(r"[^\w\- ]+", "", Path(name).stem, flags=re.UNICODE).strip()[:60] or "musik"
    return stem + Path(name).suffix.lower()


def import_track(data_dir: Path, src: Path, meta: dict | None = None, move: bool = False) -> Track:
    """Salin lagu ke data/music/ (nama sama = diberi nomor), ukur durasi dan kerasnya. `meta` = kolom
    tambahan pustaka (name, author, source, license; dari pencarian internet #116); `move` = pindahkan file
    (unduhan sementara) alih-alih menyalin."""
    from .media import MediaError, measure_loudness, probe_audio_duration

    src = Path(src)
    if src.suffix.lower() not in EXTENSIONS:
        raise MusicError(f"Jenis file {src.suffix or '(tanpa ekstensi)'} tidak didukung. Pakai MP3, WAV, M4A, "
                         "AAC, OGG, FLAC atau OPUS.",
                         f"File type {src.suffix or '(no extension)'} is not supported. Use MP3, WAV, M4A, AAC, "
                         "OGG, FLAC or OPUS.")
    if not src.is_file():
        raise MusicError("File musik tidak ditemukan.", "Music file not found.")
    try:
        duration = probe_audio_duration(src)
    except MediaError:
        duration = 0.0
    if duration < MIN_SECONDS:
        raise MusicError(f"File ini bukan musik yang bisa dibaca atau lebih pendek dari {MIN_SECONDS:g} detik.",
                         f"This file is not readable audio or is shorter than {MIN_SECONDS:g} seconds.")
    folder = user_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    name = _safe_name(src.name)
    dest, n = folder / name, 2
    while dest.exists():
        dest = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    if move:
        shutil.move(str(src), dest)
    else:
        shutil.copy2(src, dest)
    lufs = measure_loudness(dest, [(0.0, min(duration, MEASURE_SECONDS))])
    row = {"file": dest.name, "name": src.stem, "duration": round(duration, 2),
           "lufs": None if lufs is None else round(lufs, 1), "added": int(time.time())}
    for key in ("name", "author", "source", "license", "openverse"):
        if meta and meta.get(key):
            row[key] = meta[key]
    index = folder / "music.json"
    _write_index(index, _read_index(index) + [row])
    return _track(row, folder, USER_PREFIX, False)  # type: ignore[return-value]


def credit(track: Track | None) -> str | None:
    """Baris kredit untuk caption bila lisensinya mewajibkan nama pembuat (CC BY, #116); CC0 = None."""
    if track is None or not track.license.upper().startswith("CC BY"):
        return None
    by = f" - {track.author}" if track.author else ""
    return f"Musik: {track.name}{by} ({track.license})"


def delete_track(data_dir: Path, track_id: str) -> None:
    if not track_id.startswith(USER_PREFIX):
        raise MusicError("Musik bawaan tidak bisa dihapus; matikan saja dari giliran.",
                         "Built-in music cannot be deleted; take it out of the rotation instead.")
    folder = user_dir(data_dir)
    index = folder / "music.json"
    rows = _read_index(index)
    name = track_id.removeprefix(USER_PREFIX)
    if not any(r["file"] == name for r in rows):
        raise MusicError("Musik tidak ditemukan.", "Music not found.")
    _write_index(index, [r for r in rows if r["file"] != name])
    (folder / name).unlink(missing_ok=True)


def rotation(settings: Settings, tracks: list[Track]) -> list[Track]:
    """Lagu yang ikut bergiliran (urutan pustaka); pilihan yang sudah tidak ada diabaikan."""
    chosen = set(settings.music.tracks)
    picked = [t for t in tracks if t.id in chosen]
    return picked or tracks


def choose(clip: ClipCandidate, index: int, settings: Settings, tracks: list[Track]) -> tuple[Track | None, str]:
    """Lagu untuk klip ke-`index` (0 = pertama di daftar klip) + catatan untuk peringatan render."""
    if clip.music == NONE:
        return None, ""
    note = ""
    if clip.music:
        track = find(tracks, clip.music)
        if track is not None:
            return track, ""
        note = f"Musik \"{clip.music.split(':', 1)[-1]}\" sudah tidak ada di pustaka; "
        if not settings.music.enabled:
            return None, note + "klip dirender tanpa musik."
        note += "dipakai lagu bergiliran."
    if not settings.music.enabled:
        return None, note
    pool = rotation(settings, tracks)
    if not pool:
        return None, "Musik latar menyala tetapi pustaka musik kosong; klip dirender tanpa musik."
    return pool[index % len(pool)], note


def gain_db(track: Track, speech_lufs: float | None, volume: int) -> float:
    """Penguatan musik (dB) supaya kerasnya = suara orang di klip x volume (0-100, 100 = -6 dB)."""
    if volume <= 0:
        return -90.0
    music = track.lufs if track.lufs is not None else DEFAULT_LUFS
    speech = speech_lufs if speech_lufs is not None else -16.0
    return max(min(speech - music + 20 * math.log10(volume / 100 * MAX_GAIN), 20.0), -60.0)
