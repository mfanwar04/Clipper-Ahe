"""Pratinjau gaya (issue #66): satu gambar JPG dengan judul atau subtitle sesuai pengaturan sekarang.

Dipakai di Pengaturan > Judul dan Subtitle supaya pengguna melihat hasil pilihannya tanpa merender klip.
Latar = satu frame dari klip pertama proyek terbaru (dipotong tengah ke rasio export); tanpa proyek = latar
polos dengan teks contoh. Mesin selalu ASS (Remotion terlalu lambat untuk pratinjau instan).
"""
from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .config import Settings
from .media import ffmpeg_bin
from .models import Word
from .subtitles import FONTS_DIR, words_in_range
from .render import _filter_path
from .subtitles.ass import AssEngine

WIDTH = 540  # pratinjau kecil: cepat (±0,5 dtk), cukup tajam untuk menilai gaya
ASPECT_H = {"9:16": 960, "4:5": 675, "1:1": 540}
SAMPLE_TITLE = "Ini contoh judul klip kamu"
SAMPLE_WORDS = "ini contoh subtitle yang muncul di video"
SUB_AT = 1.0  # detik sampel subtitle: kata ke-2 sedang aktif
TITLE_AT = 0.6  # detik sampel judul: animasi pop sudah selesai


class PreviewError(RuntimeError):
    pass


@dataclass
class Sample:
    source: Path | None  # video sumber, None = latar polos
    at: float            # detik di video sumber untuk frame latar
    title: str
    words: list[Word]    # dimulai dari 0


def _fake_words(text: str) -> list[Word]:
    out, t = [], 0.6
    for w in text.split():
        out.append(Word(start=t, end=t + 0.32, text=w))
        t += 0.36
    return out


def find_sample(data_dir: Path) -> Sample:
    """Klip pertama (yang punya judul) dari proyek terbaru yang punya video + transkrip."""
    from .pipeline import Project

    for f in sorted((data_dir / "projects").glob("*/project.json"), reverse=True):
        try:
            p = Project(f.parent)
            if not p.source.exists():
                continue
            t = p.load_transcript()
            clips = p.load_candidates()
        except (ValueError, OSError):
            continue
        if t is None or not clips:
            continue
        clip = next((c for c in clips if c.hook.strip()), clips[0])
        words = words_in_range(t.words, clip.start, clip.start + 8)
        if len(words) < 3:
            continue
        # subtitle mulai sedikit setelah 0 agar kata ke-2 aktif di SUB_AT
        shift = SUB_AT - (words[1].start + 0.05)
        words = [w.model_copy(update={"start": w.start + shift, "end": w.end + shift}) for w in words]
        return Sample(p.source, clip.start + 1.0, clip.hook.strip() or SAMPLE_TITLE, words)
    return Sample(None, 0.0, SAMPLE_TITLE, _fake_words(SAMPLE_WORDS))


def render_preview(settings: Settings, data_dir: Path, part: Literal["title", "subtitle"],
                   out_path: Path, sample: Sample | None = None) -> Path:
    sample = sample or find_sample(data_dir)
    w, h = WIDTH, ASPECT_H.get(settings.export.aspect, 960)
    hook = settings.hook.model_copy(update={"enabled": part == "title", "hide_subtitles": True})
    style = settings.subtitle.model_copy(update={"enabled": part == "subtitle" or settings.subtitle.enabled})
    words = sample.words if part == "subtitle" else []
    at = TITLE_AT if part == "title" else SUB_AT
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ass = AssEngine().build(words, 10.0, style, sample.title if part == "title" else "", hook, w, h,
                                Path(tmp) / "p.ass")
        look = f"ass={_filter_path(ass)}:fontsdir={_filter_path(FONTS_DIR)}"
        if sample.source is not None:
            inp = ["-ss", f"{sample.at:.3f}", "-i", str(sample.source)]
            vf = (f"crop=w='min(iw,ih*{w}/{h})':h='min(ih,iw*{h}/{w})',scale={w}:{h},setsar=1,"
                  f"trim=end_frame=1,loop=loop=-1:size=1,setpts=N/25/TB,{look}")
        else:
            inp = ["-f", "lavfi", "-i", f"color=c=0x2b2b3a:s={w}x{h}:r=25"]
            vf = look
        cmd = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *inp, "-vf", vf,
               "-ss", f"{at:.2f}", "-frames:v", "1", "-q:v", "3", "-y", str(out_path)]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise PreviewError(str(exc)) from exc
    if r.returncode != 0 or not out_path.exists():
        raise PreviewError(r.stderr.strip()[-500:] or "FFmpeg gagal membuat pratinjau")
    return out_path
