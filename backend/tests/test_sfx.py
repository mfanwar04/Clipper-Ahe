import shutil
import subprocess
import wave

import numpy as np
import pytest

from clipper.config import WatermarkSettings
from clipper.media import probe
from clipper.reframe import CropPlan
from clipper.render import OutputSpec, Part, render_clip
from clipper.sfx import PEAK, ensure_sfx, plan_events, synth


def test_events_whoosh_at_teaser_to_main_hit_at_title_swish_between_teasers():
    parts = [("teaser", 2.0, False), ("teaser", 1.5, False), ("main", 10.0, False), ("main", 5.0, True)]
    ev = {(e.name, round(e.at, 2)) for e in plan_events(parts, title_shown=True)}
    assert ev == {("swish", 2.0), ("whoosh", 3.5), ("hit", 3.5)}


def test_events_without_teaser_only_hit_at_start_and_volume_zero_disables():
    parts = [("main", 10.0, False), ("main", 4.0, True)]
    ev = plan_events(parts, title_shown=True)
    assert [(e.name, e.at, e.start, e.offset) for e in ev] == [("hit", 0.0, 0.0, 0.0)]
    assert plan_events(parts, title_shown=False) == []
    assert plan_events([("teaser", 2.0, False), ("main", 5.0, False)], True, volume=0) == []


def test_whoosh_near_video_start_skips_head_of_file():
    ev = plan_events([("teaser", 0.2, False), ("main", 5.0, False)], title_shown=False)[0]
    assert ev.name == "whoosh" and ev.start == 0.0 and ev.offset == pytest.approx(PEAK["whoosh"] - 0.2)


def test_synth_peaks_where_declared(tmp_path):
    for name in ("whoosh", "hit", "swish"):
        sig = synth(name)
        assert 0.85 < np.abs(sig).max() <= 0.9
        env = np.convolve(np.abs(sig), np.ones(480) / 480, mode="same")
        assert abs(np.argmax(env) / 48000 - PEAK[name]) < 0.06, name
    files = ensure_sfx(tmp_path)
    with wave.open(str(files["hit"])) as w:
        assert (w.getnchannels(), w.getframerate()) == (2, 48000)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")
def test_render_with_flash_and_sfx(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x202020:s=320x240:d=6:r=25",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "6", "-c:v", "libx264",
                    "-shortest", str(src)], check=True)
    info = probe(src)
    plan = CropPlan(mode="center", crop_w=134, crop_h=240)
    parts = [Part(4.0, 5.0, plan, kind="teaser"), Part(0.5, 3.5, plan, kind="main")]
    events = plan_events([(p.kind, p.duration, p.contiguous) for p in parts], title_shown=True)
    files = ensure_sfx(tmp_path / "_sfx")
    out = tmp_path / "out.mp4"
    spec = OutputSpec(180, 320, None, 1.0, "libx264", [])
    render_clip(src, info, parts, spec, None, WatermarkSettings(), out,
                sfx=[(files[e.name], e.start, e.offset, e.volume) for e in events])
    assert abs(probe(out).duration - 4.0) < 0.15

    # sumber hening: suara yang terdengar hanya efek, dan harus ada di sekitar detik 1.0
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    a = np.abs(np.frombuffer(pcm, dtype=np.int16).astype(float))
    loud = lambda s, e: a[int(s * 8000):int(e * 8000)].mean()
    assert loud(0.7, 1.4) > 500 and loud(2.5, 3.9) < 50

    # kilatan putih: frame tepat setelah sambungan (detik 1.0) jauh lebih terang daripada detik 2.5
    def brightness(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, dtype=np.uint8).mean()
    assert brightness(1.02) > 200 and brightness(2.5) < 60


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")
def test_sfx_follow_speech_loudness(tmp_path):
    from clipper.sfx import speech_gain

    def tone(name, vol):
        out = tmp_path / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=200:d=3,volume={vol}",
                        str(out)], check=True)
        return out
    loud, quiet = speech_gain(tone("a.wav", 1.0), 0, 3), speech_gain(tone("b.wav", 0.05), 0, 3)
    # nada uji ±-21 dBFS (3 dB di bawah acuan -18) -> ±0,71; nada sangat pelan dibatasi 0,3
    assert 0.65 < loud < 0.77 and quiet == 0.3
    assert speech_gain(tmp_path / "tidak-ada.wav", 0, 3) == 1.0


# --- set efek suara (issue #70) ------------------------------------------------------------------------
from clipper import sfx as sfx_mod  # noqa: E402


@pytest.mark.parametrize("sfx_set", [s for s in sfx_mod.SETS if s != "classic"])
def test_every_set_has_three_effects_peaking_where_declared(tmp_path, sfx_set):
    for name in sfx_mod.NAMES:
        sig = synth(name, sfx_set)
        assert 0.85 < np.abs(sig).max() <= 0.9 and np.isfinite(sig).all()
        env = np.convolve(np.abs(sig), np.ones(480) / 480, mode="same")
        peak = sfx_mod.PEAKS[sfx_set][name]
        if name == "hit":  # dentuman: langsung keras di awal (bagian yang disaturasi boleh memuncak sedikit kemudian)
            assert env[: int(0.02 * 48000)].max() > 0.3 * env.max(), sfx_set
        else:
            assert abs(np.argmax(env) / 48000 - peak) < 0.06, (sfx_set, name)
    files = ensure_sfx(tmp_path, sfx_set)
    assert sorted(files) == ["hit", "swish", "whoosh"]
    assert all(p.name.startswith(f"{sfx_set}-") for p in files.values())


def test_classic_keeps_old_file_names_and_sound(tmp_path):
    assert {p.name for p in ensure_sfx(tmp_path).values()} == {"whoosh-v1.wav", "hit-v1.wav", "swish-v1.wav"}
    assert np.array_equal(synth("hit"), synth("hit", "classic"))


def test_events_carry_set_peak_and_gain():
    parts = [("teaser", 0.5, False), ("main", 5.0, False)]
    whoosh = plan_events(parts, False, 1.0, "cinematic")[0]
    assert whoosh.sfx_set == "cinematic" and whoosh.offset == pytest.approx(1.0 - 0.5)
    assert whoosh.volume == pytest.approx(sfx_mod.LEVEL["whoosh"] * sfx_mod.SET_GAIN["cinematic"])
    assert plan_events(parts, False, 1.0, "tidak-ada")[0].sfx_set == "classic"


def test_demo_wav_and_endpoint(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.server import create_app

    data = sfx_mod.demo_wav("digital")
    with wave.open(__import__("io").BytesIO(data)) as w:
        assert w.getnframes() == int(4.2 * 48000)
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        r = client.get("/api/preview/sfx.wav?set=punchy")
        assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
        assert client.get("/api/preview/sfx.wav?set=lain").status_code == 422
    finally:
        app.state.jobs.stop()
