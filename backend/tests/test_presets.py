"""Preset gaya video (issue #72): bawaan, simpan sendiri, terapkan, per proyek."""
import pytest
from fastapi.testclient import TestClient

from clipper import presets
from clipper.config import HookSettings, Settings, SubtitleStyle
from clipper.pipeline import Project
from clipper.server import create_app
from test_server import make_project


@pytest.mark.parametrize("key", list(presets.BUILTIN))
def test_builtin_presets_are_valid_and_keep_brand_colours(key):
    _, _, _, _, hook, sub = presets.BUILTIN[key]
    s = Settings()
    s.hook.outline_color = "#123456"
    out = presets.apply(s, presets.find(s, presets.BUILTIN_PREFIX + key))
    assert out.hook.model_dump(include=set(hook)) == hook  # semua nilai valid, tidak ada yang dibuang
    assert out.subtitle.model_dump(include=set(sub)) == sub
    assert out.hook.outline_color == "#123456"  # warna brand tidak disentuh
    assert out.hook.min_score == s.hook.min_score  # pengaturan teaser/AI tidak disentuh


def test_default_settings_match_classic_preset():
    assert presets.active_id(Settings()) == "bawaan:klasik"


def test_user_preset_snapshot_roundtrip_and_overwrite():
    s = Settings()
    s.hook.style, s.hook.sfx_set, s.subtitle.template = "box", "digital", "word"
    s = presets.save_user(s, "  Podcast   Ahe ")
    assert [p.name for p in s.presets] == ["Podcast Ahe"]
    assert presets.active_id(s) == "saya:Podcast Ahe"
    s.hook.style = "dim"
    s = presets.save_user(s, "podcast ahe")  # nama sama (beda huruf besar) = ditimpa
    assert len(s.presets) == 1 and s.presets[0].hook["style"] == "dim"
    back = presets.apply(Settings(), presets.find(s, "saya:podcast ahe"))
    assert (back.hook.style, back.hook.sfx_set, back.subtitle.template) == ("dim", "digital", "word")
    with pytest.raises(ValueError):
        presets.save_user(s, "   ")


def test_broken_values_in_old_preset_are_skipped():
    p = {"hook": {"style": "tidak-ada", "font_size": 150, "min_score": 1}, "subtitle": {"template": "karaoke"}}
    out = presets.apply(Settings(), p)
    assert out.hook.style == HookSettings().style and out.hook.font_size == 150
    assert out.hook.min_score == HookSettings().min_score  # bukan bidang tampilan
    assert out.subtitle.template == "karaoke"


def test_effective_for_project_and_deleted_preset():
    s = Settings()
    assert presets.effective(s, "") == (s, "")
    eff, note = presets.effective(s, "bawaan:sinematik")
    assert eff.hook.sfx_set == "cinematic" and note == ""
    eff, note = presets.effective(s, "saya:Sudah dihapus")
    assert eff is s and "Sudah dihapus" in note
    assert SubtitleStyle().template == "pop"


def test_preset_api_and_project_preset(tmp_path):
    make_project(tmp_path)
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        r = client.get("/api/presets").json()
        assert r["active"] == "bawaan:klasik" and len(r["presets"]) == len(presets.BUILTIN)
        r = client.post("/api/presets/bawaan:energik/apply").json()
        assert r["active"] == "bawaan:energik" and r["settings"]["hook"]["transition"] == "zoom"
        assert Settings.load(tmp_path).hook.sfx_set == "punchy"
        r = client.post("/api/presets", json={"name": "Punyaku"}).json()
        assert r["presets"][-1]["id"] == "saya:Punyaku" and r["presets"][-1]["builtin"] is False
        assert client.post("/api/presets", json={"name": " "}).status_code == 422
        assert client.delete("/api/presets/bawaan:klasik").status_code == 422
        assert client.post("/api/presets/bawaan:tidak-ada/apply").status_code == 404

        pid = "20261203-100000-tes"
        assert client.put(f"/api/projects/{pid}/preset", json={"preset": "saya:Punyaku"}).json()["preset"] == "saya:Punyaku"
        assert Project.open(pid, tmp_path).info.preset == "saya:Punyaku"
        assert client.get(f"/api/projects/{pid}").json()["preset"] == "saya:Punyaku"
        assert client.put(f"/api/projects/{pid}/preset", json={"preset": "saya:Lain"}).status_code == 404
        assert client.delete("/api/presets/saya:Punyaku").json()["presets"][-1]["builtin"] is True
        assert client.put(f"/api/projects/{pid}/preset", json={"preset": ""}).json()["preset"] == ""
    finally:
        app.state.jobs.stop()
