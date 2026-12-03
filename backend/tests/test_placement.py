from clipper.config import HookSettings, SubtitleStyle
from clipper.media import VideoInfo
from clipper.models import Word
from clipper.reframe import CropPlan, Face, FrameFaces, effective_zoom
from clipper.subtitles.ass import AssEngine
from clipper.subtitles.placement import Obstacle, choose_band, face_obstacles

LAND = VideoInfo(width=1920, height=1080, fps=30, duration=60, has_audio=True)
VERT = VideoInfo(width=1080, height=1920, fps=25, duration=60, has_audio=True)


def frames_with(y, h=0.1, cx=0.5, n=10):
    return [FrameFaces(t=i * 0.2, faces=[Face(cx, y, 0.1, h, 0.1)]) for i in range(n)]


def test_choose_band_prefers_position_when_free_and_avoids_faces():
    assert choose_band([], 0, 2, 0.665, 0.045) == 0.665
    face = [Obstacle(0, 2, 0.60, 0.78)]  # wajah di 60-78%
    c = choose_band(face, 0, 2, 0.665, 0.045)
    assert c != 0.665 and not (0.60 - 0.045 < c < 0.78 + 0.045)
    assert abs(c - 0.665) < 0.25  # terdekat yang bebas


def test_choose_band_sticks_to_previous_when_still_free():
    obstacle = [Obstacle(0, 2, 0.60, 0.78)]
    first = choose_band(obstacle, 0, 2, 0.665, 0.045)
    again = choose_band(obstacle, 0, 2, 0.665, 0.045, prev=first)
    assert again == first


def test_choose_band_ignores_obstacles_outside_time_window():
    assert choose_band([Obstacle(10, 12, 0.6, 0.8)], 0, 2, 0.665, 0.045) == 0.665


def test_choose_band_least_overlap_when_nothing_is_free():
    wall = [Obstacle(0, 2, 0.0, 1.0)]
    c = choose_band(wall, 0, 2, 0.665, 0.045)
    assert 0.0 <= c <= 1.0  # tidak error; mengembalikan posisi dengan penutupan paling sedikit


def test_face_obstacles_letterboxed_source_maps_into_video_area():
    plan = CropPlan(mode="fit")
    obs = face_obstacles(frames_with(0.5), plan, LAND, 1080, 1920, 1.0, 0.0)
    assert obs and all(0.40 < o.y0 < 0.50 < o.y1 < 0.60 for o in obs)


def test_face_obstacles_stack_places_faces_in_their_own_half():
    panels = [(100, 0, 700, 620), (1100, 0, 700, 620)]
    plan = CropPlan(mode="stack", panels=panels)
    fr = [FrameFaces(t=0.0, faces=[Face(0.25, 0.3, 0.1, 0.15, 0), Face(0.75, 0.3, 0.1, 0.15, 0)])]
    obs = face_obstacles(fr, plan, LAND, 1080, 1920, 1.0, 0.0)
    tops = sorted(o for o in obs if o.y1 <= 0.5 + 1e-9)
    bottoms = sorted(o for o in obs if o.y0 >= 0.5 - 1e-9)
    assert len(tops) == 1 and len(bottoms) == 1


def test_effective_zoom_rules():
    assert effective_zoom(CropPlan(mode="track"), LAND, 1080, 1920, 1.12) == 1.12
    assert effective_zoom(CropPlan(mode="stack"), LAND, 1080, 1920, 1.12) == 1.0
    assert effective_zoom(CropPlan(mode="fit"), LAND, 1080, 1920, 1.12) == 1.0   # latar blur
    assert effective_zoom(CropPlan(mode="fit"), VERT, 1080, 1920, 1.12) == 1.12  # sumber sudah vertikal


def test_zoom_shifts_obstacle_positions():
    plan = CropPlan(mode="track", crop_w=608, crop_h=1080)
    plain = face_obstacles(frames_with(0.3), plan, LAND, 1080, 1920, 1.0, 0.0)[0]
    zoomed = face_obstacles(frames_with(0.3), plan, LAND, 1080, 1920, 1.12, 0.0)[0]
    assert zoomed.y1 - zoomed.y0 > plain.y1 - plain.y0


WORDS = [Word(start=i * 0.4, end=i * 0.4 + 0.35, text=f"kata{i}") for i in range(6)]


def test_ass_uses_face_free_positions_and_hook_becomes_obstacle(tmp_path):
    face = [Obstacle(0, 5, 0.58, 0.80)]
    for tpl in ("karaoke", "pop", "highlight", "minimal", "slide", "bounce", "box", "word"):
        out = AssEngine().build(WORDS, 3.0, SubtitleStyle(template=tpl), "Hook uji", HookSettings(hide_subtitles=False),
                                1080, 1920, tmp_path / f"{tpl}.ass", title_start=0.0, obstacles=list(face))
        text = out.read_text(encoding="utf-8")
        assert "\\an5" in text
        found = __import__("re").findall(r"\\pos\(540,(\d+)\)|\\move\(540,\d+,540,(\d+),", text)
        ys = [int(a or b) for a, b in found]  # \pos untuk hampir semua template, \move untuk slide
        sub_ys = ys[1:]  # y pertama = hook
        assert sub_ys, tpl
        # pita subtitle (±4.5%) tidak menutupi wajah di 58-80% tinggi layar
        assert all(not (0.58 - 0.045 < y / 1920 < 0.80 + 0.045) for y in sub_ys), (tpl, sub_ys)


def test_ass_legacy_layout_without_obstacles_or_with_manual_margin(tmp_path):
    out = AssEngine().build(WORDS, 3.0, SubtitleStyle(), "Hook", HookSettings(hide_subtitles=False), 1080, 1920,
                            tmp_path / "a.ass")
    subs = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue: 0")]
    assert subs and all("\\pos(" not in l for l in subs)  # subtitle tanpa penempatan khusus
    out2 = AssEngine().build(WORDS, 3.0, SubtitleStyle(margin_v=200), "", HookSettings(), 1080, 1920,
                             tmp_path / "b.ass", obstacles=[Obstacle(0, 5, 0.6, 0.8)])
    subs2 = [l for l in out2.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue: 0")]
    assert subs2 and all("\\pos(" not in l for l in subs2)  # margin manual dihormati


def test_title_appears_after_teaser_centered_and_uppercase(tmp_path):
    out = AssEngine().build(WORDS, 8.0, SubtitleStyle(), "finish 14 besar dengan coach AI", HookSettings(),
                            1080, 1920, tmp_path / "t.ass", title_start=4.2, obstacles=[])
    title = next(l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue: 2"))
    assert title.startswith("Dialogue: 2,0:00:04.20,0:00:06.80,Hook")
    assert "FINISH 14 BESAR DENGAN COACH AI" in title and "\\pos(540,960)" in title


def test_no_subtitle_while_title_is_shown(tmp_path):
    from clipper.models import Word

    words = [Word(start=i * 0.5, end=i * 0.5 + 0.4, text=f"k{i}") for i in range(20)]  # 0-10 dtk
    hook = HookSettings()  # judul 2,6 dtk mulai 1,0
    out = AssEngine().build(words, 10.0, SubtitleStyle(), "Judul", hook, 1080, 1920, tmp_path / "h.ass",
                            title_start=1.0, obstacles=[])
    subs = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue: 0")]
    assert subs

    def secs(s):
        h, m, sec = s.split(":")
        return int(h) * 3600 + int(m) * 60 + float(sec)

    for l in subs:
        start, end = (secs(x) for x in l.split(",")[1:3])
        assert end <= 1.0 + 1e-6 or start >= 3.6 - 1e-6, l
    out2 = AssEngine().build(words, 10.0, SubtitleStyle(), "Judul", hook.model_copy(update={"hide_subtitles": False}),
                             1080, 1920, tmp_path / "h2.ass", title_start=1.0, obstacles=[])
    assert len([l for l in out2.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue: 0")]) > len(subs)


def test_fallback_band_never_leaves_the_frame():
    from clipper.subtitles.placement import Obstacle, choose_band

    # wajah memenuhi hampir seluruh tinggi layar: tidak ada posisi bebas
    faces = [Obstacle(0.0, 5.0, 0.2, 0.95)]
    c = choose_band(faces, 0.0, 2.6, preferred=0.5, half=0.16, lo=0.24, hi=0.72)
    assert c - 0.16 >= 0.0 and c + 0.16 <= 1.0
    c = choose_band([Obstacle(0.0, 5.0, 0.0, 0.8)], 0.0, 2.6, preferred=0.5, half=0.16, lo=0.24, hi=0.72)
    assert c + 0.16 <= 1.0
