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
