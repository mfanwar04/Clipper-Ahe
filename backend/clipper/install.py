"""Pemasangan lewat installer `ClipperHebat-Setup.exe` (issue #91, bagian 3 dari #43).

**Hanya pustaka standar**: `setup` dijalankan oleh installer dengan Python milik uv *sebelum* library app
terpasang, dan `remove-data` oleh uninstaller.

- `pemasangan.json` di folder app = dipasang lewat installer: uv, Python dan cache uv ada di `tools/` (drive
  yang dipilih pengguna, bukan C:), dan `cuda: false` = paket CUDA dilewati (laptop tanpa GPU NVIDIA). Pembaru
  dan update yt-dlp membaca file ini (`uv_env`, `sync_args`), jadi update tidak memasang CUDA diam-diam.
- `setup`: library (`uv sync`), FFmpeg, lalu uji impor. Progres ditulis ke file status yang dibaca halaman
  installer (persen, berjalan, sisa, jam selesai); file `<status>.batal` = pengguna menekan Batal.
- `remove-data`: kirim folder data (juga yang sudah dipindah, lihat `datalocation`) ke Recycle Bin.
- `shortcut`: shortcut Desktop + Start Menu untuk folder app git (`buat-shortcut.bat`).
- `marker`: `.clipper-version.json` awal untuk mode zip pembaru (dipakai GitHub Actions saat membuat installer).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
INSTALL_FILE = "pemasangan.json"
# nvrtc ikut terpasang sebagai dependensi cublas, jadi harus dilewati juga
CUDA_PACKAGES = ("nvidia-cublas-cu12", "nvidia-cudnn-cu12", "nvidia-cuda-nvrtc-cu12")
MUTEX = "ClipperHebatApp"  # AppMutex installer: pasang/uninstall menunggu sampai app ditutup
PYTHON = "3.12"
FFMPEG_URLS = ("https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n8.1-latest-win64-gpl-8.1.zip",
               "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip")
# Ukuran library terpasang (diukur di laptop pemilik: .venv 2,7 GB, paket nvidia 2,0 GB)
LIB_BYTES = {True: 2.8e9, False: 0.8e9}
# bagian progres keseluruhan: library, FFmpeg, uji impor
SHARES = (("lib", 0.0, 0.85), ("ffmpeg", 0.85, 0.97), ("check", 0.97, 1.0))
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_mutex = None


class InstallError(RuntimeError):
    pass


class Cancelled(Exception):
    pass


# --- dipakai app, pembaru dan update yt-dlp ----------------------------------------------------------
def info(root: Path = APP_ROOT) -> dict:
    """Isi pemasangan.json; {} = bukan pemasangan installer (folder git / Download ZIP)."""
    try:
        data = json.loads((Path(root) / INSTALL_FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_info(root: Path, **values) -> None:
    data = {**info(root), **values}
    p = Path(root) / INSTALL_FILE
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def bundled_uv(root: Path = APP_ROOT) -> Path | None:
    p = Path(root) / "tools" / "uv" / ("uv.exe" if sys.platform == "win32" else "uv")
    return p if p.exists() else None


def uv_env(root: Path = APP_ROOT, base: dict | None = None) -> dict:
    """Lingkungan untuk menjalankan uv. Pemasangan installer: cache dan Python di `tools/` folder app."""
    env = dict(os.environ if base is None else base)
    if info(root):
        tools = Path(root) / "tools"
        env["UV_CACHE_DIR"] = str(tools / "uv-cache")
        env["UV_PYTHON_INSTALL_DIR"] = str(tools / "python")
        env["UV_PYTHON_PREFERENCE"] = "only-managed"
    return env


def sync_args(root: Path = APP_ROOT) -> list[str]:
    """Argumen tambahan `uv sync`: tanpa paket CUDA bila pemasangan ini melewatinya."""
    if info(root).get("cuda") is False:
        return [arg for pkg in CUDA_PACKAGES for arg in ("--no-install-package", pkg)]
    return []


def hold_mutex() -> None:
    """Mutex bernama selama app/server berjalan; installer (AppMutex) meminta app ditutup dulu."""
    global _mutex
    if sys.platform != "win32" or _mutex is not None:
        return
    try:
        import ctypes

        _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX)
    except Exception:  # noqa: BLE001 - tanpa mutex app tetap jalan
        _mutex = None


def has_nvidia() -> bool:
    """Ada GPU NVIDIA dengan driver (nvidia-smi bisa membacanya)."""
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        exe = str(p) if p.exists() else None
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "-L"], capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and "GPU" in (r.stdout or "")


# --- progres untuk halaman installer -------------------------------------------------------------------
def fmt_dur(seconds: float) -> str:
    s = max(int(round(seconds)), 0)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def eta_line(frac: float, elapsed: float, lang: str, since: tuple[float, float] | None, now: float) -> str:
    """'~45.2% | berjalan 03:10 | sisa ~04:00 | selesai ~13:15:11' (ASCII, bahasa installer)."""
    en = lang == "en"
    parts = [f"~{frac * 100:.1f}%", f"{'elapsed' if en else 'berjalan'} {fmt_dur(elapsed)}"]
    left = None
    if since is not None:
        t1, f1 = since
        if frac - f1 >= 0.01 and elapsed - t1 >= 5:
            left = (elapsed - t1) * (1 - frac) / (frac - f1)
    if left is None:
        parts.append("remaining: estimating..." if en else "sisa: menghitung...")
    else:
        clock = datetime.fromtimestamp(now + left).strftime("%H:%M:%S")
        parts += [f"{'remaining' if en else 'sisa'} ~{fmt_dur(left)}", f"{'done' if en else 'selesai'} ~{clock}"]
    return " | ".join(parts)


class Status:
    """File status yang dibaca installer: baris 1 persen (0-100), 2 langkah, 3 waktu, 4 keadaan
    (running/done/error/cancelled), 5 dst pesan error. ASCII saja (dibaca kode Pascal Inno)."""

    def __init__(self, path: Path | None, lang: str = "id", clock=time.time):
        self.path, self.lang, self.clock = path, lang, clock
        self.t0 = clock()
        self.frac, self.step = 0.0, ""
        self.since: tuple[float, float] | None = None

    @property
    def cancel_file(self) -> Path | None:
        return self.path.with_name(self.path.name + ".batal") if self.path else None

    def cancelled(self) -> bool:
        return bool(self.cancel_file and self.cancel_file.exists())

    def update(self, frac: float, step: str | None = None) -> None:
        if step is not None:
            self.step = step
        frac = min(max(frac, self.frac), 1.0)  # tidak pernah mundur
        elapsed = self.clock() - self.t0
        if self.since is None and frac > 0.005:
            self.since = (elapsed, frac)
        self.frac = frac
        self._write("running")
        if self.cancelled():
            raise Cancelled()

    def finish(self, state: str, error: str = "") -> None:
        if state == "done":
            self.frac = 1.0
        self._write(state, error)

    def line(self) -> str:
        return eta_line(self.frac, self.clock() - self.t0, self.lang, self.since, self.clock())

    def _write(self, state: str, error: str = "") -> None:
        if not self.path:
            return
        text = "\n".join([f"{self.frac * 100:.1f}", self.step, self.line(), state, *error.splitlines()[-12:]])
        data = text.encode("ascii", "replace")
        tmp = self.path.with_name(self.path.name + ".tmp")
        for _ in range(20):  # installer bisa sedang membaca file ini
            try:
                tmp.write_bytes(data)
                os.replace(tmp, self.path)
                return
            except OSError:
                time.sleep(0.05)


def _t(lang: str, id_text: str, en_text: str) -> str:
    return en_text if lang == "en" else id_text


def dir_size(path: Path) -> int:
    total = 0
    stack = [str(path)]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


# --- langkah pemasangan ------------------------------------------------------------------------------
def _part(status: Status, key: str, frac: float, step: str | None = None) -> None:
    lo, hi = next((a, b) for k, a, b in SHARES if k == key)
    status.update(lo + (hi - lo) * min(max(frac, 0.0), 1.0), step)


def _uv(root: Path) -> str:
    uv = bundled_uv(root) or shutil.which("uv")
    if not uv:
        raise InstallError("uv tidak ditemukan di folder tools\\uv.")
    return str(uv)


def install_libraries(root: Path, status: Status, cuda: bool, log) -> None:
    lang = status.lang
    step = _t(lang, f"Langkah 1/3: memasang Python dan library (+-{LIB_BYTES[cuda] / 1e9:.1f} GB diunduh)",
              f"Step 1/3: installing Python and libraries (+-{LIB_BYTES[cuda] / 1e9:.1f} GB download)")
    env = uv_env(root)
    cache, venv = Path(env["UV_CACHE_DIR"]), root / "backend" / ".venv"

    def size() -> int:
        return dir_size(cache) + dir_size(venv)

    # unduhan masuk cache, lalu di-hard-link ke .venv: total yang tumbuh = +-2x ukuran library
    start = size()
    goal = max(2 * LIB_BYTES[cuda], start + 1)
    cmd = [_uv(root), "sync", "--python", PYTHON, "--no-progress", *sync_args(root)]
    log(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, cwd=root / "backend", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    lines: list[str] = []

    def read() -> None:
        for ln in proc.stdout:
            lines.append(ln)
            log(ln.rstrip())

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    _part(status, "lib", 0.0, step)
    last = 0.0
    try:
        while proc.poll() is None:
            if time.time() - last >= 3:  # menghitung ukuran folder ribuan file: jangan tiap detik
                last = time.time()
                _part(status, "lib", min((size() - start) / (goal - start), 0.97))
            else:
                _part(status, "lib", 0.0)  # tetap menulis waktu berjalan + cek Batal
            time.sleep(1.0)
    except Cancelled:
        proc.kill()
        raise
    reader.join(5)
    if proc.returncode != 0:
        raise InstallError(_t(lang, "Memasang library gagal (periksa internet):\n",
                              "Installing the libraries failed (check the internet connection):\n")
                           + "".join(lines[-12:]).strip())
    _part(status, "lib", 1.0)


def install_ffmpeg(root: Path, status: Status, log, urls=FFMPEG_URLS) -> None:
    lang = status.lang
    tools = root / "tools"
    if (tools / "ffmpeg" / "bin" / "ffmpeg.exe").exists():
        _part(status, "ffmpeg", 1.0)
        return
    step = _t(lang, "Langkah 2/3: mengunduh FFmpeg (+-200 MB)", "Step 2/3: downloading FFmpeg (+-200 MB)")
    _part(status, "ffmpeg", 0.0, step)
    tools.mkdir(parents=True, exist_ok=True)
    archive, tmp = tools / "ffmpeg.zip", tools / "ffmpeg_tmp"
    errors = []
    for url in urls:
        try:
            log(f"unduh {url}")
            _download(url, archive, lambda f: _part(status, "ffmpeg", 0.9 * f))
            break
        except Cancelled:
            archive.unlink(missing_ok=True)
            raise
        except Exception as exc:  # noqa: BLE001 - coba alamat berikutnya
            errors.append(f"{url}: {exc}")
            log(errors[-1])
    else:
        raise InstallError(_t(lang, "Mengunduh FFmpeg gagal (periksa internet):\n",
                              "Downloading FFmpeg failed (check the internet connection):\n") + "\n".join(errors))
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(tmp)
    inner = next((d for d in tmp.iterdir() if (d / "bin" / "ffmpeg.exe").exists()), None)
    if inner is None:
        raise InstallError("Zip FFmpeg tidak berisi bin\\ffmpeg.exe.")
    shutil.rmtree(tools / "ffmpeg", ignore_errors=True)
    shutil.move(str(inner), str(tools / "ffmpeg"))
    shutil.rmtree(tmp, ignore_errors=True)
    archive.unlink(missing_ok=True)
    _part(status, "ffmpeg", 1.0)


def _download(url: str, dest: Path, on_frac) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "ClipperHebat-installer"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            got += len(chunk)
            on_frac(got / total if total else 0.0)


def check_app(root: Path, status: Status, log) -> None:
    lang = status.lang
    _part(status, "check", 0.0, _t(lang, "Langkah 3/3: memeriksa app", "Step 3/3: checking the app"))
    py = root / "backend" / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = root / "backend" / ".venv" / "bin" / "python"
    code = "import clipper.server.app, clipper.desktop, faster_whisper, cv2, mediapipe; print('ok')"
    r = subprocess.run([str(py), "-c", code], cwd=root / "backend", capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600, creationflags=NO_WINDOW)
    log((r.stdout or "") + (r.stderr or ""))
    if r.returncode != 0:
        raise InstallError(_t(lang, "App tidak bisa dimuat setelah dipasang:\n", "The app cannot load after install:\n")
                           + "\n".join((r.stderr or r.stdout).strip().splitlines()[-8:]))
    _part(status, "check", 1.0)


def setup(root: Path, status_path: Path | None, lang: str = "id", cuda: str = "auto") -> int:
    root = Path(root)
    status = Status(status_path, lang)
    if status.cancel_file:
        status.cancel_file.unlink(missing_ok=True)
    log_path = root / "pasang-log.txt"

    def log(text: str) -> None:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(text.rstrip() + "\n")

    log(f"=== pemasangan {datetime.now().isoformat(timespec='seconds')} ===")
    try:
        use_cuda = has_nvidia() if cuda == "auto" else cuda == "yes"
        log(f"GPU NVIDIA: {'ya' if use_cuda else 'tidak'} (cuda={cuda})")
        write_info(root, cuda=use_cuda, installed=datetime.now().isoformat(timespec="seconds"))
        install_libraries(root, status, use_cuda, log)
        install_ffmpeg(root, status, log)
        check_app(root, status, log)
    except Cancelled:
        log("dibatalkan pengguna")
        status.finish("cancelled")
        return 2
    except Exception as exc:  # noqa: BLE001 - semua kegagalan dilaporkan ke halaman installer
        log(f"GAGAL: {exc!r}")
        status.finish("error", str(exc) if isinstance(exc, InstallError) else f"{type(exc).__name__}: {exc}")
        return 1
    log("selesai")
    status.finish("done")
    return 0


# --- uninstall ---------------------------------------------------------------------------------------
def remove_data(root: Path = APP_ROOT) -> int:
    """Kirim folder data ke Recycle Bin (juga bila sudah dipindah ke drive lain) dan hapus penunjuknya."""
    from .datalocation import pointer_file, resolve
    from .project_remove import recycle

    target = resolve(root)
    if target.is_dir():
        recycle(target)
    pointer_file(root).unlink(missing_ok=True)
    return 0


# --- folder app git: shortcut tanpa installer ---------------------------------------------------------
def make_shortcuts(root: Path = APP_ROOT) -> list[str]:
    """Shortcut 'Clipper Hebat' di Desktop dan Start Menu (pythonw -m clipper app)."""
    pythonw = root / "backend" / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        raise InstallError("Aplikasi belum dipasang. Jalankan setup.bat dulu.")
    icon = root / "backend" / "clipper" / "assets" / "app-icon.ico"
    script = (
        "$s = New-Object -ComObject WScript.Shell; $out = @();"
        "foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {"
        " $p = Join-Path $d 'Clipper Hebat.lnk'; $l = $s.CreateShortcut($p);"
        " $l.TargetPath = $env:CH_TARGET; $l.Arguments = '-m clipper app'; $l.WorkingDirectory = $env:CH_ROOT;"
        " $l.IconLocation = $env:CH_ICON; $l.Description = 'Clipper Hebat'; $l.Save(); $out += $p };"
        "$out -join \"`n\"")
    env = {**os.environ, "CH_TARGET": str(pythonw), "CH_ROOT": str(root), "CH_ICON": str(icon)}
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=60)
    if r.returncode != 0:
        raise InstallError("Membuat shortcut gagal:\n" + (r.stderr or r.stdout).strip())
    return [ln for ln in r.stdout.splitlines() if ln.strip()]


# --- dipakai GitHub Actions saat membuat installer -----------------------------------------------------
def write_marker(root: Path, tag: str | None) -> dict:
    """`.clipper-version.json` awal: versi + daftar file app, sama seperti yang ditulis update cara zip."""
    from .updater import MARKER, is_protected

    files = sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file())
    files = [f for f in files if not is_protected(f)]
    data = {"version": tag or None, "files": files, "installed": datetime.now().isoformat(timespec="seconds")}
    (Path(root) / MARKER).write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m clipper.install")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--root", default=str(APP_ROOT))
    s.add_argument("--status")
    s.add_argument("--lang", default="id")
    s.add_argument("--cuda", choices=("auto", "yes", "no"), default="auto")
    r = sub.add_parser("remove-data")
    r.add_argument("--root", default=str(APP_ROOT))
    sub.add_parser("shortcut")
    m = sub.add_parser("marker")
    m.add_argument("--root", required=True)
    m.add_argument("--tag")
    args = ap.parse_args(argv)
    if args.cmd == "setup":
        return setup(Path(args.root), Path(args.status) if args.status else None, args.lang, args.cuda)
    if args.cmd == "remove-data":
        return remove_data(Path(args.root))
    if args.cmd == "marker":
        data = write_marker(Path(args.root), args.tag)
        print(f"{len(data['files'])} file, versi {data['version']}")
        return 0
    try:
        for p in make_shortcuts():
            print("Shortcut dibuat:", p)
    except InstallError as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
