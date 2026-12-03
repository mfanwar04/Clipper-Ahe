"""Laporkan masalah (issue #31): zip tanpa video dan tanpa kunci API, log harian, API web app."""
import json
import logging
import os
import zipfile
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from clipper import report
from clipper.config import Settings
from clipper.server import create_app, system
from test_server import PID, make_project

KEY = "sk-ant-api03-RAHASIA-1234567890abcdef"


def zip_texts(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n).decode("utf-8") for n in z.namelist()}


def setup_data(data):
    s = Settings()
    s.api_keys.anthropic = KEY
    s.save(data)
    p = make_project(data)
    (p.clips_dir / "clip01.mp4").write_bytes(b"video" * 100)
    (p.clips_dir / "clip01.json").write_text(json.dumps({"duration": 41.5, "warnings": ["wajah hilang"]}))
    (p.clips_dir / "_ass").mkdir()
    (p.clips_dir / "_ass" / "clip01.ass").write_text("Dialogue: halo semua", encoding="utf-8")
    # kunci bocor ke tempat tak terduga (mis. pesan galat yang mengutip kunci) tetap disamarkan
    (data / "jobs.json").write_text(json.dumps([{"id": "j1", "kind": "select", "title": "Pilih klip",
        "project_id": PID, "status": "failed", "error": f"401 invalid key {KEY}",
        "params": {"hint": "teks rahasia tim"}}]), encoding="utf-8")
    (data / "logs").mkdir()
    (data / "logs" / "clipper-2026-12-01.log").write_text(f"ERROR kunci {KEY}\n", encoding="utf-8")
    return p


def test_report_has_no_video_no_keys_and_transcript_only_when_chosen(tmp_path):
    p = setup_data(tmp_path)
    info = report.build_report(tmp_path, "Render gagal di clip01", p.path, job_id="j1")
    texts = zip_texts(info["path"])
    names = set(texts)
    assert not any(n.endswith((".mp4", ".wav", ".m4a")) for n in names)
    assert "source.mp4" not in "".join(names)
    assert {"laporan.txt", "pengaturan.json", "antrian.json", "log/clipper-2026-12-01.log",
            "proyek/project.json", "proyek/candidates.json", "proyek/clips/clip01.json"} <= names
    assert "proyek/transcript.json" not in names and "proyek/clips/_ass/clip01.ass" not in names
    assert all(KEY not in t for t in texts.values())
    assert "***" in texts["antrian.json"] and "***" in texts["log/clipper-2026-12-01.log"]
    assert json.loads(texts["pengaturan.json"])["api_keys"]["anthropic"] == "(terisi)"
    assert json.loads(texts["antrian.json"])[0]["params"] == ["hint"]  # isi parameter tidak ikut
    txt = texts["laporan.txt"]
    assert "Render gagal di clip01" in txt and "401 invalid key ***" in txt and PID in txt

    info = report.build_report(tmp_path, "", p.path, include_transcript=True,
                               out=tmp_path / "laporan" / "laporan-2.zip")
    names = set(zip_texts(info["path"]))
    assert {"proyek/transcript.json", "proyek/clips/_ass/clip01.ass"} <= names


def test_redact_hides_keys_and_windows_user_folder():
    text = "jalur C:\\Users\\Budi\\Videos\\a.mp4 kunci abcdefgh12345678"
    out = report.redact(text, ["abcdefgh12345678"], ["C:\\Users\\Budi"])
    assert out == "jalur %USERPROFILE%\\Videos\\a.mp4 kunci ***"
    # json menulis backslash ganda; versi itu juga ada di daftar yang disamarkan
    if os.name == "nt":
        home = os.path.expanduser("~")
        assert home.replace("\\", "\\\\") in report.home_variants()


def test_secrets_ignore_short_values_and_read_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_dari_lingkungan_123")
    s = Settings()
    s.api_keys.openai = "abc"  # terlalu pendek untuk diganti (akan merusak teks biasa)
    found = report.secrets(s)
    assert "gsk_dari_lingkungan_123" in found and "abc" not in found


def test_daily_log_writes_file_and_prunes_old(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "clipper-2020-01-01.log").write_text("lama")
    handler = report.setup_daily_log(tmp_path)
    try:
        assert handler is not None
        assert not (logs / "clipper-2020-01-01.log").exists()
        logging.getLogger("clipper.tes").error("galat contoh")
        today = datetime.now().strftime("%Y-%m-%d")
        assert "galat contoh" in (logs / f"clipper-{today}.log").read_text(encoding="utf-8")
    finally:
        logging.getLogger("clipper").removeHandler(handler)
        handler.close()


@pytest.fixture
def client(tmp_path):
    apps = []

    def make(with_data=False):
        if with_data:
            setup_data(tmp_path)  # sebelum app dibuat: antrian membaca jobs.json saat dibuka
        apps.append(create_app(tmp_path))
        return TestClient(apps[-1], base_url="http://127.0.0.1:8765"), tmp_path
    yield make
    for a in apps:
        a.state.jobs.stop()


def test_report_api_from_failed_job_and_reveal(client, monkeypatch):
    c, data = client(with_data=True)
    r = c.post("/api/report", json={"description": "tolong", "job_id": "j1"})
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["project"] == PID and "path" not in info and info["name"].startswith("laporan-")
    assert "proyek/project.json" in info["files"]
    revealed, opened = [], []
    monkeypatch.setattr(system, "reveal_file", lambda p: revealed.append(p))
    monkeypatch.setattr(system, "open_url", lambda u: opened.append(u))
    assert c.post(f"/api/report/{info['name']}/reveal").json() == {"ok": True}
    assert revealed[0].name == info["name"]
    assert c.get(f"/api/report/{info['name']}").headers["content-type"] == "application/zip"
    assert c.post("/api/report/settings.json/reveal").status_code == 404
    assert c.get("/api/report/laporan-tidak-ada.zip").status_code == 404
    assert c.post("/api/report-github").json()["url"].startswith("https://github.com/")
    assert opened


def test_report_api_without_project_and_unknown_project(client):
    c, data = client()
    r = c.post("/api/report", json={"description": "app lambat"})
    assert r.status_code == 200 and r.json()["project"] == ""
    assert not any(f.startswith("proyek/") for f in r.json()["files"])
    assert c.post("/api/report", json={"project_id": "tidak-ada"}).status_code == 404
    assert os.path.isdir(data / "laporan")
