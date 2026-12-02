"""Orkestrasi proyek: sumber -> transkrip -> kandidat klip -> render.

Struktur folder satu proyek:
    data/projects/<id>/
        project.json      info proyek
        source.mp4        video sumber
        transcript.json
        candidates.json
        clips/<clip>.mp4  hasil render (+ .ass, .json)
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from .config import Settings, default_data_dir
from .media import VideoInfo, probe
from .models import ClipCandidate, Transcript

log = logging.getLogger(__name__)

ProgressFn = Callable[[float, str], None]


def _noop(_: float, __: str) -> None:
    pass


class ProjectInfo(BaseModel):
    id: str
    name: str
    created: float = Field(default_factory=time.time)
    source_url: str = ""
    source_file: str = "source.mp4"
    width: int = 0
    height: int = 0
    fps: float = 0
    duration: float = 0
    has_audio: bool = True


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", text)[:50] or "video"


class Project:
    def __init__(self, path: Path):
        self.path = path
        self.info = ProjectInfo.model_validate_json((path / "project.json").read_text(encoding="utf-8"))

    # -- pembuatan ------------------------------------------------------------

    @classmethod
    def create(cls, source: str, name: str = "", data_dir: Path | None = None,
               progress: ProgressFn = _noop) -> "Project":
        root = (data_dir or default_data_dir()) / "projects"
        is_url = source.startswith(("http://", "https://"))
        if not name:
            if is_url:
                from .download import video_title

                name = video_title(source)
            else:
                name = Path(source).stem
        pid = time.strftime("%Y%m%d-%H%M%S-") + slugify(name)
        path = root / pid
        path.mkdir(parents=True)
        try:
            if is_url:
                from .download import download_video

                video = download_video(source, path, progress)
                if video.name != "source.mp4":
                    video = video.rename(path / f"source{video.suffix}")
            else:
                src = Path(source)
                if not src.exists():
                    raise FileNotFoundError(f"File tidak ditemukan: {source}")
                progress(0.0, "Menyalin video ke folder proyek")
                video = path / f"source{src.suffix.lower()}"
                shutil.copy2(src, video)
            vi = probe(video)
        except Exception:
            shutil.rmtree(path, ignore_errors=True)
            raise
        info = ProjectInfo(id=pid, name=name, source_url=source if is_url else "",
                           source_file=video.name, width=vi.width, height=vi.height, fps=vi.fps,
                           duration=vi.duration, has_audio=vi.has_audio)
        (path / "project.json").write_text(info.model_dump_json(indent=2), encoding="utf-8")
        return cls(path)

    @classmethod
    def open(cls, project_id: str, data_dir: Path | None = None) -> "Project":
        path = (data_dir or default_data_dir()) / "projects" / project_id
        if not (path / "project.json").exists():
            raise FileNotFoundError(f"Proyek tidak ditemukan: {project_id}")
        return cls(path)

    # -- properti -------------------------------------------------------------

    @property
    def source(self) -> Path:
        return self.path / self.info.source_file

    @property
    def video_info(self) -> VideoInfo:
        i = self.info
        return VideoInfo(width=i.width, height=i.height, fps=i.fps, duration=i.duration,
                         has_audio=i.has_audio)

    @property
    def clips_dir(self) -> Path:
        return self.path / "clips"

    def load_transcript(self) -> Transcript | None:
        p = self.path / "transcript.json"
        return Transcript.model_validate_json(p.read_text(encoding="utf-8")) if p.exists() else None

    def load_candidates(self) -> list[ClipCandidate]:
        p = self.path / "candidates.json"
        if not p.exists():
            return []
        return [ClipCandidate.model_validate(c) for c in json.loads(p.read_text(encoding="utf-8"))]

    def save_candidates(self, clips: list[ClipCandidate]) -> None:
        (self.path / "candidates.json").write_text(
            json.dumps([c.model_dump() for c in clips], indent=2, ensure_ascii=False), encoding="utf-8")

    def delete_source(self) -> None:
        if self.source.exists():
            self.source.unlink()

    # -- langkah pipeline ------------------------------------------------------

    def transcribe(self, settings: Settings, progress: ProgressFn = _noop) -> Transcript:
        from .transcribe import transcribe

        if not self.info.has_audio:
            raise RuntimeError("Video tidak punya audio, tidak bisa ditranskripsi.")
        t = transcribe(self.source, self.path, settings, progress)
        if not t.duration:
            t.duration = self.info.duration
        (self.path / "transcript.json").write_text(t.model_dump_json(indent=1), encoding="utf-8")
        for tmp in self.path.glob("audio*"):
            tmp.unlink(missing_ok=True)
        return t

    def _require_transcript(self) -> Transcript:
        t = self.load_transcript()
        if t is None:
            raise RuntimeError("Transkrip belum ada. Jalankan transkripsi dulu.")
        return t

    def select(self, settings: Settings, hint: str = "",
               time_range: tuple[float, float] | None = None) -> list[ClipCandidate]:
        """Mode Auto/Arahan. Hasil menggantikan kandidat lama hasil AI; klip manual dipertahankan."""
        from .select import select_clips

        clips = select_clips(self._require_transcript(), settings, hint, time_range)
        manual = [c for c in self.load_candidates() if c.source == "manual"]
        merged = clips + manual
        self._renumber(merged)
        self.save_candidates(merged)
        return merged

    def add_manual(self, settings: Settings, start: float, end: float) -> ClipCandidate:
        from .select import manual_clip

        clip = manual_clip(self._require_transcript(), settings, start, end)
        clips = self.load_candidates() + [clip]
        self._renumber(clips)
        self.save_candidates(clips)
        return clip

    @staticmethod
    def _renumber(clips: list[ClipCandidate]) -> None:
        used = {c.id for c in clips if c.id}
        n = 1
        for c in clips:
            if c.id:
                continue
            while f"clip{n:02d}" in used:
                n += 1
            c.id = f"clip{n:02d}"
            used.add(c.id)

    def render(self, clip: ClipCandidate, settings: Settings, progress: ProgressFn = _noop,
               name: str | None = None) -> Path:
        from .media import snap_to_cuts
        from .reframe import FrameFaces, analyze_faces, dead_edges, plan_reframe
        from .render import Part, output_spec, render_clip
        from .select.sentences import speech_bounds
        from .subtitles import get_engine, words_in_range
        from .subtitles.placement import face_obstacles

        stem = name or clip.id
        info = self.video_info
        spec = output_spec(settings.export, info)
        for w in spec.warnings:
            log.warning(w)
        self.clips_dir.mkdir(exist_ok=True)

        transcript = self.load_transcript()
        if transcript:  # koreksi kata berlaku juga untuk transkrip lama
            from .transcribe import apply_replacements

            apply_replacements(transcript, settings.transcription.replacements)
        all_words = transcript.words if transcript else []

        # potongan: [cold open] + klip utama
        ranges = []
        if settings.hook.spoken and clip.has_spoken_hook:
            ranges.append((clip.hook_start, clip.hook_end, True))
        ranges.append((clip.start, clip.end, False))

        progress(0.0, "Menganalisis wajah")
        parts, debug, trims, obstacles = [], [], {}, []
        for a, b, is_hook in ranges:
            # jangan melintasi pergantian adegan (mis. frame kartu pertanyaan di tepi klip)
            first_w, last_w = speech_bounds(all_words, a, b)
            a2, b2 = snap_to_cuts(self.source, a, b, first_w, last_w, info.fps)
            frames = analyze_faces(self.source, a2, b2, info, settings.reframe.analysis_fps)
            if not is_hook:
                # pangkas tepi tanpa wajah dan tanpa ucapan (kartu judul/pertanyaan yang memudar masuk)
                speech = [(w.start - a2, w.end - a2) for w in all_words if a2 <= w.start <= b2]
                head, tail = dead_edges(frames, speech, b2 - a2)
                if head or tail:
                    frames = [FrameFaces(t=f.t - head, faces=f.faces) for f in frames
                              if head <= f.t <= (b2 - a2) - tail]
                    a2, b2 = a2 + head, b2 - tail
                    trims["dead_edges"] = [round(head, 2), round(tail, 2)]
            if (a2, b2) != (a, b):
                trims["snapped_" + ("hook" if is_hook else "clip")] = [round(a2 - a, 3), round(b2 - b, 3)]
            plan = plan_reframe(frames, info, settings.export.aspect, settings.reframe, b2 - a2)
            log.info("Reframe %s [%.1f-%.1f]: %s", clip.id, a2, b2, plan.note)
            zoom = settings.hook.punch_in if is_hook else 1.0
            obstacles += face_obstacles(frames, plan, info, spec.width, spec.height, zoom,
                                        t_offset=sum(pt.duration for pt in parts))
            parts.append(Part(a2, b2, plan, zoom=zoom))
            debug.append({
                "start": a2, "end": b2, "hook": is_hook, "mode": plan.mode, "note": plan.note,
                **plan.debug,
                "frames": [{"t": round(f.t, 2), "faces": [
                    {"x": round(x.cx, 3), "w": round(x.w, 3), "mouth": round(x.mouth, 3)}
                    for x in f.faces]} for f in frames],
            })
        (self.clips_dir / f"{stem}.reframe.json").write_text(json.dumps({
            "clip": clip.id, "layout": settings.reframe.two_person_layout, "parts": debug,
        }), encoding="utf-8")
        main_plan = parts[-1].plan
        total = sum(p.duration for p in parts)

        ass_path = None
        hook_len = parts[0].duration if len(parts) > 1 else None
        if settings.subtitle.enabled or (settings.hook.enabled and clip.hook):
            words, breaks, offset = [], [], 0.0
            for part in parts:
                for w in words_in_range(all_words, part.start, part.end):
                    words.append(w.model_copy(update={"start": w.start + offset, "end": w.end + offset}))
                offset += part.duration
                breaks.append(offset)
            style = settings.subtitle
            if main_plan.mode == "stack" and style.position == "middle":
                # layout atas-bawah: posisi awal di garis tengah (lalu disesuaikan agar bebas wajah)
                style = style.model_copy(update={"position": "center"})
            hook = settings.hook if clip.hook else settings.hook.model_copy(update={"enabled": False})
            ass_path = get_engine("ass").build(
                words, total, style, clip.hook, hook, spec.width, spec.height,
                self.clips_dir / f"{stem}.ass", breaks=breaks[:-1], hook_duration=hook_len,
                obstacles=obstacles)

        out = self.clips_dir / f"{stem}.mp4"
        render_clip(self.source, info, parts, spec, ass_path, settings.watermark, out,
                    lambda f: progress(0.2 + 0.8 * f, "Merender klip"),
                    transition=settings.hook.transition)
        meta = clip.model_dump() | {"file": out.name, "encoder": spec.encoder,
                                    "width": spec.width, "height": spec.height,
                                    "duration": round(total, 2),
                                    "cold_open": hook_len is not None,
                                    "transition": settings.hook.transition,
                                    "trims": trims,
                                    "reframe": main_plan.mode, "warnings": spec.warnings}
        (self.clips_dir / f"{stem}.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        progress(1.0, "Selesai")
        return out
