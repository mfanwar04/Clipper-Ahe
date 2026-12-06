"""Galeri gaya subtitle (issue #127): kunci cache, render ASS/Remotion (Remotion dipalsukan), API dan job."""
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from clipper import gallery
from clipper.config import Settings
from clipper.preview import find_sample
from clipper.server import create_app
from clipper.subtitles import motion

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="butuh ffmpeg")


def test_styles_cover_every_engine_template():
    from clipper.config import SubtitleStyle

    assert set(gallery.ASS_STYLES) == set(SubtitleStyle.model_fields["template"].annotation.__args__)
    assert set(gallery.REMOTION_STYLES) == set(SubtitleStyle.model_fields["motion_template"].annotation.__args__)
    assert gallery.valid("ass", "pop") and gallery.valid("remotion", "card")
    assert not gallery.valid("ass", "card") and not gallery.valid("x", "pop") and not gallery.valid("ass", "../x")


def test_key_follows_look_not_the_chosen_style(tmp_path):
    sample = find_sample(tmp_path)
    s = Settings()
    k = gallery.key(s, sample)
    s2 = s.model_copy(deep=True)
    s2.subtitle.template, s2.subtitle.engine, s2.subtitle.motion_template, s2.subtitle.enabled = "box", "remotion", "card", False
    assert gallery.key(s2, sample) == k  # kartu memilih gayanya sendiri
    for change in ({"font": "Anton"}, {"highlight_color": "#00FF00"}, {"font_size": 80}, {"uppercase": False},
                   {"words_per_line": 2}, {"position": "bottom"}):
        s3 = s.model_copy(deep=True)
        for name, value in change.items():
            setattr(s3.subtitle, name, value)
        assert gallery.key(s3, sample) != k, change
    s4 = s.model_copy(deep=True)
    s4.export.aspect = "1:1"
    assert gallery.key(s4, sample) != k


@needs_ffmpeg
def test_make_ass_writes_image_and_clip_and_removes_stale_files(tmp_path):
    s, sample = Settings(), find_sample(tmp_path)
    gallery.make_ass(s, tmp_path, sample, "pop")
    k = gallery.key(s, sample)
    img, vid = gallery.files(tmp_path, "ass", "pop", k)
    assert gallery.ready(tmp_path, "ass", "pop", k) and img.stat().st_size > 1000 and vid.stat().st_size > 1000
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(vid)],
                           capture_output=True, text=True).stdout
    assert float(probe) == pytest.approx(gallery.CLIP_LEN, abs=0.2)
    s.subtitle.font = "Anton"  # kunci baru: berkas lama gaya ini dibuang
    gallery.make_ass(s, tmp_path, sample, "pop")
    names = sorted(p.name for p in gallery.folder(tmp_path).iterdir())
    assert len(names) == 2 and all(gallery.key(s, sample) in n for n in names)


@needs_ffmpeg
def test_make_remotion_composites_overlay_with_fake_node(tmp_path, monkeypatch):
    seen = {}

    def fake_overlay(props, out, progress=None):
        seen["props"] = props
        if progress:
            progress(1.0)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c=red@0.5:s={props['width']}x{props['height']}:d={props['duration']}:r=30,format=argb",
                        "-c:v", "qtrle", str(out)], check=True)
        return out

    monkeypatch.setattr(motion, "available", lambda: True)
    monkeypatch.setattr(motion, "render_overlay", fake_overlay)
    s, sample = Settings(), find_sample(tmp_path)
    s.subtitle.font = "Bangers"
    gallery.make_remotion(s, tmp_path, sample, "card")
    assert seen["props"]["template"] == "card" and seen["props"]["font"] == "Bangers-Regular.ttf"
    assert seen["props"]["width"] == gallery.WIDTH and seen["props"]["phrases"]
    assert gallery.ready(tmp_path, "remotion", "card", gallery.key(s, sample))
    assert gallery.missing_remotion(s, tmp_path, sample) == [t for t in gallery.REMOTION_STYLES if t != "card"]


def test_make_remotion_refuses_without_remotion(tmp_path, monkeypatch):
    monkeypatch.setattr(motion, "available", lambda: False)
    with pytest.raises(motion.MotionError):
        gallery.make_remotion(Settings(), tmp_path, find_sample(tmp_path), "pill")


def test_api_list_files_and_job(tmp_path, monkeypatch):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        monkeypatch.setattr(motion, "available", lambda: False)
        data = client.get("/api/gallery").json()
        assert [(i["engine"], i["template"]) for i in data["items"]] == \
            [("ass", t) for t in gallery.ASS_STYLES] + [("remotion", t) for t in gallery.REMOTION_STYLES]
        assert not data["remotion_available"] and not data["has_project"]
        assert all(i["ready"] for i in data["items"] if i["engine"] == "ass")
        assert not any(i["ready"] for i in data["items"] if i["engine"] == "remotion")
        assert client.get("/api/gallery/remotion/pill.jpg").status_code == 404  # Remotion tidak dibuat saat diminta
        assert client.get("/api/gallery/ass/nope.jpg").status_code == 404
        assert client.get("/api/gallery/x/pop.mp4").status_code == 404
        assert client.post("/api/gallery/remotion").status_code == 409
        if shutil.which("ffmpeg"):
            r = client.get("/api/gallery/ass/bounce.jpg")
            assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
            assert client.get("/api/gallery/ass/bounce.mp4").headers["content-type"] == "video/mp4"

        made = []

        def fake_make(settings, data_dir, sample, template, progress=None):
            made.append((template, data_dir))
            progress and progress(1.0)
            img, vid = gallery.files(data_dir, "remotion", template, gallery.key(settings, sample))
            img.parent.mkdir(parents=True, exist_ok=True)
            img.write_bytes(b"x"), vid.write_bytes(b"y")

        monkeypatch.setattr(motion, "available", lambda: True)
        monkeypatch.setattr(gallery, "make_remotion", fake_make)
        job = client.post("/api/gallery/remotion").json()
        assert job["kind"] == "galeri"
        assert app.state.jobs.wait_idle(20)
        done = app.state.jobs.get(job["id"])
        assert done.status == "done", done.error
        assert [t for t, _ in made] == gallery.REMOTION_STYLES and done.result["made"] == gallery.REMOTION_STYLES
        assert all(d == tmp_path for _, d in made)
        assert all(i["ready"] for i in client.get("/api/gallery").json()["items"])
    finally:
        app.state.jobs.stop()


def test_title_kinds_cover_every_style_and_animation():
    from clipper.config import HookSettings

    fields = HookSettings.model_fields
    for kind, (field, names) in gallery.TITLE_KINDS.items():
        assert set(names) == set(fields[field].annotation.__args__), kind
        assert all(gallery.valid(kind, n) for n in names) and not gallery.valid(kind, "../x")
    assert not gallery.valid("title-style", "pop")


def test_title_key_follows_title_look_and_the_other_choices(tmp_path):
    sample, s = find_sample(tmp_path), Settings()
    k = gallery.title_key("title-style", s, sample)
    s2 = s.model_copy(deep=True)
    s2.hook.style = "box"  # kartu gaya memilih gayanya sendiri
    assert gallery.title_key("title-style", s2, sample) == k
    assert gallery.title_key("title-in", s2, sample) != gallery.title_key("title-in", s, sample)  # gaya terlihat di kartu animasi
    for change in ({"font": "Bangers"}, {"color": "#00FF00"}, {"font_size": 120}, {"position": "upper"}, {"title_in": "fade"}):
        s3 = s.model_copy(deep=True)
        for name, value in change.items():
            setattr(s3.hook, name, value)
        assert gallery.title_key("title-style", s3, sample) != k, change
    s4 = s.model_copy(deep=True)
    s4.hook.sfx_volume, s4.hook.transition = 0.3, "cut"  # tidak terlihat di gambar
    assert gallery.title_key("title-style", s4, sample) == k


@needs_ffmpeg
def test_make_title_renders_each_kind_and_api_lists_cards(tmp_path):
    s, sample = Settings(), find_sample(tmp_path)
    gallery.make_title(s, tmp_path, sample, "title-in", "type")
    k = gallery.title_key("title-in", s, sample)
    img, vid = gallery.files(tmp_path, "title-in", "type", k)
    assert gallery.ready(tmp_path, "title-in", "type", k) and img.stat().st_size > 1000
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        data = client.get("/api/gallery/title").json()
        assert [c["name"] for c in data["style"]] == gallery.TITLE_KINDS["title-style"][1]
        assert [c["name"] for c in data["in"]] == gallery.TITLE_KINDS["title-in"][1]
        assert [c["name"] for c in data["out"]] == gallery.TITLE_KINDS["title-out"][1] and not data["has_project"]
        r = client.get(data["style"][1]["image"])  # dibuat saat diminta
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert client.get(data["out"][3]["video"]).headers["content-type"] == "video/mp4"
        assert client.get("/api/gallery/title-style/pop.jpg").status_code == 404
    finally:
        app.state.jobs.stop()
