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
