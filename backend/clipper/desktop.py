"""Jendela app sendiri (issue #86, bagian 1 dari #43): `clipper app`, dijalankan dengan `pythonw`.

Satu proses memegang server web app (uvicorn di thread latar, port 8765, hanya 127.0.0.1) dan satu jendela
pywebview (WebView2 bawaan Windows) yang memuat UI React yang sama. Tanpa jendela konsol, tanpa Edge.

- Membuka app saat sudah berjalan = jendela yang ada dimunculkan (`POST /api/window/show`).
- Menutup jendela saat antrian masih bekerja: UI menampilkan pertanyaan (event `clipper-close-request`):
  lanjut di latar (jendela disembunyikan, ikon di tray), hentikan & tutup, atau batal.
- Update satu klik: `request_exit` menutup jendela, proses keluar dengan `EXIT_FOR_UPDATE`, pembaru membuka
  jendela app lagi (`updater.restart_app`).
- WebView2 atau pywebview tidak ada: jatuh ke cara lama (`buka-clipper.bat konsol` = server + Edge `--app`).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import notify

log = logging.getLogger("clipper.desktop")

PORT = 8765
ICON_ICO = Path(__file__).parent / "assets" / "app-icon.ico"
ICON_PNG = notify.ICON
TITLE = notify.APP_NAME
CLOSE_EVENT = "clipper-close-request"  # didengar UI (CloseAsk di App.tsx)
QUIT_WAIT = 15.0  # detik menunggu pekerjaan yang dibatalkan berhenti sebelum app ditutup
EXIT_DEADLINE = 6.0  # #119: detik setelah Update/pindah data; proses yang belum keluar dihentikan paksa
WEBVIEW2_KEY = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"  # Microsoft Edge WebView2 Runtime

CREATE_NO_WINDOW = 0x08000000
_OWN_CONSOLE = 0x00000008 | 0x00000010 | CREATE_NO_WINDOW  # DETACHED_PROCESS, CREATE_NEW_CONSOLE


# --- tanpa konsol --------------------------------------------------------------------------------------
def hide_child_consoles() -> None:
    """Di bawah `pythonw` proses ini tidak punya konsol, jadi tiap FFmpeg/Node/git yang dijalankan akan
    membuka jendela konsol sendiri yang berkedip. Tambahkan CREATE_NO_WINDOW pada setiap proses anak yang
    tidak meminta konsol sendiri (pembaru tetap boleh membuka jendela konsolnya)."""
    if sys.platform != "win32" or getattr(subprocess.Popen, "_clipper_no_window", False):
        return
    original = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        if not flags & _OWN_CONSOLE:
            kwargs["creationflags"] = flags | CREATE_NO_WINDOW
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    subprocess.Popen._clipper_no_window = True


def quiet_streams() -> None:
    """`pythonw`: sys.stdout/stderr = None; pustaka yang menulis ke sana (progres, tqdm) tidak boleh gagal.
    Log harian (`data/logs`) tetap mencatat semuanya."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def set_app_id() -> None:
    """Ikon taskbar sendiri (bukan ikon Python) dan dikelompokkan dengan notifikasi app."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(notify.APP_ID)
        except Exception:  # noqa: BLE001
            log.warning("AppUserModelID tidak bisa dipasang", exc_info=True)


def webview2_available() -> bool:
    """WebView2 Runtime terpasang (bawaan Windows 11; Windows 10 biasanya sudah lewat Edge)."""
    if sys.platform != "win32":
        return False
    import winreg

    paths = [(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}"),
             (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}"),
             (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}")]
    for root, path in paths:
        try:
            with winreg.OpenKey(root, path) as key:
                version, _ = winreg.QueryValueEx(key, "pv")
                if version and str(version) != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


def can_open_window() -> str:
    """'' = jendela app bisa dibuka; selain itu alasan (untuk log) kenapa jatuh ke cara lama."""
    try:
        import webview  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return f"pywebview tidak bisa dimuat: {e}"
    if not webview2_available():
        return "WebView2 Runtime tidak ditemukan"
    return ""


# --- server yang sudah berjalan -----------------------------------------------------------------------
def running_server(port: int = PORT) -> dict | None:
    """Jawaban /api/health dari Clipper Hebat yang sudah berjalan di port ini, atau None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            info = json.loads(r.read().decode("utf-8"))
            return info if isinstance(info, dict) else None
    except Exception:  # noqa: BLE001
        return None


def ask_show(port: int = PORT) -> bool:
    if sys.platform == "win32":  # proses ini dibuka pengguna: izinkan app yang berjalan maju ke depan
        try:
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except Exception:  # noqa: BLE001
            pass
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/window/show", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5):
            return True
    except Exception:  # noqa: BLE001
        return False


# --- jendela ------------------------------------------------------------------------------------------
TRAY_TEXT = {
    "id": {"open": "Buka Clipper Hebat", "quit": "Keluar", "tip": "Clipper Hebat (berjalan di latar)"},
    "en": {"open": "Open Clipper Hebat", "quit": "Quit", "tip": "Clipper Hebat (running in the background)"},
}


class WindowControl:
    """Menghubungkan jendela pywebview, ikon tray dan antrian. Disimpan di `app.state.window`; dipakai oleh
    endpoint /api/window/* dan oleh event `closing` jendela. `window` dan `tray_factory` diganti di tes."""

    def __init__(self, jobs, lang: Callable[[], str] = lambda: "id",
                 tray_factory: Callable[["WindowControl"], Any] | None = None):
        self.jobs = jobs
        self.lang = lang
        self.window = None
        self.tray = None
        self.tray_factory = tray_factory or make_tray
        self.allow_close = False
        self.updating = False
        self.hard_exit: Callable[[int], Any] = os._exit  # tes menggantinya
        self.hidden = False
        self.hwnd = 0  # pegangan jendela Windows (diisi saat jendela tampil), untuk memunculkannya ke depan
        self.lock = threading.RLock()

    # --- keadaan ------------------------------------------------------------------------------------
    def busy(self) -> int:
        return sum(1 for j in self.jobs.snapshot() if j["status"] in ("queued", "running"))

    # --- event jendela ------------------------------------------------------------------------------
    def on_closing(self) -> bool | None:
        """Dipanggil di thread UI saat jendela akan ditutup. False = batalkan penutupan."""
        if self.allow_close or not self.busy():
            self.allow_close = True
            return None
        # jangan menunggu JavaScript di thread UI (macet): minta UI bertanya dari thread lain
        threading.Thread(target=self.ask_close, daemon=True).start()
        return False

    def ask_close(self) -> None:
        if self.window is None:
            return
        try:
            self.window.evaluate_js(f"window.dispatchEvent(new CustomEvent('{CLOSE_EVENT}'))")
        except Exception:  # noqa: BLE001
            log.warning("pertanyaan tutup tidak bisa ditampilkan", exc_info=True)

    # --- tindakan (dari UI, tray, atau server) -----------------------------------------------------
    def show(self) -> None:
        with self.lock:
            self._stop_tray()
            self.hidden = False
        if self.window is not None:
            self.window.show()
            self._to_front()

    def on_shown(self) -> None:
        try:
            self.hwnd = int(self.window.native.Handle.ToInt64())
        except Exception:  # noqa: BLE001
            self.hwnd = 0

    def _to_front(self) -> None:
        """Kembalikan dari minimize ke keadaan sebelumnya (mis. tetap maximize) dan bawa ke depan."""
        if not self.hwnd or sys.platform != "win32":
            return
        import ctypes

        user32 = ctypes.windll.user32
        if user32.IsIconic(self.hwnd):
            user32.ShowWindow(self.hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(self.hwnd)

    def hide(self) -> None:
        """Lanjut di latar: jendela disembunyikan, ikon di tray untuk membuka lagi atau keluar."""
        with self.lock:
            if self.window is not None:
                self.window.hide()
            self.hidden = True
            if self.tray is None:
                try:
                    self.tray = self.tray_factory(self)
                except Exception:  # noqa: BLE001 - tanpa tray jendela tidak boleh hilang selamanya
                    log.warning("ikon tray gagal dibuat; jendela dimunculkan lagi", exc_info=True)
                    self.hidden = False
                    if self.window is not None:
                        self.window.show()

    def tray_quit(self) -> None:
        """Keluar dari ikon tray: kalau masih ada pekerjaan, tunjukkan jendela dan tanyakan dulu."""
        if self.busy():
            self.show()
            self.ask_close()
        else:
            self.quit()

    def quit(self, stop_jobs: bool = True, wait: float = QUIT_WAIT) -> None:
        """Hentikan & tutup: batalkan semua pekerjaan (yang berjalan diberi waktu berhenti), lalu tutup."""
        if stop_jobs:
            for j in self.jobs.snapshot():
                if j["status"] in ("queued", "running"):
                    self.jobs.cancel(j["id"])
            end = time.time() + wait
            while time.time() < end and any(j["status"] == "running" for j in self.jobs.snapshot()):
                time.sleep(0.2)
        self.close_now()

    def request_exit(self) -> None:
        """Tombol Update app / pindah data: tutup app, pembaru di jendela lain mengambil alih lalu membuka
        app lagi. Pembaru menunggu proses ini berhenti, jadi proses dihentikan paksa bila masih hidup
        `EXIT_DEADLINE` detik kemudian (#119: video/musik yang diputar di halaman, sisa thread, server yang
        menunggu koneksi, atau jendela yang lambat ditutup pernah membuat pembaru menunggu +-1 menit)."""
        self.updating = True
        threading.Thread(target=self._force_exit, args=(EXIT_DEADLINE,), name="clipper-exit-deadline",
                         daemon=True).start()
        self.close_now()

    def _force_exit(self, after: float) -> None:
        time.sleep(after)
        from .updater import EXIT_FOR_UPDATE

        log.warning("app belum berhenti %.0f dtk setelah diminta keluar untuk update; dihentikan paksa", after)
        logging.shutdown()  # tulis log harian sebelum proses berhenti
        self.hard_exit(EXIT_FOR_UPDATE)

    def close_now(self) -> None:
        with self.lock:
            self.allow_close = True
            self._stop_tray()
        if self.window is not None:
            self.window.destroy()

    def _stop_tray(self) -> None:
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:  # noqa: BLE001
                pass
            self.tray = None


def make_tray(control: WindowControl):
    """Ikon di tray (pojok kanan bawah) selama app berjalan di latar. Klik dua kali = buka."""
    import pystray
    from PIL import Image

    text = TRAY_TEXT.get(control.lang(), TRAY_TEXT["id"])
    menu = pystray.Menu(
        pystray.MenuItem(text["open"], lambda: control.show(), default=True),
        pystray.MenuItem(text["quit"], lambda: threading.Thread(target=control.tray_quit, daemon=True).start()),
    )
    icon = pystray.Icon(notify.APP_ID, Image.open(ICON_PNG), text["tip"], menu)
    icon.run_detached()
    return icon


# --- menjalankan --------------------------------------------------------------------------------------
def fallback(root: Path) -> None:
    """Cara lama: jendela konsol server + Edge `--app` (buka-clipper.bat konsol)."""
    bat = root / "buka-clipper.bat"
    subprocess.Popen(["cmd.exe", "/c", str(bat), "konsol"], cwd=root, creationflags=0x00000010)


def message_box(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)


def run(port: int = PORT, root: Path | None = None) -> int:
    """`clipper app`. Kembalian = kode keluar proses (EXIT_FOR_UPDATE saat app diperbarui)."""
    from . import updater

    root = root or updater.APP_ROOT
    quiet_streams()
    hide_child_consoles()

    info = running_server(port)
    if info is not None:  # sudah berjalan
        if info.get("window") and ask_show(port):
            return 0
        if not can_open_window():  # server lama (buka-clipper.bat konsol): buka jendela app saja
            return open_client_window(port, Path(info.get("data_dir") or root / "data"))
        os.startfile(f"http://127.0.0.1:{port}/")  # noqa: S606
        return 0

    from .datalocation import missing_text

    if missing_text(root):  # data dipindah ke drive yang sekarang tidak ada (issue #88)
        message_box(missing_text(root))
        return 1

    reason = can_open_window()
    if reason:
        log.warning("jendela app tidak bisa dibuka (%s); memakai cara lama", reason)
        fallback(root)
        return 0

    set_app_id()
    from .install import hold_mutex

    hold_mutex()  # installer/uninstall meminta app ditutup dulu
    import uvicorn

    from .config import Settings
    from .server import create_app

    logging.getLogger("asyncio").addFilter(
        lambda r: not (r.exc_info and isinstance(r.exc_info[1], ConnectionResetError)))
    app = create_app()
    data = app.state.data_dir
    control = WindowControl(app.state.jobs, lang=lambda: notify.ui_lang(Settings.load(data)))
    app.state.window = control
    app.state.request_exit = control.request_exit

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, name="clipper-server", daemon=True)
    thread.start()
    end = time.time() + 60
    while not server.started and thread.is_alive() and time.time() < end:
        time.sleep(0.05)
    if not server.started:
        message_box(f"Clipper Hebat tidak bisa dinyalakan: port {port} sedang dipakai program lain atau "
                    "server gagal mulai. Lihat data\\logs, atau kirim laporan ke Claude.")
        server.should_exit = True
        return 1

    try:
        show_window(control, f"http://127.0.0.1:{port}/", data)
    finally:
        control._stop_tray()
        server.should_exit = True
        thread.join(3 if control.updating else 15)  # pembaru sedang menunggu proses ini berhenti
    return updater.EXIT_FOR_UPDATE if control.updating else 0


def show_window(control: WindowControl, url: str, data_dir: Path) -> None:
    """Buat jendela pywebview dan jalankan loop GUI sampai jendela ditutup (thread utama)."""
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True  # tombol Unduh klip
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    window = webview.create_window(TITLE, url, width=1280, height=820, min_size=(720, 520), maximized=True,
                                   text_select=True, zoomable=True, background_color="#FFFFFF")
    window.events.closing += control.on_closing
    window.events.shown += control.on_shown
    control.window = window
    storage = Path(data_dir) / "webview"  # bahasa, panel yang diciutkan, dll. tetap tersimpan
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(storage), icon=str(ICON_ICO))


def open_client_window(port: int, data_dir: Path) -> int:
    """Server sudah dijalankan cara lama (konsol): cukup buka jendela app untuknya (menutupnya tidak
    menghentikan server; antriannya milik jendela konsol)."""
    set_app_id()
    control = WindowControl(_NoJobs())
    show_window(control, f"http://127.0.0.1:{port}/", data_dir)
    return 0


class _NoJobs:
    def snapshot(self) -> list[dict]:
        return []

    def cancel(self, job_id: str) -> None:
        return None
