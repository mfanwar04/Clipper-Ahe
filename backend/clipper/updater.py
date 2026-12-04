"""Update satu klik (issue #25, PLAN.md bagian 12): rilis GitHub, saluran stabil/beta, kembali ke versi lama.

Sumber versi = **rilis GitHub** repo ini (bukan cabang). Rilis bertanda *pre-release* (atau tag `vX.Y.Z-beta.N`)
hanya terlihat di saluran **beta**; saluran **stabil** (bawaan) hanya melihat rilis biasa.

Dua cara pasang, dipilih otomatis:
- **git** (folder hasil `git clone`, mis. laptop pemilik): ambil tag rilis lalu `git checkout <tag>`.
  Ditolak bila ada file app yang diubah tetapi belum di-commit (mode pengembang).
- **zip** (folder hasil "Download ZIP"): unduh zip rilis, timpa file app; file app lama yang tidak ada lagi
  di rilis baru dihapus (daftar file disimpan di `.clipper-version.json`). Semua yang ditimpa/dihapus
  dicadangkan dulu, jadi kegagalan di tengah jalan dikembalikan utuh.
Yang tidak pernah disentuh: `data/` (proyek, pengaturan, kunci API), `tools/`, `backend/.venv/`, `.git/`.
Sebelum memasang, `data/settings.json` dicadangkan ke `data/backups/`. Bila `uv.lock`/`pyproject.toml`
berubah, library dipasang dengan `uv sync --inexact` (paket tambahan seperti pytest tidak dibuang).
Gagal di langkah mana pun = kembali otomatis ke versi sebelumnya.

Alur dari web app: server memanggil `spawn_apply` (jendela konsol baru yang menampilkan langkahnya), lalu
server berhenti dengan kode `EXIT_FOR_UPDATE` (buka-clipper.bat lalu menutup jendelanya). Pembaru menunggu
proses server selesai, memasang, lalu membuka `buka-clipper.bat diam` (server tanpa jendela Edge baru;
jendela app yang masih terbuka memuat ulang sendiri). Dari jendela app (`clipper app`, issue #86) prosesnya
berhenti sendiri dan pembaru membuka jendela app lagi (`--restart-app`). `update-app.bat` memakai modul yang sama (menu teks).

**Hanya pustaka standar Python** (plus `clipper.progress` yang juga standar): modul ini berjalan sementara
`uv sync` mengganti library di `.venv`, jadi tidak boleh memuat pydantic/numpy dll. (file .pyd terkunci).

Semua modul clipper yang dipakai diimpor **di atas** (bukan di dalam fungsi): saat kembali ke versi lama, file
app sudah diganti versi lama sebelum library dipasang, jadi modul yang baru dimuat sesudahnya bisa tidak ada
(v0.5.0-beta.1: "No module named 'clipper.install'" saat kembali ke v0.4.0).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import install as _install  # pustaka standar saja
from .datalocation import resolve  # pustaka standar saja
from .progress import ConsoleProgress, fmt_dur  # pustaka standar saja

REPO = "mfanwar04/Clipper-Ahe"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
ZIP_URL = "https://codeload.github.com/{repo}/zip/refs/tags/{tag}"
APP_ROOT = Path(__file__).resolve().parents[2]
MARKER = ".clipper-version.json"  # versi + daftar file app (hanya cara zip; git-ignored)
PROTECTED = ("data/", "tools/", "backend/.venv/", ".git/", "remotion/node_modules/", "remotion/build/", MARKER,
             "lokasi-data.json",  # lokasi data pilihan pengguna (issue #88)
             "pemasangan.json", "pasang-log.txt")  # dipasang lewat installer (issue #91)
DEP_FILES = ("backend/uv.lock", "backend/pyproject.toml")
EXIT_FOR_UPDATE = 75  # kode keluar server: "sedang diperbarui" (buka-clipper.bat menutup jendelanya)
CHECK_EVERY = 10 * 60  # cek otomatis tiap app dibuka (#42); jeda minimum agar muat ulang halaman tidak
                       # menghabiskan batas API GitHub tanpa login (60 permintaan/jam per IP)
SERVER_PORT = 8765
TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-beta\.?(\d+))?$")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
NEW_CONSOLE = 0x00000010 if sys.platform == "win32" else 0
DETACHED = 0x00000008 if sys.platform == "win32" else 0  # pythonw tanpa konsol, lepas dari pembaru


class UpdateError(Exception):
    """Pesan untuk pengguna (bahasa Indonesia; jendela pembaru dan CLI berbahasa Indonesia)."""


# --- versi -----------------------------------------------------------------------------------------
def parse_version(tag: str | None) -> tuple[int, ...] | None:
    """`v1.2.3` -> (1, 2, 3, 1, 0); `v1.2.3-beta.4` -> (1, 2, 3, 0, 4): beta lebih rendah dari rilisnya."""
    m = TAG_RE.match(tag or "")
    if not m:
        return None
    beta = m.group(4)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if beta is not None else 1, int(beta or 0))


def data_dir_default() -> Path:
    return resolve(APP_ROOT)


# --- git ------------------------------------------------------------------------------------------
def git_exe() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    for p in (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe"):
        if Path(p).exists():
            return p
    return None


def _git(root: Path, *args: str, check: bool = True) -> str:
    exe = git_exe()
    if not exe:
        raise UpdateError("Git tidak ditemukan.")
    r = subprocess.run([exe, "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=NO_WINDOW)
    if check and r.returncode != 0:
        raise UpdateError(f"git {args[0]} gagal: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip() if r.returncode == 0 else ""


def install_mode(root: Path) -> str:
    return "git" if (root / ".git").exists() and git_exe() else "zip"


def read_marker(root: Path) -> dict:
    try:
        return json.loads((root / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def current_version(root: Path = APP_ROOT) -> dict:
    """Versi yang terpasang. `version` = tag rilis (atau tag dasar bila ada commit sesudahnya, `exact` False);
    None = tidak diketahui (mis. Download ZIP dari cabang, belum pernah diperbarui lewat app)."""
    mode = install_mode(root)
    out = {"mode": mode, "version": None, "exact": False, "branch": None, "dirty": False, "commit": None}
    if mode == "zip":
        v = read_marker(root).get("version")
        out.update(version=v, exact=bool(v))
        return out
    exact = _git(root, "describe", "--tags", "--exact-match", "--match", "v*", "HEAD", check=False)
    described = exact or _git(root, "describe", "--tags", "--match", "v*", check=False)
    m = re.match(r"^(.*)-\d+-g[0-9a-f]+$", described or "")
    base = m.group(1) if m and not exact else described
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    out.update(version=base or None, exact=bool(exact), branch=None if branch in ("", "HEAD") else branch,
               commit=_git(root, "rev-parse", "--short", "HEAD", check=False) or None,
               dirty=bool(_git(root, "status", "--porcelain", "--untracked-files=no", check=False)))
    return out


# --- daftar rilis ----------------------------------------------------------------------------------
def _fetch_json(url: str):
    """Satu permintaan ke GitHub (tanpa data pengguna). Diganti di tes (tests/conftest.py)."""
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "ClipperHebat-updater"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_releases() -> list[dict]:
    rows = []
    for r in _fetch_json(RELEASES_URL) or []:
        tag = r.get("tag_name") or ""
        v = parse_version(tag)
        if r.get("draft") or v is None:
            continue
        rows.append({"tag": tag, "name": r.get("name") or tag, "beta": bool(r.get("prerelease")) or v[3] == 0,
                     "notes": (r.get("body") or "").strip()[:4000], "date": (r.get("published_at") or "")[:10]})
    rows.sort(key=lambda x: parse_version(x["tag"]), reverse=True)
    return rows


def _state_path(data_dir: Path) -> Path:
    return data_dir / "update.json"


def load_state(data_dir: Path) -> dict:
    try:
        return json.loads(_state_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(data_dir: Path, state: dict) -> None:
    path = _state_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


_state_lock = threading.Lock()


def refresh(data_dir: Path, force: bool = False) -> dict:
    """Ambil daftar rilis (paling sering tiap CHECK_EVERY kecuali `force`). Offline = daftar terakhir + `check_error`."""
    with _state_lock:
        state = load_state(data_dir)
        if not force and time.time() - float(state.get("checked_ts") or 0) < CHECK_EVERY:
            return state
        try:
            state["releases"] = fetch_releases()
            state["check_error"] = None
        except Exception as e:  # noqa: BLE001 - offline, batas API GitHub, dll.
            state["check_error"] = f"{type(e).__name__}: {e}"[:300]
        state["checked_ts"] = time.time()
        state["checked"] = datetime.now().isoformat(timespec="seconds")
        save_state(data_dir, state)
        return state


def refresh_later(data_dir: Path) -> None:
    """Periksa rilis di belakang layar saat app dibuka (tidak membuat app menunggu internet)."""
    if time.time() - float(load_state(data_dir).get("checked_ts") or 0) < CHECK_EVERY:
        return
    threading.Thread(target=refresh, args=(data_dir,), daemon=True, name="cek-update").start()


def uv_exe() -> str | None:
    bundled = _install.bundled_uv(APP_ROOT)  # pemasangan installer: uv ada di tools/uv
    if bundled:
        return str(bundled)
    found = shutil.which("uv")
    if found:
        return found
    p = Path.home() / ".local" / "bin" / ("uv.exe" if sys.platform == "win32" else "uv")
    return str(p) if p.exists() else None


def status(root: Path, data_dir: Path, channel: str = "stable", refresh_now: bool = False,
           auto: bool = False) -> dict:
    """Semua yang dibutuhkan halaman Pengaturan > Update. `auto` = app baru dibuka: periksa GitHub bila
    pemeriksaan terakhir lebih lama dari CHECK_EVERY (offline = diam, pakai daftar terakhir)."""
    state = refresh(data_dir, force=True) if refresh_now else refresh(data_dir) if auto else load_state(data_dir)
    cur = current_version(root)
    cv = parse_version(cur["version"])
    releases = [r for r in state.get("releases") or [] if channel == "beta" or not r["beta"]]
    for r in releases:
        v = parse_version(r["tag"])
        r["installed"] = r["tag"] == cur["version"] and cur["exact"]
        r["newer"] = cv is None or v > cv
    latest = releases[0] if releases else None
    update = latest if latest and latest["newer"] and not latest["installed"] else None
    history = state.get("history") or []
    previous = None
    for h in reversed(history):  # versi sebelum update terakhir yang berhasil
        older = parse_version(h.get("from")) and (cv is None or parse_version(h["from"]) < cv)
        if h.get("ok") and h.get("to") == cur["version"] and older:  # bukan versi lebih baru (itu "update")
            previous = next((r for r in state.get("releases") or [] if r["tag"] == h["from"]),
                            {"tag": h["from"], "name": h["from"], "beta": parse_version(h["from"])[3] == 0,
                             "notes": "", "date": ""})
            break
    if previous is None and cv is not None:  # rilis tepat di bawah versi sekarang (atau tag dasarnya sendiri)
        previous = next((r for r in releases if parse_version(r["tag"]) < cv
                         or (not cur["exact"] and r["tag"] == cur["version"])), None)
    blocked = []
    if cur["mode"] == "git" and cur["dirty"]:
        blocked.append("dirty")
    if not uv_exe():
        blocked.append("no_uv")
    notified = state.get("notified") or []
    return {"current": cur, "channel": channel, "releases": releases, "update": update, "previous": previous,
            "notify": bool(update) and update["tag"] not in notified,  # pemberitahuan sekali per versi
            "checked": state.get("checked"), "check_error": state.get("check_error"), "blocked": blocked,
            "last": history[-1] if history else None}


def mark_notified(data_dir: Path, tag: str) -> None:
    """Pemberitahuan "versi baru" untuk `tag` sudah ditampilkan: jangan tampilkan lagi."""
    with _state_lock:
        state = load_state(data_dir)
        state["notified"] = [*(t for t in state.get("notified") or [] if t != tag), tag][-20:]
        save_state(data_dir, state)


def known_release(data_dir: Path, tag: str) -> dict | None:
    return next((r for r in load_state(data_dir).get("releases") or [] if r["tag"] == tag), None)


# --- memasang ----------------------------------------------------------------------------------------
def deps_fingerprint(root: Path) -> str:
    h = hashlib.sha256()
    for rel in DEP_FILES:
        p = root / rel
        h.update(rel.encode())
        h.update(p.read_bytes() if p.exists() else b"-")
    return h.hexdigest()


def is_protected(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    return any(rel == p.rstrip("/") or rel.startswith(p) for p in PROTECTED)


def install_git(root: Path, tag: str) -> dict:
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    prev = branch if branch != "HEAD" else _git(root, "rev-parse", "HEAD")
    try:
        _git(root, "fetch", "--no-tags", "origin", f"+refs/tags/{tag}:refs/tags/{tag}")
    except UpdateError:
        if not _git(root, "rev-parse", "-q", "--verify", f"refs/tags/{tag}", check=False):
            raise  # offline dan tag belum pernah diambil
    _git(root, "checkout", "--quiet", tag)
    return {"mode": "git", "prev": prev}


def _download(url: str, dest: Path, progress=None) -> None:
    """Unduh ke file. Diganti di tes."""
    req = urllib.request.Request(url, headers={"User-Agent": "ClipperHebat-updater"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while chunk := r.read(256 * 1024):
            f.write(chunk)
            got += len(chunk)
            if progress:
                progress(got / total if total else None, "unduh rilis")


def install_zip(root: Path, tag: str, data_dir: Path, progress=None) -> dict:
    work = data_dir / "update"
    shutil.rmtree(work, ignore_errors=True)
    (work / "backup").mkdir(parents=True)
    archive = work / "release.zip"
    _download(ZIP_URL.format(repo=REPO, tag=tag), archive, progress)
    if progress:
        progress(1.0, "unduh rilis")
    with zipfile.ZipFile(archive) as zf:
        entries = {}
        for info in zf.infolist():
            parts = info.filename.replace("\\", "/").split("/", 1)
            if info.is_dir() or len(parts) < 2 or not parts[1]:
                continue
            rel = parts[1]
            if rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
                raise UpdateError(f"Isi zip rilis tidak wajar: {info.filename}")
            if not is_protected(rel):
                entries[rel] = info
        if "backend/clipper/updater.py" not in entries:
            raise UpdateError("Zip rilis tidak berisi Clipper Hebat yang lengkap.")
        old = read_marker(root)
        undo = {"mode": "zip", "backup": str(work / "backup"), "created": [], "replaced": [],
                "marker": (root / MARKER).read_bytes() if (root / MARKER).exists() else None}
        try:
            for rel, info in sorted(entries.items()):
                dest = root / rel
                if dest.exists():
                    _backup(root, rel, work / "backup")
                    undo["replaced"].append(rel)
                else:
                    undo["created"].append(rel)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(info))
            for rel in old.get("files") or []:  # file app lama yang tidak ada lagi di rilis ini
                if rel not in entries and not is_protected(rel) and (root / rel).is_file():
                    _backup(root, rel, work / "backup")
                    undo["replaced"].append(rel)
                    (root / rel).unlink()
            (root / MARKER).write_text(json.dumps({"version": tag, "files": sorted(entries),
                                                   "installed": datetime.now().isoformat(timespec="seconds")},
                                                  indent=1), encoding="utf-8")
        except Exception:
            undo_install(root, undo)
            raise
    return undo


def _backup(root: Path, rel: str, backup: Path) -> None:
    dest = backup / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / rel, dest)


def undo_install(root: Path, undo: dict) -> None:
    if undo["mode"] == "git":
        _git(root, "checkout", "--quiet", undo["prev"])
        return
    for rel in undo["created"]:
        (root / rel).unlink(missing_ok=True)
    for rel in undo["replaced"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(undo["backup"]) / rel, root / rel)
    if undo["marker"] is None:
        (root / MARKER).unlink(missing_ok=True)
    else:
        (root / MARKER).write_bytes(undo["marker"])


def sync_libraries(root: Path, progress=None, expected: float = 120.0) -> None:
    """`uv sync --inexact` di backend; persen perkiraan dari durasi sebelumnya (keluaran uv disimpan)."""
    uv = uv_exe()
    if not uv:
        raise UpdateError("uv tidak ditemukan. Jalankan setup.bat sekali.")
    t0 = time.time()

    # pemasangan installer: cache/Python uv di tools/, dan paket CUDA tetap dilewati bila tidak ada GPU NVIDIA
    proc = subprocess.Popen([uv, "sync", "--inexact", *_install.sync_args(root)], cwd=root / "backend",
                            env=_install.uv_env(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    lines: list[str] = []
    reader = threading.Thread(target=lambda: lines.extend(proc.stdout), daemon=True)
    reader.start()
    while proc.poll() is None:
        if progress:
            progress.approximate(min((time.time() - t0) / expected, 0.95), "pasang library")
        time.sleep(1.0)
    reader.join(5)
    if proc.returncode != 0:
        if progress:
            progress.done()
        raise UpdateError("Memasang library gagal:\n" + "".join(lines[-15:]).strip())
    if progress:
        progress(1.0, "pasang library")


def backup_settings(data_dir: Path, tag: str) -> Path | None:
    src = data_dir / "settings.json"
    if not src.exists():
        return None
    dest = data_dir / "backups" / f"settings-sebelum-{tag}-{datetime.now():%Y%m%d-%H%M%S}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def record(data_dir: Path, entry: dict) -> None:
    with _state_lock:
        state = load_state(data_dir)
        state["history"] = (state.get("history") or [])[-19:] + [entry]
        save_state(data_dir, state)


def apply(root: Path, data_dir: Path, tag: str, progress=None, log=print) -> dict:
    """Pasang rilis `tag`. Gagal = versi lama dikembalikan, lalu UpdateError. Hasil dicatat di update.json."""
    if parse_version(tag) is None:
        raise UpdateError(f"Nama versi tidak dikenal: {tag}")
    cur = current_version(root)
    if cur["mode"] == "git" and cur["dirty"]:
        raise UpdateError("Ada file app yang diubah tetapi belum di-commit (mode pengembang). Update dibatalkan.")
    entry = {"from": cur["version"], "to": tag, "mode": cur["mode"], "ok": False, "error": None,
             "time": datetime.now().isoformat(timespec="seconds"), "libraries": False}
    before = deps_fingerprint(root)
    try:
        saved = backup_settings(data_dir, tag)
        if saved:
            log(f"  Pengaturan dicadangkan: {saved}")
        log(f"  Memasang {tag} ({'git' if cur['mode'] == 'git' else 'zip rilis'})...")
        undo = install_git(root, tag) if cur["mode"] == "git" else install_zip(root, tag, data_dir, progress)
        try:
            if deps_fingerprint(root) != before or not (root / "backend" / ".venv").exists():
                entry["libraries"] = True
                log("  Library berubah: memasang library baru (bisa beberapa menit)...")
                sync_libraries(root, progress, _expected_sync(data_dir))
        except Exception:
            log("  Gagal. Mengembalikan versi sebelumnya...")
            undo_install(root, undo)
            if entry["libraries"]:
                try:
                    sync_libraries(root, progress, _expected_sync(data_dir))
                except Exception as e2:  # noqa: BLE001
                    log(f"  Library versi lama juga gagal dipasang ulang: {e2}")
            raise
        entry["ok"] = True
    except Exception as e:
        entry["error"] = str(e)[:1000] if isinstance(e, UpdateError) else f"{type(e).__name__}: {e}"[:1000]
        record(data_dir, entry)
        raise UpdateError(entry["error"]) from e
    record(data_dir, entry)
    return entry


def _expected_sync(data_dir: Path) -> float:
    return float(load_state(data_dir).get("sync_seconds") or 120.0)


# --- dari web app ----------------------------------------------------------------------------------
def venv_python(root: Path) -> str:
    p = root / "backend" / ".venv" / "Scripts" / "python.exe"
    return str(p) if p.exists() else sys.executable


def spawn_apply(root: Path, data_dir: Path, tag: str, wait_pid: int, app_window: bool = False) -> None:
    """Jalankan pembaru di jendela konsol baru (tetap hidup setelah server berhenti).
    `app_window` = app dibuka di jendela app sendiri: buka jendela itu lagi setelah selesai."""
    subprocess.Popen([venv_python(root), "-m", "clipper.updater", "apply", tag, "--data-dir", str(data_dir),
                      "--wait-pid", str(wait_pid), "--restart-app" if app_window else "--restart"],
                     cwd=root, creationflags=NEW_CONSOLE)


def wait_for_exit(pid: int, timeout: float = 60.0, report: Callable[[float], None] | None = None) -> bool:
    """Tunggu proses `pid` berhenti, paling lama `timeout` detik. `report(detik_berjalan)` dipanggil tiap
    detik selama menunggu. Kembalian = proses sudah berhenti (False = waktu habis, lanjut saja)."""
    start = time.time()
    gone = True
    if sys.platform == "win32":
        import ctypes

        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            try:
                while k32.WaitForSingleObject(handle, 1000) != 0:  # 0 = WAIT_OBJECT_0 (proses selesai)
                    if time.time() - start >= timeout:
                        gone = False
                        break
                    if report:
                        report(time.time() - start)
            finally:
                k32.CloseHandle(handle)
    else:
        while True:
            try:
                os.kill(pid, 0)
            except OSError:
                break
            if time.time() - start >= timeout:
                gone = False
                break
            if report:
                report(time.time() - start)
            time.sleep(1.0)
    time.sleep(2.0)  # buka-clipper.bat membaca baris "keluar" sebelum file .bat ditimpa
    return gone


def wait_for_app(pid: int, timeout: float = 60.0) -> bool:
    """Seperti `wait_for_exit`, dengan baris progres di konsol (waktu berjalan + batas, ASCII)."""
    print("  Menunggu app berhenti...", end="", flush=True)

    def report(elapsed: float) -> None:
        print(f"\r  Menunggu app berhenti... {elapsed:3.0f} dtk (paling lama {timeout:.0f} dtk)", end="", flush=True)

    gone = wait_for_exit(pid, timeout, report)
    print("\r  " + ("App sudah berhenti." if gone else
                    f"App belum berhenti setelah {timeout:.0f} dtk; pemasangan tetap dilanjutkan.") + " " * 30)
    return gone


def server_running(port: int = SERVER_PORT) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2):
            return True
    except Exception:  # noqa: BLE001
        return False


def restart_app(root: Path, window: bool = False) -> None:
    """Buka app lagi setelah update. `window` = jendela app sendiri (pythonw, tanpa konsol); versi yang
    terpasang belum punya jendela app (kembali ke versi lama) = buka-clipper.bat biasa (server + Edge)."""
    pythonw = root / "backend" / ".venv" / "Scripts" / "pythonw.exe"
    if window and pythonw.exists() and (root / "backend" / "clipper" / "desktop.py").exists():
        subprocess.Popen([str(pythonw), "-m", "clipper", "app"], cwd=root, creationflags=DETACHED)
        return
    args = [] if window else ["diam"]  # "diam" = jendela Edge lama yang masih terbuka memuat ulang sendiri
    subprocess.Popen(["cmd.exe", "/c", str(root / "buka-clipper.bat"), *args], cwd=root,
                     creationflags=NEW_CONSOLE)


# --- CLI ---------------------------------------------------------------------------------------------
def _channel(data_dir: Path) -> str:
    try:
        raw = json.loads((data_dir / "settings.json").read_text(encoding="utf-8"))
        return "beta" if (raw.get("update") or {}).get("channel") == "beta" else "stable"
    except (OSError, ValueError, AttributeError):
        return "stable"


def _run_apply(root: Path, data_dir: Path, tag: str) -> bool:
    prog = ConsoleProgress()
    t0 = time.time()
    try:
        entry = apply(root, data_dir, tag, prog)
    except UpdateError as e:
        prog.done()
        print(f"\nUPDATE GAGAL: {e}\nApp tetap di versi sebelumnya. Foto layar ini dan kirim ke Claude.")
        return False
    prog.done()
    if entry["libraries"]:
        state = load_state(data_dir)
        state["sync_seconds"] = round(time.time() - t0, 1)
        save_state(data_dir, state)
    print(f"\nSELESAI: Clipper Hebat kini versi {tag} (total {fmt_dur(time.time() - t0)}).")
    return True


def _title(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetConsoleTitleW(text)


def cmd_apply(args) -> int:
    root, data_dir = APP_ROOT, Path(args.data_dir) if args.data_dir else data_dir_default()
    _title(f"Clipper Hebat - memperbarui ke {args.tag}")
    print(f"Clipper Hebat: memasang versi {args.tag}. Jangan tutup jendela ini.\n")
    if args.wait_pid:
        wait_for_app(args.wait_pid)
    ok = _run_apply(root, data_dir, args.tag)
    if args.restart or args.restart_app:
        print("Membuka Clipper Hebat lagi...")
        restart_app(root, window=args.restart_app)
    if not ok:
        input("\nTekan Enter untuk menutup jendela ini.")
    else:
        time.sleep(3)
    return 0 if ok else 1


def cmd_menu(args) -> int:
    """update-app.bat: menu teks (juga jalan keluar bila web app versi baru bermasalah)."""
    root, data_dir = APP_ROOT, Path(args.data_dir) if args.data_dir else data_dir_default()
    _title("Perbarui Clipper Hebat")
    channel = _channel(data_dir)
    print("Memeriksa versi terbaru di GitHub (data, video, pengaturan, dan kunci API tidak disentuh)...\n")
    st = status(root, data_dir, channel, refresh_now=True)
    cur = st["current"]
    label = cur["version"] or "tidak diketahui"
    if cur["version"] and not cur["exact"]:
        label += f" + perubahan ({cur['commit']})"
    print(f"  Versi sekarang : {label}")
    print(f"  Saluran        : {'beta' if channel == 'beta' else 'stabil'}")
    if st["check_error"]:
        print(f"  Tidak bisa memeriksa GitHub ({st['check_error']}). Cek internet lalu coba lagi.")
    if server_running():
        print("\nClipper Hebat sedang terbuka. Pakai tombol Update di Pengaturan app,")
        print("atau tutup Clipper Hebat dulu (juga ikonnya di pojok kanan bawah), lalu jalankan file ini lagi.")
        input("\nTekan Enter untuk menutup.")
        return 1
    if st["blocked"]:
        why = {"dirty": "ada file app yang diubah tetapi belum di-commit (mode pengembang)",
               "no_uv": "uv belum terpasang (jalankan setup.bat)"}
        print("\nUpdate tidak bisa dijalankan: " + "; ".join(why.get(b, b) for b in st["blocked"]))
        input("\nTekan Enter untuk menutup.")
        return 1
    options = []
    if st["update"]:
        options.append((f"Update ke {st['update']['tag']}", st["update"]["tag"]))
    if st["previous"]:
        options.append((f"Kembali ke versi sebelumnya ({st['previous']['tag']})", st["previous"]["tag"]))
    if not options:
        print("\nSudah versi terbaru. Tidak ada yang perlu dilakukan.")
        input("\nTekan Enter untuk menutup.")
        return 0
    if st["update"] and st["update"]["notes"]:
        print(f"\nApa yang baru di {st['update']['tag']}:\n{st['update']['notes'][:1500]}")
    print()
    for i, (text, _) in enumerate(options, 1):
        print(f"  [{i}] {text}")
    choice = input("\nKetik nomornya lalu Enter (Enter saja = batal): ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(options):
        print("Dibatalkan.")
        return 0
    ok = _run_apply(root, data_dir, options[int(choice) - 1][1])
    if ok:
        print("Buka lagi lewat buka-clipper.bat.")
    input("\nTekan Enter untuk menutup.")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m clipper.updater", description="Update Clipper Hebat dari rilis GitHub")
    ap.add_argument("--data-dir")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("apply", help="pasang satu rilis (dipakai web app)")
    a.add_argument("tag")
    a.add_argument("--data-dir")
    a.add_argument("--wait-pid", type=int)
    a.add_argument("--restart", action="store_true")
    a.add_argument("--restart-app", action="store_true", help="buka jendela app lagi (clipper app)")
    s = sub.add_parser("status", help="tampilkan status update (JSON)")
    s.add_argument("--data-dir")
    args = ap.parse_args(argv)
    if args.cmd == "apply":
        return cmd_apply(args)
    if args.cmd == "status":
        d = Path(args.data_dir) if args.data_dir else data_dir_default()
        print(json.dumps(status(APP_ROOT, d, _channel(d), refresh_now=True), indent=2, ensure_ascii=False))
        return 0
    return cmd_menu(args)


if __name__ == "__main__":
    sys.exit(main())
