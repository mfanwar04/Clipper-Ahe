import io
import time

from clipper.progress import ConsoleProgress, Overall, eta_text, fmt_dur


def test_fmt_dur_to_the_second():
    assert fmt_dur(7) == "00:07" and fmt_dur(754) == "12:34" and fmt_dur(3723) == "1:02:03"


def test_eta_text_has_percent_elapsed_left_and_clock():
    now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
    text = eta_text(0.25, 30, now=now)
    assert text == " 25.0% | berjalan 00:30 | sisa ~01:30 | selesai ~13:01:30"
    # 4 dtk persiapan tanpa persen: kecepatan dihitung sejak persen mulai bergerak
    assert "sisa ~00:30" in eta_text(0.5, 34, now=now, since=(4.0, 0.0))
    assert "menghitung" in eta_text(0.0, 3, now=now)
    assert eta_text(1.0, 95, now=now) == "100.0% | berjalan 01:35"
    assert eta_text(0.5, 10, now=now, approx=True).startswith("~ 50.0%")
    assert eta_text(0.5, 10, now=now).isascii()


def test_console_progress_keeps_clock_across_phases_of_one_clip():
    out = io.StringIO()
    p = ConsoleProgress(stream=out, tick=60)
    p(0.1, "clip01 - analisis wajah")
    started = p.started
    p(0.5, "clip01 - render video")
    assert p.started == started                    # tahap lain dari klip yang sama: jam tidak di-reset
    p(1.0, "clip01 - selesai")
    assert out.getvalue().endswith("\n") and "clip01 - selesai: 100.0% | berjalan 00:00" in out.getvalue()
    p(0.2, "clip02 - analisis wajah")
    assert p.started >= started
    p.done()


def test_overall_weights_by_clip_length():
    o = Overall([10, 30], "Klip")
    assert o.header(0, "clip01").startswith("Klip 1/2 (clip01) |   0.0%")
    o.finish(0)
    assert "25.0%" in o.header(1, "clip02")
