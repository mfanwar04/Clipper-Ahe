"""Buat data mockup dari proyek asli: data/mockup/mockup-data.js (tidak masuk Git).

Jalankan dari folder repo:
    backend\\.venv\\Scripts\\python.exe frontend\\mockup\\build_data.py [nama/sebagian nama proyek]

Tanpa nama: semua proyek dicantumkan, proyek terbaru yang punya klip jadi proyek utama.
Isinya: daftar proyek, transkrip (kata + waktu), kandidat, info render tiap klip,
gelombang suara (puncak per 0,1 dtk) untuk timeline editor. Video tidak disalin;
mockup memutarnya langsung dari data/projects/<id>/.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from clipper.config import Settings, default_data_dir  # noqa: E402
from clipper.media import ffmpeg_bin  # noqa: E402

PEAK_STEP = 0.1  # detik per titik gelombang


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def waveform(src: Path) -> list[int]:
    import numpy as np

    rate = 2000
    out = subprocess.run(
        [ffmpeg_bin(), "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(rate),
         "-f", "s16le", "-"],
        capture_output=True, check=True,
    ).stdout
    a = np.abs(np.frombuffer(out, dtype=np.int16).astype(np.float32))
    n = int(rate * PEAK_STEP)
    a = a[: len(a) // n * n].reshape(-1, n).max(axis=1)
    top = np.percentile(a, 99.5) or 1.0
    return [int(v) for v in np.clip(a / top * 100, 0, 100)]


def project_summary(d: Path, root: Path) -> dict:
    info = load(d / "project.json") or {}
    clips = sorted((d / "clips").glob("clip[0-9]*.mp4"))
    return {
        "id": d.name,
        "name": info.get("name", d.name),
        "duration": info.get("duration", 0),
        "width": info.get("width"), "height": info.get("height"), "fps": info.get("fps"),
        "created": info.get("created", 0),
        "has_transcript": (d / "transcript.json").exists(),
        "candidates": len(load(d / "candidates.json") or []),
        "rendered": len(clips),
        "has_source": (d / "source.mp4").exists(),
        "rel": d.relative_to(root.parent).as_posix() if d.is_relative_to(root.parent) else None,
    }


def main() -> None:
    data = default_data_dir()
    settings = Settings.load(data)
    root = data / "projects"
    dirs = sorted(p.parent for p in root.glob("*/project.json"))
    if not dirs:
        raise SystemExit("Belum ada proyek.")
    want = sys.argv[1].lower() if len(sys.argv) > 1 else None
    if want:
        hits = [d for d in dirs if want in d.name.lower()]
        if not hits:
            raise SystemExit(f"Proyek '{sys.argv[1]}' tidak ditemukan.")
        main_dir = hits[-1]
    else:
        with_clips = [d for d in dirs if any((d / "clips").glob("clip*.mp4"))]
        main_dir = (with_clips or dirs)[-1]

    tr = load(main_dir / "transcript.json") or {"segments": []}
    segments = [
        {"s": round(s["start"], 2), "e": round(s["end"], 2),
         "w": [[round(w["start"], 2), round(w["end"], 2), w["text"]] for w in s.get("words", [])]}
        for s in tr["segments"]
    ]
    cands = []
    for c in load(main_dir / "candidates.json") or []:
        r = load(main_dir / "clips" / f"{c['id']}.json") or {}
        rf = load(main_dir / "clips" / f"{c['id']}.reframe.json") or {}
        parts = [{"kind": p.get("kind"), "start": p.get("start"), "end": p.get("end"),
                  "mode": p.get("mode"), "note": p.get("note")} for p in rf.get("parts", [])]
        cands.append({**{k: c.get(k) for k in (
            "id", "start", "end", "title", "hook", "score", "reason", "caption", "hashtags", "source",
            "teaser", "hook_text", "hook_type", "hook_score", "hook_note")},
            "render": {k: r.get(k) for k in (
                "file", "duration", "teaser_seconds", "reframe", "shots", "warnings", "trims",
                "encoder", "loudness")} if r else None,
            "parts": parts})

    rel_root = Path("../../") / data.relative_to(REPO).as_posix() if data.is_relative_to(REPO) else None
    out = {
        "generated": __import__("time").strftime("%Y-%m-%d %H:%M"),
        "base": (rel_root.as_posix() + "/") if rel_root else None,
        "projects": [project_summary(d, data / "projects") for d in reversed(dirs)],
        "main": main_dir.name,
        "segments": segments,
        "candidates": cands,
        "peak_step": PEAK_STEP,
        "waveform": waveform(main_dir / "source.mp4") if (main_dir / "source.mp4").exists() else [],
        "timings": load(data / "timings.json") or {},
        "replacements": settings.transcription.replacements,
        "llm": {"provider": settings.llm.provider,
                "model": getattr(settings.llm, f"{settings.llm.provider}_model", ""),
                "has_key": bool(getattr(settings.api_keys, settings.llm.provider, ""))},
    }
    # Kunci API dan pengaturan lain sengaja TIDAK disalin.
    dst = data / "mockup" / "mockup-data.js"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(("window.MOCK = " + json.dumps(out, ensure_ascii=False) + ";\n").encode("utf-8"))
    print(f"Data mockup ditulis: {dst} ({dst.stat().st_size // 1024} KB), proyek utama: {main_dir.name}")


if __name__ == "__main__":
    main()
