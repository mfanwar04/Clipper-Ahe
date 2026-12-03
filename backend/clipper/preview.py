"""Pratinjau gaya: satu gambar JPG dengan judul atau subtitle sesuai pengaturan sekarang (issue #66), dan
video pendek teaser -> transisi -> judul -> awal klip, dengan efek suara (issue #68).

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
TITLE_AT = 1.2  # detik sampel judul: animasi masuk sudah selesai (maks. 60% lama judul)


class PreviewError(RuntimeError):
    pass


@dataclass
class Sample:
    source: Path | None  # video sumber, None = latar polos
    at: float            # detik di video sumber untuk frame latar
    title: str
    words: list[Word]    # dimulai dari 0
    clip_start: float = 0.0   # awal klip di video sumber (pratinjau video)
    teaser_end: float = 0.0   # akhir potongan teaser di video sumber (pratinjau video)
    source_words: list[Word] | None = None  # kata transkrip (waktu sumber) untuk subtitle pratinjau video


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
        teaser_end = clip.teaser[0][1] if clip.teaser else max(clip.start - 4.0, TEASER_LEN)
        near = [w for w in t.words if clip.start - 30 <= w.start <= clip.start + 30]
        return Sample(p.source, clip.start + 1.0, clip.hook.strip() or SAMPLE_TITLE, words,
                      clip.start, teaser_end, near)
    return Sample(None, 0.0, SAMPLE_TITLE, _fake_words(SAMPLE_WORDS))


def render_preview(settings: Settings, data_dir: Path, part: Literal["title", "subtitle"],
                   out_path: Path, sample: Sample | None = None) -> Path:
    sample = sample or find_sample(data_dir)
    w, h = WIDTH, ASPECT_H.get(settings.export.aspect, 960)
    hook = settings.hook.model_copy(update={"enabled": part == "title", "hide_subtitles": True})
    style = settings.subtitle.model_copy(update={"enabled": part == "subtitle" or settings.subtitle.enabled})
    words = sample.words if part == "subtitle" else []
    at = min(TITLE_AT, settings.hook.duration * 0.6) if part == "title" else SUB_AT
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


TEASER_LEN = 1.4  # detik teaser di pratinjau video
MAIN_LEN = 3.6    # detik klip utama di pratinjau video (judul + sedikit subtitle)


def _sample_video(folder: Path) -> Path:
    """Video contoh (gradasi bergerak + nada pelan) bila belum ada proyek."""
    path = folder / "contoh.mp4"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                            "-i", "gradients=s=960x540:d=12:r=25:speed=0.03", "-f", "lavfi",
                            "-i", "sine=f=220:d=12,volume=0.15", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-shortest", "-y", str(path)], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise PreviewError(r.stderr.strip()[-500:] or "Video contoh gagal dibuat")
    return path


def render_preview_video(settings: Settings, data_dir: Path, out_path: Path, sample: Sample | None = None,
                         cache: Path | None = None) -> Path:
    """Video pendek dengan mesin render asli: potongan teaser (zoom pelan) -> transisi -> judul (animasi masuk/
    keluar) -> awal klip dengan subtitle, plus efek suara. Gambar dipotong tengah (tanpa analisis wajah)."""
    from .media import MediaError, probe
    from .config import ReframeSettings
    from .reframe import plan_reframe
    from .render import OutputSpec, Part, render_clip
    from .sfx import ensure_sfx, plan_events

    sample = sample or find_sample(data_dir)
    cache = cache or data_dir / "preview"
    if sample.source is None:
        src, teaser_end, clip_start = _sample_video(cache), 5.0, 6.0
        src_words = [w.model_copy(update={"start": w.start + clip_start + 2.6, "end": w.end + clip_start + 2.6})
                     for w in _fake_words(SAMPLE_WORDS)]
    else:
        src, teaser_end, clip_start = sample.source, sample.teaser_end, sample.clip_start
        src_words = sample.source_words or []
    info = probe(src)
    w, h = WIDTH, ASPECT_H.get(settings.export.aspect, 960)
    hook = settings.hook
    plan = plan_reframe([], info, settings.export.aspect, ReframeSettings(no_face_fallback="center"), MAIN_LEN)
    t0 = max(teaser_end - TEASER_LEN, 0.0)
    parts = [Part(t0, teaser_end, plan, push=max(hook.punch_in - 1.0, 0.0), kind="teaser"),
             Part(clip_start, min(clip_start + MAIN_LEN, info.duration), plan, kind="main")]
    teaser_len = parts[0].duration
    main = parts[1]  # subtitle: kata klip utama, waktunya digeser ke posisi di video pratinjau
    words = [Word(start=x.start - main.start + teaser_len, end=min(x.end, main.end) - main.start + teaser_len,
                  text=x.text) for x in src_words if main.start <= x.start < main.end]
    spec = OutputSpec(w, h, 30.0, 2.5, "libx264", [])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total = sum(p.duration for p in parts)
    with tempfile.TemporaryDirectory() as tmp:
        ass = AssEngine().build(words, total, settings.subtitle, sample.title, hook.model_copy(update={"enabled": True}),
                                w, h, Path(tmp) / "p.ass", breaks=[teaser_len], title_start=teaser_len)
        sfx = []
        if hook.sfx and info.has_audio:
            events = plan_events([(p.kind, p.duration, p.contiguous) for p in parts], True, hook.sfx_volume, hook.sfx_set)
            if hook.transition == "cut":
                events = [e for e in events if e.name != "whoosh"]
            files = ensure_sfx(cache / "_sfx", hook.sfx_set)
            sfx = [(files[e.name], e.start, e.offset, e.volume) for e in events]
        try:
            render_clip(src, info, parts, spec, ass, settings.watermark, out_path, transition=hook.transition,
                        flash_duration=hook.flash_duration, sfx=sfx)
        except MediaError as exc:
            raise PreviewError(str(exc)) from exc
    return out_path
