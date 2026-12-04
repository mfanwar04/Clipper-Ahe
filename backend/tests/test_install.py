"""Pemasangan lewat installer (issue #91): clipper/install.py + kaitannya dengan pembaru dan installer .iss."""
from __future__ import annotations

import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

import pytest

from clipper import install, updater

REPO = Path(__file__).resolve().parents[2]
ISS = REPO / "installer" / "ClipperHebat.iss"


class Clock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def read_status(path: Path) -> list[str]:
    return path.read_text(encoding="ascii").split("\n")


# --- pemasangan.json dipakai pembaru ---------------------------------------------------------------------
def test_without_install_file_uv_runs_as_before(tmp_path):
    assert install.info(tmp_path) == {}
    assert install.sync_args(tmp_path) == []
    env = install.uv_env(tmp_path, base={"PATH": "x"})
    assert env == {"PATH": "x"}


def test_installer_install_keeps_uv_cache_and_python_in_app_folder_and_skips_cuda(tmp_path):
    install.write_info(tmp_path, cuda=False)
    env = install.uv_env(tmp_path, base={})
    assert env["UV_CACHE_DIR"] == str(tmp_path / "tools" / "uv-cache")
    assert env["UV_PYTHON_INSTALL_DIR"] == str(tmp_path / "tools" / "python")
    assert env["UV_PYTHON_PREFERENCE"] == "only-managed"
    assert install.sync_args(tmp_path) == ["--no-install-package", "nvidia-cublas-cu12",
                                           "--no-install-package", "nvidia-cudnn-cu12",
                                           "--no-install-package", "nvidia-cuda-nvrtc-cu12"]
    install.write_info(tmp_path, cuda=True)
    assert install.sync_args(tmp_path) == []
    assert json.loads((tmp_path / "pemasangan.json").read_text())["cuda"] is True


def test_every_nvidia_package_in_the_lock_is_skipped_without_gpu():
    """Paket nvidia turunan (mis. nvrtc dari cublas) juga harus dilewati, kalau tidak +-180 MB ikut terunduh."""
    lock = (REPO / "backend" / "uv.lock").read_text(encoding="utf-8")
    assert set(re.findall(r'^name = "(nvidia-[^"]+)"', lock, flags=re.M)) == set(install.CUDA_PACKAGES)


def test_app_update_does_not_bring_cuda_back(tmp_path, monkeypatch):
    install.write_info(tmp_path, cuda=False)
    (tmp_path / "backend").mkdir()
    seen = {}

    class FakeProc:
        returncode = 0
        stdout = io.StringIO("ok\n")

        def __init__(self, cmd, **kw):
            seen["cmd"], seen["env"] = cmd, kw["env"]

        def poll(self):
            return 0

    monkeypatch.setattr(updater, "uv_exe", lambda: "uv")
    monkeypatch.setattr(updater.subprocess, "Popen", FakeProc)
    updater.sync_libraries(tmp_path)
    assert seen["cmd"][:3] == ["uv", "sync", "--inexact"]
    assert "nvidia-cudnn-cu12" in seen["cmd"]
    assert seen["env"]["UV_CACHE_DIR"] == str(tmp_path / "tools" / "uv-cache")


def test_updater_prefers_uv_shipped_with_installer(tmp_path, monkeypatch):
    uv = tmp_path / "tools" / "uv" / "uv.exe"
    monkeypatch.setattr(install.sys, "platform", "win32")
    assert install.bundled_uv(tmp_path) is None
    uv.parent.mkdir(parents=True)
    uv.write_bytes(b"")
    monkeypatch.setattr(updater, "APP_ROOT", tmp_path)
    assert updater.uv_exe() == str(uv)


def test_installer_files_are_never_touched_by_zip_update():
    for name in ("pemasangan.json", "pasang-log.txt", "tools/uv/uv.exe", "tools/python/x", "tools/uv-cache/y"):
        assert updater.is_protected(name)


# --- progres untuk halaman installer --------------------------------------------------------------------
def test_status_file_has_percent_elapsed_remaining_and_finish_clock(tmp_path):
    clock = Clock()
    st = install.Status(tmp_path / "status.txt", "id", clock)
    st.update(0.0, "Langkah 1/3: library")
    lines = read_status(tmp_path / "status.txt")
    assert lines[0] == "0.0" and lines[1] == "Langkah 1/3: library" and lines[3] == "running"
    assert "berjalan 00:00" in lines[2] and "sisa: menghitung" in lines[2]
    clock.t += 10
    st.update(0.1)
    clock.t += 30
    st.update(0.4)
    lines = read_status(tmp_path / "status.txt")
    assert lines[0] == "40.0"
    assert re.fullmatch(r"~40\.0% \| berjalan 00:40 \| sisa ~01:00 \| selesai ~\d\d:\d\d:\d\d", lines[2])
    st.update(0.2)  # tidak pernah mundur
    assert read_status(tmp_path / "status.txt")[0] == "40.0"


def test_status_text_is_english_and_ascii(tmp_path):
    st = install.Status(tmp_path / "s.txt", "en", Clock())
    st.update(0.5, "Step 1/3")
    st.finish("error", "Gagal ±\nbaris dua")
    lines = read_status(tmp_path / "s.txt")
    assert "elapsed" in lines[2]
    assert lines[3] == "error" and lines[4] == "Gagal ?" and lines[5] == "baris dua"


def test_cancel_file_stops_the_step(tmp_path):
    st = install.Status(tmp_path / "s.txt", "id", Clock())
    st.cancel_file.write_text("1")
    with pytest.raises(install.Cancelled):
        st.update(0.1)


def _fake_steps(monkeypatch, fail=None, cancel=False):
    calls = []

    def lib(root, status, cuda, log):
        calls.append(("lib", cuda))
        if cancel:
            raise install.Cancelled()
        if fail == "lib":
            raise install.InstallError("Memasang library gagal (periksa internet):\nno route")
        status.update(0.85, "x")

    monkeypatch.setattr(install, "install_libraries", lib)
    monkeypatch.setattr(install, "install_ffmpeg", lambda root, status, log: calls.append("ffmpeg"))
    monkeypatch.setattr(install, "check_app", lambda root, status, log: calls.append("check"))
    monkeypatch.setattr(install, "has_nvidia", lambda: False)
    return calls


def test_setup_runs_every_step_and_reports_done(tmp_path, monkeypatch):
    calls = _fake_steps(monkeypatch)
    assert install.setup(tmp_path, tmp_path / "s.txt", "id") == 0
    assert calls == [("lib", False), "ffmpeg", "check"]
    lines = read_status(tmp_path / "s.txt")
    assert lines[0] == "100.0" and lines[3] == "done"
    assert install.info(tmp_path)["cuda"] is False
    assert "selesai" in (tmp_path / "pasang-log.txt").read_text(encoding="utf-8")


def test_setup_with_nvidia_installs_cuda(tmp_path, monkeypatch):
    calls = _fake_steps(monkeypatch)
    monkeypatch.setattr(install, "has_nvidia", lambda: True)
    install.setup(tmp_path, None)
    assert calls[0] == ("lib", True) and install.info(tmp_path)["cuda"] is True


def test_setup_failure_is_written_for_the_installer(tmp_path, monkeypatch):
    calls = _fake_steps(monkeypatch, fail="lib")
    assert install.setup(tmp_path, tmp_path / "s.txt", "id") == 1
    assert calls == [("lib", False)]
    lines = read_status(tmp_path / "s.txt")
    assert lines[3] == "error" and "no route" in lines


def test_setup_cancelled(tmp_path, monkeypatch):
    _fake_steps(monkeypatch, cancel=True)
    assert install.setup(tmp_path, tmp_path / "s.txt") == 2
    assert read_status(tmp_path / "s.txt")[3] == "cancelled"


def test_libraries_step_runs_uv_sync_without_cuda_in_app_folder(tmp_path, monkeypatch):
    (tmp_path / "backend").mkdir()
    install.write_info(tmp_path, cuda=False)
    monkeypatch.setattr(install, "_uv", lambda root: "uv.exe")
    seen = {}

    class FakeProc:
        returncode = 0
        stdout = io.StringIO("Installed 90 packages\n")

        def __init__(self, cmd, **kw):
            seen["cmd"], seen["kw"] = cmd, kw

        def poll(self):
            return 0

    monkeypatch.setattr(install.subprocess, "Popen", FakeProc)
    st = install.Status(tmp_path / "s.txt", "en", Clock())
    log = []
    install.install_libraries(tmp_path, st, False, log.append)
    assert seen["cmd"][:4] == ["uv.exe", "sync", "--python", "3.12"]
    assert "nvidia-cublas-cu12" in seen["cmd"]
    assert seen["kw"]["cwd"] == tmp_path / "backend"
    assert seen["kw"]["env"]["UV_PYTHON_INSTALL_DIR"] == str(tmp_path / "tools" / "python")
    assert st.frac == pytest.approx(0.85)
    assert "Installed 90 packages" in log


def test_libraries_step_failure_shows_uv_output(tmp_path, monkeypatch):
    (tmp_path / "backend").mkdir()
    install.write_info(tmp_path, cuda=True)
    monkeypatch.setattr(install, "_uv", lambda root: "uv.exe")

    class FakeProc:
        returncode = 2
        stdout = io.StringIO("error: Failed to download `numpy`\n")

        def __init__(self, cmd, **kw):
            pass

        def poll(self):
            return 2

    monkeypatch.setattr(install.subprocess, "Popen", FakeProc)
    with pytest.raises(install.InstallError, match="Failed to download"):
        install.install_libraries(tmp_path, install.Status(None), True, lambda s: None)


def _ffmpeg_zip(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ffmpeg-n8.1-win64-gpl/bin/ffmpeg.exe", b"exe")
        zf.writestr("ffmpeg-n8.1-win64-gpl/bin/ffprobe.exe", b"exe")
        zf.writestr("ffmpeg-n8.1-win64-gpl/LICENSE.txt", b"gpl")


def test_ffmpeg_download_falls_back_to_second_url_and_unpacks(tmp_path, monkeypatch):
    tried = []

    def download(url, dest, on_frac):
        tried.append(url)
        if url == "a":
            raise OSError("404")
        _ffmpeg_zip(dest)
        on_frac(1.0)

    monkeypatch.setattr(install, "_download", download)
    install.install_ffmpeg(tmp_path, install.Status(None), lambda s: None, urls=("a", "b"))
    assert tried == ["a", "b"]
    assert (tmp_path / "tools" / "ffmpeg" / "bin" / "ffprobe.exe").exists()
    assert not (tmp_path / "tools" / "ffmpeg.zip").exists() and not (tmp_path / "tools" / "ffmpeg_tmp").exists()


def test_ffmpeg_already_there_is_not_downloaded_again(tmp_path, monkeypatch):
    exe = tmp_path / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(install, "_download", lambda *a: pytest.fail("tidak boleh mengunduh"))
    install.install_ffmpeg(tmp_path, install.Status(None), lambda s: None)


# --- uninstall ---------------------------------------------------------------------------------------
def test_remove_data_sends_moved_data_folder_to_recycle_bin(tmp_path, no_real_recycle_bin, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    moved = tmp_path / "D" / "ClipperData"
    (moved / "projects").mkdir(parents=True)
    root = tmp_path / "app"
    (root / "data").mkdir(parents=True)
    from clipper import datalocation

    datalocation.write_pointer(root, moved)
    assert install.remove_data(root) == 0
    assert no_real_recycle_bin == [moved]
    assert not moved.exists() and not (root / "lokasi-data.json").exists()


def test_remove_data_default_location(tmp_path, no_real_recycle_bin, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    (tmp_path / "data" / "projects").mkdir(parents=True)
    install.remove_data(tmp_path)
    assert no_real_recycle_bin == [tmp_path / "data"]


# --- dibuat GitHub Actions -----------------------------------------------------------------------------
def test_marker_lets_the_updater_see_the_installed_version(tmp_path):
    (tmp_path / "backend" / "clipper").mkdir(parents=True)
    (tmp_path / "backend" / "clipper" / "updater.py").write_text("x")
    (tmp_path / "setup.bat").write_text("x")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "settings.json").write_text("{}")
    data = install.write_marker(tmp_path, "v0.5.0")
    assert data["files"] == ["backend/clipper/updater.py", "setup.bat"]
    cur = updater.current_version(tmp_path)
    assert cur["mode"] == "zip" and cur["version"] == "v0.5.0" and cur["exact"]


def test_installer_script_matches_the_app():
    iss = ISS.read_text(encoding="utf-8")
    from clipper import notify

    assert f"AppMutex={install.MUTEX}" in iss
    assert iss.count(f'AppUserModelID: "{notify.APP_ID}"') == 2
    assert f"--python {install.PYTHON}" in iss
    assert "-m clipper.install setup" in iss and "-m clipper.install remove-data" in iss
    assert "PrivilegesRequired=lowest" in iss
    for kind in ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "UV_PYTHON_PREFERENCE"):
        assert kind in iss and kind in Path(install.__file__).read_text(encoding="utf-8")
    # setiap pesan khusus ada dalam dua bahasa
    names = re.findall(r"^(en|id)\.(\w+)=", iss, flags=re.M)
    en = {n for lang, n in names if lang == "en"}
    assert en and en == {n for lang, n in names if lang == "id"}
    assert (REPO / "installer" / "Indonesian.isl").exists()


def test_installer_child_processes_may_follow_uv_python_junction():
    """#104: Inno 6.7+ RedirectionGuard (bawaan yes) terwarisi ke Exec saat PrivilegesRequired=lowest;
    uv lalu gagal melewati junction cpython-3.12-... (os error 448) di Windows 11 baru."""
    iss = ISS.read_text(encoding="utf-8")
    assert re.search(r"^RedirectionGuard=no\s*$", iss, flags=re.M)


def _pascal_block(iss: str, header: str) -> str:
    """Isi satu procedure/function [Code] dari baris judulnya sampai 'end;' di kolom pertama."""
    start = iss.index(header)
    return iss[start:iss.index("\nend;", start)]


def test_uninstall_asks_about_data_after_windows_confirmation():
    """#108: InitializeUninstall datang sebelum konfirmasi "Are you sure ... remove"; pertanyaan data
    harus menunggu sampai langkah usUninstall (sesudah konfirmasi, sebelum file dihapus)."""
    iss = ISS.read_text(encoding="utf-8")
    assert "function InitializeUninstall" not in iss or "AskDeleteData" not in _pascal_block(
        iss, "function InitializeUninstall")
    step = _pascal_block(iss, "procedure CurUninstallStepChanged")
    ask = step.index("AskAboutData()")
    assert "CurUninstallStep = usUninstall" in step[:ask]
    assert ask < step.index("remove-data")
    assert "AskDeleteData" in _pascal_block(iss, "procedure AskAboutData")


def test_finish_page_after_cancel_does_not_blame_the_internet():
    """#108: Batal di langkah library bukan masalah internet."""
    iss = ISS.read_text(encoding="utf-8")
    msgs = dict(re.findall(r"^(\w\w\.\w+)=(.*)$", iss, flags=re.M))
    for lang, word in (("en", "internet"), ("id", "internet")):
        assert word in msgs[f"{lang}.NotFinished"]
        assert word not in msgs[f"{lang}.NotFinishedCancelled"]
    page = _pascal_block(iss, "procedure CurPageChanged")
    assert "LibsCancelled" in page and "NotFinishedCancelled" in page
    assert "LibsCancelled := True" in _pascal_block(iss, "procedure InstallLibraries")


def test_wizard_restores_itself_when_it_opens_minimized():
    """#108: setelah SmartScreen wizard bisa terbuka minimize; pulihkan sebentar saat baru terbuka."""
    iss = ISS.read_text(encoding="utf-8")
    init = _pascal_block(iss, "procedure InitializeWizard")
    assert "CreateCallback(@RestoreWizard)" in init
    restore = _pascal_block(iss, "procedure RestoreWizard")
    assert "WIN_SW_RESTORE" in restore and "WinKillTimer" in restore


def test_hold_mutex_never_fails():
    install.hold_mutex()
    install.hold_mutex()


def test_shortcut_bat_is_crlf():
    raw = (REPO / "buat-shortcut.bat").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    assert b"-m clipper.install shortcut" in raw


def test_main_marker_command(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("x")
    assert install.main(["marker", "--root", str(tmp_path), "--tag", "v1.2.3"]) == 0
    assert "1 file, versi v1.2.3" in capsys.readouterr().out


def test_module_runs_as_script_without_app_libraries(tmp_path):
    """`python -I -c import clipper.install` tidak boleh memuat pydantic/numpy (dipakai sebelum library ada)."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import clipper.install, clipper.updater;"
            "bad = [m for m in ('pydantic', 'numpy', 'fastapi') if m in sys.modules]; print(bad); sys.exit(bool(bad))")
    r = subprocess.run([__import__("sys").executable, "-I", "-c", code, str(REPO / "backend")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_updater_imports_every_app_module_up_front():
    """Kembali ke versi lama: file app sudah diganti sebelum `uv sync`, jadi pembaru tidak boleh memuat modul
    clipper di dalam fungsi (v0.5.0-beta.1 gagal kembali ke v0.4.0: No module named 'clipper.install')."""
    import ast

    tree = ast.parse(Path(updater.__file__).read_text(encoding="utf-8"))
    late = [f"baris {node.lineno}" for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
            for node in ast.walk(fn) if isinstance(node, ast.ImportFrom) and node.level > 0]
    assert late == []


def test_library_sync_works_after_the_files_went_back_to_an_older_version(tmp_path, monkeypatch):
    import builtins

    (tmp_path / "backend").mkdir()
    real_import = builtins.__import__

    def old_version_on_disk(name, globals=None, locals=None, fromlist=(), level=0):
        if level > 0 or name.startswith("clipper"):
            raise ModuleNotFoundError(f"No module named {name!r}")
        return real_import(name, globals, locals, fromlist, level)

    class FakeProc:
        returncode = 0
        stdout = io.StringIO("")

        def __init__(self, cmd, **kw):
            pass

        def poll(self):
            return 0

    monkeypatch.setattr(updater.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(builtins, "__import__", old_version_on_disk)
    updater.uv_exe()  # tidak boleh mengimpor modul clipper
    monkeypatch.setattr(updater, "uv_exe", lambda: "uv")
    updater.sync_libraries(tmp_path)
