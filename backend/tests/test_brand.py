"""Profil brand (issue #28): nama brand di prompt AI, hashtag brand, logo lewat web app."""
import pytest
from fastapi.testclient import TestClient

import clipper.select as sel
from clipper.config import Settings
from clipper.select.common import add_brand_hashtags, brand_rule
from clipper.server import create_app, system
from clipper.transcribe import correct
from helpers import make_transcript


def test_brand_rule_default_is_ahe_and_empty_name_means_no_brand():
    s = Settings()
    rule = brand_rule(s)
    assert '"Ahe"' in rule and "bimbel" in rule and "Jangan menyisipkan promosi" in rule
    s.brand.name = "  "
    assert brand_rule(s) == ""


def test_brand_hashtags_added_once():
    s = Settings()
    s.brand.hashtags = ["#Ahe", "BimbelAhe", " ", "#ahe"]
    assert add_brand_hashtags(["#belajar", "#AHE"], s) == ["#belajar", "#AHE", "#BimbelAhe"]


def test_brand_goes_into_selection_and_manual_prompts(monkeypatch):
    s = Settings()
    s.brand.name, s.brand.description, s.brand.hashtags = "Hebat", "kursus coding", ["#Hebat"]
    tr = make_transcript(n_sentences=60)
    prompts = []

    def fake(settings, system, user, schema, **_):
        prompts.append(system)
        if "clips" in schema["properties"]:
            return {"clips": [{"start_line": 0, "end_line": 8, "title": "T", "hook": "H", "score": 80,
                               "reason": "r", "caption": "c", "hashtags": ["#x"]}]}
        return {"title": "T", "hook": "H", "caption": "c", "hashtags": ["x", "#hebat"]}

    monkeypatch.setattr(sel, "complete_json", fake)
    monkeypatch.setattr(sel, "engineer_hooks", lambda *a, **k: None)
    clips = sel.select_clips(tr, s)
    assert clips[0].hashtags == ["#x", "#Hebat"]
    manual = sel.manual_clip(tr, s, 0, 40)
    assert manual.hashtags == ["#x", "#hebat"]  # sudah ada (huruf beda): tidak dobel
    assert len(prompts) == 2 and all('"Hebat" (kursus coding)' in p for p in prompts)


def test_brand_goes_into_teaser_prompt(monkeypatch):
    from clipper.models import ClipCandidate
    from clipper.select import hooks
    from clipper.select.sentences import build_sentences

    s = Settings()
    seen = []

    def fake(settings, system, user, schema, **_):
        seen.append(system)
        return {"clips": []}

    monkeypatch.setattr(hooks, "complete_json", fake)
    tr = make_transcript(n_sentences=60)
    clip = ClipCandidate(id="clip01", start=100.0, end=140.0, title="T")
    hooks.engineer_hooks([clip], build_sentences(tr), tr.words, s, tr)
    assert seen and '"Ahe"' in seen[0]


def test_transcript_check_prompt_names_brand():
    assert 'NAMA BRAND (ejaan resmi): "Ahe"' in correct._system_prompt({}, "Ahe")
    assert "NAMA BRAND" not in correct._system_prompt({}, "")


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    yield TestClient(app, base_url="http://127.0.0.1:8765"), tmp_path
    app.state.jobs.stop()


def test_logo_pick_copies_image_and_turns_watermark_on(client, monkeypatch, tmp_path_factory):
    c, data = client
    src = tmp_path_factory.mktemp("asli") / "Logo Ahe.PNG"
    src.write_bytes(b"\x89PNG fake")
    monkeypatch.setattr(system, "pick_image_file", lambda title="": "")
    r = c.post("/api/brand/logo/pick").json()
    assert r["picked"] is False and r["settings"]["watermark"]["enabled"] is False
    assert c.get("/api/brand/logo").status_code == 404

    monkeypatch.setattr(system, "pick_image_file", lambda title="": str(src))
    r = c.post("/api/brand/logo/pick").json()
    wm = r["settings"]["watermark"]
    assert r["picked"] and wm["enabled"] and wm["image_path"] == str(data / "brand" / "logo.png")
    assert c.get("/api/brand/logo").content == b"\x89PNG fake"

    r = c.delete("/api/brand/logo").json()
    assert r["watermark"] == {**wm, "enabled": False, "image_path": ""}
    assert not (data / "brand" / "logo.png").exists() and src.exists()  # file asli pengguna tetap


def test_logo_pick_rejects_non_image(client, monkeypatch, tmp_path_factory):
    c, _ = client
    src = tmp_path_factory.mktemp("asli") / "video.mp4"
    src.write_bytes(b"x")
    monkeypatch.setattr(system, "pick_image_file", lambda title="": str(src))
    assert c.post("/api/brand/logo/pick").status_code == 422


def test_brand_settings_patch_and_reset(client):
    c, data = client
    r = c.patch("/api/settings", json={"brand": {"name": "Hebat", "hashtags": ["#a", "#b"]}}).json()
    assert r["brand"]["name"] == "Hebat" and r["brand"]["hashtags"] == ["#a", "#b"]
    r = c.patch("/api/settings", json={"brand": {"hashtags": ["#a"]}}).json()
    assert r["brand"]["hashtags"] == ["#a"]  # daftar dikirim utuh
    c.patch("/api/settings", json={"brand": {"name": "Ahe", "hashtags": []}})
    assert "brand" not in Settings.load(data).model_dump(exclude_defaults=True)  # kembali ke bawaan
