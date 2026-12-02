"""Render satu klip: potong, reframe, subtitle, hook, watermark, lalu encode (NVENC jika ada)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import ExportSettings, WatermarkSettings
from .media import MediaError, VideoInfo, ffmpeg_bin, pick_video_encoder
from .reframe import CropPlan, build_video_filter
from .subtitles import FONTS_DIR

BASE_WIDTH = {"720p": 720, "1080p": 1080, "2k": 1440, "4k": 2160}
# Mbps untuk 1080x1920 @30fps; diskalakan menurut jumlah piksel dan fps
BITRATE_1080 = {"low": 4.0, "recommended": 8.0, "high": 14.0}


@dataclass
class OutputSpec:
    width: int
    height: int
    fps: float | None  # None = ikut sumber
    bitrate_mbps: float
    encoder: str
    warnings: list[str]


def output_spec(export: ExportSettings, info: VideoInfo) -> OutputSpec:
    a, b = (float(x) for x in export.aspect.split(":"))
    width = BASE_WIDTH[export.resolution]
    height = int(round(width * b / a / 2)) * 2
    warnings = []
    # sumber 1080p hanya punya ~1080 piksel vertikal untuk crop vertikal
    if height > info.height * 1.05 and width > min(info.width, info.height) * 1.05:
        warnings.append(
            f"Resolusi {export.resolution} lebih tinggi dari sumber ({info.width}x{info.height}). "
            "Hasil tidak akan lebih tajam, hanya ukuran file yang membesar."
        )
    fps = None if export.fps == "source" else float(export.fps)
    eff_fps = fps or info.fps
    if export.bitrate == "custom":
        mbps = export.custom_bitrate_mbps
    else:
        mbps = BITRATE_1080[export.bitrate] * (width * height) / (1080 * 1920) * max(eff_fps / 30, 1)
        if export.codec == "hevc":
            mbps *= 0.7
    encoder = pick_video_encoder(export.codec, export.encoder)
    return OutputSpec(width, height, fps, round(mbps, 2), encoder, warnings)


def _filter_path(path: Path) -> str:
    """Path aman untuk argumen filter FFmpeg (termasuk 'C:' di Windows)."""
    p = str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"'{p}'"


def _encoder_args(spec: OutputSpec) -> list[str]:
    b = f"{spec.bitrate_mbps}M"
    maxrate = f"{spec.bitrate_mbps * 1.5:.2f}M"
    bufsize = f"{spec.bitrate_mbps * 2:.2f}M"
    args = ["-c:v", spec.encoder]
    if spec.encoder.endswith("_nvenc"):
        args += ["-preset", "p5", "-rc", "vbr", "-b:v", b, "-maxrate", maxrate, "-bufsize", bufsize]
    else:
        args += ["-preset", "medium", "-b:v", b, "-maxrate", maxrate, "-bufsize", bufsize]
    if spec.encoder.startswith("hevc") or spec.encoder == "libx265":
        args += ["-tag:v", "hvc1"]
    else:
        args += ["-profile:v", "high"]
    return args + ["-pix_fmt", "yuv420p"]


@dataclass
class Part:
    """Satu potongan video sumber dengan rencana crop-nya sendiri."""
    start: float
    end: float
    plan: CropPlan
    zoom: float = 1.0  # punch-in; dipakai untuk potongan hook

    @property
    def duration(self) -> float:
        return self.end - self.start


def render_clip(src: Path, info: VideoInfo, parts: list[Part], spec: OutputSpec,
                ass_path: Path | None, watermark: WatermarkSettings, out_path: Path,
                progress: Callable[[float], None] | None = None,
                transition: str = "dip") -> Path:
    """Render satu klip dari satu atau beberapa potongan (mis. cold open + klip utama).

    transition: dip   = memudar lewat putih (video dan audio), halus dan terasa disengaja
                flash = kilatan putih singkat
                cut   = potong langsung
    """
    duration = sum(p.duration for p in parts)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    inputs: list[str] = []
    chain: list[str] = []
    parts_v: list[str] = []
    n = len(parts)
    for i, part in enumerate(parts):
        inputs += ["-ss", f"{part.start:.3f}", "-t", f"{part.duration:.3f}", "-i", str(src)]
        label = f"pv{i}"
        chain.append(build_video_filter(part.plan, info, spec.width, spec.height, f"{i}:v", label,
                                        zoom=part.zoom))
        if n > 1 and transition == "dip":
            fx = []
            if i < n - 1:
                fx.append(f"fade=t=out:st={max(part.duration - 0.09, 0):.3f}:d=0.09:color=white")
            if i > 0:
                fx.append("fade=t=in:st=0:d=0.14:color=white")
            if fx:
                chain.append(f"[{label}]{','.join(fx)}[{label}f]")
                label = f"{label}f"
        parts_v.append(label)
        if info.has_audio:
            # ujung hook memudar agak panjang agar tidak terdengar terpotong; sambungan lain 30 ms
            out_d = 0.12 if (n > 1 and i < n - 1 and transition != "cut") else 0.03
            in_d = 0.06 if (i > 0 and transition != "cut") else 0.03
            fo = max(part.duration - out_d, 0)
            chain.append(f"[{i}:a]aresample=48000,afade=t=in:d={in_d},"
                         f"afade=t=out:st={fo:.3f}:d={out_d}[pa{i}]")
    if n > 1:
        pairs = "".join(f"[{parts_v[i]}]" + (f"[pa{i}]" if info.has_audio else "") for i in range(n))
        chain.append(f"{pairs}concat=n={n}:v=1:a={1 if info.has_audio else 0}[vc]"
                     + ("[ac]" if info.has_audio else ""))
        last, audio = "vc", "ac"
        if transition == "flash":
            t = 0.0
            for part in parts[:-1]:
                t += part.duration
                chain.append(f"[{last}]drawbox=x=0:y=0:w=iw:h=ih:color=white@0.85:t=fill:"
                             f"enable='between(t,{t - 0.04:.3f},{t + 0.08:.3f})'[fl{int(t * 1000)}]")
                last = f"fl{int(t * 1000)}"
    else:
        last, audio = parts_v[0], "pa0"

    if ass_path is not None:
        chain.append(f"[{last}]ass={_filter_path(ass_path)}:fontsdir={_filter_path(FONTS_DIR)}[v1]")
        last = "v1"
    wm_path = Path(watermark.image_path) if watermark.image_path else None
    if watermark.enabled and wm_path and wm_path.exists():
        inputs += ["-i", str(wm_path)]
        logo_w = max(2, int(spec.width * watermark.scale))
        m = watermark.margin
        pos = {
            "top-left": (f"{m}", f"{m}"),
            "top-right": (f"W-w-{m}", f"{m}"),
            "bottom-left": (f"{m}", f"H-h-{m}"),
            "bottom-right": (f"W-w-{m}", f"H-h-{m}"),
        }[watermark.position]
        chain.append(f"[{n}:v]scale={logo_w}:-1,format=rgba,"
                     f"colorchannelmixer=aa={watermark.opacity:.2f}[wm]")
        chain.append(f"[{last}][wm]overlay={pos[0]}:{pos[1]}[v2]")
        last = "v2"
    if spec.fps:
        chain.append(f"[{last}]fps={spec.fps:g}[v3]")
        last = "v3"

    cmd = [ffmpeg_bin(), "-y", "-v", "error", "-progress", "pipe:1", "-nostats", *inputs,
           "-filter_complex", ";".join(chain), "-map", f"[{last}]"]
    if info.has_audio:
        cmd += ["-map", f"[{audio}]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += _encoder_args(spec) + ["-movflags", "+faststart", str(out_path)]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    assert proc.stdout is not None
    for line in proc.stdout:
        if progress and line.startswith("out_time_us="):
            try:
                progress(min(int(line.split("=")[1]) / 1e6 / duration, 1.0))
            except ValueError:
                pass
    stderr = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        tail = "\n".join(stderr.strip().splitlines()[-15:])
        raise MediaError(f"Render gagal:\n{tail}")
    return out_path
