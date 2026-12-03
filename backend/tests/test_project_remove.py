"""Hapus proyek (issue #38): dari daftar saja (folder diarsipkan) atau sekalian file (Recycle Bin)."""
import os

from clipper.server.jobs import JobQueue
from test_server import PID, env, make_project  # noqa: F401 - fixture env dipakai lewat nama


def test_remove_info_counts_hardlinked_versions_once(env):
    client, _, data = env
    p = make_project(data)
    before = client.get(f"/api/projects/{PID}/remove-info").json()["bytes"]
    (p.clips_dir / "_versions" / "clip01").mkdir(parents=True)
    (p.clips_dir / "_versions" / "clip01" / "v1.mp4").write_bytes(b"x" * 5000)
    os.link(p.clips_dir / "_versions" / "clip01" / "v1.mp4", p.clips_dir / "clip01.mp4")
    info = client.get(f"/api/projects/{PID}/remove-info").json()
    assert info["rendered"] == 1
    assert info["bytes"] == before + 5000  # klip 5000 byte dihitung sekali walau ada dua nama (hard link)
    assert info["busy"] is False


def test_remove_from_list_keeps_files_in_archive(env):
    client, _, data = env
    p = make_project(data)
    r = client.delete(f"/api/projects/{PID}")
    assert r.status_code == 200 and r.json()["mode"] == "list"
    assert not p.path.exists()
    kept = data / "projects-arsip" / PID
    assert (kept / "source.mp4").read_bytes() == b"0123456789" * 100
    assert (kept / "candidates.json").exists()
    assert client.get("/api/projects").json() == []
    assert client.get(f"/api/projects/{PID}").status_code == 404
    # dibuat lagi dengan id sama lalu dihapus lagi: arsip lama tidak tertimpa
    make_project(data)
    client.delete(f"/api/projects/{PID}")
    assert (data / "projects-arsip" / f"{PID}-2" / "project.json").exists()


def test_remove_with_files_goes_to_recycle_bin(env, no_real_recycle_bin):
    client, _, data = env
    p = make_project(data)
    r = client.delete(f"/api/projects/{PID}?files=true")
    assert r.status_code == 200 and r.json()["mode"] == "files"
    assert no_real_recycle_bin == [p.path]
    assert not p.path.exists() and not (data / "projects-arsip").exists()


def test_remove_refused_while_project_has_queued_work(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.server import create_app

    queue = JobQueue(tmp_path / "jobs.json", {"render": lambda job, rep: None}, autostart=False)  # pekerjaan tetap "menunggu"
    client = TestClient(create_app(tmp_path, queue=queue), base_url="http://127.0.0.1:8765")
    p = make_project(tmp_path)
    queue.submit("render", "Render", project_id=PID)
    assert client.get(f"/api/projects/{PID}/remove-info").json()["busy"] is True
    r = client.delete(f"/api/projects/{PID}?files=true")
    assert r.status_code == 409
    assert p.path.exists()


def test_archived_project_keeps_its_name_in_ai_usage(env):
    client, _, data = env
    make_project(data)
    client.delete(f"/api/projects/{PID}")
    assert client.get("/api/usage").json()["project_names"] == {PID: "Video tes"}
