"""Unduh video dari link (YouTube, dll.) memakai yt-dlp. Hanya untuk konten milik sendiri."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .media import MediaError, ffmpeg_bin

ProgressFn = Callable[[float, str], None]


def download_video(url: str, dest_dir: Path, progress: ProgressFn | None = None,
                   max_height: int = 1080) -> Path:
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)

    def hook(d: dict) -> None:
        if progress is None:
            return
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            progress(done / total if total else 0.0, "Mengunduh video")
        elif d.get("status") == "finished":
            progress(1.0, "Unduhan selesai, menggabungkan")

    opts = {
        "format": (
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={max_height}]+bestaudio/best[height<={max_height}]/best"
        ),
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "source.%(ext)s"),
        "ffmpeg_location": str(Path(ffmpeg_bin()).parent),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
    except Exception as exc:  # yt-dlp melempar banyak jenis error
        raise MediaError(
            f"Gagal mengunduh video: {exc}\n"
            "Coba Pengaturan > Update yt-dlp (atau update-ytdlp.bat), lalu ulangi."
        ) from exc
    if not path.exists():
        matches = sorted(dest_dir.glob("source.*"))
        if not matches:
            raise MediaError("Unduhan selesai tetapi file video tidak ditemukan.")
        path = matches[0]
    return path


def video_title(url: str) -> str:
    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return info.get("title") or "video"
