"""Galeri gaya subtitle (issue #127): satu gambar + klip pendek asli untuk tiap gaya ASS dan Remotion.

Hasil dirender dengan kode yang sama dengan video akhir (ASS lewat `AssEngine` + FFmpeg, Remotion lewat
`motion.render_overlay`), memakai latar dan kalimat contoh pratinjau (`preview.find_sample`) dan pengaturan
subtitle yang berlaku (font, warna, ukuran, posisi, rasio). Disimpan di `data/preview/galeri/` dengan kunci
hash pengaturan di nama file: pengaturan berubah = kunci berubah = dibuat ulang, yang lama dibersihkan.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from . import fonts
from .config import Settings, SubtitleStyle, HookSettings
from .media import ffmpeg_bin
from .preview import ASPECT_H, WIDTH, PreviewError, Sample
from .render import _filter_path
from .subtitles import FONTS_DIR, motion
from .subtitles.ass import AssEngine

CLIP_LEN = 2.6     # detik klip contoh (tiga kata muncul bergantian)
POSTER_AT = 1.8    # detik di klip untuk gambar diam: ketiga kata sudah muncul dan animasi masuk selesai
FPS = 25
VERSION = 2        # naikkan bila tampilan galeri berubah (membuang cache lama)
ASS_STYLES = ["pop", "karaoke", "highlight", "minimal", "slide", "bounce", "box", "word"]
REMOTION_STYLES = ["pill", "spring", "sweep", "bigword", "underline", "card"]
ENGINES = {"ass": ASS_STYLES, "remotion": REMOTION_STYLES}
# galeri gaya judul (issue #128): gaya + animasi masuk + animasi keluar, semuanya ASS (cepat, dibuat saat diminta)
TITLE_KINDS = {
    "title-style": ("style", ["headline", "box", "dim", "accent", "clean"]),
    "title-in": ("title_in", ["pop", "slide", "zoom", "type", "drop", "fade"]),
    "title-out": ("title_out", ["fade", "zoom", "shrink", "none"]),
}
TITLE_DURATION = 2.2   # detik judul di contoh (animasi keluar terlihat)
TITLE_CLIP = 2.6       # detik klip judul
TITLE_POSTER_AT = 1.2  # animasi masuk sudah selesai, keluar belum mulai
_TITLE_FIELDS = ("position", "uppercase", "font", "font_size", "color", "outline_color", "box_color", "accent_color")
_TITLE_CHOICES = {"title-style": ("title_in", "title_out"), "title-in": ("style", "title_out"),
                  "title-out": ("style", "title_in")}  # pilihan lain yang ikut tampil di contoh
# bidang subtitle yang memengaruhi gambar contoh; mesin/gaya dipilih per kartu, enabled tidak berarti di sini
_SKIP = {"enabled", "engine", "template", "motion_template"}


def folder(data_dir: Path) -> Path:
    return data_dir / "preview" / "galeri"


def key(settings: Settings, sample: Sample) -> str:
    """Kunci cache: semua yang memengaruhi gambar contoh."""
    look = {k: v for k, v in settings.subtitle.model_dump().items() if k not in _SKIP}
    src = {"source": str(sample.source) if sample.source else "", "at": round(sample.at, 2),
           "words": [w.text for w in sample.words][:8]}
    blob = json.dumps({"v": VERSION, "look": look, "aspect": settings.export.aspect, "sample": src,
                       "fonts": [settings.subtitle.font, fonts.get(settings.subtitle.font).file]},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:10]


def title_key(kind: str, settings: Settings, sample: Sample) -> str:
    """Kunci cache contoh judul: tampilan judul + dua pilihan lain (gaya/animasi) yang ikut terlihat."""
    hook = settings.hook
    look = {f: getattr(hook, f) for f in _TITLE_FIELDS}
    look.update({f: getattr(hook, f) for f in _TITLE_CHOICES[kind]})
    src = {"source": str(sample.source) if sample.source else "", "at": round(sample.at, 2), "title": sample.title}
    blob = json.dumps({"v": VERSION, "look": look, "aspect": settings.export.aspect, "sample": src,
                       "font": fonts.get(hook.font).file}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:10]


def key_for(engine: str, settings: Settings, sample: Sample) -> str:
    return title_key(engine, settings, sample) if engine in TITLE_KINDS else key(settings, sample)


def files(data_dir: Path, engine: str, template: str, k: str) -> tuple[Path, Path]:
    """(gambar, klip) untuk satu kartu."""
    stem = f"{engine}-{template}-{k}"
    return folder(data_dir) / f"{stem}.jpg", folder(data_dir) / f"{stem}.mp4"


def ready(data_dir: Path, engine: str, template: str, k: str) -> bool:
    img, vid = files(data_dir, engine, template, k)
    return img.is_file() and vid.is_file()


def valid(engine: str, template: str) -> bool:
    if engine in TITLE_KINDS:
        return template in TITLE_KINDS[engine][1]
    return template in ENGINES.get(engine, [])


def _size(settings: Settings) -> tuple[int, int]:
    return WIDTH, ASPECT_H.get(settings.export.aspect, 960)


def _background(sample: Sample, w: int, h: int) -> tuple[list[str], str]:
    """(argumen input FFmpeg, filter) untuk latar yang terus berulang dari satu frame."""
    if sample.source is not None:
        inp = ["-ss", f"{sample.at:.3f}", "-i", str(sample.source)]
        vf = (f"crop=w='min(iw,ih*{w}/{h})':h='min(ih,iw*{h}/{w})',scale={w}:{h},setsar=1,"
              f"trim=end_frame=1,loop=loop=-1:size=1,setpts=N/{FPS}/TB,fps={FPS}")
        return inp, vf
    return ["-f", "lavfi", "-i", f"color=c=0x2b2b3a:s={w}x{h}:r={FPS}"], f"fps={FPS}"


def _ffmpeg(cmd: list[str]) -> None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise PreviewError(str(exc)) from exc
    if r.returncode != 0:
        raise PreviewError(r.stderr.strip()[-500:] or "FFmpeg gagal membuat contoh gaya")


def _finish(data_dir: Path, engine: str, template: str, k: str, mp4: Path, poster_at: float = POSTER_AT) -> None:
    """Ambil gambar diam dari klip, pindahkan keduanya ke cache (jpg dulu, mp4 terakhir = penanda siap)
    dan buang berkas lama gaya ini yang kuncinya sudah berubah."""
    img, vid = files(data_dir, engine, template, k)
    tmp_img = img.with_name(img.name + ".tmp.jpg")
    _ffmpeg([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-ss", f"{poster_at:.2f}", "-i", str(mp4),
             "-frames:v", "1", "-q:v", "3", "-y", str(tmp_img)])
    os.replace(tmp_img, img)
    os.replace(mp4, vid)
    for old in folder(data_dir).glob(f"{engine}-{template}-*"):
        if old not in (img, vid):
            old.unlink(missing_ok=True)


def _encode_args() -> list[str]:
    return ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart"]


def make_ass(settings: Settings, data_dir: Path, sample: Sample, template: str) -> None:
    """Klip + gambar contoh satu gaya ASS."""
    w, h = _size(settings)
    k = key(settings, sample)
    style = settings.subtitle.model_copy(update={"enabled": True, "engine": "ass", "template": template})
    hook = HookSettings(enabled=False)
    out_dir = folder(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ass = AssEngine().build(sample.words, CLIP_LEN, style, "", hook, w, h, Path(tmp) / "g.ass")
        inp, vf = _background(sample, w, h)
        look = f"{vf},ass={_filter_path(ass)}:fontsdir={_filter_path(FONTS_DIR)}"
        mp4 = Path(tmp) / "g.mp4"
        _ffmpeg([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *inp, "-vf", look, "-t", f"{CLIP_LEN}",
                 *_encode_args(), "-y", str(mp4)])
        _finish(data_dir, "ass", template, k, mp4)


def make_remotion(settings: Settings, data_dir: Path, sample: Sample, template: str,
                  progress: Callable[[float], None] | None = None) -> None:
    """Klip + gambar contoh satu gaya Remotion (butuh Remotion terpasang)."""
    if not motion.available():
        raise motion.MotionError("Remotion belum terpasang (Pengaturan > Subtitle > Pasang Remotion).")
    w, h = _size(settings)
    k = key(settings, sample)
    style: SubtitleStyle = settings.subtitle.model_copy(update={"enabled": True, "engine": "remotion",
                                                                "motion_template": template})
    hook = HookSettings(enabled=False)
    phrases = motion.layout_phrases(sample.words, CLIP_LEN, style, "", hook, h)
    props = motion.build_props(phrases, CLIP_LEN, style, w, h, 30)
    out_dir = folder(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        mov = motion.render_overlay(props, Path(tmp) / "o.mov", progress)
        inp, vf = _background(sample, w, h)
        mp4 = Path(tmp) / "g.mp4"
        _ffmpeg([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *inp, "-i", str(mov),
                 "-filter_complex", f"[0:v]{vf}[bg];[bg][1:v]overlay=shortest=1:format=auto,fps={FPS}[v]",
                 "-map", "[v]", "-t", f"{CLIP_LEN}", *_encode_args(), "-y", str(mp4)])
        _finish(data_dir, "remotion", template, k, mp4)


def missing_remotion(settings: Settings, data_dir: Path, sample: Sample) -> list[str]:
    k = key(settings, sample)
    return [t for t in REMOTION_STYLES if not ready(data_dir, "remotion", t, k)]


def make_title(settings: Settings, data_dir: Path, sample: Sample, kind: str, name: str) -> None:
    """Klip + gambar contoh satu gaya atau animasi judul (ASS)."""
    field = TITLE_KINDS[kind][0]
    w, h = _size(settings)
    k = title_key(kind, settings, sample)
    hook = settings.hook.model_copy(update={"enabled": True, "hide_subtitles": True, "duration": TITLE_DURATION,
                                            field: name})
    style = settings.subtitle.model_copy(update={"enabled": False})
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ass = AssEngine().build([], TITLE_CLIP, style, sample.title, hook, w, h, Path(tmp) / "t.ass")
        inp, vf = _background(sample, w, h)
        look = f"{vf},ass={_filter_path(ass)}:fontsdir={_filter_path(FONTS_DIR)}"
        mp4 = Path(tmp) / "t.mp4"
        _ffmpeg([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *inp, "-vf", look, "-t", f"{TITLE_CLIP}",
                 *_encode_args(), "-y", str(mp4)])
        _finish(data_dir, kind, name, k, mp4, TITLE_POSTER_AT)
