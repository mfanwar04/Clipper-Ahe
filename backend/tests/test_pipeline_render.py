"""Render satu klip lewat Project (seperti dari web app) dengan video buatan."""
import json
import shutil
import subprocess

import pytest

from clipper.config import Settings
from clipper.models import ClipCandidate
from clipper.pipeline import Project
from helpers import make_transcript

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


def test_render_never_exposes_half_written_clip(tmp_path, monkeypatch):
    """Selama render, clips/<id>.mp4 lama tetap utuh (web app menghitungnya 'jadi'); file baru
    ditulis ke clips/_tmp lalu diganti sekaligus. Bug: dulu file setengah jadi sudah terlihat."""
    import clipper.render as render_mod

    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=12:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=12", "-c:v", "libx264", "-shortest", str(src)], check=True)
    proj = Project.create(str(src), "uji", tmp_path / "data")
    (proj.path / "transcript.json").write_text(make_transcript().model_dump_json(), encoding="utf-8")
    proj.clips_dir.mkdir(exist_ok=True)
    final = proj.clips_dir / "clip01.mp4"
    final.write_bytes(b"hasil lama")
    seen = {}

    real = render_mod.render_clip

    def spy(source, info, parts, spec, ass, wm, out, *args, **kwargs):
        seen["out"] = out
        seen["final_during"] = final.read_bytes()
        return real(source, info, parts, spec, ass, wm, out, *args, **kwargs)

    monkeypatch.setattr(render_mod, "render_clip", spy)
    s = Settings()
    s.export.resolution = "720p"
    s.subtitle.enabled = False
    s.hook.enabled = False
    s.export.loudness_target = 0
    proj.render(ClipCandidate(id="clip01", start=2.0, end=9.0), s)

    assert seen["out"] != final and seen["out"].parent.name == "_tmp"
    assert seen["final_during"] == b"hasil lama"
    assert final.stat().st_size > 1000 and not seen["out"].exists()
    assert (proj.clips_dir / "clip01.json").exists()
    # render ulang = versi baru; "hasil lama" (proyek lama) jadi v1, tidak ditimpa (issue #35)
    vdir = proj.clips_dir / "_versions" / "clip01"
    assert (vdir / "v1.mp4").read_bytes() == b"hasil lama"
    assert (vdir / "v2.mp4").stat().st_size == final.stat().st_size
    assert json.loads((proj.clips_dir / "clip01.json").read_text(encoding="utf-8"))["version"] == 2


def test_failed_or_cancelled_render_makes_no_version(tmp_path, monkeypatch):
    import clipper.render as render_mod
    from clipper import versions

    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=12:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=12", "-c:v", "libx264", "-shortest", str(src)], check=True)
    proj = Project.create(str(src), "uji", tmp_path / "data")
    (proj.path / "transcript.json").write_text(make_transcript().model_dump_json(), encoding="utf-8")
    proj.clips_dir.mkdir(exist_ok=True)
    (proj.clips_dir / "clip01.mp4").write_bytes(b"hasil lama")

    def boom(*args, **kwargs):
        raise RuntimeError("dibatalkan")

    monkeypatch.setattr(render_mod, "render_clip", boom)
    s = Settings()
    s.subtitle.enabled = False
    s.hook.enabled = False
    s.export.loudness_target = 0
    with pytest.raises(RuntimeError):
        proj.render(ClipCandidate(id="clip01", start=2.0, end=9.0), s)
    assert (proj.clips_dir / "clip01.mp4").read_bytes() == b"hasil lama"
    assert [v["version"] for v in versions.list_versions(proj.clips_dir, "clip01")] == [1]
    assert not (proj.clips_dir / "_versions").exists()
