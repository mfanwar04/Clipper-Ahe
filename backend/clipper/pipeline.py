"""Orkestrasi proyek: sumber -> transkrip -> kandidat klip -> render.

Struktur folder satu proyek:
    data/projects/<id>/
        project.json      info proyek
        source.mp4        video sumber
        transcript.json
        candidates.json
        clips/<clip>.mp4  hasil render (+ .json; clips/_ass/<clip>.ass = subtitle yang dibakar)
"""
from __future__ import annotations

import json
import logging
import os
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
FACE_SHARE = 0.4  # progres satu klip: analisis wajah 0-40%, render 40-100%
MOTION_SHARE = 0.7  # progres satu klip saat memakai Remotion: wajah 0-40%, subtitle 40-70%, render 70-100%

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
    # preset gaya video untuk proyek ini (clipper/presets.py, issue #72); "" = pengaturan umum
    preset: str = ""


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", text)[:50] or "video"


TITLE_LOOK = ("style", "position", "uppercase", "font", "font_size", "color", "outline_color", "box_color",
              "accent_color", "duration", "title_in", "title_out", "punch_in", "flash_duration", "sfx", "sfx_volume",
              "sfx_set")


def look_signature(settings: Settings) -> dict:
    """Pengaturan tampilan judul + subtitle yang dipakai render (dibandingkan antar-versi render)."""
    return {"title": settings.hook.model_dump(include=set(TITLE_LOOK)), "subtitle": settings.subtitle.model_dump()}


def teaser_choice(clip: ClipCandidate, start: float, end: float) -> str:
    """Pilihan kamera untuk potongan teaser [start, end]: bagian teaser tersimpan yang paling banyak
    bertumpuk dengannya (waktu potongan bisa sedikit bergeser karena menempel ke potongan adegan)."""
    best, mode = 0.0, "auto"
    for c in clip.camera:
        overlap = min(c.end, end) - max(c.start, start)
        if c.kind == "teaser" and overlap > best:
            best, mode = overlap, c.mode
    return mode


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
                progress(1.0, "Menyalin video ke folder proyek")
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

    def save_transcript(self, t: Transcript) -> None:
        (self.path / "transcript.json").write_text(
            t.model_dump_json(indent=1, exclude_none=True), encoding="utf-8")

    def load_candidates(self) -> list[ClipCandidate]:
        p = self.path / "candidates.json"
        if not p.exists():
            return []
        return [ClipCandidate.model_validate(c) for c in json.loads(p.read_text(encoding="utf-8"))]

    def set_preset(self, preset_id: str) -> None:
        self.info.preset = preset_id
        (self.path / "project.json").write_text(self.info.model_dump_json(indent=2), encoding="utf-8")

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
        with self.usage_scope():
            t = transcribe(self.source, self.path, settings, progress)
        if not t.duration:
            t.duration = self.info.duration
        self.save_transcript(t)
        for tmp in self.path.glob("audio*"):
            tmp.unlink(missing_ok=True)
        return t

    def usage_scope(self):
        """Panggilan AI di dalam blok ini dicatat atas nama proyek ini (clipper/usage.py)."""
        from . import usage

        return usage.scope(self.info.id, self.path.parent.parent)

    def _require_transcript(self) -> Transcript:
        t = self.load_transcript()
        if t is None:
            raise RuntimeError("Transkrip belum ada. Jalankan transkripsi dulu.")
        return t

    def select(self, settings: Settings, hint: str = "",
               time_range: tuple[float, float] | None = None) -> list[ClipCandidate]:
        """Mode Auto/Arahan. Hasil menggantikan kandidat lama hasil AI; klip manual dipertahankan."""
        from .select import select_clips

        with self.usage_scope():
            clips = select_clips(self._require_transcript(), settings, hint, time_range)
        manual = [c for c in self.load_candidates() if c.source == "manual"]
        merged = clips + manual
        self._renumber(merged)
        self.save_candidates(merged)
        return merged

    def add_manual(self, settings: Settings, start: float, end: float) -> ClipCandidate:
        from .select import manual_clip

        with self.usage_scope():
            clip = manual_clip(self._require_transcript(), settings, start, end)
        clips = self.load_candidates() + [clip]
        self._renumber(clips)
        self.save_candidates(clips)
        return clip

    def add_requests(self, settings: Settings, requests, progress: ProgressFn = _noop) -> list[ClipCandidate]:
        """Tambahkan klip dari daftar permintaan (clipper.requests) ke kandidat proyek ini."""
        from .select import request_clips

        with self.usage_scope():
            new = request_clips(self._require_transcript(), settings, requests, progress)
        clips = self.load_candidates() + new
        self._renumber(clips)
        self.save_candidates(clips)
        return new

    def rehook(self, clip_id: str, settings: Settings, retitle: bool = False) -> tuple[ClipCandidate, bool]:
        """AI mencari teaser LAIN untuk satu klip (editor / menu Review). Potongan teaser klip lain dan
        teaser klip ini sekarang tidak boleh dipakai. `retitle` = judul di video ikut diganti (kecuali
        judul dari daftar permintaan tim). Bila tidak ada teaser baru, teaser lama tetap dipakai.
        Hasil: (klip tersimpan, ada teaser baru)."""
        from .select.hooks import engineer_hooks
        from .select.sentences import build_sentences

        if not settings.hook.spoken:
            raise ValueError("Teaser dimatikan di Pengaturan > Judul & teaser.")
        t = self._require_transcript()
        clips = self.load_candidates()
        clip = next((c for c in clips if c.id == clip_id), None)
        if clip is None:
            raise ValueError(f"Klip {clip_id} tidak ditemukan.")
        taken = [(a, b) for c in clips for a, b in c.teaser]
        work = clip.model_copy(deep=True)
        work.teaser = []
        forced = settings.model_copy(update={"hook": settings.hook.model_copy(update={"always_teaser": True})})
        with self.usage_scope():
            engineer_hooks([work], build_sentences(t), t.words, forced, t, taken=taken, require_pieces=True)
        if work.hook_note.startswith("teaser dilewati"):  # panggilan AI gagal (kunci, jaringan, saldo)
            raise ValueError("AI gagal mencari teaser: " + work.hook_note.split(": ", 1)[-1])

        clips = self.load_candidates()  # bisa berubah selama AI bekerja (mis. klip lain diedit)
        clip = next((c for c in clips if c.id == clip_id), None)
        if clip is None:
            raise ValueError(f"Klip {clip_id} sudah dibuang dari daftar.")
        found = bool(work.teaser)
        if found:
            clip.teaser, clip.hook_text, clip.hook_type = work.teaser, work.hook_text, work.hook_type
            clip.hook_score, clip.hook_note = work.hook_score, work.hook_note
        else:
            clip.hook_note = work.hook_note + ("; teaser lama tetap dipakai" if clip.teaser else "")
        if retitle and clip.source != "request" and work.hook:
            clip.hook = work.hook
        self.save_candidates(clips)
        return clip, found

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

    def _music(self, clip: ClipCandidate, settings: Settings, info: VideoInfo, parts: list, title_start: float,
               total: float, loudness: float | None, spec) -> tuple:
        """(MusicMix atau None, info lagu untuk clips/<klip>.json). Catatan masuk ke peringatan render."""
        from . import music
        from .render import MusicMix

        if clip.music == music.NONE or not (settings.music.enabled or clip.music):
            return None, None
        tracks = music.library(self.path.parent.parent)
        order = [c.id for c in self.load_candidates()]
        index = order.index(clip.id) if clip.id in order else 0
        track, note = music.choose(clip, index, settings, tracks)
        if note:
            spec.warnings.append(note)
            log.warning(note)
        if track is None:
            return None, None
        if not info.has_audio:
            spec.warnings.append("Video sumber tanpa suara; musik latar dilewati.")
            return None, None
        if loudness is None:
            from .media import measure_loudness, merge_ranges

            loudness = measure_loudness(self.source, merge_ranges([(pt.start, pt.end) for pt in parts]))
        start = title_start if settings.music.start == "main" else 0.0
        if total - start < 1.0:
            return None, None
        gain = music.gain_db(track, loudness, settings.music.volume)
        mix = MusicMix(track.path, gain, start=start, duck=settings.music.ducking)
        return mix, {"id": track.id, "name": track.name, "volume": settings.music.volume,
                     "ducking": settings.music.ducking, "start": settings.music.start,
                     "gain_db": round(gain, 1), "credit": music.credit(track)}

    def _voice_at(self, start: float):
        """Pemilih pembicara dari suara untuk rentang yang dimulai di `start` (waktu sumber), atau None.
        Analisis suara baru berjalan saat pertama kali ada klip 2 orang yang membutuhkannya."""
        from .diarize import Voice

        if getattr(self, "_voice", None) is None:
            self._voice = Voice(self.path, self.source)
        voice = self._voice
        return lambda ts, mouth, seen, min_shot: voice.choose([start + t for t in ts], mouth, seen, min_shot)

    def _motion_overlay(self, words, total, style, hook_text, hook, spec, info, breaks, title_start, obstacles,
                        out_path: Path, stem: str, progress: ProgressFn) -> Path | None:
        """Lapisan caption Remotion. Gagal/belum terpasang = None + peringatan (render lanjut dengan ASS)."""
        from .subtitles import motion

        try:
            phrases = motion.layout_phrases(words, total, style, hook_text, hook, spec.height, breaks=breaks,
                                            title_start=title_start, obstacles=obstacles)
            props = motion.build_props(phrases, total, style, spec.width, spec.height, spec.fps or info.fps)
            span = MOTION_SHARE - FACE_SHARE
            return motion.render_overlay(props, out_path, lambda f: progress(
                FACE_SHARE + span * min(f, 0.999), f"{stem} - subtitle Remotion"))
        except motion.MotionError as exc:
            msg = f"Subtitle Remotion tidak dipakai, kembali ke gaya biasa: {exc}"
            log.warning(msg)
            spec.warnings.append(msg)
            return None

    def render(self, clip: ClipCandidate, settings: Settings, progress: ProgressFn = _noop,
               name: str | None = None) -> Path:
        from .media import snap_to_cuts
        from .reframe import FrameFaces, analyze_faces, dead_edges, plan_choices, plan_forced
        from .render import Part, output_spec, render_clip
        from .select.sentences import speech_bounds
        from .subtitles import get_engine, words_in_range
        from .presets import effective
        from .subtitles.placement import face_obstacles

        settings, preset_note = effective(settings, self.info.preset)
        stem = name or clip.id
        info = self.video_info
        # progres satu klip: analisis wajah 0-40%, render 40-100% (jam & sisa waktu untuk seluruh klip)
        face_total = sum(b - a for a, b in (clip.teaser or [])) + (clip.end - clip.start)
        face_done = [0.0]

        def face_progress(span: float):
            base = face_done[0]

            def cb(f: float) -> None:
                frac = (base + f * span) / max(face_total, 1e-6)
                progress(FACE_SHARE * min(frac, 1.0), f"{stem} - analisis wajah")
            face_done[0] += span
            return cb
        spec = output_spec(settings.export, info)
        if preset_note:
            spec.warnings.append(preset_note)
        for w in spec.warnings:
            log.warning(w)
        self.clips_dir.mkdir(exist_ok=True)

        transcript = self.load_transcript()
        if transcript:  # koreksi kata berlaku juga untuk transkrip lama
            from .transcribe import apply_replacements

            apply_replacements(transcript, settings.transcription.replacements)
        all_words = transcript.words if transcript else []
        aspect = settings.export.aspect
        # teaser selalu satu orang di layar (seperti montase di video acuan)
        single = settings.reframe.model_copy(
            update={"two_person_layout": "switch"} if settings.reframe.two_person_layout == "auto" else {})

        progress(0.0, f"{stem} - analisis wajah")
        parts: list[Part] = []
        debug, trims, obstacles = [], {}, []

        def add(part: Part, frames, label: str, choice: str = "auto") -> None:
            nonlocal obstacles
            zoom_for_faces = 1.0 + part.push if part.push else part.zoom
            obstacles += face_obstacles(frames, part.plan, info, spec.width, spec.height, zoom_for_faces,
                                        t_offset=sum(pt.duration for pt in parts))
            parts.append(part)
            debug.append({
                "kind": part.kind, "start": part.start, "end": part.end, "mode": part.plan.mode,
                "choice": choice, "note": part.plan.note, **part.plan.debug,
                "frames": [{"t": round(f.t, 2), "faces": [
                    {"x": round(x.cx, 3), "y": round(x.cy, 3), "w": round(x.w, 3), "mouth": round(x.mouth, 3),
                     "motion": round(x.motion, 4)}
                    for x in f.faces]} for f in frames],
            })

        # --- teaser: potongan dari luar klip, montase cepat ---------------------------------
        if settings.hook.spoken and clip.has_teaser:
            for k, (a, b) in enumerate(clip.teaser):
                fw, lw = speech_bounds(all_words, a, b)
                a2, b2 = snap_to_cuts(self.source, a, b, fw, lw, info.fps)
                frames = analyze_faces(self.source, a2, b2, info, settings.reframe.analysis_fps,
                                       face_progress(b - a))
                choice = teaser_choice(clip, a, b)
                plan = plan_forced(frames, info, aspect, single, b2 - a2, choice, self._voice_at(a2))
                add(Part(a2, b2, plan, push=max(settings.hook.punch_in - 1.0, 0.0), kind="teaser"),
                    frames, f"teaser{k}", choice)

        # --- klip utama ------------------------------------------------------------------------
        a, b = clip.start, clip.end
        fw, lw = speech_bounds(all_words, a, b)
        a2, b2 = snap_to_cuts(self.source, a, b, fw, lw, info.fps)
        frames = analyze_faces(self.source, a2, b2, info, settings.reframe.analysis_fps,
                               face_progress(b - a))
        speech = [(w.start - a2, w.end - a2) for w in all_words if a2 <= w.start <= b2]
        head, tail = dead_edges(frames, speech, b2 - a2)
        if head or tail:
            frames = [FrameFaces(t=f.t - head, faces=f.faces) for f in frames if head <= f.t <= (b2 - a2) - tail]
            a2, b2 = a2 + head, b2 - tail
            trims["dead_edges"] = [round(head, 2), round(tail, 2)]
        if (a2, b2) != (a, b):
            trims["snapped_clip"] = [round(a2 - a, 3), round(b2 - b, 3)]
        title_start = sum(pt.duration for pt in parts)
        choices = [(c.start - a2, c.end - a2, c.mode) for c in clip.camera if c.kind == "main"]
        for n, (s0, s1, plan, choice) in enumerate(plan_choices(frames, info, aspect, settings.reframe, b2 - a2,
                                                                choices, self._voice_at(a2))):
            sub = [FrameFaces(t=f.t - s0, faces=f.faces) for f in frames if s0 <= f.t < s1]
            add(Part(a2 + s0, a2 + s1, plan, kind="main", contiguous=n > 0), sub, f"main{n}", choice)
        (self.clips_dir / f"{stem}.reframe.json").write_text(json.dumps({
            "clip": clip.id, "layout": settings.reframe.two_person_layout, "parts": debug,
        }), encoding="utf-8")
        total = sum(pt.duration for pt in parts)

        # --- subtitle + judul ----------------------------------------------------------------
        ass_path = overlay_path = None
        render_lo = FACE_SHARE  # progres: analisis wajah [Remotion] lalu render video
        # .ass TIDAK disimpan di samping .mp4: pemutar (VLC/MPC) memuat otomatis subtitle berawalan sama
        # dan menumpuknya di atas teks yang sudah dibakar, dengan font pengganti yang jelek.
        ass_dir = self.clips_dir / "_ass"
        ass_dir.mkdir(exist_ok=True)
        (self.clips_dir / f"{stem}.ass").unlink(missing_ok=True)  # sisa dari versi lama
        if settings.subtitle.enabled or (settings.hook.enabled and clip.hook):
            words, breaks, offset = [], [], 0.0
            for i, part in enumerate(parts):
                if i and not part.contiguous:
                    breaks.append(offset)  # frasa subtitle tidak melewati sambungan teaser/klip
                for w in words_in_range(all_words, part.start, part.end):
                    words.append(w.model_copy(update={"start": w.start + offset, "end": w.end + offset}))
                offset += part.duration
            hook = settings.hook if clip.hook else settings.hook.model_copy(update={"enabled": False})
            sub_style = settings.subtitle
            if sub_style.enabled and sub_style.engine == "remotion" and words:
                overlay_path = self._motion_overlay(words, total, sub_style, clip.hook, hook, spec, info, breaks,
                                                    title_start, obstacles, ass_dir / f"{stem}.mov", stem, progress)
                if overlay_path is not None:  # subtitle dari Remotion; ASS hanya untuk judul
                    render_lo = MOTION_SHARE
                    sub_style = sub_style.model_copy(update={"enabled": False})
            ass_path = get_engine("ass").build(
                words, total, sub_style, clip.hook, hook, spec.width, spec.height,
                ass_dir / f"{stem}.ass", breaks=breaks, title_start=title_start,
                obstacles=obstacles)

        # --- efek suara buatan app (whoosh di kilatan, hit saat judul, swish antar-teaser) ----------
        sfx_events, sfx_inputs = [], []
        if settings.hook.sfx and info.has_audio:
            from .sfx import ensure_sfx, plan_events, speech_gain

            main_parts = [pt for pt in parts if pt.kind == "main"]
            gain = speech_gain(self.source, main_parts[0].start, main_parts[-1].end) if main_parts else 1.0
            sfx_events = plan_events([(pt.kind, pt.duration, pt.contiguous) for pt in parts],
                                     title_shown=bool(settings.hook.enabled and clip.hook),
                                     volume=settings.hook.sfx_volume * gain,
                                     sfx_set=settings.hook.sfx_set)
            if settings.hook.transition == "cut":  # tanpa kilatan, tanpa whoosh
                sfx_events = [e for e in sfx_events if e.name != "whoosh"]
            if sfx_events:
                files = ensure_sfx(self.clips_dir / "_sfx", settings.hook.sfx_set)
                sfx_inputs = [(files[e.name], e.start, e.offset, e.volume) for e in sfx_events]

        # --- kerasnya suara: samakan ke target (mis. -14 LUFS) dengan satu penguatan tetap -----------
        gain_db, loudness = 0.0, None
        if settings.export.loudness_target and info.has_audio:
            from .media import measure_loudness, merge_ranges

            loudness = measure_loudness(self.source, merge_ranges([(pt.start, pt.end) for pt in parts]))
            if loudness is not None:
                gain_db = max(min(settings.export.loudness_target - loudness, 15.0), -12.0)

        # --- musik latar (#111): bergiliran dari pustaka, atau lagu pilihan klip ini ---------------------
        music_mix, music_info = self._music(clip, settings, info, parts, title_start, total, loudness, spec)
        # kredit lagu CC BY untuk caption (#116); di luar music_track supaya render lama tanpa kolom ini
        # tidak dihitung "musik berubah" di versi render
        music_credit = music_info.pop("credit", None) if music_info else None

        out = self.clips_dir / f"{stem}.mp4"
        # render ke file sementara lalu diganti sekaligus: selama render, web app dan pemutar tidak melihat
        # file setengah jadi, dan hasil lama tetap utuh bila render gagal/dibatalkan
        tmp = self.clips_dir / "_tmp" / f"{stem}.mp4"
        tmp.parent.mkdir(exist_ok=True)
        render_clip(self.source, info, parts, spec, ass_path, settings.watermark, tmp,
                    lambda f: progress(render_lo + (1 - render_lo) * min(f, 0.999), f"{stem} - render video"),
                    transition=settings.hook.transition, flash_duration=settings.hook.flash_duration,
                    sfx=sfx_inputs, audio_gain_db=gain_db, overlay_path=overlay_path, music=music_mix)
        if overlay_path is not None:
            overlay_path.unlink(missing_ok=True)  # lapisan ProRes besar: hanya perlu selama render
        modes = sorted({pt.plan.mode for pt in parts if pt.kind == "main"})
        meta = clip.model_dump() | {"file": out.name, "encoder": spec.encoder,
                                    "width": spec.width, "height": spec.height,
                                    "duration": round(total, 2),
                                    "teaser_seconds": round(title_start, 2),
                                    "transition": settings.hook.transition,
                                    # gaya judul + subtitle (perubahan = "tampilan" di versi render)
                                    "style": look_signature(settings),
                                    "sfx": [{"name": e.name, "at": round(e.at, 2)} for e in sfx_events],
                                    "loudness": {"source_lufs": None if loudness is None else round(loudness, 1),
                                                 "gain_db": round(gain_db, 1)},
                                    # lagu yang dipakai (perubahan = "musik" di versi render); None = tanpa
                                    "music_track": music_info,
                                    "music_credit": music_credit,
                                    "trims": trims, "reframe": "+".join(modes),
                                    # bagian kamera render ini (editor: kartu "Kamera per bagian")
                                    "parts": [{k: (round(x[k], 2) if k in ("start", "end") else x[k])
                                               for k in ("kind", "start", "end", "mode", "choice", "note")}
                                              for x in debug],
                                    "shots": sum(1 for pt in parts if pt.kind == "main"),
                                    "warnings": spec.warnings}
        if stem == clip.id:
            # render ulang = versi baru (v1, v2, ...); yang lama tidak ditimpa (clipper/versions.py)
            from . import versions

            versions.add(self.clips_dir, stem, tmp, meta, settings.export.max_versions, time.time())
        else:  # nama lain (mis. banding_flash dari compare-transitions): file biasa tanpa versi
            os.replace(tmp, out)
            (self.clips_dir / f"{stem}.json").write_text(
                json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        progress(1.0, f"{stem} - selesai")
        return out
