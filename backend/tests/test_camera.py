"""Kamera per bagian (issue #37): pilihan pengguna di editor mengubah CropPlan; "Otomatis" tidak."""
import json
import shutil
import subprocess

import pytest

from clipper.config import ReframeSettings, Settings
from clipper.editor import apply_edit
from clipper.media import VideoInfo
from clipper.models import CameraChoice, ClipCandidate
from clipper.pipeline import Project, teaser_choice
from clipper.reframe import Face, FrameFaces, cover_choices, plan_choices, plan_forced, plan_layout
from helpers import make_transcript
from test_server import PID, env, make_project  # noqa: F401  (env = fixture)

INFO = VideoInfo(width=1920, height=1080, fps=30, duration=60, has_audio=True)


def _two(n=150, step=0.2):
    """Dua orang (kiri, kanan); kiri bicara 0-12 dtk, saling sahut 12-22, kanan bicara sesudahnya."""
    frames = []
    for i in range(n):
        t = i * step
        if t < 12:
            m = (0.4 if i % 2 else 0.0, 0.0)
        elif t < 22:
            who = int((t - 12) // 2) % 2
            m = ((0.4 if i % 2 else 0.0), 0.0) if who == 0 else (0.0, (0.4 if i % 2 else 0.0))
        else:
            m = (0.0, 0.4 if i % 2 else 0.0)
        frames.append(FrameFaces(t=t, faces=[Face(0.25, 0.4, 0.1, 0.18, m[0]), Face(0.75, 0.4, 0.1, 0.18, m[1])]))
    return frames


def _one(n=50):
    return [FrameFaces(t=i * 0.2, faces=[Face(0.3, 0.4, 0.1, 0.18, 0.1)]) for i in range(n)]


def _modes(shots):
    return [(round(a, 2), round(b, 2), p.mode) for a, b, p, *_ in shots]


# --- rencana kamera ---------------------------------------------------------------------------------------
def test_auto_choices_give_exactly_the_automatic_layout():
    frames, s = _two(), ReframeSettings()
    auto = plan_layout(frames, INFO, "9:16", s, 30.0)
    for choices in ([], [(0.0, 30.0, "auto")], [(0.0, 12.0, "auto"), (12.0, 30.0, "auto")]):
        shots = plan_choices(frames, INFO, "9:16", s, 30.0, choices)
        assert _modes(shots) == _modes(auto)
        assert all(c == "auto" for *_, c in shots)
        assert [p.segments for _, _, p, _ in shots] == [p.segments for _, _, p in auto]


def test_manual_choice_changes_only_its_part():
    frames, s = _two(), ReframeSettings()
    auto = plan_layout(frames, INFO, "9:16", s, 30.0)
    assert "stack" in [p.mode for _, _, p in auto]
    shots = plan_choices(frames, INFO, "9:16", s, 30.0, [(0.0, 10.0, "auto"), (10.0, 24.0, "fit"), (24.0, 30.0, "auto")])
    middle = [x for x in shots if x[3] == "fit"]
    assert len(middle) == 1 and middle[0][2].mode == "fit" and middle[0][2].note.startswith("Dipilih manual")
    assert (middle[0][0], middle[0][1]) == (10.0, 24.0)
    assert "stack" not in [p.mode for _, _, p, _ in shots]
    # tanpa celah, menutup seluruh rentang
    assert shots[0][0] == 0.0 and abs(shots[-1][1] - 30.0) < 1e-6
    assert all(abs(b1 - a2) < 1e-6 for (_, b1, *_), (a2, *_) in zip(shots, shots[1:]))


@pytest.mark.parametrize("mode", ["track", "switch", "stack", "fit"])
def test_each_forced_mode_on_two_people(mode):
    plan = plan_forced(_two(50), INFO, "9:16", ReframeSettings(), 10.0, mode)
    assert plan.mode == mode
    if mode == "stack":
        assert len(plan.panels) == 2


def test_forced_modes_fall_back_when_impossible():
    s = ReframeSettings()
    one = plan_forced(_one(), INFO, "9:16", s, 10.0, "stack")
    assert one.mode == "track" and "1 orang" in one.note
    none = plan_forced([FrameFaces(t=i * 0.2, faces=[]) for i in range(50)], INFO, "9:16", s, 10.0, "switch")
    assert none.mode in ("fit", "center") and "wajah tidak terdeteksi" in none.note
    vertical = VideoInfo(width=1080, height=1920, fps=30, duration=10, has_audio=True)
    assert plan_forced(_one(), vertical, "9:16", s, 10.0, "stack").mode == "fit"


def test_cover_choices_clamps_fills_gaps_and_merges():
    # rentang klip digeser di editor: bagian lama dipotong ke rentang baru, celah ditutup
    assert cover_choices([(-3.0, 5.0, "fit"), (6.0, 12.0, "fit"), (12.0, 40.0, "stack")], 20.0) == [
        (0.0, 12.0, "fit"), (12.0, 20.0, "stack")]
    assert cover_choices([(25.0, 30.0, "fit")], 20.0) == [(0.0, 20.0, "auto")]
    assert cover_choices([(0.0, 0.2, "fit"), (0.2, 20.0, "track")], 20.0) == [(0.0, 20.0, "track")]
    assert cover_choices([(0.0, 20.0, "zoom")], 20.0) == [(0.0, 20.0, "auto")]


def test_teaser_choice_matches_by_overlap():
    clip = ClipCandidate(id="c", start=50, end=80, camera=[
        CameraChoice(kind="teaser", start=10.0, end=12.0, mode="fit"),
        CameraChoice(kind="main", start=10.0, end=12.0, mode="stack"),
        CameraChoice(kind="teaser", start=20.0, end=23.0, mode="track")])
    assert teaser_choice(clip, 10.1, 12.2) == "fit"       # potongan bergeser sedikit (menempel ke adegan)
    assert teaser_choice(clip, 20.0, 23.0) == "track"
    assert teaser_choice(clip, 30.0, 32.0) == "auto"


# --- simpan dari editor -----------------------------------------------------------------------------------
def test_editor_saves_camera_and_drops_all_auto():
    words = make_transcript().words
    clip = ClipCandidate(id="c", start=10, end=40)
    new = apply_edit(clip, {"camera": [{"kind": "main", "start": 10.004, "end": 25.0, "mode": "stack"},
                                       {"kind": "main", "start": 25.0, "end": 40.0, "mode": "auto"}]}, 164.0, words)
    assert [(c.start, c.mode) for c in new.camera] == [(10.0, "stack"), (25.0, "auto")]
    assert apply_edit(new, {"camera": [{"kind": "main", "start": 10, "end": 40, "mode": "auto"}]}, 164.0, words).camera == []


def test_server_camera_patch_and_parts_view(env):
    client, _, data = env
    p = make_project(data)
    (p.clips_dir / "clip01.mp4").write_bytes(b"video")
    parts = [{"kind": "main", "start": 0.0, "end": 40.0, "mode": "switch", "choice": "auto", "note": "2 orang"}]
    (p.clips_dir / "clip01.json").write_text(json.dumps({"parts": parts}), encoding="utf-8")
    r = client.patch(f"/api/projects/{PID}/clips/clip01",
                     json={"camera": [{"kind": "main", "start": 0, "end": 40, "mode": "stack"}]})
    assert r.status_code == 200, r.text
    assert r.json()["camera"][0]["mode"] == "stack" and r.json()["render"]["parts"] == parts
    bad = client.patch(f"/api/projects/{PID}/clips/clip01",
                       json={"camera": [{"kind": "main", "start": 0, "end": 40, "mode": "zoom"}]})
    assert bad.status_code == 422
    # render lama tanpa "parts": diambil dari reframe.json (tanpa data per bingkai)
    (p.clips_dir / "clip01.json").write_text("{}", encoding="utf-8")
    (p.clips_dir / "clip01.reframe.json").write_text(json.dumps({"parts": [
        {"kind": "teaser", "start": 70.123, "end": 72.0, "mode": "track", "note": "1 orang", "frames": [1, 2]}]}),
        encoding="utf-8")
    got = client.get(f"/api/projects/{PID}").json()
    view = next(c for c in got["candidates"] if c["id"] == "clip01")["render"]["parts"]
    assert view == [{"kind": "teaser", "start": 70.12, "end": 72.0, "mode": "track", "choice": "auto", "note": "1 orang"}]


# --- render sungguhan -------------------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")
def test_render_uses_camera_choices_and_records_parts(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=16:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=16", "-c:v", "libx264", "-shortest", str(src)], check=True)
    proj = Project.create(str(src), "uji", tmp_path / "data")
    (proj.path / "transcript.json").write_text(make_transcript().model_dump_json(), encoding="utf-8")
    s = Settings()
    s.export.resolution = "720p"
    s.subtitle.enabled = False
    s.hook.enabled = False
    s.hook.sfx = False
    s.export.loudness_target = 0
    s.reframe.no_face_fallback = "center"  # otomatis tanpa wajah = "center", jadi pilihan "fit" terlihat beda
    clip = ClipCandidate(id="clip01", start=2.0, end=9.0, teaser=[[11.0, 12.5]], camera=[
        CameraChoice(kind="teaser", start=11.0, end=12.5, mode="fit"),
        CameraChoice(kind="main", start=2.0, end=5.0, mode="auto"),
        CameraChoice(kind="main", start=5.0, end=9.0, mode="fit")])
    proj.render(clip, s)
    meta = json.loads((proj.clips_dir / "clip01.json").read_text(encoding="utf-8"))
    got = [(x["kind"], x["mode"], x["choice"]) for x in meta["parts"]]
    assert got[0] == ("teaser", "fit", "fit")
    assert ("main", "center", "auto") in got and ("main", "fit", "fit") in got
    assert meta["camera"][2]["mode"] == "fit" and meta["reframe"] == "center+fit"
