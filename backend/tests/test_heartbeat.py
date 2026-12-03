import time
from types import SimpleNamespace

from clipper.transcribe.local import iterate_with_heartbeat


def fake_segments():
    yield SimpleNamespace(start=0.0, end=3.0, text=" halo dunia")
    time.sleep(0.35)  # segmen lambat -> harus memicu penanda
    yield SimpleNamespace(start=3.0, end=6.0, text=" lanjut")


def test_heartbeat_reports_slow_segment():
    lines = []
    out = list(iterate_with_heartbeat(fake_segments(), 10.0, lines.append, interval=0.1))
    assert len(out) == 2
    assert any("masih memproses" in l for l in lines)
    assert any("halo dunia" in l for l in lines)


def test_heartbeat_propagates_errors():
    def boom():
        yield SimpleNamespace(start=0, end=1, text="x")
        raise RuntimeError("rusak")

    try:
        list(iterate_with_heartbeat(boom(), 5.0, lambda _: None, interval=0.1))
        assert False, "harus melempar error"
    except RuntimeError as exc:
        assert "rusak" in str(exc)


def test_quiet_mode_prints_only_stalls():
    lines = []
    list(iterate_with_heartbeat(fake_segments(), 10.0, lines.append, interval=0.1, quiet=True))
    assert lines and all("masih memproses" in l for l in lines)
