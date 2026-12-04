"""Update satu klik (issue #25): versi, saluran, pasang lewat git dan zip, kembali otomatis bila gagal."""
import json
import subprocess
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from clipper import updater
from clipper.server import create_app

GIT = updater.git_exe()
needs_git = pytest.mark.skipif(GIT is None, reason="git tidak ada")


def rel(tag, beta=False, notes=""):
    return {"tag_name": tag, "name": tag, "prerelease": beta, "draft": False, "body": notes,
            "published_at": "2026-12-03T10:00:00Z"}


RELEASES = [rel("v0.2.0", notes="Update satu klik"), rel("v0.3.0-beta.1", beta=True), rel("v0.1.0"),
            rel("nightly"), {**rel("v9.9.9"), "draft": True}]


@pytest.fixture(autouse=True)
def has_uv(monkeypatch):
    monkeypatch.setattr(updater, "uv_exe", lambda: "uv")


def git(cwd, *args):
    subprocess.run([GIT, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True)


def write(root, files):
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


VERSIONS = {
    "v0.1.0": {"backend/clipper/updater.py": "# 1", "backend/uv.lock": "lock 1", "buka-clipper.bat": "a",
               "lama.txt": "dihapus di 0.2.0"},
    "v0.2.0": {"backend/clipper/updater.py": "# 2", "backend/uv.lock": "lock 1", "buka-clipper.bat": "b",
               "baru.txt": "baru"},
    "v0.3.0-beta.1": {"backend/clipper/updater.py": "# 3", "backend/uv.lock": "lock 2", "buka-clipper.bat": "c",
                      "baru.txt": "baru"},
}


@pytest.fixture
def git_app(tmp_path):
    """Repo 'GitHub' dengan tiga tag rilis, dan folder app hasil git clone pada v0.1.0."""
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    for tag, files in VERSIONS.items():
        for old in origin.glob("*.txt"):
            old.unlink()
        write(origin, files)
        git(origin, "add", "-A")
        git(origin, "commit", "-q", "-m", tag)
        git(origin, "tag", tag)
    app = tmp_path / "app"
    git(tmp_path, "clone", "-q", str(origin), str(app))
    git(app, "checkout", "-q", "v0.1.0")
    (app / "backend" / ".venv").mkdir()  # library sudah terpasang (git-ignored di repo asli)
    git(app, "tag", "-d", "v0.2.0", "v0.3.0-beta.1")  # seperti clone lama: tag baru belum diambil
    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.json").write_text('{"version": 2}', encoding="utf-8")
    return app, data


def make_zip(path, tag, files):
    top = f"Clipper-Ahe-{tag.lstrip('v')}/"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(top, "")
        for name, text in files.items():
            zf.writestr(top + name, text)
        zf.writestr(top + "data/settings.json", "{}")  # tidak boleh pernah menimpa data pengguna


@pytest.fixture
def zip_app(tmp_path, no_network_releases):
    for tag, files in VERSIONS.items():
        z = tmp_path / f"{tag}.zip"
        make_zip(z, tag, files)
        no_network_releases["zips"][tag] = z
    app = tmp_path / "app"
    write(app, {"backend/clipper/updater.py": "# unduh zip cabang main", "lama.txt": "x"})
    data = tmp_path / "data"
    write(data, {"settings.json": '{"version": 2, "api_keys": {"anthropic": "rahasia"}}'})
    monkey = pytest.MonkeyPatch()
    monkey.setattr(updater, "git_exe", lambda: None)  # folder hasil Download ZIP: tanpa git
    yield app, data
    monkey.undo()


def test_version_order():
    v = updater.parse_version
    assert v("v0.2.0") > v("v0.2.0-beta.3") > v("v0.2.0-beta.1") > v("v0.1.9")
    assert v("v0.10.0") > v("v0.9.0")
    assert v("nightly") is None and v("0.1.0") is None


def test_releases_and_channels(tmp_path, no_network_releases):
    no_network_releases["releases"] = RELEASES
    app = tmp_path / "app"
    app.mkdir()
    st = updater.status(app, tmp_path, "stable", refresh_now=True)
    assert [r["tag"] for r in st["releases"]] == ["v0.2.0", "v0.1.0"]  # draft, tag lain, dan beta tidak tampil
    assert st["current"]["version"] is None and st["update"]["tag"] == "v0.2.0"
    beta = updater.status(app, tmp_path, "beta")
    assert [r["tag"] for r in beta["releases"]] == ["v0.3.0-beta.1", "v0.2.0", "v0.1.0"]
    assert beta["update"]["tag"] == "v0.3.0-beta.1" and beta["update"]["beta"]


def test_offline_keeps_last_list_and_checks_once_a_day(tmp_path, no_network_releases):
    no_network_releases["releases"] = RELEASES
    first = updater.refresh(tmp_path, force=True)
    no_network_releases["releases"] = None  # internet putus
    assert updater.refresh(tmp_path)["check_error"] is None  # belum sehari: tidak memeriksa lagi
    again = updater.refresh(tmp_path, force=True)
    assert again["releases"] == first["releases"] and "internet" in again["check_error"]


@needs_git
def test_git_update_then_back(git_app, no_network_releases, monkeypatch):
    app, data = git_app
    no_network_releases["releases"] = RELEASES
    synced = []
    monkeypatch.setattr(updater, "sync_libraries", lambda root, *a: synced.append(root))
    st = updater.status(app, data, "stable", refresh_now=True)
    assert st["current"]["version"] == "v0.1.0" and st["current"]["exact"] and st["update"]["tag"] == "v0.2.0"

    entry = updater.apply(app, data, "v0.2.0", log=lambda *_: None)
    assert entry["ok"] and not entry["libraries"] and synced == []  # uv.lock sama: library tidak dipasang ulang
    assert (app / "baru.txt").exists() and not (app / "lama.txt").exists()
    assert list((data / "backups").glob("settings-sebelum-v0.2.0-*.json"))
    st = updater.status(app, data, "stable")
    assert st["current"]["version"] == "v0.2.0" and st["update"] is None and st["previous"]["tag"] == "v0.1.0"

    updater.apply(app, data, "v0.3.0-beta.1", log=lambda *_: None)  # uv.lock berubah
    assert synced == [app]
    assert updater.status(app, data, "beta")["previous"]["tag"] == "v0.2.0"
    updater.apply(app, data, "v0.2.0", log=lambda *_: None)  # kembali ke versi sebelumnya
    assert (app / "buka-clipper.bat").read_text() == "b"
    # setelah kembali, versi yang ditinggalkan (lebih baru) adalah "update", bukan "versi sebelumnya"
    st = updater.status(app, data, "beta")
    assert st["update"]["tag"] == "v0.3.0-beta.1" and st["previous"]["tag"] == "v0.1.0"


@needs_git
def test_git_failed_libraries_go_back(git_app, no_network_releases, monkeypatch):
    app, data = git_app
    no_network_releases["releases"] = RELEASES
    updater.refresh(data, force=True)
    calls = []

    def sync(root, *a):
        calls.append(1)
        if len(calls) == 1:
            raise updater.UpdateError("Memasang library gagal: internet putus")

    monkeypatch.setattr(updater, "sync_libraries", sync)
    with pytest.raises(updater.UpdateError, match="internet putus"):
        updater.apply(app, data, "v0.3.0-beta.1", log=lambda *_: None)
    assert updater.current_version(app)["version"] == "v0.1.0"  # kembali ke versi lama
    assert len(calls) == 2  # library versi lama dipasang ulang
    last = updater.status(app, data, "beta")["last"]
    assert not last["ok"] and "internet putus" in last["error"]


@needs_git
def test_git_refuses_uncommitted_changes(git_app, no_network_releases):
    app, data = git_app
    no_network_releases["releases"] = RELEASES
    (app / "buka-clipper.bat").write_text("diubah pengembang")
    st = updater.status(app, data, "stable", refresh_now=True)
    assert "dirty" in st["blocked"]
    with pytest.raises(updater.UpdateError, match="belum di-commit"):
        updater.apply(app, data, "v0.2.0", log=lambda *_: None)
    assert (app / "buka-clipper.bat").read_text() == "diubah pengembang"


def test_zip_update_replaces_app_files_only(zip_app, monkeypatch):
    app, data = zip_app
    synced = []
    monkeypatch.setattr(updater, "sync_libraries", lambda root, *a: synced.append(root))
    cur = updater.current_version(app)
    assert cur["mode"] == "zip" and cur["version"] is None  # Download ZIP dari cabang: versi tidak diketahui

    updater.apply(app, data, "v0.1.0", log=lambda *_: None)
    assert updater.current_version(app)["version"] == "v0.1.0" and synced == [app]  # .venv belum ada
    assert json.loads((data / "settings.json").read_text())["api_keys"]["anthropic"] == "rahasia"
    assert not (app / "data").exists()

    (app / "backend" / ".venv").mkdir(parents=True)
    updater.apply(app, data, "v0.2.0", log=lambda *_: None)
    assert (app / "buka-clipper.bat").read_text() == "b" and (app / "baru.txt").exists()
    assert not (app / "lama.txt").exists()  # file app lama yang tidak ada di rilis baru dihapus
    assert synced == [app]  # uv.lock sama


def test_zip_failure_restores_everything(zip_app, monkeypatch):
    app, data = zip_app
    (app / "backend" / ".venv").mkdir(parents=True)
    monkeypatch.setattr(updater, "sync_libraries", lambda *a: None)
    updater.apply(app, data, "v0.2.0", log=lambda *_: None)
    before = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}

    def broken(*a):
        raise updater.UpdateError("Memasang library gagal")

    monkeypatch.setattr(updater, "sync_libraries", broken)
    with pytest.raises(updater.UpdateError):
        updater.apply(app, data, "v0.3.0-beta.1", log=lambda *_: None)
    after = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}
    assert after == before


def test_zip_rejects_paths_outside_app(zip_app, tmp_path, no_network_releases):
    app, data = zip_app
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("Clipper-Ahe-0.2.0/backend/clipper/updater.py", "#")
        zf.writestr("Clipper-Ahe-0.2.0/../../jahat.txt", "x")
    no_network_releases["zips"]["v0.2.0"] = bad
    with pytest.raises(updater.UpdateError, match="tidak wajar"):
        updater.apply(app, data, "v0.2.0", log=lambda *_: None)
    assert not (tmp_path / "jahat.txt").exists()


# --- server ------------------------------------------------------------------------------------------
@pytest.fixture
def server(tmp_path, no_network_releases, monkeypatch):
    no_network_releases["releases"] = RELEASES
    monkeypatch.setattr(updater, "git_exe", lambda: None)
    data = tmp_path / "data"
    app = create_app(data)
    app.state.app_root = tmp_path / "app"
    (tmp_path / "app").mkdir()
    spawned, exits = [], []
    monkeypatch.setattr(updater, "spawn_apply", lambda root, d, tag, pid, app_window=False: spawned.append(tag))
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    return client, app, spawned, exits


def test_server_update_status_and_channel(server):
    client, app, *_ = server
    st = client.get("/api/update?refresh=true").json()
    assert st["update"]["tag"] == "v0.2.0" and st["channel"] == "stable" and not st["can_restart"]
    client.patch("/api/settings", json={"update": {"channel": "beta"}})
    assert client.get("/api/update").json()["update"]["tag"] == "v0.3.0-beta.1"


def test_server_apply(server):
    client, app, spawned, exits = server
    client.get("/api/update?refresh=true")
    assert client.post("/api/update/apply", json={"tag": "v0.2.0"}).status_code == 409  # tak bisa menutup diri
    app.state.request_exit = lambda: exits.append(1)
    assert client.post("/api/update/apply", json={"tag": "v7.0.0"}).status_code == 404
    r = client.post("/api/update/apply", json={"tag": "v0.2.0"})
    assert r.status_code == 202 and spawned == ["v0.2.0"]
    time.sleep(1.0)
    assert exits == [1]


def test_server_apply_waits_for_queue(server):
    client, app, spawned, exits = server
    client.get("/api/update?refresh=true")
    app.state.request_exit = lambda: exits.append(1)
    import threading

    release = threading.Event()
    app.state.jobs.handlers["render"] = lambda job, rep: release.wait(5) and None
    app.state.jobs.submit("render", "Render", project_id="x")
    r = client.post("/api/update/apply", json={"tag": "v0.2.0"}, headers={"X-Clipper-Lang": "en"})
    release.set()
    assert r.status_code == 409 and "queue" in r.json()["detail"] and spawned == []


def test_auto_check_each_open_with_short_gap_and_notify_once(server, no_network_releases, monkeypatch):
    """Issue #42: tiap app dibuka (GET /api/update?auto=true) daftar rilis diperiksa, paling sering tiap
    10 menit; pemberitahuan versi baru muncul sekali per versi; offline = diam, pakai daftar terakhir."""
    import threading

    client, app, *_ = server
    for th in threading.enumerate():  # pemeriksaan saat server mulai (latar belakang) selesai dulu
        if th.name == "cek-update":
            th.join(5)
    state = updater.load_state(app.state.data_dir)
    state["checked_ts"] = 0
    updater.save_state(app.state.data_dir, state)
    calls = []
    real = updater._fetch_json
    monkeypatch.setattr(updater, "_fetch_json", lambda url: calls.append(url) or real(url))
    st = client.get("/api/update?auto=true").json()
    assert len(calls) == 1 and st["update"]["tag"] == "v0.2.0" and st["notify"] is True
    assert client.get("/api/update?auto=true").json()["notify"] is True and len(calls) == 1  # < 10 menit
    assert client.post("/api/update/notified", json={"tag": "v0.2.0"}).status_code == 200
    assert client.get("/api/update?auto=true").json()["notify"] is False

    # 10 menit kemudian app dibuka lagi tanpa internet: daftar lama dipakai, tidak ada galat yang mengganggu
    state = updater.load_state(app.state.data_dir)
    state["checked_ts"] -= updater.CHECK_EVERY + 1
    updater.save_state(app.state.data_dir, state)
    no_network_releases["releases"] = None
    st = client.get("/api/update?auto=true").json()
    assert len(calls) == 2 and st["update"]["tag"] == "v0.2.0" and st["check_error"]

    # versi lebih baru terbit: diberitahu lagi
    no_network_releases["releases"] = [rel("v0.4.0"), *RELEASES]
    state = updater.load_state(app.state.data_dir)
    state["checked_ts"] = 0
    updater.save_state(app.state.data_dir, state)
    st = client.get("/api/update?auto=true").json()
    assert st["update"]["tag"] == "v0.4.0" and st["notify"] is True

    client.patch("/api/settings", json={"update": {"auto_check": False}})
    state["checked_ts"] = 0
    updater.save_state(app.state.data_dir, state)
    n = len(calls)
    st = client.get("/api/update?auto=true").json()
    assert len(calls) == n and st["notify"] is False  # periksa otomatis dimatikan pengguna
