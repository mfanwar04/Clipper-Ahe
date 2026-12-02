import json

from clipper.speakercheck import (evaluate, format_report, label_at, load_parts, parse_labels,
                                  write_label_page)


def _reframe(tmp_path, speaker_of):
    """reframe.json sintetis: 2 orang, 20 dtk @5fps mulai di detik 100; speaker_of(t) -> 0/1 (yang mulutnya terbuka)."""
    frames = []
    for i in range(100):
        t = i * 0.2
        s = speaker_of(100 + t)
        frames.append({"t": t, "faces": [
            {"x": 0.3, "y": 0.4, "w": 0.1, "mouth": 0.4 if s == 0 and i % 2 else 0.02, "motion": 0.01},
            {"x": 0.7, "y": 0.4, "w": 0.1, "mouth": 0.4 if s == 1 and i % 2 else 0.02, "motion": 0.01}]})
    f = tmp_path / "clip01.reframe.json"
    f.write_text(json.dumps({"clip": "clip01", "parts": [
        {"kind": "main", "start": 100.0, "end": 120.0, "mode": "switch", "tracks": [0.3, 0.7],
         "speaker": [0] * 100, "frames": frames}]}))
    return f


def test_parse_labels_and_lookup():
    lab = parse_labels("clip01: kiri 100.0-110.5; kanan 110.5-120; diam 120-121\n# komentar\nclip02: kanan 5-6")
    assert lab["clip01"] == [("kiri", 100.0, 110.5), ("kanan", 110.5, 120.0), ("diam", 120.0, 121.0)]
    assert label_at(lab["clip01"], 110.5) == "kanan" and label_at(lab["clip01"], 99) is None
    assert "clip02" in lab


def test_evaluate_reports_accuracy_and_wrong_spans(tmp_path):
    f = _reframe(tmp_path, lambda t: 0 if t < 110 else 1)
    labels = parse_labels("clip01: kiri 100-110; kanan 110-120")
    parts = load_parts(f)
    saved = evaluate(parts, labels, use_saved=True)[0]      # tersimpan: selalu 0 -> separuh benar
    assert 0.45 < saved.accuracy < 0.55
    assert any(lab == "kanan" and pick == "kiri" and b - a > 5 for a, b, lab, pick in saved.wrong_spans)
    replayed = evaluate(parts, labels, use_saved=False)[0]  # kode saat ini harus ikuti mulut
    assert replayed.accuracy > 0.85
    assert "clip01" in format_report([replayed], "x") and "TOTAL" in format_report([replayed], "x")


def test_diam_is_not_counted(tmp_path):
    f = _reframe(tmp_path, lambda t: 0)
    s = evaluate(load_parts(f), parse_labels("clip01: diam 100-120"))
    assert s[0].n == 0 and "Tidak ada sampel" in format_report(s, "x")


def test_label_page_written_only_for_two_person_clips(tmp_path):
    clips = tmp_path / "clips"
    clips.mkdir()
    _reframe(clips, lambda t: 0)
    page = write_label_page(clips, tmp_path / "video.mp4")
    html = page.read_text(encoding="utf-8")
    assert '"clip01"' in html and "../video.mp4" in html
    (clips / "clip01.reframe.json").write_text(json.dumps({"clip": "clip01", "parts": [
        {"kind": "main", "start": 0, "end": 5, "mode": "track", "frames": []}]}))
    assert write_label_page(clips, tmp_path / "video.mp4") is None
