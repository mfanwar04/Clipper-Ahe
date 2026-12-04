"""Musik latar (issue #111): pustaka, giliran per klip, campuran di render, API."""
import json
import shutil
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

from clipper import music
from clipper.config import Settings, WatermarkSettings
from clipper.models import ClipCandidate

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


@pytest.fixture
def builtin(tmp_path, monkeypatch):
    """Folder musik bawaan palsu dengan dua lagu (file kecil, tidak perlu bisa diputar)."""
    folder = tmp_path / "assets-music"
    folder.mkdir()
    rows = []
    for name in ("santai.mp3", "ceria.mp3"):
        (folder / name).write_bytes(b"x" * 10)
        rows.append({"file": name, "name": name[:-4].title(), "duration": 60, "lufs": -14.0,
                     "author": "Tes", "source": "https://contoh", "license": "CC0"})
    rows.append({"file": "hilang.mp3", "name": "Hilang"})  # file tidak ada = tidak ditampilkan
    (folder / "music.json").write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(music, "ASSETS", folder)
    return folder


def _sine(path, seconds=8.0, freq=440):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={freq}:d={seconds}",
                    str(path)], check=True)
    return path


def _settings(**music_values) -> Settings:
    s = Settings()
    s.music = s.music.model_copy(update=music_values)
    return s


def test_library_lists_builtin_then_imported_and_skips_missing_files(tmp_path, builtin):
    user = music.user_dir(tmp_path / "data")
    user.mkdir(parents=True)
    (user / "lagu.wav").write_bytes(b"x")
    (user / "music.json").write_text(json.dumps([{"file": "lagu.wav", "name": "Lagu saya"}]), encoding="utf-8")
    tracks = music.library(tmp_path / "data")
    assert [t.id for t in tracks] == ["bawaan:santai.mp3", "bawaan:ceria.mp3", "saya:lagu.wav"]
    assert tracks[0].builtin and tracks[0].license == "CC0" and not tracks[2].builtin


def test_clips_rotate_through_chosen_tracks(tmp_path, builtin):
    tracks = music.library(tmp_path)
    clip = ClipCandidate(id="c", start=0, end=30)
    s = _settings(enabled=True)
    assert [music.choose(clip, i, s, tracks)[0].id for i in range(3)] == [
        "bawaan:santai.mp3", "bawaan:ceria.mp3", "bawaan:santai.mp3"]
    # hanya lagu yang dipilih ikut bergiliran; pilihan yang sudah dihapus diabaikan
    s = _settings(enabled=True, tracks=["bawaan:ceria.mp3", "saya:sudah-dihapus.mp3"])
    assert {music.choose(clip, i, s, tracks)[0].id for i in range(3)} == {"bawaan:ceria.mp3"}
    # musik latar mati = tanpa musik, kecuali klip memilih lagu sendiri di editor
    off = _settings(enabled=False)
    assert music.choose(clip, 0, off, tracks) == (None, "")
    own = clip.model_copy(update={"music": "bawaan:ceria.mp3"})
    assert music.choose(own, 0, off, tracks)[0].id == "bawaan:ceria.mp3"
    assert music.choose(clip.model_copy(update={"music": "none"}), 0, s, tracks) == (None, "")


def test_chosen_track_that_was_deleted_falls_back_with_a_note(tmp_path, builtin):
    tracks = music.library(tmp_path)
    clip = ClipCandidate(id="c", start=0, end=30, music="saya:lama.mp3")
    track, note = music.choose(clip, 1, _settings(enabled=True), tracks)
    assert track.id == "bawaan:ceria.mp3" and "lama" in note
    track, note = music.choose(clip, 1, _settings(enabled=False), tracks)
    assert track is None and "tanpa musik" in note


def test_empty_library_warns(tmp_path, monkeypatch):
    monkeypatch.setattr(music, "ASSETS", tmp_path / "kosong")
    track, note = music.choose(ClipCandidate(id="c", start=0, end=9), 0, _settings(enabled=True), [])
    assert track is None and "kosong" in note


def test_music_gain_follows_speech_and_volume():
    t = music.Track(id="x", name="x", path=None, builtin=True, lufs=-10.0)  # type: ignore[arg-type]
    # volume 100 = 6 dB di bawah suara; lagu keras (-10) diturunkan ke tingkat suara (-20)
    assert music.gain_db(t, -20.0, 100) == pytest.approx(-10 - 6.02, abs=0.05)
    assert music.gain_db(t, -20.0, 25) == pytest.approx(-10 - 18.06, abs=0.05)
    assert music.gain_db(t, -20.0, 0) == -90.0


@needs_ffmpeg
def test_import_copies_measures_and_numbers_same_names(tmp_path):
    src = _sine(tmp_path / "Lagu Tes!.wav")
    data = tmp_path / "data"
    a = music.import_track(data, src)
    b = music.import_track(data, src)
    assert a.id == "saya:Lagu Tes.wav" and b.id == "saya:Lagu Tes-2.wav"
    assert a.duration == pytest.approx(8.0, abs=0.1) and a.lufs is not None and a.lufs < -5
    assert (data / "music" / "Lagu Tes.wav").exists() and src.exists()
    music.delete_track(data, a.id)
    assert [t.id for t in music.library(data, tmp_path / "tanpa-bawaan")] == [b.id]
    assert not (data / "music" / "Lagu Tes.wav").exists()


@needs_ffmpeg
def test_import_refuses_non_audio_and_too_short(tmp_path):
    (tmp_path / "x.txt").write_text("bukan musik")
    with pytest.raises(music.MusicError):
        music.import_track(tmp_path / "data", tmp_path / "x.txt")
    with pytest.raises(music.MusicError):
        music.import_track(tmp_path / "data", _sine(tmp_path / "pendek.wav", seconds=2))
    fake = tmp_path / "rusak.mp3"
    fake.write_bytes(b"bukan mp3")
    with pytest.raises(music.MusicError):
        music.import_track(tmp_path / "data", fake)


def test_builtin_music_cannot_be_deleted(tmp_path):
    with pytest.raises(music.MusicError):
        music.delete_track(tmp_path, "bawaan:apa.mp3")


@needs_ffmpeg
def test_render_mixes_looped_music_and_ducks_it_under_speech(tmp_path):
    from clipper.media import probe
    from clipper.reframe import CropPlan
    from clipper.render import MusicMix, OutputSpec, Part, render_clip

    # sumber 8 dtk: hening 0-4, "bicara" (nada 300 Hz keras) 4-8
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=8:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=8,volume='if(gte(t,4),0.5,0)':eval=frame",
                    "-c:v", "libx264", "-shortest", str(src)], check=True)
    song = _sine(tmp_path / "lagu.wav", seconds=1.5, freq=2000)  # lebih pendek dari klip: harus diulang
    info = probe(src)
    plan = CropPlan(mode="center", crop_w=134, crop_h=240)
    spec = OutputSpec(180, 320, None, 1.0, "libx264", [])

    def band(out, lo, hi, freq):
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(lo), "-t", str(hi - lo), "-i", str(out),
                              "-af", f"bandpass=f={freq}:w=200", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(pcm, dtype=np.int16).astype(float)
        return float(np.sqrt((x ** 2).mean()))

    def render(name, mix):
        out = tmp_path / name
        render_clip(src, info, [Part(0.0, 8.0, plan)], spec, None, WatermarkSettings(), out, music=mix)
        assert abs(probe(out).duration - 8.0) < 0.15
        return out

    flat = render("rata.mp4", MusicMix(song, -12.0, duck=False))
    ducked = render("duck.mp4", MusicMix(song, -12.0, duck=True))
    # musik terdengar sampai akhir (diulang), juga tanpa ducking
    assert band(flat, 2.0, 3.5, 2000) > 300 and band(flat, 6.0, 7.0, 2000) > 300
    # ducking: saat hening musik sama, saat "bicara" musik jauh lebih pelan
    assert band(ducked, 2.0, 3.5, 2000) > 0.7 * band(flat, 2.0, 3.5, 2000)
    assert band(ducked, 5.5, 7.0, 2000) < 0.5 * band(flat, 5.5, 7.0, 2000)
    # mulai di klip utama: sebelum `start` tanpa musik
    late = render("telat.mp4", MusicMix(song, -12.0, start=3.0, duck=False))
    assert band(late, 0.5, 2.5, 2000) < 50 and band(late, 4.5, 5.5, 2000) > 300


def _client(tmp_path):
    from clipper.server import create_app

    app = create_app(tmp_path)
    return TestClient(app, base_url="http://127.0.0.1:8765"), app


def test_api_lists_rotation_and_auto_track_per_clip(tmp_path, builtin):
    from test_server import make_project

    make_project(tmp_path, clips=3)
    client, app = _client(tmp_path)
    try:
        r = client.patch("/api/settings", json={"music": {"enabled": True, "tracks": ["bawaan:ceria.mp3"]}})
        assert r.status_code == 200
        view = client.get("/api/music", params={"project": "20261203-100000-tes"}).json()
        assert [t["in_rotation"] for t in view["tracks"]] == [False, True]
        assert {c: a["name"] for c, a in view["auto"].items()} == {"clip01": "Ceria", "clip02": "Ceria",
                                                                    "clip03": "Ceria"}
        # klip memilih lagu sendiri / tanpa musik; id yang tidak ada ditolak
        base = "/api/projects/20261203-100000-tes/clips/clip02"
        assert client.patch(base, json={"music": "bawaan:santai.mp3"}).json()["music"] == "bawaan:santai.mp3"
        assert client.patch(base, json={"music": "none"}).status_code == 200
        assert client.patch(base, json={"music": "saya:tidak-ada.mp3"}).status_code == 422
        assert client.delete("/api/music", params={"id": "bawaan:santai.mp3"}).status_code == 422
        assert client.get("/api/music/file", params={"id": "bawaan:ceria.mp3"}).content == b"x" * 10
        assert client.get("/api/music/file", params={"id": "bawaan:apa.mp3"}).status_code == 404
    finally:
        app.state.jobs.stop()


def test_api_pick_cancelled_and_imported(tmp_path, builtin, monkeypatch):
    from clipper.server import system

    client, app = _client(tmp_path)
    try:
        monkeypatch.setattr(system, "pick_audio_file", lambda title="": "")
        assert client.post("/api/music/pick").json()["picked"] is False
        monkeypatch.setattr(system, "pick_audio_file", lambda title="": str(tmp_path / "x.txt"))
        (tmp_path / "x.txt").write_text("bukan musik")
        assert client.post("/api/music/pick").status_code == 422
    finally:
        app.state.jobs.stop()


def test_music_change_is_a_render_version_change():
    from clipper import versions

    old = {"music_track": {"id": "bawaan:a.mp3", "volume": 30}}
    assert versions.changes(old, {"music_track": {"id": "bawaan:b.mp3", "volume": 30}}) == ["music"]
    assert "music" not in versions.changes({}, {"music_track": None})  # render lama tanpa catatan musik


@needs_ffmpeg
def test_project_render_uses_rotating_track_and_records_it(tmp_path, monkeypatch):
    """Render proyek sungguhan: klip ke-2 memakai lagu ke-2, info lagu masuk clips/<klip>.json, render ulang
    dengan lagu lain = kode versi "music"."""
    from clipper.pipeline import Project
    from helpers import make_transcript

    monkeypatch.setattr(music, "ASSETS", tmp_path / "tanpa-bawaan")
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=12:r=25",
                    "-f", "lavfi", "-i", "sine=f=300:d=12,volume=0.3", "-c:v", "libx264", "-shortest", str(src)],
                   check=True)
    data = tmp_path / "data"
    proj = Project.create(str(src), "uji", data)
    (proj.path / "transcript.json").write_text(make_transcript().model_dump_json(), encoding="utf-8")
    a = music.import_track(data, _sine(tmp_path / "satu.wav", freq=1000))
    b = music.import_track(data, _sine(tmp_path / "dua.wav", freq=2000),
                           meta={"name": "Dua", "author": "Pembuat", "license": "CC BY 4.0"})  # dari internet (#116)
    clips = [ClipCandidate(id="clip01", start=0.5, end=4.0), ClipCandidate(id="clip02", start=5.0, end=9.0)]
    proj.save_candidates(clips)
    s = Settings()
    s.export.resolution = "720p"
    s.subtitle.enabled = s.hook.enabled = s.hook.sfx = False
    s.music.enabled = True
    s.music.start = "main"
    proj.render(clips[1], s)
    meta = json.loads((proj.clips_dir / "clip02.json").read_text(encoding="utf-8"))
    assert meta["music_track"]["id"] == b.id and meta["music_track"]["start"] == "main"
    # lagu CC BY: kredit untuk caption, di luar music_track (render lama tanpa kolom ini tidak "berubah")
    assert meta["music_credit"] == "Musik: Dua - Pembuat (CC BY 4.0)" and "credit" not in meta["music_track"]
    # klip memilih lagu sendiri di editor: render ulang = versi baru dengan perubahan "music"
    proj.render(clips[1].model_copy(update={"music": a.id}), s)
    meta = json.loads((proj.clips_dir / "clip02.json").read_text(encoding="utf-8"))
    assert meta["music_track"]["id"] == a.id and "music" in meta["changes"] and meta["music_credit"] is None
    from clipper.server.app import _clip_view

    assert _clip_view(proj, clips[1])["render"]["music_credit"] is None
    # tanpa musik untuk klip ini
    proj.render(clips[1].model_copy(update={"music": "none"}), s)
    assert json.loads((proj.clips_dir / "clip02.json").read_text(encoding="utf-8"))["music_track"] is None


def test_builtin_music_is_complete_cc0_and_measured():
    """Musik bawaan (#111): tiap lagu ada filenya, CC0 dengan halaman sumber, durasi dan kerasnya tercatat."""
    rows = json.loads((music.ASSETS / "music.json").read_text(encoding="utf-8"))
    assert len(rows) >= 10
    credits = (music.ASSETS / "LICENSE-CC0.txt").read_text(encoding="utf-8")
    for r in rows:
        assert (music.ASSETS / r["file"]).stat().st_size > 50_000, r["file"]
        assert r["license"] == "CC0" and r["source"].startswith("https://opengameart.org/content/")
        assert r["author"] and r["name"] and r["duration"] > 5 and -40 < r["lufs"] < -5
        assert r["file"] in credits
    tracks = music.library(music.ASSETS.parent / "tidak-ada")
    assert [t.id for t in tracks] == [f"bawaan:{r['file']}" for r in rows] and all(t.builtin for t in tracks)


def test_default_music_volume_is_60():
    # #117: pemilik menaikkan volume ke 60 saat uji v0.6.0-beta.1; 30 terlalu pelan
    assert Settings().music.volume == 60


@needs_ffmpeg
def test_editor_adds_music_and_chooses_it_for_the_clip(tmp_path, builtin, monkeypatch):
    """#117: editor klip memanggil /api/music/pick, lalu memuat pustaka proyek dan memilih lagu baru
    untuk klip itu walaupun musik latar mati di Pengaturan."""
    from test_server import make_project

    from clipper.server import system

    make_project(tmp_path, clips=2)
    src = _sine(tmp_path / "Lagu Saya.wav")
    client, app = _client(tmp_path)
    try:
        monkeypatch.setattr(system, "pick_audio_file", lambda title="": str(src))
        r = client.post("/api/music/pick").json()
        assert r["picked"] is True and r["track"]["id"] == "saya:Lagu Saya.wav"
        view = client.get("/api/music", params={"project": "20261203-100000-tes"}).json()
        assert "saya:Lagu Saya.wav" in [t["id"] for t in view["tracks"]]
        base = "/api/projects/20261203-100000-tes/clips/clip01"
        assert client.patch(base, json={"music": "saya:Lagu Saya.wav"}).json()["music"] == "saya:Lagu Saya.wav"
    finally:
        app.state.jobs.stop()
