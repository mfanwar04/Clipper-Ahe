import json

import numpy as np

from clipper.diarize import Voice, pick_by_voice, sides_from_stats


def test_sides_from_stats_right_person_has_quiet_left_mouth():
    stats = {0: [100, 14.0], 1: [60, 2.7], 5: [3, 9.0]}  # id 5 terlalu sedikit sampel -> diabaikan
    assert sides_from_stats(stats) == {0: 0, 1: 1}


def test_pick_by_voice_holds_through_silence_and_respects_min_shot():
    segs = [(0, 3, 0), (3.2, 6, 1), (6.5, 7, 0), (7.2, 10, 1)]
    times = [i * 0.5 for i in range(20)]
    out = pick_by_voice(times, segs, {0: 0, 1: 1}, min_shot=1.5)
    assert out[0] == 0 and out[5] == 0            # 2.5 dtk: masih kiri
    assert out[7] == 1                            # 3.5 dtk: pindah ke kanan
    assert out[12] == 1                           # 6.0-6.9: hening/jeda pendek, bertahan
    assert out[13] == 0                           # 6.5 dtk: kiri bicara, sudah 3 dtk sejak pindah terakhir
    assert out[15] == 0                           # 7.5 dtk: kanan bicara lagi tapi baru 1 dtk sejak pindah
    assert out[16] == 1                           # 8.0 dtk: sudah 1,5 dtk -> pindah ke kanan


def test_voice_choose_uses_saved_diarization_and_returns_none_when_unusable(tmp_path, monkeypatch):
    from clipper import diarize as d

    (tmp_path / "diarization.json").write_text(json.dumps(
        {"windows": [[0, 15]], "segments": [[0, 5, 0], [5, 10, 1]], "stats": {}}), encoding="utf-8")
    monkeypatch.setattr(d, "diarize", lambda *a, **k: [])  # jendela baru: tidak ada suara
    v = Voice(tmp_path, tmp_path / "source.mp4")
    times = [i * 0.5 for i in range(20)]
    mouth = np.zeros((20, 2))
    mouth[:10, 0] = 0.3                            # orang kiri bicara 0-5 dtk; mulut kiri diam saat kanan bicara
    seen = np.ones((20, 2), dtype=bool)
    out = v.choose(times, mouth, seen, 1.5)
    assert out[0] == 0 and out[-1] == 1
    assert (tmp_path / "diarization.json").exists()
    # rentang tanpa suara dikenal -> None (pemanggil jatuh kembali ke gerak mulut)
    assert v.choose([100.0, 100.5], np.zeros((2, 2)), np.ones((2, 2), dtype=bool), 1.5) is None


def test_voice_failure_is_not_fatal(tmp_path, monkeypatch):
    from clipper import diarize as d

    def boom(*a, **k):
        raise RuntimeError("model tidak bisa diunduh")

    monkeypatch.setattr(d, "diarize", boom)
    v = Voice(tmp_path, tmp_path / "source.mp4")
    assert v.choose([0.0, 0.5], np.zeros((2, 2)), np.ones((2, 2), dtype=bool), 1.5) is None
    assert v.failed


def test_voice_analyzes_only_the_needed_range_with_two_speakers_and_caches(tmp_path, monkeypatch):
    from clipper import diarize as d

    calls = []

    def fake(source, threshold=0.5, start=0.0, end=None, num_speakers=-1, quiet=False):
        calls.append((start, end, num_speakers))
        mid = (start + end) / 2
        return [(start, mid, 0), (mid, end, 1)]

    monkeypatch.setattr(d, "diarize", fake)
    times = [600 + i * 0.5 for i in range(20)]          # klip 600-609.5 dtk di video panjang
    mouth = np.zeros((20, 2))
    mouth[:10, 0] = 0.3
    seen = np.ones((20, 2), dtype=bool)
    v = Voice(tmp_path, tmp_path / "source.mp4")
    assert v.choose(times, mouth, seen, 1.5) is not None
    assert calls == [(595.0, 614.5, 2)]                  # hanya rentang klip + 5 dtk, dipaksa 2 suara
    # rentang lain = jendela baru dengan id suara berbeda
    v.choose([1000.0, 1000.5], np.zeros((2, 2)), seen[:2], 1.5)
    assert len(calls) == 2 and {s // d.ID_STRIDE for _, _, s in v.segs} == {0, 1}
    # proyek dibuka lagi: tidak ada analisis ulang untuk rentang yang sudah ada
    v2 = Voice(tmp_path, tmp_path / "source.mp4")
    assert v2.choose(times[2:8], mouth[2:8], seen[2:8], 1.5) is not None
    assert len(calls) == 2


def test_old_full_video_diarization_file_is_replaced(tmp_path, monkeypatch):
    from clipper import diarize as d

    (tmp_path / "diarization.json").write_text(json.dumps(
        {"segments": [[0, 5, 7], [5, 10, 31]], "stats": {"7": [17, 0.1]}}), encoding="utf-8")
    monkeypatch.setattr(d, "diarize", lambda *a, **k: [(0.0, 5.0, 0), (5.0, 10.0, 1)])
    v = Voice(tmp_path, tmp_path / "source.mp4")
    v.choose([1.0, 2.0], np.zeros((2, 2)), np.ones((2, 2), dtype=bool), 1.5)
    saved = json.loads((tmp_path / "diarization.json").read_text(encoding="utf-8"))
    assert saved["windows"] == [[0.0, 7.0]] and all(s < d.ID_STRIDE for _, _, s in saved["segments"])


def test_window_with_only_the_right_person_is_not_forced_to_left():
    from clipper.diarize import sides_from_stats

    # 2 suara di jendela pendek, mulut kiri nyaris diam untuk keduanya -> keduanya orang kanan
    assert sides_from_stats({0: [10, 0.1], 1: [8, 0.12]}) == {0: 1, 1: 1}
    # bacaan normal tetap: yang mulut kirinya hidup = kiri
    assert sides_from_stats({0: [10, 1.5], 1: [8, 0.1]}) == {0: 0, 1: 1}
