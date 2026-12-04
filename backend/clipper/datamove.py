"""Pindah folder data ke drive/folder lain (issue #88, bagian 2 dari #43). **Hanya pustaka standar.**

Dijalankan saat app tertutup, seperti pembaru: server memanggil `spawn_move` (jendela konsol baru dengan
progres standar), lalu berhenti; pemindah menunggu proses app selesai, memindahkan, menulis penunjuk lokasi
(`datalocation`), lalu membuka app lagi. Tidak ada file yang terkunci karena app sudah tertutup.

- Drive yang sama: folder diganti nama (seketika). Bila Windows menolak karena ada folder di dalamnya yang
  masih dibuka program lain (mis. jendela Explorer di folder klip), data disalin seperti ke drive lain (#99).
- Drive lain: semua file disalin (hard link versi render tetap hard link), ukuran tiap file dicek, penunjuk
  ditulis, baru folder lama dihapus. Gagal sebelum penunjuk ditulis = salinan dihapus, data lama utuh.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from . import datalocation

FOLDER_NAME = "Clipper Hebat data"
MARGIN = 1 << 30  # 1 GB cadangan di drive tujuan
CHUNK = 8 << 20
NEW_CONSOLE = 0x00000010 if sys.platform == "win32" else 0

Progress = Callable[[float | None, str], None]


class MoveError(Exception):
    pass


PROBLEM_TEXT = {
    "not_absolute": ("Pilih folder lengkap dengan drive-nya, mis. D:\\.", "Choose a full folder with its drive, e.g. D:\\."),
    "same": ("Data sudah ada di folder itu.", "The data is already in that folder."),
    "inside_source": ("Tujuan tidak boleh di dalam folder data sekarang.", "The destination cannot be inside the current data folder."),
    "source_inside": ("Folder data sekarang tidak boleh ada di dalam tujuan.", "The current data folder cannot be inside the destination."),
    "no_drive": ("Drive tujuan tidak ditemukan.", "The destination drive was not found."),
    "not_empty": ("Folder tujuan sudah berisi file. Pilih folder kosong atau folder lain.", "The destination folder already has files in it. Choose an empty or different folder."),
    "not_writable": ("Tidak bisa menulis di folder tujuan.", "Cannot write to the destination folder."),
    "no_space": ("Ruang kosong di drive tujuan tidak cukup.", "Not enough free space on the destination drive."),
    "env": ("Lokasi data diatur lewat CLIPPER_DATA_DIR; ubah variabel itu.", "The data location is set by CLIPPER_DATA_DIR; change that variable."),
}


def target_for(chosen: str | Path) -> Path:
    """Folder yang dipilih + subfolder 'Clipper Hebat data' (kecuali namanya memang itu): memilih D:\\ tidak
    menaburkan file app di akar drive."""
    p = Path(chosen)
    return p if p.name.lower() == FOLDER_NAME.lower() else p / FOLDER_NAME


# --- isi folder ---------------------------------------------------------------------------------------
def _walk(src: Path):
    """(path, stat) tiap file dan folder, urut (folder induk lebih dulu)."""
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames.sort()
        base = Path(dirpath)
        yield base, None
        for name in sorted(filenames):
            p = base / name
            try:
                yield p, p.stat()
            except OSError:
                continue


def scan(src: Path) -> dict:
    """Ukuran data (hard link dihitung sekali) dan jumlah file."""
    total, files, seen = 0, 0, set()
    if not Path(src).is_dir():
        return {"bytes": 0, "files": 0}
    for p, st in _walk(Path(src)):
        if st is None:
            continue
        files += 1
        key = (st.st_dev, st.st_ino)
        if st.st_ino and st.st_nlink > 1:
            if key in seen:
                continue
            seen.add(key)
        total += st.st_size
    return {"bytes": total, "files": files}


def same_drive(a: Path, b: Path) -> bool:
    da = os.path.splitdrive(os.path.abspath(a))[0].lower()
    db = os.path.splitdrive(os.path.abspath(b))[0].lower()
    return da == db


def _existing_parent(p: Path) -> Path | None:
    p = Path(os.path.abspath(p))
    while not p.exists():
        if p.parent == p:
            return None
        p = p.parent
    return p


def check(src: Path, dest: Path, size: int | None = None) -> dict:
    """Bisakah data dipindah ke `dest`? `problems` = kode (lihat PROBLEM_TEXT); kosong = boleh."""
    src, dest = Path(src), Path(dest)
    problems: list[str] = []
    if not dest.is_absolute() or not os.path.splitdrive(str(dest))[0]:
        problems.append("not_absolute")
        return {"dest": str(dest), "problems": problems, "bytes": size or 0, "free": None, "same_drive": False}
    if datalocation.same_path(src, dest):
        problems.append("same")
    elif datalocation.inside(dest, src):
        problems.append("inside_source")
    elif datalocation.inside(src, dest):
        problems.append("source_inside")
    size = scan(src)["bytes"] if size is None else size
    base = _existing_parent(dest)
    free = None
    if base is None:
        problems.append("no_drive")
    else:
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
            problems.append("not_empty")
        try:
            free = shutil.disk_usage(base).free
        except OSError:
            problems.append("no_drive")
        if free is not None and not problems:
            try:
                probe = base / f".clipper-tes-tulis-{os.getpid()}"
                probe.write_bytes(b"x")
                probe.unlink()
            except OSError:
                problems.append("not_writable")
    sd = base is not None and same_drive(src, dest)
    if free is not None and not sd and size + MARGIN > free:
        problems.append("no_space")
    return {"dest": str(dest), "problems": problems, "bytes": size, "free": free, "same_drive": sd}


# --- memindahkan --------------------------------------------------------------------------------------
def _copy_file(a: Path, b: Path, done: list[int], total: int, progress: Progress) -> None:
    with open(a, "rb") as fa, open(b, "wb") as fb:
        while True:
            chunk = fa.read(CHUNK)
            if not chunk:
                break
            fb.write(chunk)
            done[0] += len(chunk)
            progress(done[0] / total if total else None, "menyalin data")
    shutil.copystat(a, b)


def copy_tree(src: Path, dest: Path, progress: Progress, total: int | None = None) -> None:
    total = scan(src)["bytes"] if total is None else total
    done, links = [0], {}
    for p, st in _walk(src):
        rel = p.relative_to(src)
        target = dest / rel
        if st is None:
            target.mkdir(parents=True, exist_ok=True)
            continue
        key = (st.st_dev, st.st_ino)
        if st.st_ino and st.st_nlink > 1 and key in links:
            try:
                os.link(links[key], target)  # versi render: tetap satu file di disk
                continue
            except OSError:
                pass
        _copy_file(p, target, done, total, progress)
        if st.st_ino and st.st_nlink > 1:
            links.setdefault(key, target)


def verify(src: Path, dest: Path) -> list[str]:
    """File yang tidak ada atau ukurannya berbeda di salinan."""
    bad = []
    for p, st in _walk(src):
        if st is None:
            continue
        rel = p.relative_to(src)
        try:
            if (dest / rel).stat().st_size != st.st_size:
                bad.append(str(rel))
        except OSError:
            bad.append(str(rel))
    return bad


RENAME_TRIES = 10  # +-10 dtk: app (WebView2) melepas folder sesudah tertutup


def _retry(fn, tries: int = 20, wait: float = 1.0):
    """File bisa masih dipegang sebentar setelah app ditutup (mis. WebView2): coba lagi."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait)


def remove_tree(path: Path) -> list[str]:
    """Hapus folder lama; kembalikan file yang tidak bisa dihapus (tidak menggagalkan pemindahan)."""
    left: list[str] = []

    def onerror(func, p, exc):  # noqa: ARG001
        try:
            os.chmod(p, 0o666)
            func(p)
        except OSError:
            left.append(p)

    for _ in range(5):
        left.clear()
        if not path.exists():
            return []
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=onerror)
        else:
            shutil.rmtree(path, onerror=onerror)
        if not path.exists():
            return []
        time.sleep(1.0)
    return left


def move(src: Path, dest: Path, root: Path, progress: Progress) -> dict:
    """Pindahkan data `src` -> `dest` dan tulis penunjuk lokasi. MoveError = data lama tetap dipakai."""
    src, dest = Path(src), Path(dest)
    info = check(src, dest)
    if info["problems"]:
        raise MoveError(PROBLEM_TEXT[info["problems"][0]][0])
    t0 = time.time()
    created = not dest.exists()
    if info["same_drive"]:
        progress(None, "memindahkan folder")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.rmdir()  # kosong (sudah dicek)
        try:
            _retry(lambda: os.rename(src, dest), tries=RENAME_TRIES)
        except OSError as e:
            # folder (atau subfolder) masih dibuka program lain: salin saja, seperti ke drive lain (#99)
            if info["free"] is not None and info["bytes"] + MARGIN > info["free"]:
                raise MoveError(f"Folder data sedang dibuka program lain ({e}) dan ruang kosong tidak cukup untuk "
                                "menyalinnya. Tutup jendela Explorer atau pemutar video yang membuka folder Clipper "
                                "Hebat, lalu coba lagi.") from e
            progress(None, "folder sedang dibuka program lain; menyalin")
            created = True
        else:
            datalocation.write_pointer(root, dest)
            progress(1.0, "selesai")
            return {"dest": str(dest), "bytes": info["bytes"], "seconds": round(time.time() - t0, 1),
                    "same_drive": True, "left": []}
    try:
        dest.mkdir(parents=True, exist_ok=True)
        copy_tree(src, dest, progress, info["bytes"])
        progress(None, "memeriksa salinan")
        bad = verify(src, dest)
        if bad:
            raise MoveError(f"{len(bad)} file berbeda setelah disalin (mis. {bad[0]}).")
        datalocation.write_pointer(root, dest)
    except BaseException as e:
        if created:
            shutil.rmtree(dest, ignore_errors=True)
        else:
            for child in list(dest.iterdir()) if dest.exists() else []:
                shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink(missing_ok=True)
        if isinstance(e, MoveError):
            raise
        if isinstance(e, OSError):
            raise MoveError(f"Penyalinan gagal: {e}") from e
        raise
    progress(None, "menghapus folder lama")
    left = remove_tree(src)
    progress(1.0, "selesai")
    return {"dest": str(dest), "bytes": info["bytes"], "seconds": round(time.time() - t0, 1),
            "same_drive": info["same_drive"], "left": left}


# --- dari web app -------------------------------------------------------------------------------------
def spawn_move(root: Path, src: Path, dest: Path, wait_pid: int, app_window: bool) -> None:
    from .updater import venv_python

    subprocess.Popen([venv_python(root), "-m", "clipper.datamove", "move", str(dest), "--from", str(src),
                      "--wait-pid", str(wait_pid), "--restart-app" if app_window else "--restart"],
                     cwd=root, creationflags=NEW_CONSOLE)


def main(argv: list[str] | None = None) -> int:
    from .progress import ConsoleProgress, fmt_dur
    from .updater import _title, restart_app, wait_for_exit

    ap = argparse.ArgumentParser(prog="python -m clipper.datamove", description="Pindah folder data Clipper Hebat")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("move")
    m.add_argument("dest")
    m.add_argument("--from", dest="src")
    m.add_argument("--wait-pid", type=int)
    m.add_argument("--restart", action="store_true")
    m.add_argument("--restart-app", action="store_true")
    args = ap.parse_args(argv)

    root = datalocation.APP_ROOT
    src = Path(args.src) if args.src else datalocation.resolve(root)
    dest = Path(args.dest)
    _title("Clipper Hebat - memindahkan data")
    print(f"Clipper Hebat: memindahkan data.\n  dari : {src}\n  ke   : {dest}\nJangan tutup jendela ini.\n")
    if args.wait_pid:
        print("  Menunggu app berhenti...")
        wait_for_exit(args.wait_pid)
    prog = ConsoleProgress()
    ok = True
    try:
        r = move(src, dest, root, prog)
        prog.done()
        print(f"\nSELESAI dalam {fmt_dur(r['seconds'])}. Data Clipper Hebat kini di:\n  {r['dest']}")
        if r["left"]:
            print(f"\n{len(r['left'])} file lama tidak bisa dihapus; hapus sendiri folder ini bila sudah tidak "
                  f"dipakai:\n  {src}")
    except MoveError as e:
        prog.done()
        ok = False
        print(f"\nPINDAH DATA GAGAL: {e}\nData tetap di tempat lama dan tidak ada yang hilang. "
              "Foto layar ini dan kirim ke Claude bila perlu.")
    if args.restart or args.restart_app:
        print("Membuka Clipper Hebat lagi...")
        restart_app(root, window=args.restart_app)
    if not ok or r["left"]:
        input("\nTekan Enter untuk menutup jendela ini.")
    else:
        time.sleep(3)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
