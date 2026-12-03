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


def test_voice_choose_uses_saved_diarization_and_returns_none_when_unusable(tmp_path):
    (tmp_path / "diarization.json").write_text(json.dumps(
        {"segments": [[0, 5, 0], [5, 10, 1]], "stats": {}}), encoding="utf-8")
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
