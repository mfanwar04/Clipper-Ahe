import numpy as np

from clipper.config import HookSettings, ReframeSettings, SubtitleStyle
from clipper.media import VideoInfo
from clipper.models import Word
from clipper.reframe import (Face, FrameFaces, Segment, _x_expression, pick_speakers,
                             plan_reframe)
from clipper.subtitles import words_in_range
from clipper.subtitles.ass import AssEngine, ass_color, ass_time, group_phrases

INFO = VideoInfo(width=1920, height=1080, fps=30, duration=60, has_audio=True)


def test_pick_speakers_switches_after_min_shot():
    times = [i * 0.2 for i in range(50)]  # 10 detik
    rng = np.random.default_rng(0)
    mouth = np.zeros((50, 2))
    mouth[:25, 0] = rng.uniform(0, 0.6, 25)  # orang 0 bicara 0-5 detik
    mouth[25:, 1] = rng.uniform(0, 0.6, 25)  # orang 1 bicara 5-10 detik
    seen = np.ones((50, 2), dtype=bool)
    sp = pick_speakers(mouth, seen, times, min_shot=1.5)
    assert sp[5] == 0 and sp[-1] == 1
    switches = sum(1 for a, b in zip(sp, sp[1:]) if a != b)
    assert switches == 1


def test_plan_single_person_tracks_face():
    frames = [FrameFaces(t=i * 0.2, faces=[Face(cx=0.3 + i * 0.005, cy=0.4, w=0.1, h=0.18, mouth=0.1)])
              for i in range(50)]
    plan = plan_reframe(frames, INFO, "9:16", ReframeSettings(), 10.0)
    assert plan.mode == "track"
    assert plan.crop_w == 608 and plan.crop_h == 1080
    # kamera bergerak ke kanan mengikuti wajah
    assert plan.segments[-1].x1 > plan.segments[0].x0


def test_plan_two_people_stack_and_switch():
    frames = [FrameFaces(t=i * 0.2, faces=[Face(0.25, 0.4, 0.1, 0.18, 0.1),
                                           Face(0.75, 0.4, 0.1, 0.18, 0.1)]) for i in range(50)]
    stack = plan_reframe(frames, INFO, "9:16", ReframeSettings(two_person_layout="stack"), 10)
    assert stack.mode == "stack" and len(stack.panels) == 2
    assert stack.panels[0][0] < stack.panels[1][0]
    switch = plan_reframe(frames, INFO, "9:16", ReframeSettings(two_person_layout="switch"), 10)
    assert switch.mode == "switch"


def test_plan_no_faces_and_vertical_source():
    empty = [FrameFaces(t=i * 0.2, faces=[]) for i in range(20)]
    assert plan_reframe(empty, INFO, "9:16", ReframeSettings(), 4).mode == "fit"
    assert plan_reframe(empty, INFO, "9:16", ReframeSettings(no_face_fallback="center"), 4).mode == "center"
    vertical = VideoInfo(width=1080, height=1920, fps=30, duration=10, has_audio=True)
    assert plan_reframe(empty, vertical, "9:16", ReframeSettings(), 4).mode == "fit"


def test_x_expression_piecewise():
    expr = _x_expression([Segment(0, 2, 100, 100), Segment(2, 4, 100, 300), Segment(4, 6, 700, 700)])
    assert expr.startswith("if(lt(t,2.000),100.0,")
    assert "700.0" in expr


def test_ass_helpers():
    assert ass_color("#FFD400") == "&H0000D4FF"
    assert ass_time(65.5) == "0:01:05.50"


def test_words_in_range_shifts_times():
    words = [Word(start=9.0, end=9.5, text="a"), Word(start=10.2, end=10.6, text="b"),
             Word(start=30, end=31, text="c")]
    out = words_in_range(words, 10.0, 20.0)
    assert [w.text for w in out] == ["b"]
    assert abs(out[0].start - 0.2) < 1e-9


def test_group_phrases_respects_limits():
    words = [Word(start=i * 0.4, end=i * 0.4 + 0.3, text=f"w{i}") for i in range(7)]
    words[3].text = "akhir."
    phrases = group_phrases(words, max_words=3)
    assert [len(p.words) for p in phrases] == [3, 1, 3]


def test_ass_engine_writes_all_templates(tmp_path):
    words = [Word(start=i * 0.5, end=i * 0.5 + 0.4, text=f"kata{i}") for i in range(8)]
    for tpl in ("karaoke", "pop", "highlight", "minimal", "slide", "bounce", "box", "word"):
        style = SubtitleStyle(template=tpl)
        out = AssEngine().build(words, 4.0, style, "Hook {aneh}", HookSettings(enabled=True, hide_subtitles=False),
                                1080, 1920, tmp_path / f"{tpl}.ass")
        text = out.read_text(encoding="utf-8")
        assert "PlayResY: 1920" in text
        assert "HOOK (ANEH)" in text  # kurung kurawal di-escape, judul huruf besar
        assert text.count("Dialogue:") >= 3
        assert "KATA0" in text  # uppercase aktif


def test_group_phrases_never_cross_part_boundary():
    words = [Word(start=i * 0.4, end=i * 0.4 + 0.35, text=f"w{i}") for i in range(6)]
    phrases = group_phrases(words, max_words=5, breaks=[1.2])  # sambungan di t=1.2 (kata ke-3)
    assert [w.text for w in phrases[0].words] == ["w0", "w1", "w2"]
    assert phrases[0].end <= 1.2 + 1e-6


def _frames(pattern, step=0.2):
    return [FrameFaces(t=i * step, faces=[Face(0.5, 0.4, 0.1, 0.18, 0.1)] if p else [])
            for i, p in enumerate(pattern)]


def test_dead_edges_trims_silent_faceless_card_at_start():
    from clipper.reframe import dead_edges

    frames = _frames([0] * 10 + [1] * 40)          # kartu 2 dtk tanpa wajah, lalu pembicara
    head, tail = dead_edges(frames, speech=[(2.5, 3.0), (3.1, 3.6)], duration=10.0)
    assert abs(head - 2.0) < 1e-6 and tail == 0.0


def test_dead_edges_keeps_speech_without_face():
    from clipper.reframe import dead_edges

    frames = _frames([0] * 10 + [1] * 40)
    speech = [(0.2 * i, 0.2 * i + 0.15) for i in range(10)]   # ada ucapan saat wajah tak terlihat
    assert dead_edges(frames, speech, 10.0) == (0.0, 0.0)


def test_dead_edges_trims_tail_and_ignores_short_gaps():
    from clipper.reframe import dead_edges

    frames = _frames([1] * 40 + [0] * 12)
    head, tail = dead_edges(frames, speech=[(1.0, 1.4)], duration=10.4)
    assert head == 0.0 and 2.0 < tail <= 2.5
    # jeda tanpa wajah hanya 0.4 dtk -> tidak dipangkas
    assert dead_edges(_frames([0] * 2 + [1] * 48), [], 10.0) == (0.0, 0.0)


def test_exchange_windows_finds_rapid_turns_only():
    from clipper.reframe import exchange_windows

    times = [i * 0.2 for i in range(150)]  # 30 dtk
    # 0-12 dtk orang 0 monolog, 12-22 dtk saling sahut tiap 2 dtk, 22-30 orang 1 monolog
    speaker = []
    for t in times:
        if t < 12:
            speaker.append(0)
        elif t < 22:
            speaker.append(int((t - 12) // 2) % 2)
        else:
            speaker.append(1)
    wins = exchange_windows(times, speaker, 30.0)
    assert len(wins) == 1
    a, b = wins[0]
    assert 9 <= a <= 13 and 20 <= b <= 24


def test_plan_layout_mixes_single_and_stack():
    from clipper.reframe import plan_layout

    frames = []
    for i in range(150):
        t = i * 0.2
        if t < 12:
            m = (0.4 if i % 2 else 0.0, 0.0)
        elif t < 22:
            who = int((t - 12) // 2) % 2
            m = ((0.4 if i % 2 else 0.0), 0.0) if who == 0 else (0.0, (0.4 if i % 2 else 0.0))
        else:
            m = (0.0, 0.4 if i % 2 else 0.0)
        frames.append(FrameFaces(t=t, faces=[Face(0.25, 0.4, 0.1, 0.18, m[0]), Face(0.75, 0.4, 0.1, 0.18, m[1])]))
    shots = plan_layout(frames, INFO, "9:16", ReframeSettings(), 30.0)
    modes = [p.mode for _, _, p in shots]
    assert "stack" in modes and "switch" in modes
    assert shots[0][0] == 0.0 and abs(shots[-1][1] - 30.0) < 1e-6
    assert all(abs(b1 - a2) < 1e-6 for (_, b1, _), (a2, _, _) in zip(shots, shots[1:]))


def test_plan_layout_single_shot_for_fixed_modes():
    from clipper.reframe import plan_layout

    frames = [FrameFaces(t=i * 0.2, faces=[Face(0.25, 0.4, 0.1, 0.18, 0.1), Face(0.75, 0.4, 0.1, 0.18, 0.1)])
              for i in range(50)]
    for layout, mode in (("switch", "switch"), ("stack", "stack")):
        shots = plan_layout(frames, INFO, "9:16", ReframeSettings(two_person_layout=layout), 10.0)
        assert len(shots) == 1 and shots[0][2].mode == mode


def test_pick_speakers_falls_back_to_motion_when_one_mediapipe_reading_is_dead():
    # Kasus nyata: bacaan jawOpen orang kanan terkunci ~0 padahal ia bicara (wajah kecil/miring).
    n = 100  # 20 detik @5 fps
    times = [i * 0.2 for i in range(n)]
    rng = np.random.default_rng(1)
    mouth = np.zeros((n, 2))
    motion = rng.uniform(0, 0.002, (n, 2))  # derau kecil pada orang yang diam
    mouth[:50, 0] = rng.uniform(0, 0.5, 50)       # orang kiri bicara 0-10 dtk (MediaPipe hidup)
    motion[:50, 0] = rng.uniform(0, 0.03, 50)
    motion[50:, 1] = rng.uniform(0, 0.03, 50)     # orang kanan bicara 10-20 dtk, hanya terlihat dari gerak
    seen = np.ones((n, 2), dtype=bool)
    without = pick_speakers(mouth, seen, times, min_shot=1.5)
    assert set(without) == {0}  # tanpa cadangan: sorotan tidak pernah pindah
    sp = pick_speakers(mouth, seen, times, min_shot=1.5, motion=motion)
    assert sp[10] == 0 and sp[-1] == 1
    assert sum(1 for a, b in zip(sp, sp[1:]) if a != b) == 1


def test_camera_cut_motion_does_not_cause_false_switch():
    n = 100
    times = [i * 0.2 for i in range(n)]
    rng = np.random.default_rng(2)
    mouth = np.zeros((n, 2))
    mouth[:, 0] = rng.uniform(0, 0.5, n)          # orang kiri bicara terus
    motion = rng.uniform(0, 0.002, (n, 2))
    motion[:, 0] = rng.uniform(0, 0.03, n)
    for c in (30, 31, 60, 61, 62):                # potongan kamera: kedua wajah "bergerak" hebat
        motion[c] = 0.4
    seen = np.ones((n, 2), dtype=bool)
    sp = pick_speakers(mouth, seen, times, min_shot=1.5, motion=motion)
    assert set(sp) == {0}


def test_restless_dead_person_does_not_steal_spotlight_while_other_speaks():
    # Kasus nyata clip01 657: orang kanan (MediaPipe mati) banyak bergerak; orang kiri bicara terus.
    n = 100
    times = [i * 0.2 for i in range(n)]
    rng = np.random.default_rng(3)
    mouth = np.zeros((n, 2))
    mouth[:, 0] = rng.uniform(0, 0.5, n)
    motion = np.zeros((n, 2))
    motion[:, 0] = rng.uniform(0, 0.03, n)
    motion[:, 1] = rng.uniform(0.08, 0.2, n)      # gerak dasar tinggi tanpa bicara
    seen = np.ones((n, 2), dtype=bool)
    sp = pick_speakers(mouth, seen, times, min_shot=1.5, motion=motion)
    assert np.mean(sp) < 0.1


def test_new_subtitle_styles_bounce_box_word(tmp_path):
    """Issue #40: muncul per kata (kata berikutnya tak terlihat tapi memakan tempat), kotak, satu kata."""
    words = [Word(start=i * 0.5, end=i * 0.5 + 0.4, text=f"kata{i}") for i in range(3)]

    def events(tpl):
        out = AssEngine().build(words, 2.0, SubtitleStyle(template=tpl, words_per_line=3), "", HookSettings(enabled=False),
                                1080, 1920, tmp_path / f"{tpl}.ass")
        return [ln for ln in out.read_text(encoding="utf-8").splitlines() if ln.startswith("Dialogue:")]

    first = events("bounce")[0]
    assert r"\alpha&HFF&}KATA1" in first and r"\alpha&HFF&}KATA2" in first  # belum diucapkan
    assert r"\alpha&HFF&" not in events("bounce")[2]  # kata terakhir: semuanya terlihat
    box = events("box")
    assert all(",SubBox," in e for e in box)
    word = events("word")
    assert len(word) == 3 and all(e.count("KATA") == 1 for e in word)  # satu kata per layar
