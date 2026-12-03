"""Tes server web app (FastAPI) dan antrian pekerjaan. Tanpa AI, GPU, atau video asli."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from clipper.models import ClipCandidate
from clipper.pipeline import Project, ProjectInfo
from clipper.server import create_app
from clipper.server.jobs import JobQueue
from helpers import make_transcript

PID = "20261203-100000-tes"


def make_project(data_dir, pid=PID, transcript=True, clips=2):
    path = data_dir / "projects" / pid
    (path / "clips").mkdir(parents=True)
    info = ProjectInfo(id=pid, name="Video tes", width=1920, height=1080, fps=25, duration=164.0)
    (path / "project.json").write_text(info.model_dump_json(), encoding="utf-8")
    (path / "source.mp4").write_bytes(b"0123456789" * 100)
    if transcript:
        (path / "transcript.json").write_text(make_transcript().model_dump_json(), encoding="utf-8")
    p = Project(path)
    p.save_candidates([ClipCandidate(id=f"clip{i + 1:02d}", start=10.0 * i, end=10.0 * i + 40,
                                     title=f"Judul {i + 1}") for i in range(clips)])
    return p


@pytest.fixture
def env(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    yield client, app.state.jobs, tmp_path
    app.state.jobs.stop()


def wait_job(client, job_id, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.02)
    raise AssertionError("pekerjaan tidak selesai")


# --- hanya laptop ini ---------------------------------------------------------------------------------
def test_only_localhost_and_no_foreign_origin(env):
    client, _, _ = env
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"Origin": "http://localhost:5173"}).status_code == 200
    assert client.get("/api/health", headers={"Origin": "https://situs-jahat.com"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "situs-jahat.com"}).status_code == 403


# --- proyek lama terbuka langsung --------------------------------------------------------------------
def test_list_and_open_existing_project(env):
    client, _, data = env
    p = make_project(data)
    (p.clips_dir / "clip01.mp4").write_bytes(b"x" * 50)
    (p.clips_dir / "clip01.json").write_text(json.dumps({"duration": 41.5, "encoder": "libx264"}))
    projects = client.get("/api/projects").json()
    assert [x["id"] for x in projects] == [PID]
    assert projects[0]["clips"] == 2 and projects[0]["rendered"] == 1 and projects[0]["has_transcript"]
    d = client.get(f"/api/projects/{PID}").json()
    c1, c2 = d["candidates"]
    assert c1["render"]["duration"] == 41.5 and c1["render"]["url"].endswith("/files/clips/clip01.mp4")
    assert c2["render"] is None
    t = client.get(f"/api/projects/{PID}/transcript").json()
    assert t["segments"][0]["words"][0]["text"] == "kata0_0"
    assert client.get("/api/projects/tidak-ada").status_code == 404


def test_video_files_support_range_and_block_other_files(env):
    client, _, data = env
    make_project(data)
    r = client.get(f"/api/projects/{PID}/files/source.mp4", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == b"0123456789"
    assert client.get(f"/api/projects/{PID}/files/project.json").status_code == 404
    assert client.get(f"/api/projects/{PID}/files/../../settings.json").status_code == 404
    assert client.get(f"/api/projects/{PID}/files/clips/clip09.mp4").status_code == 404


def test_edit_and_remove_clip(env):
    client, _, data = env
    p = make_project(data)
    r = client.patch(f"/api/projects/{PID}/clips/clip02", json={"title": "Baru", "hashtags": ["#ahe"]})
    assert r.status_code == 200 and r.json()["title"] == "Baru"
    assert client.patch(f"/api/projects/{PID}/clips/clip02", json={"score": 99}).status_code == 422
    assert client.delete(f"/api/projects/{PID}/clips/clip01").status_code == 200
    assert [c.id for c in p.load_candidates()] == ["clip02"]
    assert p.load_candidates()[0].hashtags == ["#ahe"]


# --- pengaturan --------------------------------------------------------------------------------------
def test_settings_offer_model_choices_with_prices(env):
    """Pengaturan > AI: pilihan model per penyedia dengan tarif; model yang dipilih tersimpan."""
    client, _, _ = env
    s = client.get("/api/settings").json()
    ids = {p: [m["id"] for m in ms] for p, ms in s["models"].items()}
    assert {"claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"} <= set(ids["anthropic"])
    sonnet = next(m for m in s["models"]["anthropic"] if m["id"] == "claude-sonnet-5-5")
    assert (sonnet["input"], sonnet["output"]) == (2.0, 10.0)
    assert s["llm"]["anthropic_model"] in ids["anthropic"]  # bawaan ada di daftar
    # bawaan Gemini lama (gemini-2.5-flash) ditolak Google untuk kunci baru: 404
    assert s["llm"]["gemini_model"] == "gemini-3.5-flash-lite" and s["llm"]["gemini_model"] in ids["gemini"]
    assert all(m["input"] is not None for ms in s["models"].values() for m in ms)  # semua bertarif
    r = client.patch("/api/settings", json={"llm": {"anthropic_model": "claude-sonnet-5-5"}}).json()
    assert r["llm"]["anthropic_model"] == "claude-sonnet-5-5" and "models" in r
    # model di luar daftar ("Lainnya") tetap boleh
    r = client.patch("/api/settings", json={"llm": {"anthropic_model": "claude-fable-5-2"}}).json()
    assert r["llm"]["anthropic_model"] == "claude-fable-5-2"
    assert r["model_prices"]["claude-fable-5-2"] == {"input": 8.0, "output": 40.0}  # tarif tetap terlihat
    r = client.patch("/api/settings", json={"llm": {"anthropic_model": "model-tak-dikenal"}}).json()
    assert r["model_prices"]["model-tak-dikenal"] is None


def test_settings_patch_saves_changes_and_never_returns_keys(env):
    client, _, data = env
    r = client.patch("/api/settings", json={"api_keys": {"anthropic": "sk-ant-rahasia-1234"},
                                            "hook": {"font_size": 150}})
    assert r.status_code == 200
    body = r.json()
    assert body["api_keys"]["anthropic"] == {"set": True, "hint": "...1234"}
    assert "rahasia" not in r.text and body["hook"]["font_size"] == 150
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["api_keys"]["anthropic"] == "sk-ant-rahasia-1234"
    assert saved["hook"] == {"font_size": 150}  # hanya yang diubah
    # mengubah hal lain tidak menghapus kunci
    client.patch("/api/settings", json={"subtitle": {"enabled": False}})
    assert client.get("/api/settings").json()["api_keys"]["anthropic"]["set"]
    assert client.patch("/api/settings", json={"llm": {"provider": "tidak-ada"}}).status_code == 422


def test_check_requests_without_ai(env):
    client, _, _ = env
    text = "Pak Giyas\n1.00 - 1.45\nJudul satu\n\nPak Giyas\n1.00-1.45\nJudul ganda\n"
    r = client.post("/api/requests/check", json={"text": text, "duration": 600}).json()
    assert len(r["requests"]) == 1 and len(r["warnings"]) == 1
    req = r["requests"][0]
    assert (req["start"], req["end"], req["title"], req["name"]) == (60, 105, "Judul satu", "Pak Giyas")


# --- antrian -----------------------------------------------------------------------------------------
def test_render_job_reports_standard_progress(env, monkeypatch):
    client, jobs, data = env
    make_project(data)
    gate = threading.Event()

    def fake_render(self, clip, settings, progress, name=None):
        steps = 12 if clip.id == "clip01" else 1
        for k in range(steps):  # clip01: 0% -> 55% dalam +-3 detik, lalu menunggu
            progress(k * 0.05, f"{clip.id} - render video")
            time.sleep(0.25 if clip.id == "clip01" else 0)
        if clip.id == "clip01":
            gate.wait(10)
        progress(1.0, f"{clip.id} - selesai")
        out = self.clips_dir / f"{clip.id}.mp4"
        out.write_bytes(b"v")
        return out

    monkeypatch.setattr(Project, "render", fake_render)
    r = client.post(f"/api/projects/{PID}/render", json={"clips": []})
    assert r.status_code == 202
    job_id = r.json()["id"]
    time.sleep(3.3)  # sisa waktu baru dihitung setelah persen bergerak >= 2 detik
    j = client.get(f"/api/jobs/{job_id}").json()
    assert j["status"] == "running" and j["step"] == "clip01 - render video"
    assert 0.25 <= j["progress"] <= 0.3  # 55% dari klip pertama (2 klip sama panjang)
    assert j["remaining"] is not None and j["finish_at"]
    assert "berjalan" in j["text"] and "sisa" in j["text"] and "selesai" in j["text"]
    gate.set()
    j = wait_job(client, job_id)
    assert j["status"] == "done" and j["progress"] == 1.0
    assert j["result"]["files"] == ["clips/clip01.mp4", "clips/clip02.mp4"]


def test_select_requires_transcript_and_hint(env, monkeypatch):
    client, _, data = env
    make_project(data, transcript=False)
    assert client.post(f"/api/projects/{PID}/select", json={}).status_code == 409
    make_project(data, pid="20261203-110000-dua")
    assert client.post("/api/projects/20261203-110000-dua/select",
                       json={"mode": "guided"}).status_code == 422
    seen = {}

    def fake_select(self, settings, hint="", time_range=None):
        seen.update(hint=hint, time_range=time_range)
        return self.load_candidates()

    monkeypatch.setattr(Project, "select", fake_select)
    r = client.post("/api/projects/20261203-110000-dua/select",
                    json={"mode": "guided", "hint": "bagian biaya", "start": "00:01:00", "end": "2:00"})
    j = wait_job(client, r.json()["id"])
    assert j["status"] == "done" and j["result"]["clips"] == ["clip01", "clip02"]
    assert seen == {"hint": "bagian biaya", "time_range": (60.0, 120.0)}


def test_failed_job_shows_message_and_can_retry(env, monkeypatch):
    client, _, data = env
    make_project(data)
    calls = []

    def flaky(self, settings, start, end):
        calls.append((start, end))
        if len(calls) == 1:
            raise RuntimeError("Kunci API Anthropic belum diisi.")
        return ClipCandidate(id="clip03", start=start, end=end)

    monkeypatch.setattr(Project, "add_manual", flaky)
    r = client.post(f"/api/projects/{PID}/manual", json={"start": "1:00", "end": "1:40"})
    j = wait_job(client, r.json()["id"])
    assert j["status"] == "failed" and "Kunci API" in j["error"]
    assert client.post(f"/api/jobs/{j['id']}/retry").status_code == 200
    j = wait_job(client, j["id"])
    assert j["status"] == "done" and j["error"] == "" and calls == [(60.0, 100.0)] * 2
    assert client.post(f"/api/jobs/{j['id']}/retry").status_code == 409


def test_jobs_run_one_at_a_time_and_cancel(tmp_path):
    running, order, release = [], [], threading.Event()

    def slow(job, rep):
        running.append(job.id)
        try:
            assert len(running) == 1  # tidak pernah dua sekaligus
            order.append(job.params["n"])
            for _ in range(200):
                rep(0.1, "kerja")
                if release.is_set():
                    break
                time.sleep(0.01)
        finally:
            running.remove(job.id)

    q = JobQueue(tmp_path / "jobs.json", {"slow": slow})
    try:
        a, b, c = (q.submit("slow", params={"n": n}) for n in range(3))
        time.sleep(0.1)
        q.cancel(c.id)          # masih menunggu: langsung batal
        q.cancel(a.id)          # sedang berjalan: berhenti di laporan progres berikutnya
        release.set()
        assert q.wait_idle()
        assert [q.get(x.id).status for x in (a, b, c)] == ["cancelled", "done", "cancelled"]
        assert order == [0, 1]
    finally:
        q.stop()


def test_queue_survives_restart(tmp_path):
    path = tmp_path / "jobs.json"
    q = JobQueue(path, {"x": lambda job, rep: None}, autostart=False)
    a = q.submit("x")
    b = q.submit("x")
    q.jobs[0].status = "running"  # seolah laptop mati saat a berjalan
    q._save()
    q2 = JobQueue(path, {"x": lambda job, rep: {"ok": True}})
    try:
        assert q2.get(a.id).status == "interrupted" and "Terputus" in q2.get(a.id).error
        assert q2.wait_idle()
        assert q2.get(b.id).status == "done"  # yang menunggu dilanjutkan
        q2.retry(a.id)
        assert q2.wait_idle() and q2.get(a.id).status == "done"
    finally:
        q2.stop()


# --- render: batal menghentikan FFmpeg ----------------------------------------------------------------
def test_cancel_during_render_kills_ffmpeg(tmp_path, monkeypatch):
    from clipper import render

    class FakeProc:
        killed = False

        def __init__(self, *a, **k):
            self.stdout = iter(["out_time_us=1000000\n", "out_time_us=2000000\n", "out_time_us=3000000\n"])
            self.stderr = None

        def kill(self):
            FakeProc.killed = True

        def wait(self):
            return -9

    monkeypatch.setattr(render.subprocess, "Popen", FakeProc)
    out = tmp_path / "clip01.mp4"
    out.write_bytes(b"setengah jadi")

    def progress(frac):
        if frac >= 0.2:
            raise KeyboardInterrupt  # sama seperti Cancelled dari antrian

    with pytest.raises(KeyboardInterrupt):
        render._run_ffmpeg(["ffmpeg"], 10.0, progress, out)
    assert FakeProc.killed and not out.exists()


# --- tampilan web dan bantuan sistem -----------------------------------------------------------------
def test_pick_file_uses_windows_dialog_and_reports_failure(env, monkeypatch):
    from clipper.server import system

    client, _, _ = env
    seen = {}
    monkeypatch.setattr(system, "pick_video_file", lambda d="": seen.setdefault("dir", d) and "D:\\video\\a.mp4")
    assert client.post("/api/system/pick-file", json={"initial_dir": "D:\\video"}).json() == {"path": "D:\\video\\a.mp4"}
    assert seen["dir"] == "D:\\video"

    def boom(d=""):
        raise RuntimeError("tidak ada layar")
    monkeypatch.setattr(system, "pick_video_file", boom)
    r = client.post("/api/system/pick-file", json={})
    assert r.status_code == 500 and "Tempel jalur file" in r.json()["detail"]


def test_open_folder_opens_clips_folder(env, monkeypatch):
    from clipper.server import system

    client, _, data = env
    p = make_project(data)
    opened = []
    monkeypatch.setattr(system, "open_folder", opened.append)
    assert client.post(f"/api/projects/{PID}/open-folder").status_code == 200
    assert opened == [p.clips_dir]
    assert client.post("/api/projects/tidak-ada/open-folder").status_code == 404


def test_clear_teaser_from_clip(env):
    client, _, data = env
    p = make_project(data)
    clips = p.load_candidates()
    clips[0].teaser = [[100.0, 102.5]]
    p.save_candidates(clips)
    r = client.patch(f"/api/projects/{PID}/clips/clip01", json={"teaser": []})
    assert r.status_code == 200 and r.json()["teaser"] == []
    assert p.load_candidates()[0].teaser == []


def test_web_page_served_with_page_fallback(env, monkeypatch, tmp_path):
    from clipper.server import app as app_mod

    client, _, _ = env
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><title>Clipper Hebat</title>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setattr(app_mod, "STATIC_DIR", static)
    assert "Clipper Hebat" in client.get("/").text
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert "Clipper Hebat" in client.get("/proyek/abc").text       # alamat halaman React
    assert client.get("/assets/tidak-ada.js").status_code == 404
    assert client.get("/api/tidak-ada").status_code == 404
    assert client.get("/../pyproject.toml").status_code == 404

def test_dictionary_patch_replaces_whole_dictionary(env):
    client, _, _ = env
    r = client.patch("/api/settings", json={"transcription": {"replacements": {"pelak": "plak"}}})
    assert r.json()["transcription"]["replacements"] == {"pelak": "plak"}
    r = client.patch("/api/settings", json={"transcription": {"engine": "groq"}})
    assert r.json()["transcription"]["replacements"] == {"pelak": "plak"}

# --- koreksi transkrip ----------------------------------------------------------------------------------
def test_transcript_word_edit_and_stale_rev(env):
    client, _, data = env
    p = make_project(data)
    t = client.get(f"/api/projects/{PID}/transcript").json()
    rev = t["rev"]
    r = client.post(f"/api/projects/{PID}/transcript/edits", json={"rev": rev, "edits": [[1, "Ahe"]]})
    assert r.status_code == 200 and r.json()["changed"] == 1
    w = r.json()["segments"][0]["words"][1]
    assert w["text"] == "Ahe" and w["orig"] == "kata0_1" and "prob" not in w
    saved = p.load_transcript()
    assert saved.words[1].text == "Ahe" and saved.segments[0].text.startswith("kata0_0 Ahe")
    # rev lama ditolak: indeks kata bisa sudah bergeser
    assert client.post(f"/api/projects/{PID}/transcript/edits",
                       json={"rev": rev, "edits": [[2, "x"]]}).status_code == 409
    assert client.post(f"/api/projects/{PID}/transcript/edits",
                       json={"rev": r.json()["rev"], "edits": [[99999, "x"]]}).status_code == 422


def test_transcript_replace_all(env):
    client, _, data = env
    make_project(data)
    rev = client.get(f"/api/projects/{PID}/transcript").json()["rev"]
    r = client.post(f"/api/projects/{PID}/transcript/replace",
                    json={"rev": rev, "find": "kata3_2 kata3_3", "replace": "buka Ahe"}).json()
    assert r["replaced"] == 1
    assert r["segments"][3]["text"].startswith("kata3_0 kata3_1 buka Ahe kata3_4")
    assert client.post(f"/api/projects/{PID}/transcript/replace",
                       json={"rev": r["rev"], "find": " ", "replace": "x"}).status_code == 422


def test_transcript_ai_suggestions_job(env, monkeypatch):
    client, _, data = env
    p = make_project(data)
    monkeypatch.setattr("clipper.select.llm.complete_json", lambda *a, **k: {"fixes": [
        {"line": 2, "wrong": "kata2_5", "right": "plak", "reason": "istilah"}]})
    job = client.post(f"/api/projects/{PID}/transcript/suggest").json()
    done = wait_job(client, job["id"])
    assert done["status"] == "done", done["error"]
    sug = done["result"]["suggestions"]
    assert [(s["wrong"], s["right"], s["i"]) for s in sug] == [("kata2_5", "plak", 21)]
    assert p.load_transcript().words[21].text == "kata2_5"  # belum diterapkan
    r = client.post(f"/api/projects/{PID}/transcript/edits",
                    json={"rev": done["result"]["rev"], "edits": sug[0]["edits"]})
    assert r.status_code == 200 and p.load_transcript().words[21].text == "plak"


# --- dua bahasa (issue #14) --------------------------------------------------------------------------
def test_display_language_setting(env):
    client, _, data = env
    assert client.get("/api/settings").json()["ui"] == {"language": "auto"}
    assert client.patch("/api/settings", json={"ui": {"language": "en"}}).json()["ui"]["language"] == "en"
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["ui"] == {"language": "en"}
    assert client.patch("/api/settings", json={"ui": {"language": "fr"}}).status_code == 422


def test_error_messages_follow_display_language(env):
    client, _, data = env
    make_project(data, transcript=False)
    assert client.get("/api/projects/tidak-ada").json()["detail"] == "Proyek tidak ditemukan."
    r = client.get("/api/projects/tidak-ada", headers={"X-Clipper-Lang": "en"})
    assert r.status_code == 404 and r.json()["detail"] == "Project not found."
    r = client.post(f"/api/projects/{PID}/select", json={}, headers={"X-Clipper-Lang": "en"})
    assert r.status_code == 409 and r.json()["detail"].startswith("This project has no transcript yet")
    # bahasa satu permintaan tidak terbawa ke permintaan berikutnya
    assert client.get("/api/projects/tidak-ada").json()["detail"] == "Proyek tidak ditemukan."


def _job_text_table():
    """Pola terjemahan teks antrian dari web app (frontend/app/src/i18n.ts, JOB_TEXT)."""
    import re
    from pathlib import Path

    src = (Path(__file__).resolve().parents[2] / "frontend/app/src/i18n.ts").read_text(encoding="utf-8")
    pairs = re.findall(r'\[/(.+?)/, "(.*?)"\]', src)
    assert len(pairs) > 20
    return [(re.compile(p), en) for p, en in pairs]


def test_job_titles_and_steps_have_english_text(env, monkeypatch):
    """Judul pekerjaan dan langkah dari server (bahasa Indonesia, juga dipakai CLI) harus punya terjemahan
    di web app; teks baru di server tanpa terjemahan membuat tes ini gagal."""
    client, jobs, data = env
    make_project(data)
    for kind in list(jobs.handlers):  # hanya judulnya yang diuji: pekerjaan tidak menyentuh AI/FFmpeg
        monkeypatch.setitem(jobs.handlers, kind, lambda job, rep: {})
    titles = [client.post(f"/api/projects/{PID}/select", json=body).json()["title"]
              for body in ({}, {"mode": "guided", "hint": "biaya"})]
    titles.append(client.post(f"/api/projects/{PID}/transcribe").json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/manual", json={"start": "0:10", "end": "0:50"}).json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/requests", json={"text": "1.00 - 1.45\nJudul"}).json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/transcript/suggest").json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/render", json={}).json()["title"])
    titles.append(client.post("/api/system/benchmark", json={}).json()["title"])
    titles.append(client.post("/api/system/ytdlp").json()["title"])
    titles.append(client.post("/api/system/remotion").json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={}).json()["title"])
    titles.append(client.post(f"/api/projects/{PID}/clips/clip02/rehook", json={"title": True}).json()["title"])
    steps = ["Mencari teaser lain (AI)", "Mencari judul & teaser baru (AI)",
             "Teaser dimatikan di Pengaturan > Judul & teaser.","Menyalin video ke folder proyek", "Mengunduh video", "Unduhan selesai, menggabungkan", "Video siap",
             "Memuat model Whisper", "Transkripsi (CUDA)", "Transkripsi lewat API", "Memilih klip + teaser (AI)",
             "Klip manual: judul + teaser (AI)", "Menyiapkan klip permintaan (AI)", "AI memeriksa transkrip (1/3)",
             "AI memeriksa transkrip", "14 usulan", "Analisis suara", "clip01 - analisis wajah",
             "clip01 - render video", "clip01 - selesai", "Membatalkan...",
             "Terputus: app ditutup atau laptop mati saat pekerjaan berjalan.",
             # scan sistem + benchmark (clipper/sysbench.py)
             "Scan sistem", "Menyiapkan audio uji", "Tes transkripsi: large-v3-turbo di GPU (int8_float16)",
             "Tes transkripsi: small di CPU (int8)", "Tes render 5 dtk: GPU", "Tes render 5 dtk: CPU",
             "Memilih pengaturan", "Memperbarui yt-dlp",
             # subtitle Remotion (clipper/remotion_setup.py, Project._motion_overlay)
             "Mengunduh Node.js", "Memasang paket Remotion", "Mengunduh browser Remotion",
             "Menyiapkan subtitle Remotion", "clip01 - subtitle Remotion"]
    table = _job_text_table()
    for text in titles + steps:
        hit = next(((re, en) for re, en in table if re.search(text)), None)
        assert hit, f"tidak ada terjemahan Inggris untuk teks antrian: {text!r}"
        assert "$" not in hit[0].sub(hit[1].replace("$", "\\"), text)


def test_request_check_notes_have_english_text(env):
    client, _, _ = env
    text = "A\n1.00 - 1.10\n\nB\n1.00 - 1.10\nGanda\n\nC\n9.00 - 9-50\nJudul\n\nD\n30.00 - 31.00\nX\n\nE\n2.00 - 1.00\nY\n"
    r = client.post("/api/requests/check", json={"text": text, "duration": 600}).json()
    msgs = [n for q in r["requests"] for n in q["notes"]] + r["warnings"]
    assert len(msgs) >= 4
    table = _job_text_table()
    for m in msgs:
        assert any(re.search(m) for re, _ in table), f"tidak ada terjemahan Inggris untuk: {m!r}"


# --- scan sistem + benchmark ---------------------------------------------------------------------------
def test_system_benchmark_auto_start_once_and_apply(env, monkeypatch):
    from clipper import sysbench

    client, jobs, data = env
    st = client.get("/api/system").json()
    assert st["result"] is None and st["auto_start"] is True and st["changes"] == []
    assert client.post("/api/system/apply").status_code == 409

    gate = threading.Event()
    rec = {"transcription": {"local_model": "small", "device": "cpu", "compute_type": "auto"},
           "export": {"encoder": "auto"}}

    def fake_benchmark(progress, data_dir, do_apply=False):
        gate.wait(5)
        result = {"version": sysbench.RESULT_VERSION, "recommended": rec, "issues": ["no_gpu"],
                  "applied": sysbench.apply(rec, data_dir) if do_apply else []}
        (data_dir / sysbench.RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")
        return result

    monkeypatch.setattr(sysbench, "benchmark", fake_benchmark)
    first = client.post("/api/system/benchmark", json={"apply": False}).json()
    again = client.post("/api/system/benchmark", json={"apply": False}).json()
    assert again["id"] == first["id"]  # tidak dobel di antrian
    assert client.get("/api/system").json()["job"]["id"] == first["id"]
    gate.set()
    assert wait_job(client, first["id"])["status"] == "done"

    st = client.get("/api/system").json()
    assert st["auto_start"] is False and st["job"] is None
    assert {(c["key"], c["recommended"]) for c in st["changes"]} == {("local_model", "small"), ("device", "cpu")}
    out = client.post("/api/system/apply").json()
    assert out["settings"]["transcription"]["local_model"] == "small"
    assert client.get("/api/system").json()["changes"] == []


def test_system_auto_start_not_repeated_after_cancel(env, monkeypatch):
    client, jobs, _ = env
    monkeypatch.setitem(jobs.handlers, "benchmark", lambda job, rep: {})
    job = client.post("/api/system/benchmark", json={"apply": True}).json()
    client.post(f"/api/jobs/{job['id']}/cancel")
    wait_job(client, job["id"])
    # dibatalkan atau selesai tanpa hasil: web app tidak memulainya lagi sendiri (bisa dari Pengaturan)
    assert client.get("/api/system").json()["auto_start"] is False


def test_system_never_auto_starts_again_once_started(env, monkeypatch):
    """Issue #41: benchmark yang pernah dimulai tidak diulang otomatis, juga setelah riwayat antrian
    terpangkas atau system.json hilang/berformat lama."""
    from clipper import sysbench

    client, jobs, data = env
    monkeypatch.setitem(jobs.handlers, "benchmark", lambda job, rep: {})
    job = client.post("/api/system/benchmark", json={"apply": True}).json()
    wait_job(client, job["id"])
    jobs.jobs.clear()  # riwayat antrian terpangkas (hanya 50 pekerjaan selesai yang disimpan)
    assert client.get("/api/system").json()["auto_start"] is False
    assert sysbench.load_state(data)["started"]


def test_system_asks_when_hardware_changed(env, fake_hardware):
    from clipper import sysbench

    client, _, data = env
    info = {"cpu": {"name": "CPU tes", "threads": 8}, "ram": {"total_gb": 16.0},
            "gpus": [{"name": "NVIDIA GeForce GTX 1650", "nvidia": True, "vram_gb": 4.0}]}
    result = {"version": sysbench.RESULT_VERSION, "when": 1764900000, "scan": info, "recommended": {},
              "issues": [], "applied": [], "whisper": [], "render": []}
    (data / sysbench.RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")
    fake_hardware["gpus"] = ["NVIDIA GeForce GTX 1650"]
    st = client.get("/api/system").json()
    assert st["hardware_changed"] == [] and "GTX 1650 (4,0 GB)" in st["notes"]
    assert "GTX 1650 (4.0 GB)" in client.get("/api/system", headers={"X-Clipper-Lang": "en"}).json()["notes"]

    client.app.state.hardware = None  # server dibuka lagi di laptop dengan kartu grafis lain
    fake_hardware["gpus"] = ["NVIDIA GeForce RTX 4060"]
    st = client.get("/api/system").json()
    assert st["hardware_changed"][0]["now"] == "NVIDIA GeForce RTX 4060" and st["auto_start"] is False
    client.post("/api/system/hardware-ok")
    assert client.get("/api/system").json()["hardware_changed"] == []
