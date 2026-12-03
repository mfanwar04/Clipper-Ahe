import shutil
import subprocess

import pytest

from clipper.media import scene_cuts, snap_to_cuts

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


@pytest.fixture(scope="module")
def card_video(tmp_path_factory):
    """3 detik kartu merah, lalu 6 detik adegan biru; kontras sedang agar mirip kartu -> wajah."""
    out = tmp_path_factory.mktemp("v") / "card.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=0xCC2222:s=640x360:d=3:r=30",
        "-f", "lavfi", "-i", "color=c=0x334455:s=640x360:d=6:r=30",
        "-f", "lavfi", "-i", "sine=f=220:d=9",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
        "-c:v", "libx264", "-g", "30", "-shortest", str(out)], check=True)
    return out


def test_scene_cut_found_near_three_seconds(card_video):
    cuts = scene_cuts(card_video, 2.0, 4.5)
    assert len(cuts) == 1 and abs(cuts[0] - 3.0) < 0.05
    assert scene_cuts(card_video, 4.0, 8.0) == []


def test_start_snaps_after_question_card(card_video):
    # klip diminta mulai 2.92 (kartu masih tampil), kata pertama baru di 3.25
    start, end = snap_to_cuts(card_video, 2.92, 8.0, first_word=3.25, last_word=7.7)
    assert 2.98 <= start <= 3.001, start       # frame kartu tidak ikut
    assert end == 8.0                           # tidak ada cut di zona akhir


def test_end_snaps_before_next_scene(card_video):
    # klip diakhiri 3.2 padahal adegan berganti di 3.0; kata terakhir selesai 2.8
    start, end = snap_to_cuts(card_video, 0.5, 3.2, first_word=0.7, last_word=2.8)
    assert 2.95 <= end <= 3.0, end


def test_no_change_when_cut_is_inside_speech(card_video):
    assert snap_to_cuts(card_video, 2.0, 5.0, first_word=2.1, last_word=4.9) == (2.0, 5.0)
