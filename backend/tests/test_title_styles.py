"""Gaya judul siap pakai + pratinjau gambar (issue #66)."""
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from clipper import versions
from clipper.config import HookSettings, Settings, SubtitleStyle
from clipper.models import ClipCandidate, Transcript
from clipper.pipeline import Project, ProjectInfo, look_signature
from clipper.preview import find_sample, render_preview
from clipper.server import create_app
from clipper.subtitles.ass import TITLE_BANDS, AssEngine, title_band
from clipper.subtitles.placement import Obstacle
from helpers import make_transcript

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


def title_lines(tmp_path, **hook):
    out = AssEngine().build([], 5.0, SubtitleStyle(enabled=False), "Kenapa atlet bisa kena jantung?",
                            HookSettings(**hook), 1080, 1920, tmp_path / "t.ass")
    text = out.read_text(encoding="utf-8")
    return [ln for ln in text.splitlines() if ln.startswith("Dialogue:")], text


def test_default_title_is_unchanged_headline(tmp_path):
    lines, header = title_lines(tmp_path)
    assert len(lines) == 1 and ",Hook,," in lines[0]
    assert "KENAPA ATLET BISA KENA JANTUNG?" in lines[0]
    assert "\\pos(540,960)" in lines[0]  # tengah layar seperti sebelum issue #66
    assert "Style: HookBox,Anton" in header


def test_box_style_uses_box_style_with_box_colour(tmp_path):
    lines, header = title_lines(tmp_path, style="box", box_color="#112233")
    assert ",HookBox,," in lines[0]
    box = next(ln for ln in header.splitlines() if ln.startswith("Style: HookBox"))
    assert "&H00332211" in box and ",3," in box  # BorderStyle 3 = kotak, warna dalam BGR


def test_dim_style_darkens_whole_screen_below_title(tmp_path):
    lines, _ = title_lines(tmp_path, style="dim")
    assert len(lines) == 2
    assert lines[0].startswith("Dialogue: 1,") and "\\p1" in lines[0] and "l 1080 0 1080 1920 0 1920" in lines[0]
    assert lines[1].startswith("Dialogue: 2,")


def test_accent_style_colours_second_half_of_words(tmp_path):
    lines, _ = title_lines(tmp_path, style="accent", accent_color="#ef851a")
    text = lines[0].split("}", 1)[1]
    assert text.startswith("KENAPA ATLET BISA ")
    assert "{\\c&H001A85EF}KENA" in text


def test_clean_style_soft_shadow_and_lowercase_option(tmp_path):
    lines, _ = title_lines(tmp_path, style="clean", uppercase=False)
    assert "\\blur" in lines[0] and "\\3a&H70&" in lines[0]
    assert "Kenapa atlet bisa kena jantung?" in lines[0]


@pytest.mark.parametrize("position", ["center", "upper", "lower"])
def test_title_position_and_face_avoidance(position):
    hook = HookSettings(position=position)
    assert title_band(None, 0, 2, hook) == TITLE_BANDS[position][0]
    pref = TITLE_BANDS[position][0]
    obstacles = [Obstacle(0, 5, pref - 0.05, pref + 0.05)]  # wajah tepat di posisi pilihan
    c = title_band(obstacles, 0, 2, hook)
    assert TITLE_BANDS[position][1] <= c <= TITLE_BANDS[position][2]
    assert c + 0.16 <= pref - 0.05 or c - 0.16 >= pref + 0.05  # judul tidak menutupi wajah
    assert obstacles[-1].t0 == 0 and obstacles[-1].t1 == 2  # subtitle menghindari judul


def test_style_change_counts_as_look_change(tmp_path):
    s = Settings()
    old = {"start": 1, "end": 2, "style": look_signature(s)}
    s.hook.style = "box"
    assert versions.changes(old, old | {"style": look_signature(s)}) == ["look"]
    # versi lama tanpa "style" tidak dianggap berubah tampilan
    assert versions.changes({"start": 1, "end": 2}, old) == ["same"]


def test_sample_without_projects_uses_example_text(tmp_path):
    s = find_sample(tmp_path)
    assert s.source is None and s.title and len(s.words) >= 3


def make_video_project(data_dir):
    path = data_dir / "projects" / "20261204-100000-tes"
    (path / "clips").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=12:r=25",
                    "-c:v", "libx264", str(path / "source.mp4")], check=True)
    info = ProjectInfo(id=path.name, name="Tes", width=320, height=180, fps=25, duration=12.0)
    (path / "project.json").write_text(info.model_dump_json(), encoding="utf-8")
    t: Transcript = make_transcript(n_sentences=4, words_per=6, word_len=0.4)
    (path / "transcript.json").write_text(t.model_dump_json(), encoding="utf-8")
    Project(path).save_candidates([ClipCandidate(id="clip01", start=1.0, end=9.0, title="t", hook="Judul tes")])
    return path


@needs_ffmpeg
def test_preview_renders_jpg_from_latest_project(tmp_path):
    make_video_project(tmp_path)
    sample = find_sample(tmp_path)
    assert sample.source is not None and sample.title == "Judul tes"
    s = Settings()
    s.hook.style = "dim"
    for part in ("title", "subtitle"):
        out = render_preview(s, tmp_path, part, tmp_path / f"{part}.jpg", sample)
        assert out.read_bytes()[:2] == b"\xff\xd8"


@needs_ffmpeg
def test_preview_endpoint(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        r = client.get("/api/preview/look.jpg?part=title")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert client.get("/api/preview/look.jpg?part=lain").status_code == 422
    finally:
        app.state.jobs.stop()
