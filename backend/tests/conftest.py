"""Bersama untuk semua tes."""
import pytest

from clipper import notify, usage


@pytest.fixture(autouse=True)
def no_real_notifications(monkeypatch):
    """Tes tidak pernah memunculkan pop-up Windows atau membunyikan apa pun (juga di laptop pengguna).
    Panggilan dicatat di daftar ini supaya tes notifikasi bisa memeriksanya."""
    calls: list[tuple] = []
    monkeypatch.setattr(notify, "show_toast", lambda title, body: calls.append(("popup", title, body)))
    monkeypatch.setattr(notify, "play_sound", lambda ok: calls.append(("sound", ok)))
    return calls


@pytest.fixture(autouse=True)
def no_network_rate(monkeypatch):
    """Tes tidak pernah mengambil kurs dari internet; kurs palsu bisa diatur lewat fixture ini."""
    answer = {"value": None}
    monkeypatch.setattr(usage, "_fetch_rate", lambda: answer["value"])
    return answer
