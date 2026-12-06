"""Isi tiap jenis pekerjaan antrian: memanggil langkah pipeline yang sama dengan file .bat."""
from __future__ import annotations

from pathlib import Path

from ..config import Settings
from ..pipeline import Project
from ..progress import waiting
from .jobs import Job, Reporter


def make_handlers(data_dir: Path) -> dict:
    def settings() -> Settings:
        return Settings.load(data_dir)

    def project(job: Job) -> Project:
        return Project.open(job.project_id, data_dir)

    def clip_ids(clips) -> list[str]:
        return [c.id for c in clips]

    def import_video(job: Job, rep: Reporter) -> dict:
        """Video baru (file lokal atau link YouTube) -> folder proyek -> transkripsi."""
        p = job.params
        s = settings()
        do_transcribe = p.get("transcribe", True)
        prep = rep.part(0.0, 0.15 if do_transcribe else 1.0)
        proj = Project.create(p["source"], p.get("name", ""), data_dir, prep)
        prep(1.0, "Video siap")
        job.project_id = proj.info.id
        if do_transcribe:
            transcribe_step(proj, s, rep.part(0.15, 1.0))
        return {"project_id": proj.info.id}

    def transcribe_step(proj: Project, s: Settings, rep: Reporter) -> dict:
        t = proj.transcribe(s, rep)
        return {"language": t.language, "segments": len(t.segments)}

    def transcribe(job: Job, rep: Reporter) -> dict:
        return transcribe_step(project(job), settings(), rep)

    def select(job: Job, rep: Reporter) -> dict:
        p = job.params
        proj = project(job)
        rng = (p["start"], p["end"]) if p.get("end") else None
        minutes = max(proj.info.duration / 60, 1.0)
        with waiting(rep, "Memilih klip + teaser (AI)", "select_s_per_video_min", minutes, 3.0):
            clips = proj.select(settings(), p.get("hint", ""), rng)
        return {"clips": clip_ids(clips)}

    def manual(job: Job, rep: Reporter) -> dict:
        p = job.params
        with waiting(rep, "Klip manual: judul + teaser (AI)", "manual_s_per_clip", 1.0, 20.0):
            clip = project(job).add_manual(settings(), p["start"], p["end"])
        return {"clips": [clip.id]}

    def requests(job: Job, rep: Reporter) -> dict:
        from ..requests import parse_requests

        proj = project(job)
        reqs, warnings = parse_requests(job.params["text"], proj.info.duration)
        if not reqs:
            raise ValueError("Tidak ada rentang waktu yang terbaca. Contoh baris rentang: 10.34 - 11.54")
        with waiting(rep, "Menyiapkan klip permintaan (AI)", "request_s_per_clip", len(reqs), 15.0):
            clips = proj.add_requests(settings(), reqs)
        moved = [{"clip": c.id, "asked": [r.start, r.end], "used": [c.start, c.end]}
                 for r, c in zip(reqs, clips) if abs(c.start - r.start) > 0.6 or abs(c.end - r.end) > 0.6]
        return {"clips": clip_ids(clips), "warnings": warnings, "adjusted": moved}

    def rehook(job: Job, rep: Reporter) -> dict:
        """Teaser lain (opsional judul baru) untuk satu klip."""
        p = job.params
        label = "Mencari judul & teaser baru (AI)" if p.get("title") else "Mencari teaser lain (AI)"
        with waiting(rep, label, "rehook_s_per_clip", 1.0, 25.0):
            clip, found = project(job).rehook(p["clip"], settings(), bool(p.get("title")))
        return {"clips": [clip.id], "found": found, "note": clip.hook_note}

    def fix_transcript(job: Job, rep: Reporter) -> dict:
        from ..transcribe.correct import revision, suggest_fixes

        proj = project(job)
        t = proj._require_transcript()
        with proj.usage_scope():
            suggestions = suggest_fixes(t, settings(), rep)
        rep(1.0, f"{len(suggestions)} usulan")
        return {"rev": revision(t), "suggestions": suggestions}

    def render(job: Job, rep: Reporter) -> dict:
        proj = project(job)
        s = settings()
        wanted = job.params.get("clips") or []
        clips = [c for c in proj.load_candidates() if not wanted or c.id in wanted]
        if not clips:
            raise ValueError("Tidak ada klip untuk dirender.")
        # bobot = durasi klip + teaser (sama dengan progres total di CLI)
        weights = [max((c.end - c.start) + c.teaser_duration, 0.001) for c in clips]
        total, done, files = sum(weights), 0.0, []
        for clip, w in zip(clips, weights):
            out = proj.render(clip, s, rep.part(done / total, (done + w) / total))
            files.append(f"clips/{out.name}")
            done += w
        return {"clips": clip_ids(clips), "files": files}

    def system_benchmark(job: Job, rep: Reporter) -> dict:
        from ..sysbench import benchmark

        r = benchmark(rep, data_dir, do_apply=bool(job.params.get("apply")))
        return {"issues": r["issues"], "applied": r["applied"], "recommended": r["recommended"]}

    def update_ytdlp(job: Job, rep: Reporter) -> dict:
        from ..ytdlp import update

        return update(rep)

    def remotion_setup(job: Job, rep: Reporter) -> dict:
        from ..remotion_setup import install

        return install(rep, data_dir)

    def galeri(job: Job, rep: Reporter) -> dict:
        from .. import gallery
        from ..config import Settings
        from ..preview import find_sample

        settings, sample = Settings.load(data_dir), find_sample(data_dir)
        todo = gallery.missing_remotion(settings, data_dir, sample)
        for i, template in enumerate(todo):
            rep.check()
            sub = rep.part(i / len(todo), (i + 1) / len(todo))
            sub(0.0, f"Contoh gaya {template}")
            gallery.make_remotion(settings, data_dir, sample, template, lambda f, s=sub, t=template: s(f, f"Contoh gaya {t}"))
        return {"made": todo}

    return {"import": import_video, "transcribe": transcribe, "select": select, "manual": manual,
            "requests": requests, "rehook": rehook, "render": render, "fix_transcript": fix_transcript,
            "benchmark": system_benchmark, "ytdlp": update_ytdlp,
            "remotion": remotion_setup, "galeri": galeri}
