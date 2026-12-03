"""Pembungkus FFmpeg/FFprobe: info video, ekstrak audio, deteksi encoder GPU."""
from __future__ import annotations

import functools
import json
import math
import os
import re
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


def measure_loudness(src: Path, ranges: list[tuple[float, float]]) -> float | None:
    """Kerasnya suara (LUFS terintegrasi, EBU R128) gabungan beberapa rentang sumber, atau None."""
    total, energy = 0.0, 0.0
    for a, b in ranges:
        if b - a < 0.5:
            continue
        try:
            out = subprocess.run(
                [ffmpeg_bin(), "-hide_banner", "-nostats", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src),
                 "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=300).stderr
        except (OSError, subprocess.SubprocessError):
            return None
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
        if not m or float(m[-1]) <= -69:  # -70 = hening
            continue
        total += b - a
        energy += (b - a) * 10 ** (float(m[-1]) / 10)
    return 10 * math.log10(energy / total) if total else None


def waveform(src: Path, start: float, end: float, step: float = 0.1) -> list[int]:
    """Gelombang suara [start, end] untuk timeline editor: puncak per `step` detik, 0-100.

    Disamakan terhadap suara paling keras di rentang itu (persentil 99,5), tapi bagian yang hampir
    hening tidak dibesarkan jadi seolah ramai."""
    import numpy as np

    rate = 2000
    out = subprocess.run(
        [ffmpeg_bin(), "-v", "error", "-ss", f"{max(start, 0):.3f}", "-t", f"{max(end - start, 0):.3f}",
         "-i", str(src), "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
        capture_output=True, check=True, timeout=120,
    ).stdout
    a = np.abs(np.frombuffer(out, dtype=np.int16).astype(np.float32))
    n = max(int(rate * step), 1)
    if len(a) < n:
        return []
    a = a[: len(a) // n * n].reshape(-1, n).max(axis=1)
    top = max(float(np.percentile(a, 99.5)), 1500.0)
    return [int(v) for v in np.clip(a / top * 100, 0, 100)]


def merge_ranges(ranges: list[tuple[float, float]], gap: float = 0.05) -> list[tuple[float, float]]:
    """Gabungkan rentang yang bertumpuk/bersambung (shot klip utama yang berurutan jadi satu)."""
    out: list[list[float]] = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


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


def scene_cuts(src: Path, t0: float, t1: float, threshold: float = 0.15) -> list[float]:
    """Waktu pergantian adegan (potongan keras) di dalam [t0, t1]. Waktu = frame pertama adegan baru."""
    t0 = max(t0, 0.0)
    if t1 <= t0:
        return []
    proc = subprocess.run(
        [ffmpeg_bin(), "-hide_banner", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(src),
         "-an", "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [t0 + float(m.group(1)) for m in re.finditer(r"pts_time:\s*([0-9.]+)", proc.stderr)]


def snap_to_cuts(src: Path, start: float, end: float, first_word: float, last_word: float,
                 fps: float = 30.0) -> tuple[float, float]:
    """Geser tepi klip agar tidak melintasi pergantian adegan.

    Di video hasil edit, jawaban sering dimulai tepat setelah kartu pertanyaan atau adegan lain.
    Jeda sebelum kata pertama bisa membawa 1-3 frame adegan sebelumnya; jeda setelah kata terakhir
    bisa membawa frame adegan berikutnya. Hanya zona di antara tepi klip dan ucapan yang diperiksa.
    """
    frame = 1.0 / max(fps, 1.0)
    new_start, new_end = start, end
    if first_word - start > 0.01:
        zone = [c for c in scene_cuts(src, start - 0.1, first_word + 0.02)
                if start - 0.005 <= c <= first_word + 0.01]
        if zone:
            new_start = min(max(zone) - 0.3 * frame, first_word)
    if end - last_word > 0.01:
        zone = [c for c in scene_cuts(src, last_word - 0.02, end + 0.1)
                if last_word - 0.01 <= c <= end + 0.005]
        if zone:
            new_end = max(min(zone) - 0.3 * frame, last_word)
    return new_start, new_end
