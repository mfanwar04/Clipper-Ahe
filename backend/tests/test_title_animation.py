"""Animasi judul, transisi xfade teaser -> klip, pratinjau video (issue #68)."""
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from clipper.config import ExportSettings, HookSettings, ReframeSettings, Settings, SubtitleStyle, WatermarkSettings
from clipper.media import probe
from clipper.preview import find_sample, render_preview_video
from clipper.reframe import plan_reframe
from clipper.render import XFADE, Part, output_spec, render_clip
from clipper.server import create_app
from clipper.subtitles.ass import AssEngine, title_animation, type_words

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


def title_line(tmp_path, **hook):
    out = AssEngine().build([], 5.0, SubtitleStyle(enabled=False), "Satu dua tiga empat", HookSettings(**hook),
                            1080, 1920, tmp_path / "t.ass")
    return [ln for ln in out.read_text(encoding="utf-8").splitlines() if ln.startswith("Dialogue: 2")][0]


def test_default_animation_is_the_old_pop(tmp_path):
    line = title_line(tmp_path)
    assert "\\pos(540,960)\\fscx125\\fscy125\\t(0,130,0.6,\\fscx94\\fscy94)" in line
    assert line.endswith("\\fad(60,180)}SATU DUA TIGA EMPAT")


@pytest.mark.parametrize("title_in,expect", [
    ("slide", "\\move(540,1100,540,960,0,260)"),
    ("drop", "\\move(540,740,540,960,0,220)"),
    ("zoom", "\\fscx35\\fscy35\\t(0,280,0.5,\\fscx100\\fscy100)"),
    ("fade", "\\fad(320,180)"),
])
def test_entrance_animations(tmp_path, title_in, expect):
    assert expect in title_line(tmp_path, title_in=title_in)


@pytest.mark.parametrize("title_out,expect", [
    ("zoom", "\\t(2380,2600,1.6,\\fscx135\\fscy135)\\fad(60,220)"),
    ("shrink", "\\t(2380,2600,0.6,\\fscx20\\fscy20)\\fad(60,220)"),
    ("none", "\\fad(60,0)"),
])
def test_exit_animations(title_out, expect):
    assert expect in title_animation(HookSettings(title_out=title_out), 540, 960, 2600, 1.0)


def test_type_reveals_words_one_by_one(tmp_path):
    line = title_line(tmp_path, title_in="type")
    assert line.count("\\1a&HFF&") == 4
    assert "\\t(0,1,\\1a&H00&" in line and "\\t(270,271,\\1a&H00&" in line
    # gaya clean: bayangan lembut tetap transparan setelah kata muncul
    assert "\\3a&H70&" in type_words(["A"], HookSettings(style="clean"))[0]


@needs_ffmpeg
@pytest.mark.parametrize("transition", sorted(XFADE))
def test_xfade_transitions_keep_clip_timing(tmp_path, transition):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=10:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=10", "-c:v", "libx264", "-shortest", str(src)], check=True)
    info = probe(src)
    spec = output_spec(ExportSettings(resolution="720p", encoder="cpu"), info)
    plan = plan_reframe([], info, "9:16", ReframeSettings(no_face_fallback="center"), 3)
    parts = [Part(1, 2.5, plan, push=0.12, kind="teaser"), Part(6, 7, plan, kind="teaser"),
             Part(3, 5, plan, kind="main"), Part(5, 6, plan, kind="main", contiguous=True)]
    out = render_clip(src, info, parts, spec, None, WatermarkSettings(), tmp_path / "o.mp4",
                      transition=transition, flash_duration=0.3)
    # total = jumlah potongan: transisi tidak memendekkan atau menggeser klip utama
    assert abs(probe(out).duration - 5.5) < 0.1


@needs_ffmpeg
def test_preview_video_without_projects(tmp_path):
    s = Settings()
    s.hook.transition, s.hook.title_in, s.hook.title_out = "slide", "type", "zoom"
    out = render_preview_video(s, tmp_path, tmp_path / "p.mp4", find_sample(tmp_path))
    info = probe(out)
    assert info.width == 540 and info.height == 960 and info.has_audio
    assert 4.5 < info.duration < 5.5


@needs_ffmpeg
def test_preview_video_endpoint(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        assert client.get("/api/preview/look.mp4").status_code == 404
        url = client.post("/api/preview/look-video").json()["url"]
        r = client.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    finally:
        app.state.jobs.stop()
