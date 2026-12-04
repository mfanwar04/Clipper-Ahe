"""Cari musik di internet lewat Openverse (issue #116). Jaringan selalu dipalsukan."""
import json
import shutil
import subprocess
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from clipper import music, music_online

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")
ID_BY = "12966e50-ea5e-4600-9359-892b35661602"
ID_CC0 = "22966e50-ea5e-4600-9359-892b35661602"


def _row(id_, title, license_="by", seconds=150, filetype="mp32"):
    return {"id": id_, "title": title, "creator": "Pembuat", "license": license_, "license_version": "4.0",
            "duration": seconds * 1000, "source": "jamendo", "foreign_landing_url": f"https://contoh/{id_}",
            "url": f"https://cdn.contoh/{id_}.mp3", "filetype": filetype}


@pytest.fixture
def fake_openverse(monkeypatch):
    calls = {"get": [], "download": []}
    rows = {ID_BY: _row(ID_BY, "Lagu Ceria (ISRC USUAN1500063)"), ID_CC0: _row(ID_CC0, "Loop 95 BPM.wav", "cc0", 40, "mp3")}

    def get(url):
        calls["get"].append(url)
        path = urllib.parse.urlparse(url).path
        item = path.rstrip("/").rsplit("/", 1)[-1]
        if item in rows:
            return json.dumps(rows[item]).encode()
        results = list(rows.values()) + [_row("x", "Terlalu pendek", seconds=2), _row("y", "Non-komersial", "by-nc")]
        return json.dumps({"result_count": 240, "page_count": 12, "results": results}).encode()

    monkeypatch.setattr(music_online, "_get", get)
    return calls


def test_search_asks_only_commercial_licences_and_cleans_results(fake_openverse):
    r = music_online.search("  upbeat  ", 2, full=True)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(fake_openverse["get"][0]).query)
    assert q["q"] == ["upbeat"] and q["license"] == ["cc0,by"] and q["page"] == ["2"]
    assert q["length"] == ["medium,long"] and q["mature"] == ["false"]
    assert [x["title"] for x in r["results"]] == ["Lagu Ceria (ISRC USUAN1500063)", "Loop 95 BPM"]
    assert [x["license"] for x in r["results"]] == ["CC BY 4.0", "CC0"]
    assert [x["isrc"] for x in r["results"]] == [True, False]
    assert r["results"][0]["duration"] == 150 and (r["page"], r["pages"], r["total"]) == (2, 12, 240)
    music_online.search("lofi")
    assert "length=" not in fake_openverse["get"][-1]


def test_search_needs_a_keyword():
    with pytest.raises(music_online.OnlineError):
        music_online.search("   ")


def test_add_refuses_unknown_ids_and_non_commercial(fake_openverse, tmp_path):
    with pytest.raises(music_online.OnlineError):
        music_online.add(tmp_path, "../../etc")
    assert fake_openverse["get"] == []  # id aneh tidak pernah dikirim


@needs_ffmpeg
def test_add_downloads_into_library_with_credit_once(fake_openverse, tmp_path, monkeypatch):
    downloads = []

    def download(url, dest):
        downloads.append((url, dest.suffix))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=8", "-f", "mp3",
                        str(dest)], check=True)

    monkeypatch.setattr(music_online, "_download", download)
    data = tmp_path / "data"
    t = music_online.add(data, ID_BY)
    assert downloads == [(f"https://cdn.contoh/{ID_BY}.mp3", ".mp3")]  # alamat dari Openverse, "mp32" -> .mp3
    assert t.name == "Lagu Ceria (ISRC USUAN1500063)" and t.author == "Pembuat" and t.license == "CC BY 4.0"
    assert t.source == f"https://contoh/{ID_BY}" and t.extra == {"openverse": ID_BY}
    assert music.credit(t) == "Musik: Lagu Ceria (ISRC USUAN1500063) - Pembuat (CC BY 4.0)"
    assert not any((data / "music" / "_unduh").iterdir())  # unduhan sementara dipindah, tidak tertinggal
    again = music_online.add(data, ID_BY)
    assert again.id == t.id and len(downloads) == 1  # sudah ada = tidak diunduh lagi
    cc0 = music_online.add(data, ID_CC0)
    assert cc0.name == "Loop 95 BPM" and music.credit(cc0) is None


def test_credit_only_for_cc_by():
    mk = lambda lic: music.Track(id="saya:a.mp3", name="A", path=None, builtin=False, author="B", license=lic)  # type: ignore[arg-type]
    assert music.credit(mk("CC BY 3.0")) == "Musik: A - B (CC BY 3.0)"
    assert music.credit(mk("CC0")) is None and music.credit(mk("")) is None and music.credit(None) is None


def test_api_search_errors_and_add(fake_openverse, tmp_path, monkeypatch):
    from clipper.server import create_app

    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        r = client.get("/api/music/online", params={"q": "upbeat", "full": "true"})
        assert r.status_code == 200 and len(r.json()["results"]) == 2

        def down(url):
            raise music_online.OnlineError("Tidak bisa terhubung ke layanan musik Openverse.", "x", 502)

        monkeypatch.setattr(music_online, "_get", down)
        assert client.get("/api/music/online", params={"q": "x"}).status_code == 502
        assert client.get("/api/music/online", params={"q": ""}).status_code == 422
        track = music.Track(id="saya:a.mp3", name="A", path=tmp_path, builtin=False, license="CC BY 4.0")
        monkeypatch.setattr(music_online, "add", lambda data, item_id: track)
        r = client.post("/api/music/online", json={"id": ID_BY, "project": ""})
        assert r.status_code == 200 and r.json()["picked"] is True and r.json()["track"]["license"] == "CC BY 4.0"
    finally:
        app.state.jobs.stop()
