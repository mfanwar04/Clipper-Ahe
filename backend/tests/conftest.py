"""Bersama untuk semua tes."""
import pytest

from clipper import notify


@pytest.fixture(autouse=True)
def no_real_notifications(monkeypatch):
    """Tes tidak pernah memunculkan pop-up Windows atau membunyikan apa pun (juga di laptop pengguna).
    Panggilan dicatat di daftar ini supaya tes notifikasi bisa memeriksanya."""
    calls: list[tuple] = []
    monkeypatch.setattr(notify, "show_toast", lambda title, body: calls.append(("popup", title, body)))
    monkeypatch.setattr(notify, "play_sound", lambda ok: calls.append(("sound", ok)))
    return calls
