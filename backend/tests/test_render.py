import shutil
import subprocess

import numpy as np
import pytest

from clipper.config import WatermarkSettings
from clipper.media import probe
from clipper.reframe import CropPlan
from clipper.render import OutputSpec, Part, render_clip

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


def test_teaser_push_in_does_not_freeze_when_source_fps_differs(tmp_path):
    """Sumber 25 fps, output 30 fps: teaser dengan zoom pelan tidak boleh membeku di ujungnya."""
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=8:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=8", "-c:v", "libx264", "-shortest", str(src)], check=True)
    info = probe(src)
    plan = CropPlan(mode="center", crop_w=134, crop_h=240)
    parts = [Part(5.0, 7.0, plan, push=0.12, kind="teaser"), Part(0.5, 3.0, plan, kind="main")]
    out = tmp_path / "out.mp4"
    render_clip(src, info, parts, OutputSpec(180, 320, 30.0, 1.0, "libx264", []), None,
                WatermarkSettings(), out)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-t", "2.0", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 320 * 180).astype(float)
    assert len(frames) >= 58
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=1)
    frozen = np.flatnonzero(diffs < 0.05)
    assert len(frozen) <= 2, f"frame beku di {frozen / 30}"


def test_loudness_is_normalized_to_target_with_peak_ceiling(tmp_path):
    from clipper.media import measure_loudness, merge_ranges

    assert merge_ranges([(5, 7), (0, 2), (2.02, 3)]) == [(0, 3), (5, 7)]
    src = tmp_path / "quiet.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=5:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=5,volume=0.1", "-c:v", "libx264", "-shortest", str(src)],
                   check=True)
    before = measure_loudness(src, [(0, 5)])
    assert before is not None and before < -30
    info = probe(src)
    plan = CropPlan(mode="center", crop_w=134, crop_h=240)
    out = tmp_path / "out.mp4"
    render_clip(src, info, [Part(0, 5, plan)], OutputSpec(180, 320, None, 1.0, "libx264", []), None,
                WatermarkSettings(), out, audio_gain_db=-14 - before)
    after = measure_loudness(out, [(0, 5)])
    assert after is not None and abs(after - -14) < 1.0
    vol = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    peak = float(vol.split("max_volume:")[1].split("dB")[0])
    assert peak <= -0.8
