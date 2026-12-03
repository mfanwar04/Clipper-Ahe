"""Editor klip (issue #36): menempel ke batas kata, validasi rentang/teaser, teaser lain dari AI."""
import shutil
import subprocess
import threading

import pytest

from clipper import editor
from clipper.editor import EditError, apply_edit, snap
from clipper.models import ClipCandidate
from helpers import make_transcript
from test_server import PID, env, make_project, wait_job  # noqa: F401  (env = fixture)

WORDS = make_transcript().words  # kalimat i mulai i*4,3 dtk; kata j mulai +j*0,5, panjang 0,45


# --- menempel ke batas kata ---------------------------------------------------------------------------
def test_snap_to_nearest_word_edges_with_natural_padding():
    s, e = snap(WORDS, 8.5, 20.0)
    # awal: kata terdekat mulai 8,6 -> jeda 0,08 sebelum kata (kata sebelumnya selesai 8,25)
    assert s == pytest.approx(8.52, abs=1e-3)
    # akhir: kata terdekat selesai 20,15; kata berikutnya mulai 20,2 -> potong di tengah celah
    assert e == pytest.approx(20.175, abs=1e-3)
    assert snap(WORDS, s, e) == (s, e)  # sudah menempel: tidak bergeser lagi


def test_snap_one_edge_keeps_the_other_and_teaser_padding():
    s, e = snap(WORDS, 8.5, 20.0, edge="start")
    assert s == pytest.approx(8.52, abs=1e-3) and e == 20.0
    s, e = snap(WORDS, 8.5, 20.0, edge="end")
    assert s == 8.5 and e == pytest.approx(20.175, abs=1e-3)
    s, _ = snap(WORDS, 8.5, 20.0, kind="teaser")
    assert s == pytest.approx(8.55, abs=1e-3)


def test_snap_leaves_times_far_from_any_word():
    assert snap(WORDS, 300.0, 310.0) == (300.0, 310.0)
    assert snap([], 5.0, 9.0) == (5.0, 9.0)


# --- validasi rentang dan teaser ---------------------------------------------------------------------
CLIP = ClipCandidate(id="clip01", start=10.0, end=50.0, title="Judul", hook_note="juri 8/10: bagus",
                     hook_score=8, teaser=[[100.0, 102.5]], hook_text="lama")


def test_range_rules():
    clip = CLIP.model_copy(update={"teaser": []})
    assert apply_edit(clip, {"start": 30, "end": 70}, 164.0, WORDS).start == 30
    assert apply_edit(clip, {"end": 500}, 164.0, WORDS).end == 164.0  # dipotong di akhir video
    with pytest.raises(EditError, match="terlalu pendek"):
        apply_edit(clip, {"end": 11}, 164.0, WORDS)
    with pytest.raises(EditError, match="sebelum awal video"):
        apply_edit(clip, {"start": -1}, 164.0, WORDS)
    with pytest.raises(EditError, match="melewati akhir"):
        apply_edit(clip, {"start": 170, "end": 180}, 164.0, WORDS)


def test_teaser_from_inside_the_clip_is_rejected():
    with pytest.raises(EditError, match="dua kali") as e:
        apply_edit(CLIP, {"teaser": [[1.0, 3.0], [20.0, 22.0]]}, 164.0, WORDS)
    assert "heard twice" in e.value.en_text
    # rentang klip digeser sehingga teaser lama jadi di dalam klip -> juga ditolak
    with pytest.raises(EditError, match="dua kali"):
        apply_edit(CLIP, {"start": 90, "end": 130}, 164.0, WORDS)
    # bersentuhan dengan tepi klip (jeda) masih boleh
    assert apply_edit(CLIP, {"teaser": [[7.0, 10.03]]}, 164.0, WORDS).teaser == [[7.0, 10.03]]


def test_teaser_piece_rules():
    with pytest.raises(EditError, match="bertumpuk"):
        apply_edit(CLIP, {"teaser": [[1.0, 4.0], [3.0, 6.0]]}, 164.0, WORDS)
    with pytest.raises(EditError, match="terlalu pendek"):
        apply_edit(CLIP, {"teaser": [[1.0, 1.1]]}, 164.0, WORDS)
    with pytest.raises(EditError, match="di luar video"):
        apply_edit(CLIP, {"teaser": [[160.0, 170.0]]}, 164.0, WORDS)
    with pytest.raises(EditError):
        apply_edit(CLIP, {"teaser": [["a", 2]]}, 164.0, WORDS)


def test_changed_teaser_takes_text_from_transcript_and_manual_note():
    new = apply_edit(CLIP, {"teaser": [[60.0, 62.0], [0.9, 2.0]]}, 164.0, WORDS)
    assert new.teaser == [[60.0, 62.0], [0.9, 2.0]]  # urutan pengguna dipertahankan
    assert new.hook_text.startswith("kata14_") and "kata0_2" in new.hook_text
    assert new.hook_note == editor.MANUAL_NOTE and new.hook_score == 0
    off = apply_edit(CLIP, {"teaser": []}, 164.0, WORDS)
    assert off.teaser == [] and off.hook_note == editor.OFF_NOTE
    same = apply_edit(CLIP, {"teaser": [[100.0, 102.5]], "hook": "Baru"}, 164.0, WORDS)
    assert same.hook_note == CLIP.hook_note and same.hook_score == 8 and same.hook == "Baru"


# --- server ----------------------------------------------------------------------------------------------
def test_server_saves_range_and_rejects_teaser_inside_clip(env):
    client, _, data = env
    p = make_project(data)
    r = client.patch(f"/api/projects/{PID}/clips/clip01", json={"start": 4.22, "end": 48.5, "hook": "Judul video"})
    assert r.status_code == 200 and r.json()["start"] == 4.22
    c = p.load_candidates()[0]
    assert (c.start, c.end, c.hook) == (4.22, 48.5, "Judul video")
    r = client.patch(f"/api/projects/{PID}/clips/clip01", json={"teaser": [[20.0, 22.0]]})
    assert r.status_code == 422 and "dua kali" in r.json()["detail"]
    r = client.patch(f"/api/projects/{PID}/clips/clip01", json={"teaser": [[20.0, 22.0]]},
                     headers={"X-Clipper-Lang": "en"})
    assert "heard twice" in r.json()["detail"]
    assert client.patch(f"/api/projects/{PID}/clips/clip01", json={"id": "x"}).status_code == 422
    r = client.patch(f"/api/projects/{PID}/clips/clip01", json={"teaser": [[60.0, 62.0]]})
    assert r.status_code == 200 and r.json()["hook_text"].startswith("kata14_")


def test_server_snap_endpoint(env):
    client, _, data = env
    make_project(data)
    r = client.post(f"/api/projects/{PID}/snap", json={"start": 8.5, "end": 20.0}).json()
    assert r["start"] == pytest.approx(8.52, abs=1e-3) and r["end"] == pytest.approx(20.175, abs=1e-3)
    r = client.post(f"/api/projects/{PID}/snap", json={"start": 8.5, "end": 20.0, "edge": "end"}).json()
    assert r["start"] == 8.5
    make_project(data, pid="tanpa-transkrip", transcript=False)
    assert client.post("/api/projects/tanpa-transkrip/snap", json={"start": 1, "end": 5}).status_code == 409


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")
def test_server_waveform_of_a_range(env, monkeypatch):
    client, _, data = env
    p = make_project(data)
    # 2 dtk hening lalu 3 dtk nada
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-filter_complex",
                    "[0][1]concat=n=2:v=0:a=1", "-c:a", "aac", "-f", "mp4", str(p.source)], check=True)
    monkeypatch.setattr("clipper.media.ffmpeg_bin", lambda: "ffmpeg")
    r = client.get(f"/api/projects/{PID}/waveform", params={"start": 1.0, "end": 4.0}).json()
    assert r["start"] == 1.0 and r["step"] == 0.1 and 28 <= len(r["peaks"]) <= 30
    assert max(r["peaks"][:8]) < 10 and min(r["peaks"][12:25]) > 50  # hening lalu nada
    p.source.unlink()
    assert client.get(f"/api/projects/{PID}/waveform", params={"start": 1, "end": 4}).status_code == 409


def fake_hooks(monkeypatch, teaser=None, hook="Judul dari AI", note="juri 7/10: baru"):
    calls = []

    def fake(clips, sentences, words, settings, transcript, taken=None, require_pieces=False):
        calls.append({"taken": taken, "always": settings.hook.always_teaser, "teaser_in": clips[0].teaser,
                      "require": require_pieces})
        c = clips[0]
        c.hook = hook
        if teaser:
            c.teaser, c.hook_text, c.hook_score, c.hook_note = teaser, "teks baru", 7.0, note
        else:
            c.hook_note = "tanpa teaser: tidak ada kandidat yang lolos validasi"

    monkeypatch.setattr("clipper.select.hooks.engineer_hooks", fake)
    return calls


def test_rehook_finds_another_teaser_without_reusing_pieces(env, monkeypatch):
    client, _, data = env
    p = make_project(data)
    clips = p.load_candidates()
    clips[0].teaser, clips[0].hook = [[100.0, 102.0]], "Judul saya"
    clips[1].teaser = [[120.0, 121.5]]
    p.save_candidates(clips)
    calls = fake_hooks(monkeypatch, teaser=[[140.0, 143.0]])
    j = wait_job(client, client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={}).json()["id"])
    assert j["status"] == "done" and j["result"]["found"] is True
    assert sorted(calls[0]["taken"]) == [(100.0, 102.0), (120.0, 121.5)]  # teaser sekarang + klip lain
    assert calls[0]["always"] is True and calls[0]["teaser_in"] == [] and calls[0]["require"] is True
    c = p.load_candidates()[0]
    assert c.teaser == [[140.0, 143.0]] and c.hook_text == "teks baru" and c.hook == "Judul saya"  # judul tetap
    j = wait_job(client, client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={"title": True}).json()["id"])
    assert p.load_candidates()[0].hook == "Judul dari AI"
    assert "Judul & teaser baru" in j["title"]
    assert client.post(f"/api/projects/{PID}/clips/clip99/rehook", json={}).status_code == 404


def test_rehook_keeps_old_teaser_and_team_title_when_nothing_new(env, monkeypatch):
    client, _, data = env
    p = make_project(data)
    clips = p.load_candidates()
    clips[0].teaser, clips[0].hook, clips[0].source = [[100.0, 102.0]], "Judul tim", "request"
    p.save_candidates(clips)
    fake_hooks(monkeypatch, teaser=None)
    j = wait_job(client, client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={"title": True}).json()["id"])
    assert j["status"] == "done" and j["result"]["found"] is False
    c = p.load_candidates()[0]
    assert c.teaser == [[100.0, 102.0]] and c.hook == "Judul tim"
    assert "teaser lama tetap dipakai" in c.hook_note


def test_rehook_fails_visibly_when_the_ai_call_fails(env, monkeypatch):
    """Kunci API kosong/jaringan putus: pekerjaan GAGAL dengan alasannya (bukan "selesai" tanpa teaser)."""
    client, _, data = env
    p = make_project(data)
    clips = p.load_candidates()
    clips[0].teaser = [[100.0, 102.0]]
    p.save_candidates(clips)

    def fake(clips, *a, **k):
        clips[0].hook_note = "teaser dilewati: penyusun gagal (API key anthropic belum diisi)"

    monkeypatch.setattr("clipper.select.hooks.engineer_hooks", fake)
    j = wait_job(client, client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={}).json()["id"])
    assert j["status"] == "failed" and j["error"].startswith("AI gagal mencari teaser: penyusun gagal")
    assert p.load_candidates()[0].teaser == [[100.0, 102.0]]  # tidak ada yang berubah


def test_clip_cannot_be_edited_while_ai_works_on_it(env, monkeypatch):
    client, jobs, data = env
    make_project(data)
    gate = threading.Event()
    monkeypatch.setitem(jobs.handlers, "rehook", lambda job, rep: gate.wait(5) and {})
    job = client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={}).json()
    assert client.patch(f"/api/projects/{PID}/clips/clip01", json={"hook": "x"}).status_code == 409
    assert client.post(f"/api/projects/{PID}/clips/clip01/rehook", json={}).status_code == 409
    assert client.patch(f"/api/projects/{PID}/clips/clip02", json={"hook": "x"}).status_code == 200
    gate.set()
    wait_job(client, job["id"])
    assert client.patch(f"/api/projects/{PID}/clips/clip01", json={"hook": "x"}).status_code == 200
