"""Notifikasi Windows + bunyi saat pekerjaan antrian selesai/gagal (issue #20). Tanpa pop-up/bunyi sungguhan."""
import io
import time
import wave
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from clipper import notify
from clipper.config import Settings
from clipper.server import create_app
from clipper.server.jobs import JobQueue


def test_message_per_status_and_language():
    ok = notify.message("render", "done", "Render semua klip: Bikin Podcast", "", {"clips": ["a", "b"]}, "id")
    assert ok == ("Render selesai", "Bikin Podcast\n2 klip dirender")
    en = notify.message("render", "done", "Render clip01: Bikin Podcast", "", {"clips": ["a"]}, "en")
    assert en == ("Render finished", "Bikin Podcast\n1 clip rendered")
    fail = notify.message("transcribe", "failed", "Transkripsi: Video", "x " * 200, {}, "id")
    assert fail[0] == "Transkripsi gagal" and fail[1].startswith("Video\n")
    assert len(fail[1].split("\n")[1]) <= notify.MAX_ERROR_CHARS and fail[1].endswith("...")
    assert notify.message("benchmark", "done", "Scan sistem + benchmark", "", {}, "en") == ("System scan finished", "")
    # dibatalkan/terputus: pengguna sendiri yang menekan Batal, tidak perlu notifikasi
    assert notify.message("render", "cancelled", "Render: x", "", {}, "id") is None
    assert notify.message("render", "interrupted", "Render: x", "", {}, "id") is None


def test_every_job_kind_has_its_own_text(tmp_path):
    from clipper.server.handlers import make_handlers

    assert set(make_handlers(tmp_path)) <= set(notify.TITLES)


def test_chime_is_valid_wav_and_differs_for_failure():
    ok, bad = notify.chime(True), notify.chime(False)
    with wave.open(io.BytesIO(ok)) as w:
        assert w.getframerate() == notify.RATE and 0.5 < w.getnframes() / w.getframerate() < 1.0
    assert ok != bad


def test_toast_xml_escapes_text_and_is_silent():
    xml = notify.toast_xml("Render <selesai> & siap", "baris 1\nbaris 2\nbaris 3")
    assert "Render &lt;selesai&gt; &amp; siap" in xml and "baris 3" not in xml
    assert '<audio silent="true"/>' in xml  # bunyinya dari app sendiri, bukan bunyi Windows


def job(status="done", kind="render"):
    return SimpleNamespace(kind=kind, status=status, title="Render: Proyek", error="rusak", result={"clips": ["a"]})


def test_settings_turn_popup_and_sound_off(no_real_notifications):
    calls = no_real_notifications
    s = Settings()
    s.ui.language = "id"
    notify.job_finished(job(), s)
    assert calls == [("sound", True), ("popup", "Render selesai", "Proyek\n1 klip dirender")]
    calls.clear()
    s.notify.popup = False
    notify.job_finished(job("failed"), s)
    assert calls == [("sound", False)]
    calls.clear()
    s.notify.sound = False
    assert notify.job_finished(job(), s) is None and calls == []


def test_notification_error_never_breaks_anything(monkeypatch):
    def boom(*_):
        raise RuntimeError("PowerShell tidak ada")

    monkeypatch.setattr(notify, "show_toast", boom)
    sent = notify.send("a", "b", ok=True)
    assert sent == {"popup": False, "sound": True, "error": "PowerShell tidak ada"}


def test_queue_calls_on_finish_and_survives_its_errors(tmp_path):
    seen = []

    def on_finish(j):
        seen.append((j.kind, j.status))
        raise RuntimeError("notifikasi rusak")

    q = JobQueue(tmp_path / "jobs.json", {"ok": lambda j, r: None, "bad": lambda j, r: 1 / 0}, on_finish=on_finish)
    try:
        a, b = q.submit("ok"), q.submit("bad")
        assert q.wait_idle()
        assert q.get(a.id).status == "done" and q.get(b.id).status == "failed"
        assert seen == [("ok", "done"), ("bad", "failed")]
    finally:
        q.stop()


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    yield TestClient(app, base_url="http://127.0.0.1:8765"), app, tmp_path
    app.state.jobs.stop()


def test_app_notifies_when_job_ends(client, no_real_notifications):
    c, app, data = client
    c.patch("/api/settings", json={"ui": {"language": "en"}})
    jobs = app.state.jobs
    jobs.handlers["render"] = lambda j, r: {"clips": ["clip01", "clip02"]}
    j = jobs.submit("render", "Render semua klip: Video tes", "pid")
    assert jobs.wait_idle()
    end = time.time() + 2
    while not any(x[0] == "popup" for x in no_real_notifications) and time.time() < end:
        time.sleep(0.01)
    assert ("popup", "Render finished", "Video tes\n2 clips rendered") in no_real_notifications
    assert ("sound", True) in no_real_notifications
    assert jobs.get(j.id).status == "done"


def test_notify_test_endpoint(client, no_real_notifications):
    c, _, _ = client
    r = c.post("/api/system/notify-test", json={"ok": False}, headers={"X-Clipper-Lang": "en"})
    assert r.status_code == 200 and r.json()["popup"] and r.json()["sound"]
    assert no_real_notifications[0] == ("sound", False)
    assert no_real_notifications[1][1] == "Example: render failed"
    c.patch("/api/settings", json={"notify": {"popup": False, "sound": False}})
    assert c.post("/api/system/notify-test", json={}).status_code == 409
    assert c.get("/api/settings").json()["notify"] == {"popup": False, "sound": False}
