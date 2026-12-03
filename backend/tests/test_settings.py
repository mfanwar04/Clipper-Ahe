import json

from clipper.config import Settings


def test_old_settings_file_keeps_keys_but_gets_new_defaults(tmp_path):
    # berkas gaya lama: tanpa version, berisi nilai bawaan lama
    old = Settings().model_dump()
    old.pop("version")
    old["hook"]["enabled"] = False
    old["subtitle"]["font_size"] = 72
    old["api_keys"]["anthropic"] = "sk-test"
    old["llm"]["provider"] = "anthropic"
    (tmp_path / "settings.json").write_text(json.dumps(old))
    s = Settings.load(tmp_path)
    assert s.api_keys.anthropic == "sk-test"
    assert s.hook.enabled is True and s.subtitle.font_size == 96


def test_save_stores_only_changes_and_roundtrips(tmp_path):
    s = Settings()
    s.api_keys.gemini = "k"
    s.subtitle.template = "karaoke"
    path = s.save(tmp_path)
    data = json.loads(path.read_text())
    assert data["version"] == 2 and data["subtitle"] == {"template": "karaoke"}
    assert "reframe" not in data
    s2 = Settings.load(tmp_path)
    assert s2.api_keys.gemini == "k" and s2.subtitle.template == "karaoke" and s2.hook.enabled


def test_title_outline_is_ahe_purple(tmp_path):
    """Garis tepi judul bawaan = Ungu Ahe #851a87 (panduan merek), dan ikut ke subtitle .ass."""
    from clipper.subtitles.ass import ass_color

    s = Settings.load(tmp_path)
    assert s.hook.outline_color.lower() == "#851a87"
    assert ass_color(s.hook.outline_color) == "&H00871A85"  # ASS memakai urutan BGR
