"""Daftar font app (issue #126): file ada, nama cocok dengan isi TTF, dipakai ASS, Remotion dan preset."""
import struct

import pytest
from fastapi.testclient import TestClient

from clipper import fonts, presets
from clipper.config import HookSettings, Settings, SubtitleStyle
from clipper.models import Word
from clipper.server import create_app
from clipper.subtitles import motion
from clipper.subtitles.ass import AssEngine

REF_TEXT = "KENAPA ORANG SUKSES SELALU BANGUN PAGI HARI"
# huruf dan tanda baca yang muncul di transkrip bahasa Indonesia
COVERED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,!?'\"-:;()%&\u201c\u201d\u2018\u2019\u2026\u2013\u00e9"


def family_name(path) -> str:
    """Nama keluarga (name ID 1) dari tabel name TTF, tanpa pustaka tambahan."""
    d = path.read_bytes()
    for i in range(struct.unpack(">H", d[4:6])[0]):
        tag, _, off, _ = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
        if tag == b"name":
            count, so = struct.unpack(">HH", d[off + 2:off + 6])
            for j in range(count):
                pid, _, _, nid, ln, o = struct.unpack(">6H", d[off + 6 + 12 * j:off + 18 + 12 * j])
                if pid == 3 and nid == 1:
                    return d[off + so + o:off + so + o + ln].decode("utf-16-be")
    raise AssertionError(path)


def test_every_font_file_exists_with_matching_family_and_licence_file():
    assert len(set(fonts.FONT_NAMES)) == len(fonts.FONTS)
    for f in fonts.FONTS:
        assert f.path.is_file(), f.file
        assert family_name(f.path) == f.family, f.name
        assert fonts.FONTS_DIR.joinpath(f.remotion).is_file()
        stem = f.file.split("-")[0].lower()
        assert any(stem in p.name.lower() for p in fonts.FONTS_DIR.glob("*.txt")), f"lisensi {f.name}"


def test_fonts_cover_indonesian_characters_and_title_fit_matches_width():
    pil = pytest.importorskip("PIL.ImageFont")
    from PIL import Image, ImageDraw

    def image(ft, c):
        im = Image.new("L", (90, 90), 0)
        ImageDraw.Draw(im).text((10, 5), c, font=ft, fill=255)
        return im.tobytes()

    anton = pil.truetype(str(fonts.get("Anton").path), 100).getlength(REF_TEXT)
    for f in fonts.FONTS:
        ft = pil.truetype(str(f.path), 60)
        blank = image(ft, "\uffff")
        assert not [c for c in COVERED if image(ft, c) == blank], f.name
        if f.fit != 1.0:
            width = pil.truetype(str(f.path), 100).getlength(REF_TEXT)
            assert f.fit == pytest.approx(anton / width, abs=0.06), f.name


def test_unknown_font_falls_back_to_poppins_and_lookup_ignores_case():
    assert fonts.get("tidak ada").name == "Poppins" and not fonts.known("tidak ada")
    assert fonts.get("  BEBAS neue ").name == "Bebas Neue" and fonts.known("anton")


def test_ass_uses_family_bold_and_fitted_title_size(tmp_path):
    words = [Word(text="halo", start=0.0, end=0.5)]
    out = AssEngine().build(words, 5.0, SubtitleStyle(font="Luckiest Guy", bold=True), "Judul",
                            HookSettings(font="Archivo Black", font_size=165), 1080, 1920, tmp_path / "f.ass")
    styles = {ln.split(",")[0]: ln.split(",") for ln in out.read_text(encoding="utf-8").splitlines()
              if ln.startswith("Style:")}
    sub, hook = styles["Style: Sub"], styles["Style: Hook"]
    assert sub[1] == "Luckiest Guy" and sub[7] == "0"  # satu bobot saja: tanpa tebal palsu
    assert hook[1] == "Archivo Black" and int(hook[2]) == int(165 * 0.61)
    plain = AssEngine().build(words, 5.0, SubtitleStyle(), "Judul", HookSettings(), 1080, 1920, tmp_path / "g.ass")
    text = plain.read_text(encoding="utf-8")
    assert "Style: Hook,Anton,165," in text and "Style: Sub,Poppins," in text  # font lama tidak berubah


def test_remotion_props_use_registry_file():
    assert motion.build_props([], 5.0, SubtitleStyle(font="Bangers"), 1080, 1920, 30)["font"] == "Bangers-Regular.ttf"
    assert motion.build_props([], 5.0, SubtitleStyle(font="Poppins"), 1080, 1920, 30)["font"] == "Poppins-ExtraBold.ttf"
    assert motion.build_props([], 5.0, SubtitleStyle(font="???"), 1080, 1920, 30)["font"] == "Poppins-ExtraBold.ttf"


def test_preset_keeps_subtitle_and_title_font_and_old_preset_leaves_font_alone():
    s = Settings()
    s.subtitle.font, s.hook.font = "Lilita One", "Passion One Black"
    s = presets.save_user(s, "Santai")
    back = presets.apply(Settings(), presets.find(s, "saya:Santai"))
    assert (back.subtitle.font, back.hook.font) == ("Lilita One", "Passion One Black")
    old = presets.apply(Settings(subtitle=SubtitleStyle(font="Titan One")), {"hook": {"style": "box"}, "subtitle": {"template": "word"}})
    assert old.subtitle.font == "Titan One" and old.subtitle.template == "word"


def test_api_lists_fonts_and_serves_files(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        data = client.get("/api/fonts").json()["fonts"]
        assert [f["name"] for f in data] == fonts.FONT_NAMES
        r = client.get(f"/api/fonts/file/{data[0]['file']}")
        assert r.status_code == 200 and r.content == fonts.FONTS[0].path.read_bytes()
        assert client.get("/api/fonts/file/..%2Fconfig.py").status_code == 404
        assert client.get("/api/fonts/file/nope.ttf").status_code == 404
    finally:
        app.state.jobs.stop()
