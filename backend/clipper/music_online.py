"""Cari musik di internet (issue #116) lewat Openverse (api.openverse.org, tanpa kunci API).

Hanya lisensi yang boleh dipakai komersial dan diubah: CC0 (bebas) dan CC BY (wajib menyebut pembuat; app
menambahkan baris kredit ke caption klip, lihat `music.credit`). Lagu YouTube/Spotify sengaja tidak bisa
dicari: video bisa diklaim hak cipta atau dibisukan.

Yang dikirim ke Openverse hanya kata kunci pencarian dan nomor halaman. Unduhan memakai alamat dari data
Openverse untuk id itu (bukan alamat kiriman halaman web), lalu masuk pustaka lewat `music.import_track`.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import music

API = "https://api.openverse.org/v1/audio/"
LICENSES = "cc0,by"
PAGE_SIZE = 20
USER_AGENT = "ClipperHebat/1.0 (aplikasi desktop; https://github.com/mfanwar04/Clipper-Ahe)"
TIMEOUT = 20
MAX_BYTES = 60 * 1024 * 1024  # lagu > 60 MB tidak diunduh
ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
# filetype Openverse -> ekstensi yang dibaca FFmpeg (Jamendo "mp32", Wikimedia "ogx")
EXT = {"mp3": ".mp3", "mp32": ".mp3", "ogg": ".ogg", "ogx": ".ogg", "oga": ".ogg", "opus": ".opus",
       "wav": ".wav", "flac": ".flac", "m4a": ".m4a", "aac": ".aac"}


class OnlineError(music.MusicError):
    """`status` = kode HTTP untuk web app: 502 = layanan/internet bermasalah, 422 = permintaan tidak bisa."""

    def __init__(self, id_text: str, en_text: str, status: int = 422):
        super().__init__(id_text, en_text)
        self.status = status


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 (alamat https tetap)
            return r.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise OnlineError("Terlalu banyak pencarian dalam waktu singkat. Tunggu 1-2 menit lalu coba lagi.",
                              "Too many searches in a short time. Wait 1-2 minutes and try again.", 502) from exc
        raise OnlineError(f"Layanan musik Openverse menjawab galat {exc.code}. Coba lagi nanti.",
                          f"The Openverse music service returned error {exc.code}. Try again later.", 502) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OnlineError("Tidak bisa terhubung ke layanan musik Openverse. Periksa internet lalu coba lagi.",
                          "Could not reach the Openverse music service. Check the internet and try again.", 502) from exc


def _license(row: dict) -> str:
    code = (row.get("license") or "").lower()
    if code == "cc0":
        return "CC0"
    version = row.get("license_version") or ""
    return f"CC {code.upper()} {version}".strip()


def _title(row: dict) -> str:
    """Judul tanpa ekstensi file di ujungnya (judul Freesound sering "Loop 95 BPM.wav")."""
    title = re.sub(r"\.(wav|mp3|ogg|oga|flac|aiff?|m4a|aac|opus)$", "", (row.get("title") or "").strip(), flags=re.I)
    return title.strip() or "Tanpa judul"


def _item(row: dict) -> dict:
    return {"id": row.get("id", ""), "title": _title(row),
            "creator": (row.get("creator") or "").strip(), "license": _license(row),
            "duration": round((row.get("duration") or 0) / 1000, 1), "source": row.get("source") or "",
            "page": row.get("foreign_landing_url") or "", "preview": row.get("url") or "",
            # kode ISRC = rekaman terdaftar; platform kadang tetap mengklaimnya otomatis (ditandai di UI)
            "isrc": "ISRC" in (row.get("title") or "").upper()}


def search(query: str, page: int = 1, full: bool = False) -> dict:
    """Satu halaman hasil: {results, page, pages, total}. Lagu < `music.MIN_SECONDS` dan konten dewasa
    dilewati. `full` = hanya lagu penuh (Openverse `length` medium/long = 2 menit ke atas), bukan loop."""
    query = (query or "").strip()
    if not query:
        raise OnlineError("Ketik kata kunci dulu, mis. lofi, upbeat, piano.",
                          "Type a keyword first, e.g. lofi, upbeat, piano.")
    params = {"q": query[:100], "license": LICENSES, "page_size": PAGE_SIZE, "page": max(1, int(page)),
              "mature": "false"}
    if full:
        params["length"] = "medium,long"
    data = json.loads(_get(API + "?" + urllib.parse.urlencode(params)))
    items = [_item(r) for r in data.get("results") or []
             if r.get("id") and r.get("url") and (r.get("duration") or 0) >= music.MIN_SECONDS * 1000
             and (r.get("license") or "").lower() in ("cc0", "by")]
    return {"results": items, "page": params["page"], "pages": int(data.get("page_count") or 0),
            "total": int(data.get("result_count") or 0)}


def detail(item_id: str) -> dict:
    if not ID_RE.match(item_id or ""):
        raise OnlineError("Lagu tidak dikenal.", "Unknown track.")
    return json.loads(_get(API + item_id + "/"))


def _download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:  # noqa: S310
            size = 0
            while chunk := r.read(1 << 16):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise OnlineError("Lagu ini terlalu besar untuk diunduh (lebih dari 60 MB).",
                                      "This track is too large to download (over 60 MB).")
                f.write(chunk)
    except OnlineError:
        dest.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        dest.unlink(missing_ok=True)
        raise OnlineError("Lagu gagal diunduh. Periksa internet atau pilih lagu lain.",
                          "The track could not be downloaded. Check the internet or choose another track.", 502) from exc


def add(data_dir: Path, item_id: str) -> music.Track:
    """Unduh lagu Openverse `item_id` ke pustaka (data/music/) dengan judul, pembuat, lisensi dan sumbernya.
    Lagu yang sudah pernah ditambahkan tidak diunduh lagi."""
    for t in music.library(data_dir):
        if not t.builtin and t.extra.get("openverse") == item_id:
            return t
    row = detail(item_id)
    if (row.get("license") or "").lower() not in ("cc0", "by"):
        raise OnlineError("Lisensi lagu ini tidak boleh dipakai untuk video komersial.",
                          "This track's licence does not allow commercial videos.")
    url = row.get("url") or ""
    if not url.startswith("https://"):
        raise OnlineError("Lagu ini tidak bisa diunduh.", "This track cannot be downloaded.")
    item = _item(row)
    ext = EXT.get((row.get("filetype") or "").lower(), ".mp3")
    folder = music.user_dir(data_dir) / "_unduh"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (music._safe_name(item["title"] + ext).removesuffix(ext) + ext)
    _download(url, tmp)
    try:
        return music.import_track(data_dir, tmp, move=True, meta={
            "name": item["title"], "author": item["creator"], "license": item["license"],
            "source": item["page"] or url, "openverse": item_id})
    finally:
        tmp.unlink(missing_ok=True)
