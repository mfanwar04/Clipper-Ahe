"""Update yt-dlp (issue #33): modul `clipper.ytdlp`, pekerjaan antrian "ytdlp", API, notifikasi.
uv dan pip tidak pernah dijalankan sungguhan: `subprocess.run` dipalsukan."""
import subprocess
import sys
import types

import pytest
from fastapi.testclient import TestClient

from clipper import notify, updater, ytdlp
from clipper.server.app import create_app


class FakeRun:
    """Meniru `python -c "...version"` dan `uv pip install`; versi berubah setelah install berhasil."""

    def __init__(self, before="2025.01.01", after="2026.11.30", install_rc=0, stderr=""):
        self.version, self.after, self.install_rc, self.stderr = before, after, install_rc, stderr
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if cmd[1:3] == ["pip", "install"]:
            if self.install_rc == 0:
                self.version = self.after
            return subprocess.CompletedProcess(cmd, self.install_rc, "", self.stderr)
        out = f"{self.version}\n" if self.version else ""
        return subprocess.CompletedProcess(cmd, 0 if self.version else 1, out, "")


@pytest.fixture
def fake(monkeypatch):
    run = FakeRun()
    monkeypatch.setattr(ytdlp.subprocess, "run", run)
    monkeypatch.setattr(updater, "uv_exe", lambda: "C:/uv/uv.exe")
    return run


def test_update_upgrades_only_ytdlp_and_reports_versions(fake):
    sys.modules["yt_dlp"] = types.ModuleType("yt_dlp")  # versi lama yang sudah dimuat
    sys.modules["yt_dlp.version"] = types.ModuleType("yt_dlp.version")
    r = ytdlp.update()
    assert r == {"before": "2025.01.01", "after": "2026.11.30", "updated": True}
    install = next(c for c in fake.calls if c[1:3] == ["pip", "install"])
    # hanya yt-dlp yang dinaikkan; pustaka lain (dipakai server yang sedang jalan) tidak disentuh
    assert "--upgrade-package" in install and "-U" not in install and "--upgrade" not in install
    assert install[install.index("--python") + 1] == sys.executable
    # modul lama dibuang dari memori: unduhan berikutnya memuat versi baru tanpa membuka ulang app
    assert "yt_dlp" not in sys.modules and "yt_dlp.version" not in sys.modules


def test_update_already_latest(fake):
    fake.after = fake.version
    assert ytdlp.update() == {"before": "2025.01.01", "after": "2025.01.01", "updated": False}


def test_update_failure_and_missing_uv(fake, monkeypatch):
    fake.install_rc, fake.stderr = 1, "error: Failed to fetch: pypi.org"
    with pytest.raises(ytdlp.YtdlpError, match="pypi.org"):
        ytdlp.update()
    monkeypatch.setattr(updater, "uv_exe", lambda: None)
    with pytest.raises(ytdlp.YtdlpError, match="setup.bat"):
        ytdlp.update()


def test_api_queues_one_update_and_shows_result(fake, tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        assert client.get("/api/system/ytdlp").json() == {"version": "2025.01.01", "job": None, "last": None}
        job = client.post("/api/system/ytdlp").json()
        assert job["kind"] == "ytdlp" and job["title"] == "Update yt-dlp"
        assert app.state.jobs.wait_idle()
        st = client.get("/api/system/ytdlp").json()
        assert st["version"] == "2026.11.30" and st["job"] is None
        assert st["last"]["status"] == "done" and st["last"]["result"]["updated"] is True
        # gagal: galat tampil sebagai hasil terakhir
        fake.install_rc, fake.stderr = 1, "no internet"
        client.post("/api/system/ytdlp")
        assert app.state.jobs.wait_idle()
        last = client.get("/api/system/ytdlp").json()["last"]
        assert last["status"] == "failed" and "no internet" in last["error"]
    finally:
        app.state.jobs.stop()


def test_api_does_not_queue_twice(fake, tmp_path):
    app = create_app(tmp_path)
    app.state.jobs.stop()  # pekerjaan tetap menunggu di antrian
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    a = client.post("/api/system/ytdlp").json()
    b = client.post("/api/system/ytdlp").json()
    assert a["id"] == b["id"]
    assert client.get("/api/system/ytdlp").json()["job"]["id"] == a["id"]


def test_notification_text():
    head, body = notify.message("ytdlp", "done", "Update yt-dlp", "",
                                {"before": "2025.01.01", "after": "2026.11.30", "updated": True}, "id")
    assert head == "yt-dlp sudah diperbarui" and body == "Versi 2025.01.01 -> 2026.11.30"
    head, body = notify.message("ytdlp", "done", "Update yt-dlp", "",
                                {"before": "1", "after": "1", "updated": False}, "en")
    assert head == "yt-dlp is up to date" and body == "Already the latest version (1)"
    head, body = notify.message("ytdlp", "failed", "Update yt-dlp", "Gagal memperbarui yt-dlp", {}, "id")
    assert head == "Update yt-dlp gagal" and body == "Gagal memperbarui yt-dlp"
