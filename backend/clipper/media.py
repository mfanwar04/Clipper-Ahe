"""Pembungkus FFmpeg/FFprobe: info video, ekstrak audio, deteksi encoder GPU."""
from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class MediaError(RuntimeError):
    pass


def _find_binary(name: str) -> str:
    env = os.environ.get(f"CLIPPER_{name.upper()}")
    if env:
        return env
    # binari yang diunduh setup.bat disimpan di <repo>/tools/ffmpeg/bin
    bundled = Path(__file__).resolve().parents[2] / "tools" / "ffmpeg" / "bin"
    for candidate in (bundled / f"{name}.exe", bundled / name):
        if candidate.exists():
            return str(candidate)
    found = shutil.which(name)
    if not found:
        raise MediaError(f"{name} tidak ditemukan. Jalankan setup.bat terlebih dahulu.")
    return found


def ffmpeg_bin() -> str:
    return _find_binary("ffmpeg")


def ffprobe_bin() -> str:
    return _find_binary("ffprobe")


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise MediaError(f"Perintah gagal ({Path(cmd[0]).name}):\n{tail}")
    return proc


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool


def probe(path: Path) -> VideoInfo:
    out = run([
        ffprobe_bin(), "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]).stdout
    data = json.loads(out)
    video = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    if video is None:
        raise MediaError("File tidak berisi stream video.")
    has_audio = any(s.get("codec_type") == "audio" for s in data["streams"])
    num, _, den = video.get("avg_frame_rate", "30/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    if fps <= 0:
        fps = 30.0
    width, height = int(video["width"]), int(video["height"])
    # video HP yang direkam portrait sering disimpan landscape + metadata rotasi
    rotation = 0
    for side in video.get("side_data_list", []) or []:
        if "rotation" in side:
            rotation = abs(int(side["rotation"]))
    if rotation in (90, 270):
        width, height = height, width
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    return VideoInfo(width=width, height=height, fps=fps, duration=duration, has_audio=has_audio)


def probe_audio_duration(path: Path) -> float:
    out = run([
        ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def extract_audio(src: Path, dst: Path, compressed: bool = False) -> Path:
    """Audio mono 16 kHz. `compressed=True` menghasilkan MP3 kecil untuk dikirim ke API."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_bin(), "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000"]
    if compressed:
        cmd += ["-c:a", "libmp3lame", "-b:a", "48k"]
    else:
        cmd += ["-c:a", "pcm_s16le"]
    run(cmd + [str(dst)])
    return dst


@functools.lru_cache(maxsize=None)
def encoder_available(name: str) -> bool:
    """Coba encode 1 frame kecil untuk memastikan encoder benar-benar jalan (bukan cuma terdaftar)."""
    try:
        run([
            ffmpeg_bin(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
            "-frames:v", "1", "-c:v", name, "-f", "null", "-",
        ])
        return True
    except MediaError:
        return False


def pick_video_encoder(codec: str, preference: str) -> str:
    gpu = {"h264": "h264_nvenc", "hevc": "hevc_nvenc"}[codec]
    cpu = {"h264": "libx264", "hevc": "libx265"}[codec]
    if preference == "cpu":
        return cpu
    if encoder_available(gpu):
        return gpu
    if preference == "gpu":
        raise MediaError(f"Encoder GPU {gpu} tidak tersedia. Ganti encoder ke 'auto' atau 'cpu'.")
    return cpu
