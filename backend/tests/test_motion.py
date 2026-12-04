"""Mesin subtitle Remotion (motion graphics): tata letak frasa, props, cadangan ke ASS, pemasang.
Tanpa Node/Remotion sungguhan: proses render dan unduhan dipalsukan."""
import hashlib
import io
import json
import zipfile

import pytest

from clipper import remotion_setup
from clipper.config import HookSettings, SubtitleStyle
from clipper.models import Word
from clipper.subtitles import motion
from clipper.subtitles.placement import Obstacle

class Prog:
    """Seperti Reporter antrian: persen + perkiraan untuk langkah tanpa persen nyata."""

    def __call__(self, frac, label=""):
        pass

    def approximate(self, frac, label):
        pass


WORDS = [Word(start=i * 0.4, end=i * 0.4 + 0.35, text=f"kata{i}") for i in range(6)]


def test_layout_matches_ass_rules_faces_title_and_hidden_words():
    face = [Obstacle(0, 5, 0.58, 0.80)]
    hook = HookSettings(duration=0.8, hide_subtitles=True)
    phrases = motion.layout_phrases(WORDS, 3.0, SubtitleStyle(words_per_line=3), "Judul", hook, 1920,
                                    title_start=0.0, obstacles=face)
    texts = [w["text"] for p in phrases for w in p["words"]]
    assert "kata0" not in texts and "kata1" not in texts  # tersembunyi selama judul tampil
    assert all(not (0.58 - 0.045 < p["y"] / 1920 < 0.80 + 0.045) for p in phrases)  # tidak menutupi wajah
    assert all(p["end"] <= 3.0 for p in phrases)


def test_props_scale_font_and_pick_font_file():
    style = SubtitleStyle(font="Anton", font_size=100, highlight_color="#00FF00")
    props = motion.build_props([], 10.0, style, 720, 1280, 30)
    assert props["font"] == "Anton-Regular.ttf" and props["fontSize"] == round(100 * 720 / 1080 * 0.96)
    assert props["highlight"] == "#00FF00" and props["template"] == "pill" and props["duration"] == 10.0
    assert props["cardFrom"] == motion.CARD_FROM and props["cardTo"] == motion.CARD_TO
    assert motion.build_props([], 10.0, SubtitleStyle(motion_template="card"), 1080, 1920, 30)["template"] == "card"


def test_bigword_shows_one_word_per_phrase_with_word_end_times():
    hook = HookSettings(enabled=False)
    many = motion.layout_phrases(WORDS, 3.0, SubtitleStyle(words_per_line=3), "", hook, 1920)
    big = motion.layout_phrases(WORDS, 3.0, SubtitleStyle(words_per_line=3, motion_template="bigword"), "", hook, 1920)
    assert any(len(p["words"]) > 1 for p in many)
    assert all(len(p["words"]) == 1 for p in big) and len(big) == len(WORDS)
    assert big[0]["words"][0]["end"] == WORDS[0].end


def test_render_overlay_reports_progress_and_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setattr(motion, "available", lambda: True)
    monkeypatch.setattr(motion, "node_exe", lambda: "node")
    seen = {}

    class FakeProc:
        def __init__(self, cmd, **kw):
            seen["cmd"] = cmd
            seen["props"] = json.loads(open(cmd[6].split("=", 1)[1], encoding="utf-8").read())
            self.stdout = io.StringIO("Bundling\nRendered 5/10\nRendered 10/10\n")
            (tmp_path / "o.mov").write_bytes(b"x")

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(motion.subprocess, "Popen", FakeProc)
    fracs = []
    out = motion.render_overlay({"phrases": []}, tmp_path / "o.mov", fracs.append)
    assert out.exists() and fracs == [0.5, 1.0]
    assert "--codec=prores" in seen["cmd"] and "--prores-profile=4444" in seen["cmd"]
    assert not list(tmp_path.glob("*.props.json"))  # props sementara dihapus


def test_render_overlay_not_installed_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(motion, "available", lambda: False)
    with pytest.raises(motion.MotionError, match="belum terpasang"):
        motion.render_overlay({}, tmp_path / "o.mov")


def test_render_overlay_failure_keeps_error_line_before_long_stack(tmp_path, monkeypatch):
    """Issue #77: kutipan kode + stack Remotion mendorong baris "Error: ..." keluar dari 15 baris terakhir."""
    monkeypatch.setattr(motion, "available", lambda: True)
    monkeypatch.setattr(motion, "node_exe", lambda: "node")
    log = ["Bundling", "\x1b[31m\x1b[0mError: inputRange must be strictly monotonically increasing but got "
                       "[1,1.12,1.05,1.17]\x1b[0m\x1b[39m"]
    log += [f"{n} | kode baris {n}" for n in range(120, 135)] + [f"at fungsi{n} (react-dom.js:{n})" for n in range(20)]

    class FakeProc:
        def __init__(self, cmd, **kw):
            self.stdout = io.StringIO("\n".join(log) + "\n")

        def wait(self):
            return 1

        def kill(self):
            pass

    monkeypatch.setattr(motion.subprocess, "Popen", FakeProc)
    with pytest.raises(motion.MotionError) as err:
        motion.render_overlay({"phrases": []}, tmp_path / "o.mov")
    assert "inputRange must be strictly monotonically increasing" in str(err.value)
    assert "fungsi19" in str(err.value)  # ekor tetap ada
    assert "\x1b" not in str(err.value) and "[31m" not in str(err.value)  # tanpa kode warna terminal


@pytest.mark.skipif(not motion.available(), reason="Remotion belum terpasang di folder ini")
@pytest.mark.parametrize("template", ["pill", "spring", "sweep", "bigword", "underline", "card"])
def test_real_remotion_renders_every_template_with_very_short_words(tmp_path, template):
    """Issue #77: kata < 0,12 dtk (umum di podcast) membuat 'underline' melempar error di Remotion sungguhan.
    Hanya jalan di laptop yang sudah memasang Remotion (CI GitHub melewatinya)."""
    words = [Word(start=0.10, end=0.15, text="ya"), Word(start=0.15, end=0.20, text="mas"),
             Word(start=0.20, end=0.50, text="bener"), Word(start=0.50, end=0.55, text="ya")]
    style = SubtitleStyle(engine="remotion", motion_template=template, words_per_line=4)
    phrases = motion.layout_phrases(words, 1.0, style, "", HookSettings(enabled=False), 384)
    props = motion.build_props(phrases, 1.0, style, 216, 384, 10)
    out = motion.render_overlay(props, tmp_path / "o.mov")
    assert out.exists() and out.stat().st_size > 0


def test_pipeline_falls_back_to_ass_when_remotion_missing(tmp_path, monkeypatch):
    """Render dengan mesin Remotion yang belum terpasang: tetap jadi (ASS) + peringatan, tidak gagal."""
    from clipper.pipeline import Project
    from clipper.render import OutputSpec

    monkeypatch.setattr(motion, "available", lambda: False)
    spec = OutputSpec(1080, 1920, 30.0, 8.0, "libx264", [])
    p = Project.__new__(Project)
    got = p._motion_overlay(WORDS, 3.0, SubtitleStyle(engine="remotion"), "", HookSettings(enabled=False), spec,
                            None, [], 0.0, None, tmp_path / "x.mov", "clip01", lambda *a: None)
    assert got is None and "kembali ke gaya biasa" in spec.warnings[0]


def test_install_downloads_node_with_checksum_and_runs_steps(tmp_path, monkeypatch):
    node_dir = tmp_path / "tools" / "node"
    monkeypatch.setattr(remotion_setup, "NODE_DIR", node_dir)
    monkeypatch.setattr(remotion_setup, "node_exe", lambda: None)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"node-{remotion_setup.NODE_VERSION}-win-x64/node.exe", "exe")
        zf.writestr(f"node-{remotion_setup.NODE_VERSION}-win-x64/node_modules/npm/bin/npm-cli.js", "npm")
    zdata = buf.getvalue()

    def download(url, dest, progress=None):
        if url.endswith("SHASUMS256.txt"):
            dest.write_text(f"{hashlib.sha256(zdata).hexdigest()}  {remotion_setup.NODE_ZIP}\n", encoding="utf-8")
        else:
            dest.write_bytes(zdata)

    monkeypatch.setattr(remotion_setup, "_download", download)
    runs = []
    monkeypatch.setattr(remotion_setup, "_run", lambda cmd, check, label: runs.append(label))
    build = tmp_path / "build"
    build.mkdir()
    monkeypatch.setattr(remotion_setup, "bundle_dir", lambda: build)
    monkeypatch.setattr(remotion_setup, "status", lambda: {"installed": True})
    remotion_setup.install(Prog(), tmp_path / "data")
    assert (node_dir / "node.exe").read_text() == "exe"
    assert runs == ["Memasang paket Remotion", "Mengunduh browser Remotion", "Menyiapkan subtitle Remotion"]
    assert (build / remotion_setup.STAMP).read_text() == remotion_setup.stamp()


def test_install_refuses_corrupt_node_download(tmp_path, monkeypatch):
    monkeypatch.setattr(remotion_setup, "NODE_DIR", tmp_path / "node")
    monkeypatch.setattr(remotion_setup, "node_exe", lambda: None)

    def download(url, dest, progress=None):
        dest.write_text(f"{'0' * 64}  {remotion_setup.NODE_ZIP}\n" if url.endswith(".txt") else "rusak",
                        encoding="utf-8")

    monkeypatch.setattr(remotion_setup, "_download", download)
    with pytest.raises(remotion_setup.SetupError, match="checksum"):
        remotion_setup.install(Prog(), tmp_path / "data")
    assert not (tmp_path / "node").exists()
