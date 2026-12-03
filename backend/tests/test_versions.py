"""Versi render per klip (issue #35): penomoran, batas versi, proyek lama, pakai/hapus versi.
Tanpa FFmpeg: file video diganti byte buatan."""
import json

import pytest
from fastapi.testclient import TestClient

from clipper import versions
from clipper.server import create_app
from test_server import PID, make_project


def render(clips_dir, clip_id, content, keep=5, now=1000.0, **meta):
    """Seperti Project.render: hasil di clips/_tmp lalu diserahkan ke versions.add."""
    tmp = clips_dir / "_tmp" / f"{clip_id}.mp4"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(content)
    base = {"start": 10.0, "end": 50.0, "hook": "JUDUL", "teaser": [], "reframe": "track", "shots": 1,
            "width": 1080, "height": 1920, "encoder": "h264_nvenc", "transition": "flash", "duration": 40.0}
    return versions.add(clips_dir, clip_id, tmp, base | meta, keep, now)


def nums(clips_dir, clip_id="clip01"):
    return [v["version"] for v in versions.list_versions(clips_dir, clip_id)]


def test_each_render_is_a_new_version_and_becomes_active(tmp_path):
    c = tmp_path / "clips"
    c.mkdir()
    assert versions.list_versions(c, "clip01") == [] and versions.active(c, "clip01") is None
    assert render(c, "clip01", b"satu") == 1
    assert render(c, "clip01", b"dua", hook="JUDUL BARU") == 2
    assert (c / "clip01.mp4").read_bytes() == b"dua"
    assert json.loads((c / "clip01.json").read_text(encoding="utf-8"))["version"] == 2
    vs = versions.list_versions(c, "clip01")
    assert [v["version"] for v in vs] == [2, 1] and [v["active"] for v in vs] == [True, False]
    assert vs[0]["changes"] == ["title"] and vs[1]["changes"] == ["first"]
    assert (c / "_versions" / "clip01" / "v1.mp4").read_bytes() == b"satu"
    assert not (c / "_tmp" / "clip01.mp4").exists()


def test_change_summary_codes():
    old = {"start": 1, "end": 9, "hook": "A", "teaser": [], "reframe": "track", "shots": 1,
           "width": 1080, "height": 1920, "encoder": "x", "transition": "flash"}
    assert versions.changes(None, old) == ["first"]
    assert versions.changes(old, dict(old)) == ["same"]
    assert versions.changes(old, old | {"end": 10, "teaser": [[20, 22]], "reframe": "stack"}) == \
        ["range", "teaser", "camera"]


def test_oldest_versions_dropped_beyond_limit_but_never_the_active_one(tmp_path):
    c = tmp_path / "clips"
    c.mkdir()
    for i in range(3):
        render(c, "clip01", f"v{i + 1}".encode(), keep=3)
    versions.use(c, "clip01", 1)  # pengguna kembali memakai v1
    render(c, "clip01", b"v4", keep=3)  # v4 jadi dipakai; v1 tertua dan tidak dipakai lagi
    assert nums(c) == [4, 3, 2]
    versions.use(c, "clip01", 2)
    render(c, "clip01", b"v5", keep=2)
    assert nums(c) == [5, 4]
    # batas 1 = hanya versi terbaru
    render(c, "clip01", b"v6", keep=1)
    assert nums(c) == [6] and (c / "clip01.mp4").read_bytes() == b"v6"


def test_prune_keeps_active_even_if_oldest(tmp_path):
    c = tmp_path / "clips"
    c.mkdir()
    for i in range(4):
        render(c, "clip01", f"v{i + 1}".encode(), keep=10)
    versions.use(c, "clip01", 1)
    assert versions.prune(c, "clip01", 2) == [2, 3]
    assert nums(c) == [4, 1] and versions.active(c, "clip01") == 1


def test_old_project_clip_counts_as_v1_without_reprocessing(tmp_path):
    c = tmp_path / "clips"
    c.mkdir()
    (c / "clip01.mp4").write_bytes(b"render lama")
    (c / "clip01.json").write_text(json.dumps({"hook": "LAMA", "start": 10.0, "end": 50.0, "duration": 40.0}),
                                   encoding="utf-8")
    vs = versions.list_versions(c, "clip01")
    assert [(v["version"], v["active"], v["file"]) for v in vs] == [(1, True, "clips/clip01.mp4")]
    assert not (c / "_versions").exists()  # hanya dibaca, tidak ada yang dipindah
    render(c, "clip01", b"baru", hook="BARU")
    assert nums(c) == [2, 1]
    assert (c / "_versions" / "clip01" / "v1.mp4").read_bytes() == b"render lama"
    assert versions.list_versions(c, "clip01")[0]["changes"] == ["title"]
    versions.use(c, "clip01", 1)
    assert (c / "clip01.mp4").read_bytes() == b"render lama"


def test_use_and_delete_others(tmp_path):
    c = tmp_path / "clips"
    c.mkdir()
    for i in range(3):
        render(c, "clip01", f"v{i + 1}".encode())
    assert versions.use(c, "clip01", 2, delete_others=True) == [1, 3]
    assert nums(c) == [2] and (c / "clip01.mp4").read_bytes() == b"v2"
    with pytest.raises(KeyError):
        versions.use(c, "clip01", 7)
    assert render(c, "clip01", b"v3 lagi") == 3  # nomor lanjut dari yang tersisa


def test_server_lists_versions_switches_and_serves_files(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        p = make_project(tmp_path)
        render(p.clips_dir, "clip01", b"satu")
        render(p.clips_dir, "clip01", b"dua", start=12.0)
        clip = client.get(f"/api/projects/{PID}").json()["candidates"][0]
        assert clip["render"]["version"] == 2
        assert [(v["version"], v["active"], v["changes"]) for v in clip["versions"]] == \
            [(2, True, ["range"]), (1, False, ["first"])]
        assert client.get(clip["versions"][1]["url"]).content == b"satu"
        assert client.get(f"/api/projects/{PID}/files/clips/_versions/clip01/v1.json").status_code == 404

        r = client.post(f"/api/projects/{PID}/clips/clip01/versions/1/use", json={})
        assert r.status_code == 200 and r.json()["clip"]["render"]["version"] == 1
        assert (p.clips_dir / "clip01.mp4").read_bytes() == b"satu"
        r = client.post(f"/api/projects/{PID}/clips/clip01/versions/1/use", json={"delete_others": True})
        assert r.json()["removed"] == [2] and len(r.json()["clip"]["versions"]) == 1
        assert client.post(f"/api/projects/{PID}/clips/clip01/versions/9/use", json={}).status_code == 404
        assert client.post(f"/api/projects/{PID}/clips/clip99/versions/1/use", json={}).status_code == 404
        # klip belum dirender: tanpa versi
        assert client.get(f"/api/projects/{PID}").json()["candidates"][1]["versions"] == []
    finally:
        app.state.jobs.stop()


def test_max_versions_setting_is_bounded():
    from pydantic import ValidationError

    from clipper.config import Settings

    assert Settings().export.max_versions == 5
    with pytest.raises(ValidationError):
        Settings.model_validate({"export": {"max_versions": 0}})
