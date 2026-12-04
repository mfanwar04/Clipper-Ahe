"""Versi render per klip (issue #35).

Setiap render sebuah klip menjadi versi baru (v1, v2, ...) dan tidak menimpa yang lama:

    clips/_versions/<klip>/v<N>.mp4   video versi N
    clips/_versions/<klip>/v<N>.json  info render versi N (+ "version", "rendered", "changes")
    clips/<klip>.mp4                  versi yang DIPAKAI (Hasil, unduh, hitungan "sudah dirender")
    clips/<klip>.json                 info render versi yang dipakai (+ "version")

`clips/<klip>.mp4` adalah hard link ke file versinya (tanpa memakan ruang disk dua kali); bila disk
tidak mendukung hard link (mis. flashdisk exFAT) file disalin. Penggantian selalu lewat file sementara
+ `os.replace`, jadi web app tidak pernah melihat file setengah jadi.

Proyek lama (sebelum fitur ini) hanya punya `clips/<klip>.mp4`: dianggap v1 tanpa diproses ulang. Baru
saat render berikutnya file itu dipindah ke `_versions` sebagai v1 (lewat hard link, tanpa salin).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

DIR = "_versions"
MAX_LIMIT = 20  # batas atas pengaturan export.max_versions
_NAME = re.compile(r"^v(\d+)\.json$")

# kode ringkasan perubahan dibanding versi yang dipakai sebelumnya (diterjemahkan di web app)
FIRST, SAME = "first", "same"
CHANGE_FIELDS = {
    "range": ("start", "end"),
    "title": ("hook",),
    "teaser": ("teaser",),
    "camera": ("reframe", "shots", "camera"),
    "look": ("width", "height", "encoder", "transition", "style"),
    "music": ("music_track",),
}


def folder(clips_dir: Path, clip_id: str) -> Path:
    return clips_dir / DIR / clip_id


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _numbers(d: Path) -> list[int]:
    if not d.is_dir():
        return []
    return sorted(int(m.group(1)) for f in d.iterdir() if (m := _NAME.match(f.name))
                  and (d / f"v{m.group(1)}.mp4").exists())


def active(clips_dir: Path, clip_id: str) -> int | None:
    """Nomor versi yang sedang dipakai, atau None bila klip belum pernah dirender."""
    if not (clips_dir / f"{clip_id}.mp4").exists():
        return None
    n = _read(clips_dir / f"{clip_id}.json").get("version")
    nums = _numbers(folder(clips_dir, clip_id))
    if isinstance(n, int) and n in nums:
        return n
    return nums[-1] if nums else 1  # proyek lama: file yang ada = v1


def list_versions(clips_dir: Path, clip_id: str) -> list[dict]:
    """Semua versi, terbaru dulu: {version, file, rendered, size, duration, changes, active}."""
    cur = active(clips_dir, clip_id)
    if cur is None:
        return []
    d = folder(clips_dir, clip_id)
    nums = _numbers(d)
    out = []
    if not nums:  # proyek lama: belum ada folder versi, file yang dipakai = v1
        video = clips_dir / f"{clip_id}.mp4"
        meta = _read(clips_dir / f"{clip_id}.json")
        st = video.stat()
        return [{"version": 1, "file": f"clips/{video.name}", "rendered": st.st_mtime, "size": st.st_size,
                 "duration": meta.get("duration"), "changes": [FIRST], "active": True}]
    for n in reversed(nums):
        meta = _read(d / f"v{n}.json")
        video = d / f"v{n}.mp4"
        st = video.stat()
        out.append({"version": n, "file": f"clips/{DIR}/{clip_id}/{video.name}",
                    "rendered": meta.get("rendered", st.st_mtime), "size": st.st_size,
                    "duration": meta.get("duration"), "changes": meta.get("changes", []),
                    "active": n == cur})
    return out


def _place(src: Path, dst: Path) -> None:
    """Jadikan `dst` berisi `src` (hard link, atau salinan) lewat file sementara + os.replace."""
    tmp = dst.parent / "_tmp" / f"{dst.stem}.link{dst.suffix}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.unlink(missing_ok=True)
    try:
        os.link(src, tmp)
    except OSError:
        shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def _adopt_old(clips_dir: Path, clip_id: str) -> None:
    """Proyek lama: clips/<klip>.mp4 tanpa folder versi -> jadikan v1 (tanpa render ulang)."""
    d = folder(clips_dir, clip_id)
    video = clips_dir / f"{clip_id}.mp4"
    if _numbers(d) or not video.exists():
        return
    d.mkdir(parents=True, exist_ok=True)
    meta = _read(clips_dir / f"{clip_id}.json")
    rendered = video.stat().st_mtime
    try:
        os.link(video, d / "v1.mp4")
    except OSError:
        shutil.copy2(video, d / "v1.mp4")
    meta.update(version=1, rendered=rendered, changes=[FIRST])
    _write(d / "v1.json", meta)
    _write(clips_dir / f"{clip_id}.json", meta)


def changes(old: dict | None, new: dict) -> list[str]:
    if not old:
        return [FIRST]
    # hanya kolom yang tercatat di versi lama (info render dari versi app lama bisa tidak lengkap)
    out = [code for code, keys in CHANGE_FIELDS.items()
           if any(k in old and old[k] != new.get(k) for k in keys)]
    return out or [SAME]


def add(clips_dir: Path, clip_id: str, rendered_file: Path, meta: dict, keep: int, now: float) -> int:
    """Simpan hasil render sebagai versi baru dan pakai versi itu. Mengembalikan nomornya.

    `rendered_file` (biasanya clips/_tmp/<klip>.mp4) dipindah, bukan disalin. Versi lama melebihi `keep`
    dibuang, yang tertua dulu (versi baru ini selalu tetap ada)."""
    _adopt_old(clips_dir, clip_id)
    d = folder(clips_dir, clip_id)
    d.mkdir(parents=True, exist_ok=True)
    nums = _numbers(d)
    cur = active(clips_dir, clip_id)
    prev = _read(d / f"v{cur}.json") if cur in nums else None
    n = (nums[-1] if nums else 0) + 1
    meta = {**meta, "version": n, "rendered": now, "changes": changes(prev, meta)}
    os.replace(rendered_file, d / f"v{n}.mp4")
    _write(d / f"v{n}.json", meta)
    _use(clips_dir, clip_id, n)
    prune(clips_dir, clip_id, keep)
    return n


def _use(clips_dir: Path, clip_id: str, n: int) -> None:
    d = folder(clips_dir, clip_id)
    _place(d / f"v{n}.mp4", clips_dir / f"{clip_id}.mp4")
    _write(clips_dir / f"{clip_id}.json", _read(d / f"v{n}.json") | {"version": n})


def _remove(d: Path, n: int) -> bool:
    try:
        (d / f"v{n}.mp4").unlink(missing_ok=True)
    except OSError as e:  # mis. sedang diputar di pemutar video: coba lagi lain kali
        log.warning("Versi v%s tidak bisa dihapus: %s", n, e)
        return False
    (d / f"v{n}.json").unlink(missing_ok=True)
    return True


def prune(clips_dir: Path, clip_id: str, keep: int) -> list[int]:
    """Buang versi tertua sampai tersisa `keep`; versi yang dipakai tidak pernah dibuang."""
    keep = max(1, min(int(keep), MAX_LIMIT))
    d = folder(clips_dir, clip_id)
    nums = _numbers(d)
    cur = active(clips_dir, clip_id)
    removed = []
    for n in nums:
        if len(nums) - len(removed) <= keep:
            break
        if n != cur and _remove(d, n):
            removed.append(n)
    return removed


def use(clips_dir: Path, clip_id: str, n: int, delete_others: bool = False) -> list[int]:
    """Pakai versi `n` (jadi clips/<klip>.mp4). `delete_others` = hapus semua versi lain.
    Mengembalikan nomor versi yang dihapus. KeyError bila versi itu tidak ada."""
    _adopt_old(clips_dir, clip_id)
    d = folder(clips_dir, clip_id)
    nums = _numbers(d)
    if n not in nums:
        raise KeyError(n)
    _use(clips_dir, clip_id, n)
    return [m for m in nums if m != n and _remove(d, m)] if delete_others else []
