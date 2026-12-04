"""Jendela app sendiri (issue #86): tutup saat antrian bekerja, tray, endpoint /api/window/*, pembaru.
Jendela pywebview dan ikon tray selalu dipalsukan: tes tidak pernah membuka jendela sungguhan."""
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from clipper import desktop, updater
from clipper.server import create_app


class FakeWindow:
    def __init__(self):
        self.calls: list[str] = []
        self.js: list[str] = []

    def evaluate_js(self, code):
        self.js.append(code)

    def show(self):
        self.calls.append("show")

    def restore(self):
        self.calls.append("restore")

    def hide(self):
        self.calls.append("hide")

    def destroy(self):
        self.calls.append("destroy")


class FakeTray:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class FakeJobs:
    def __init__(self, statuses=()):
        self.jobs = [{"id": f"j{i}", "status": s} for i, s in enumerate(statuses)]
        self.cancelled: list[str] = []

    def snapshot(self):
        return [dict(j) for j in self.jobs]

    def cancel(self, job_id):
        self.cancelled.append(job_id)
        for j in self.jobs:
            if j["id"] == job_id:
                j["status"] = "cancelled"


def control(statuses=(), tray=None):
    trays = []

    def factory(c):
        if tray == "fail":
            raise RuntimeError("tanpa tray")
        trays.append(FakeTray())
        return trays[-1]

    c = desktop.WindowControl(FakeJobs(statuses), tray_factory=factory)
    c.window = FakeWindow()
    return c, trays


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def test_close_without_work_closes_at_once():
    c, _ = control(["done", "failed"])
    assert c.on_closing() is None and c.allow_close
    assert c.window.js == []


def test_close_with_work_asks_the_page_instead():
    c, _ = control(["running", "queued"])
    assert c.on_closing() is False  # penutupan dibatalkan
    assert wait_for(lambda: c.window.js)
    assert desktop.CLOSE_EVENT in c.window.js[0]
    assert not c.allow_close and c.jobs.cancelled == []


def test_background_hides_window_and_shows_tray_then_opens_again():
    c, trays = control(["running"])
    c.hide()
    assert c.window.calls == ["hide"] and c.hidden and len(trays) == 1
    c.hide()  # tidak membuat ikon kedua
    assert len(trays) == 1
    c.show()
    assert trays[0].stopped and c.tray is None and not c.hidden
    assert c.window.calls[-1] == "show"


def test_no_tray_means_the_window_comes_back():
    c, _ = control(["running"], tray="fail")
    c.hide()
    assert c.window.calls == ["hide", "show"] and not c.hidden


def test_quit_cancels_all_work_and_closes():
    c, trays = control(["running", "queued", "done"])
    c.hide()
    c.quit(wait=0.5)
    assert c.jobs.cancelled == ["j0", "j1"]
    assert c.window.calls[-1] == "destroy" and c.allow_close and trays[0].stopped
    assert c.on_closing() is None  # penutupan berikutnya tidak bertanya lagi


def test_quit_waits_for_running_job_to_stop():
    c, _ = control(["running"])
    c.jobs.cancel = lambda job_id: threading.Timer(0.3, lambda: c.jobs.jobs[0].update(status="cancelled")).start()
    t0 = time.time()
    c.quit(wait=5)
    assert 0.25 < time.time() - t0 < 3 and c.window.calls[-1] == "destroy"


def test_tray_quit_with_work_shows_window_and_asks():
    c, _ = control(["running"])
    c.hide()
    c.tray_quit()
    assert "show" in c.window.calls and "destroy" not in c.window.calls
    assert wait_for(lambda: c.window.js)


def test_tray_quit_without_work_closes():
    c, _ = control([])
    c.hide()
    c.tray_quit()
    assert c.window.calls[-1] == "destroy"


def test_update_closes_window_and_marks_updating():
    c, _ = control(["done"])
    c.request_exit()
    assert c.updating and c.window.calls == ["destroy"]


def test_update_forces_the_process_out_when_it_lingers(monkeypatch):
    """#119: pembaru menunggu proses app berhenti; yang masih hidup sesudah batas dihentikan paksa (75)."""
    monkeypatch.setattr(desktop, "EXIT_DEADLINE", 0.05)
    c, _ = control(["done"])
    exits = []
    c.hard_exit = exits.append
    c.request_exit()
    assert wait_for(lambda: exits == [updater.EXIT_FOR_UPDATE])


def test_normal_close_never_forces_exit(monkeypatch):
    monkeypatch.setattr(desktop, "EXIT_DEADLINE", 0.05)
    c, _ = control(["done"])
    exits = []
    c.hard_exit = exits.append
    c.quit()
    time.sleep(0.2)
    assert exits == [] and c.window.calls == ["destroy"]


def test_wait_for_exit_reports_each_second_and_gives_up(monkeypatch):
    """#119: konsol pembaru menampilkan waktu menunggu; waktu habis = lanjut (False), bukan macet."""
    import subprocess
    import sys

    monkeypatch.setattr(updater.time, "sleep", lambda s: None)  # lewati jeda 2 dtk sesudahnya
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        seen = []
        assert updater.wait_for_exit(child.pid, timeout=2.5, report=seen.append) is False
        assert len(seen) >= 1 and all(0 < s < 3 for s in seen)
    finally:
        child.kill()
        child.wait()
    assert updater.wait_for_exit(child.pid, timeout=5) is True  # sudah berhenti = langsung lanjut


def test_wait_for_app_prints_ascii_progress(monkeypatch, capsys):
    monkeypatch.setattr(updater, "wait_for_exit", lambda pid, timeout, report: (report(1.0), report(2.0), True)[-1])
    assert updater.wait_for_app(123) is True
    out = capsys.readouterr().out
    assert "2 dtk (paling lama 60 dtk)" in out and "App sudah berhenti." in out
    out.encode("ascii")


# --- server -------------------------------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "data")
    return TestClient(app, base_url="http://127.0.0.1:8765"), app


def test_window_endpoints_without_window(client):
    c, app = client
    assert c.get("/api/health").json()["window"] is False
    assert c.post("/api/window/show").status_code == 409
    assert c.post("/api/window/close", json={"action": "background"}).status_code == 409


def test_window_endpoints_drive_the_window(client):
    c, app = client
    ctl, trays = control(["running"])
    app.state.window = ctl
    assert c.get("/api/health").json()["window"] is True
    assert c.post("/api/window/close", json={"action": "background"}).status_code == 200
    assert ctl.hidden and len(trays) == 1
    assert c.post("/api/window/show").status_code == 200 and not ctl.hidden
    assert c.post("/api/window/close", json={"action": "lain"}).status_code == 422
    assert c.post("/api/window/close", json={"action": "quit"}).status_code == 200
    assert wait_for(lambda: "destroy" in ctl.window.calls)
    assert ctl.jobs.cancelled == ["j0"]


def test_update_from_app_window_reopens_the_window(client, no_network_releases, monkeypatch):
    c, app = client
    no_network_releases["releases"] = [{"tag_name": "v0.2.0", "name": "v0.2.0", "prerelease": False,
                                        "draft": False, "body": "", "published_at": "2026-12-03T10:00:00Z"}]
    monkeypatch.setattr(updater, "git_exe", lambda: None)
    monkeypatch.setattr(updater, "uv_exe", lambda: "uv")
    spawned = []
    monkeypatch.setattr(updater, "spawn_apply", lambda root, d, tag, pid, app_window=False: spawned.append(app_window))
    ctl, _ = control([])
    app.state.window = ctl
    app.state.request_exit = ctl.request_exit
    c.get("/api/update?refresh=true")
    assert c.post("/api/update/apply", json={"tag": "v0.2.0"}).status_code == 202
    assert spawned == [True]
    assert wait_for(lambda: ctl.updating and "destroy" in ctl.window.calls)


# --- pembaru ------------------------------------------------------------------------------------------
@pytest.fixture
def popen(monkeypatch):
    calls = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))
    return calls


def test_restart_app_window(tmp_path, popen):
    (tmp_path / "backend" / ".venv" / "Scripts").mkdir(parents=True)
    (tmp_path / "backend" / ".venv" / "Scripts" / "pythonw.exe").write_text("")
    (tmp_path / "backend" / "clipper").mkdir()
    (tmp_path / "backend" / "clipper" / "desktop.py").write_text("")
    updater.restart_app(tmp_path, window=True)
    assert popen[0][0][-3:] == ["-m", "clipper", "app"] and popen[0][0][0].endswith("pythonw.exe")


def test_restart_app_to_old_version_without_window_uses_bat(tmp_path, popen):
    (tmp_path / "backend" / ".venv" / "Scripts").mkdir(parents=True)
    (tmp_path / "backend" / ".venv" / "Scripts" / "pythonw.exe").write_text("")
    updater.restart_app(tmp_path, window=True)  # versi lama: belum ada clipper/desktop.py
    assert popen[0][0][-1].endswith("buka-clipper.bat")  # tanpa "diam": jendela Edge baru dibuka
    updater.restart_app(tmp_path)
    assert popen[1][0][-1] == "diam"


def test_spawn_apply_passes_restart_mode(tmp_path, popen):
    updater.spawn_apply(tmp_path, tmp_path / "data", "v1.0.0", 123, app_window=True)
    updater.spawn_apply(tmp_path, tmp_path / "data", "v1.0.0", 123)
    assert popen[0][0][-1] == "--restart-app" and popen[1][0][-1] == "--restart"


# --- tanpa konsol -------------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="hanya Windows")
def test_child_processes_get_no_console_window(monkeypatch):
    seen = []

    class Recorder:
        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get("creationflags", 0))

    assert not hasattr(subprocess.Popen, "_clipper_no_window")
    monkeypatch.setattr(subprocess.Popen, "__init__", Recorder.__init__)  # dikembalikan setelah tes
    try:
        desktop.hide_child_consoles()
        subprocess.Popen(["ffmpeg"])
        subprocess.Popen(["ffmpeg"], creationflags=0x00000200)
        subprocess.Popen(["updater"], creationflags=0x00000010)  # pembaru: konsol sendiri tetap boleh
    finally:
        del subprocess.Popen._clipper_no_window
    assert seen == [desktop.CREATE_NO_WINDOW, 0x00000200 | desktop.CREATE_NO_WINDOW, 0x00000010]


def test_quiet_streams_replaces_missing_stdout(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    desktop.quiet_streams()
    print("tidak gagal di pythonw")
    assert sys.stdout is not None


def test_quit_really_cancels_queue_jobs(tmp_path):
    """Hentikan & tutup dengan antrian sungguhan: yang berjalan berhenti di titik cek, yang menunggu batal."""
    from clipper.server.jobs import JobQueue

    started = threading.Event()

    def slow(job, rep):
        started.set()
        for _ in range(200):
            rep.check()
            time.sleep(0.05)

    q = JobQueue(tmp_path / "jobs.json", {"render": slow})
    try:
        q.submit("render", "Render")
        q.submit("render", "Render 2")
        assert started.wait(3)
        c = desktop.WindowControl(q, tray_factory=lambda _: FakeTray())
        c.window = FakeWindow()
        c.quit(wait=5)
        assert [j["status"] for j in q.snapshot()] == ["cancelled", "cancelled"]
        assert c.window.calls == ["destroy"]
    finally:
        q.stop()
