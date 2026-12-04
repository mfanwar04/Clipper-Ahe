"""Pindah lokasi data (issue #88): penunjuk lokasi, pemeriksaan tujuan, salin + cek + hapus, gagal = utuh."""
import json
import os
from collections import namedtuple

import pytest
from fastapi.testclient import TestClient

from clipper import datalocation, datamove
from clipper.server import create_app


@pytest.fixture
def app_root(tmp_path, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    root = tmp_path / "app"
    root.mkdir()
    return root


def make_data(d):
    (d / "projects" / "p1" / "clips" / "_versions" / "clip01").mkdir(parents=True)
    (d / "settings.json").write_text('{"version": 3}', encoding="utf-8")
    (d / "projects" / "p1" / "source.mp4").write_bytes(b"v" * 300_000)
    v1 = d / "projects" / "p1" / "clips" / "_versions" / "clip01" / "v1.mp4"
    v1.write_bytes(b"c" * 50_000)
    os.link(v1, d / "projects" / "p1" / "clips" / "clip01.mp4")  # versi render = hard link
    (d / "logs").mkdir()
    (d / "kosong").mkdir()
    return d


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, frac, label):
        self.calls.append((frac, label))


# --- penunjuk lokasi -----------------------------------------------------------------------------------
def test_location_order(app_root, tmp_path, monkeypatch):
    assert datalocation.resolve(app_root) == app_root / "data" and datalocation.source(app_root) == "default"
    datalocation.write_pointer(app_root, tmp_path / "di-D")
    assert datalocation.resolve(app_root) == tmp_path / "di-D" and datalocation.source(app_root) == "pointer"
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "env"))
    assert datalocation.resolve(app_root) == tmp_path / "env" and datalocation.source(app_root) == "env"
    monkeypatch.delenv("CLIPPER_DATA_DIR")
    datalocation.write_pointer(app_root, app_root / "data")  # kembali ke bawaan = penunjuk dihapus
    assert not datalocation.pointer_file(app_root).exists()


def test_missing_moved_folder_is_reported_not_silently_empty(app_root, tmp_path):
    assert datalocation.missing_text(app_root) == ""
    datalocation.write_pointer(app_root, tmp_path / "drive-dicabut")
    assert "tidak ditemukan" in datalocation.missing_text(app_root)
    (tmp_path / "drive-dicabut").mkdir()
    assert datalocation.missing_text(app_root) == ""


def test_pointer_is_protected_from_updates():
    from clipper import updater

    assert updater.is_protected("lokasi-data.json")


# --- pemeriksaan tujuan --------------------------------------------------------------------------------
def test_target_adds_own_folder():
    assert datamove.target_for("D:\\") == datamove.Path("D:\\") / "Clipper Hebat data"
    assert datamove.target_for("D:\\x\\Clipper Hebat data").name == "Clipper Hebat data"


def test_check_rejects_bad_destinations(tmp_path, monkeypatch):
    src = make_data(tmp_path / "data")
    assert datamove.check(src, datamove.Path("relatif"))["problems"] == ["not_absolute"]
    assert "same" in datamove.check(src, src)["problems"]
    assert "inside_source" in datamove.check(src, src / "projects" / "x")["problems"]
    assert "source_inside" in datamove.check(src, tmp_path)["problems"]
    full = tmp_path / "isi"
    full.mkdir()
    (full / "a.txt").write_text("x")
    assert "not_empty" in datamove.check(src, full)["problems"]
    ok = datamove.check(src, tmp_path / "baru" / "Clipper Hebat data")
    assert ok["problems"] == [] and ok["bytes"] == 300_000 + 50_000 + len('{"version": 3}')  # hard link sekali
    monkeypatch.setattr(datamove, "same_drive", lambda a, b: False)
    Usage = namedtuple("Usage", "total used free")
    monkeypatch.setattr(datamove.shutil, "disk_usage", lambda p: Usage(10, 0, 1000))
    assert datamove.check(src, tmp_path / "baru")["problems"] == ["no_space"]


# --- memindahkan ---------------------------------------------------------------------------------------
def test_move_to_other_drive_copies_checks_and_removes_old(app_root, tmp_path, monkeypatch):
    monkeypatch.setattr(datamove, "same_drive", lambda a, b: False)
    src = make_data(app_root / "data")
    dest = tmp_path / "E" / "Clipper Hebat data"
    prog = Recorder()
    r = datamove.move(src, dest, app_root, prog)
    assert not src.exists() and r["left"] == [] and not r["same_drive"]
    assert (dest / "projects" / "p1" / "source.mp4").read_bytes() == b"v" * 300_000
    assert (dest / "kosong").is_dir() and (dest / "settings.json").read_text(encoding="utf-8") == '{"version": 3}'
    a = (dest / "projects" / "p1" / "clips" / "clip01.mp4").stat()
    b = (dest / "projects" / "p1" / "clips" / "_versions" / "clip01" / "v1.mp4").stat()
    assert a.st_ino == b.st_ino and a.st_nlink == 2  # tetap satu file di disk
    assert datalocation.resolve(app_root) == dest
    assert prog.calls[-1] == (1.0, "selesai") and any(f and 0 < f < 1 for f, _ in prog.calls)


def test_move_on_same_drive_renames(app_root, tmp_path):
    src = make_data(app_root / "data")
    dest = tmp_path / "lain" / "Clipper Hebat data"
    r = datamove.move(src, dest, app_root, Recorder())
    assert r["same_drive"] and not src.exists() and (dest / "settings.json").exists()
    assert json.loads(datalocation.pointer_file(app_root).read_text(encoding="utf-8"))["data_dir"] == str(dest)
    datamove.move(dest, app_root / "data", app_root, Recorder())  # kembali ke bawaan
    assert (app_root / "data" / "settings.json").exists() and not datalocation.pointer_file(app_root).exists()


def test_same_drive_folder_held_by_another_program_is_copied_instead(app_root, tmp_path, monkeypatch):
    """#99: Windows menolak ganti nama bila ada folder di dalamnya yang dibuka program lain (mis. Explorer)."""
    src = make_data(app_root / "data")
    dest = tmp_path / "lain" / "Clipper Hebat data"

    def refused(a, b):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(datamove.os, "rename", refused)
    monkeypatch.setattr(datamove.time, "sleep", lambda s: None)
    prog = Recorder()
    r = datamove.move(src, dest, app_root, prog)
    assert r["same_drive"] and not src.exists() and r["left"] == []
    assert (dest / "projects" / "p1" / "source.mp4").read_bytes() == b"v" * 300_000
    a = (dest / "projects" / "p1" / "clips" / "clip01.mp4").stat()
    assert a.st_nlink == 2  # hard link versi render tetap
    assert datalocation.resolve(app_root) == dest
    assert any("dibuka program lain" in label for _, label in prog.calls)


def test_same_drive_held_folder_without_space_for_a_copy_keeps_data(app_root, tmp_path, monkeypatch):
    src = make_data(app_root / "data")
    dest = tmp_path / "lain" / "Clipper Hebat data"
    monkeypatch.setattr(datamove.os, "rename", lambda a, b: (_ for _ in ()).throw(PermissionError(5, "denied")))
    monkeypatch.setattr(datamove.time, "sleep", lambda s: None)
    Usage = namedtuple("Usage", "total used free")
    monkeypatch.setattr(datamove.shutil, "disk_usage", lambda p: Usage(10, 10, 1000))
    with pytest.raises(datamove.MoveError, match="Tutup jendela Explorer"):
        datamove.move(src, dest, app_root, Recorder())
    assert (src / "settings.json").exists() and datalocation.resolve(app_root) == app_root / "data"


def test_failed_copy_keeps_everything_where_it_was(app_root, tmp_path, monkeypatch):
    monkeypatch.setattr(datamove, "same_drive", lambda a, b: False)
    src = make_data(app_root / "data")
    dest = tmp_path / "E" / "Clipper Hebat data"
    real, n = datamove._copy_file, []

    def flaky(a, b, *rest):
        n.append(a)
        if len(n) == 2:
            raise OSError(28, "No space left on device")
        real(a, b, *rest)

    monkeypatch.setattr(datamove, "_copy_file", flaky)
    with pytest.raises(datamove.MoveError, match="Penyalinan gagal"):
        datamove.move(src, dest, app_root, Recorder())
    assert not dest.exists() and (src / "projects" / "p1" / "source.mp4").exists()
    assert datalocation.resolve(app_root) == app_root / "data"


def test_size_mismatch_after_copy_is_refused(app_root, tmp_path, monkeypatch):
    monkeypatch.setattr(datamove, "same_drive", lambda a, b: False)
    src = make_data(app_root / "data")
    dest = tmp_path / "E"
    dest.mkdir()  # folder kosong yang sudah ada: tetap ada, tetapi kosong lagi
    monkeypatch.setattr(datamove, "verify", lambda a, b: ["projects/p1/source.mp4"])
    with pytest.raises(datamove.MoveError, match="berbeda"):
        datamove.move(src, dest, app_root, Recorder())
    assert dest.exists() and not any(dest.iterdir()) and src.exists()
    assert not datalocation.pointer_file(app_root).exists()


# --- server --------------------------------------------------------------------------------------------
@pytest.fixture
def server(app_root, monkeypatch):
    data = make_data(app_root / "data")
    app = create_app(data)
    app.state.app_root = app_root
    spawned, exits = [], []
    monkeypatch.setattr(datamove, "spawn_move", lambda root, src, dest, pid, app_window: spawned.append((src, dest, app_window)))
    return TestClient(app, base_url="http://127.0.0.1:8765"), app, spawned, exits


def test_server_location_and_check(server, tmp_path):
    c, app, *_ = server
    info = c.get("/api/data/location").json()
    assert info["is_builtin"] and info["source"] == "default" and info["files"] >= 4 and not info["can_restart"]
    r = c.post("/api/data/location/check", json={"path": str(tmp_path / "D")}, headers={"X-Clipper-Lang": "en"}).json()
    assert r["problems"] == [] and r["dest"].endswith("Clipper Hebat data")
    r = c.post("/api/data/location/check", json={"path": "relatif"}, headers={"X-Clipper-Lang": "en"}).json()
    assert r["problems"] == ["not_absolute"] and "drive" in r["messages"][0]
    assert c.post("/api/data/location/check", json={"path": ""}).status_code == 422


def test_server_move_closes_app_and_starts_mover(server, tmp_path):
    import time

    c, app, spawned, exits = server
    body = {"path": str(tmp_path / "D")}
    assert c.post("/api/data/move", json=body).status_code == 409  # tidak bisa menutup diri
    app.state.request_exit = lambda: exits.append(1)
    assert c.post("/api/data/move", json={"path": "relatif"}).status_code == 422
    r = c.post("/api/data/move", json=body)
    assert r.status_code == 202 and spawned[0][1].name == "Clipper Hebat data" and spawned[0][2] is False
    time.sleep(1.0)
    assert exits == [1]


def test_server_move_waits_for_queue_and_env(server, tmp_path, monkeypatch):
    import threading

    c, app, spawned, exits = server
    app.state.request_exit = lambda: exits.append(1)
    release = threading.Event()
    app.state.jobs.handlers["render"] = lambda job, rep: release.wait(5) and None
    app.state.jobs.submit("render", "Render", project_id="x")
    r = c.post("/api/data/move", json={"path": str(tmp_path / "D")})
    release.set()
    assert r.status_code == 409 and spawned == []
    app.state.jobs.wait_idle(5)
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "env"))
    r = c.post("/api/data/move", json={"path": str(tmp_path / "D")})
    assert r.status_code == 422 and "CLIPPER_DATA_DIR" in r.json()["detail"]
