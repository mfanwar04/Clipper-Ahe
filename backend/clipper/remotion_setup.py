"""Pasang mesin subtitle Remotion di laptop ini (satu tombol di Pengaturan > Subtitle).

Langkah (semua di dalam folder app, tidak menyentuh sistem Windows):
1. Node.js: pakai Node di PATH bila ada (versi >= 18); kalau tidak, unduh Node portabel resmi dari
   nodejs.org ke `tools/node` (zip diperiksa dengan SHA-256 dari SHASUMS256.txt nodejs.org).
2. `npm ci` di folder `remotion/` (versi paket terkunci di package-lock.json).
3. `remotion browser ensure`: Chrome headless khusus Remotion (diunduh oleh Remotion).
4. `remotion bundle` -> `remotion/build`, lalu cap versi (`.clipper-stamp`) agar app tahu kapan perlu
   dibundel ulang setelah update app.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from .subtitles.motion import NO_WINDOW, NODE_DIR, REMOTION_DIR, available, bundle_dir, cli_js, node_exe

NODE_VERSION = "v22.12.0"  # LTS; dipakai hanya bila Node belum ada di laptop
NODE_BASE = f"https://nodejs.org/dist/{NODE_VERSION}/"
NODE_ZIP = f"node-{NODE_VERSION}-win-x64.zip"
MIN_NODE_MAJOR = 18
STAMP = ".clipper-stamp"
STEP_TIMEOUT = 1800


class SetupError(RuntimeError):
    pass


def stamp() -> str:
    """Sidik isi proyek Remotion (paket terkunci + kode): berubah = perlu dibundel ulang."""
    h = hashlib.sha256()
    files = [REMOTION_DIR / "package-lock.json", *sorted((REMOTION_DIR / "src").rglob("*"))]
    for f in files:
        if f.is_file():
            h.update(f.relative_to(REMOTION_DIR).as_posix().encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def status() -> dict:
    node = node_exe()
    stamp_file = bundle_dir() / STAMP
    current = stamp_file.read_text(encoding="utf-8").strip() if stamp_file.exists() else ""
    ok = available()
    return {"installed": ok, "node": node, "node_version": node_version(node) if node else None,
            "needs_update": ok and current != stamp(), "project": REMOTION_DIR.exists()}


def node_version(node: str) -> str | None:
    try:
        out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=20,
                             creationflags=NO_WINDOW).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out or None


def _major(version: str | None) -> int:
    try:
        return int((version or "v0").lstrip("v").split(".")[0])
    except ValueError:
        return 0


def _download(url: str, dest: Path, progress: Callable[[float], None] | None = None) -> None:
    """Unduh ke file (tanpa data pengguna). Diganti di tes."""
    req = urllib.request.Request(url, headers={"User-Agent": "ClipperHebat-setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)


def install_node(work: Path, progress: Callable[[float], None]) -> str:
    """Node portabel resmi ke tools/node; mengembalikan jalur node.exe."""
    work.mkdir(parents=True, exist_ok=True)
    sums = work / "SHASUMS256.txt"
    _download(NODE_BASE + "SHASUMS256.txt", sums)
    want = next((ln.split()[0] for ln in sums.read_text(encoding="utf-8").splitlines()
                 if ln.strip().endswith(NODE_ZIP)), None)
    if not want:
        raise SetupError(f"Daftar checksum Node.js tidak memuat {NODE_ZIP}.")
    zpath = work / NODE_ZIP
    _download(NODE_BASE + NODE_ZIP, zpath, progress)
    got = hashlib.sha256(zpath.read_bytes()).hexdigest()
    if got != want:
        raise SetupError("Unduhan Node.js rusak (checksum tidak cocok). Coba lagi.")
    tmp = NODE_DIR.with_name("node-baru")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            if ".." in Path(name).parts:
                raise SetupError("Isi zip Node.js tidak wajar.")
        zf.extractall(tmp)
    inner = next(tmp.iterdir())  # node-v22.x-win-x64/
    shutil.rmtree(NODE_DIR, ignore_errors=True)
    NODE_DIR.parent.mkdir(parents=True, exist_ok=True)
    inner.replace(NODE_DIR)
    shutil.rmtree(tmp, ignore_errors=True)
    zpath.unlink(missing_ok=True)
    return str(NODE_DIR / "node.exe")


def npm_cli(node: str) -> list[str]:
    """Perintah npm untuk Node ini: npm-cli.js bawaan Node portabel, atau npm di PATH."""
    bundled = Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    if bundled.exists():
        return [node, str(bundled)]
    npm = shutil.which("npm")
    if not npm:
        raise SetupError("npm tidak ditemukan bersama Node.js.")
    return [npm]


def _run(cmd: list[str], check: Callable[[], None] | None, label: str) -> None:
    """Jalankan satu langkah; bisa dibatalkan (check melempar) dan dibatasi waktunya."""
    proc = subprocess.Popen(cmd, cwd=REMOTION_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    assert proc.stdout is not None
    tail: list[str] = []
    t0 = time.time()
    try:
        for line in proc.stdout:
            tail = (tail + [line.rstrip()])[-12:]
            if check:
                check()
            if time.time() - t0 > STEP_TIMEOUT:
                raise SetupError(f"{label} terlalu lama (lebih dari 30 menit). Periksa internet, lalu coba lagi.")
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    if proc.wait() != 0:
        raise SetupError(f"{label} gagal:\n" + "\n".join(tail))


def install(progress: Callable, data_dir: Path) -> dict:
    """Pasang/perbarui Remotion. `progress` = Reporter antrian (punya `check`) atau fungsi biasa."""
    from .progress import waiting

    check = getattr(progress, "check", None)
    if not REMOTION_DIR.exists():
        raise SetupError("Folder remotion tidak ada di folder app. Update app dulu.")
    node = node_exe()
    if node is None or _major(node_version(node)) < MIN_NODE_MAJOR:
        progress(0.02, "Mengunduh Node.js")
        node = install_node(data_dir / "remotion-setup", lambda f: progress(0.02 + 0.25 * f, "Mengunduh Node.js"))
    npm = npm_cli(node)
    with waiting(progress.part(0.3, 0.6) if hasattr(progress, "part") else progress,
                 "Memasang paket Remotion", "remotion_npm_s", 1.0, 90.0):
        _run([*npm, "ci", "--no-audit", "--no-fund"], check, "Memasang paket Remotion")
    cli = [node, str(cli_js())]
    with waiting(progress.part(0.6, 0.85) if hasattr(progress, "part") else progress,
                 "Mengunduh browser Remotion", "remotion_browser_s", 1.0, 60.0):
        _run([*cli, "browser", "ensure"], check, "Mengunduh browser Remotion")
    with waiting(progress.part(0.85, 0.99) if hasattr(progress, "part") else progress,
                 "Menyiapkan subtitle Remotion", "remotion_bundle_s", 1.0, 20.0):
        _run([*cli, "bundle", "src/index.ts", "--public-dir", "../backend/clipper/assets/fonts",
              "--out-dir", "build"], check, "Menyiapkan subtitle Remotion")
    (bundle_dir() / STAMP).write_text(stamp(), encoding="utf-8")
    progress(1.0, "Menyiapkan subtitle Remotion")
    return status()
