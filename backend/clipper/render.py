"""Render satu klip: potong, reframe, subtitle, hook, watermark, lalu encode (NVENC jika ada)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import ExportSettings, WatermarkSettings
from .media import MediaError, VideoInfo, ffmpeg_bin, pick_video_encoder
from .reframe import CropPlan, build_video_filter, effective_zoom
from .subtitles import FONTS_DIR

# transisi teaser -> klip yang dibuat dengan filter xfade FFmpeg (nama pengaturan -> nama xfade)
XFADE = {"black": "fadeblack", "zoom": "zoomin", "slide": "slideleft", "circle": "circleopen", "blur": "hblur"}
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
class MusicMix:
    """Musik latar (issue #111) yang dicampur di bawah suara klip."""
    path: Path
    gain_db: float
    start: float = 0.0       # detik output saat musik mulai (0 = sejak teaser)
    duck: bool = True        # mengecil saat ada suara orang (sidechaincompress dipicu suara klip)
    fade_in: float = 1.0
    fade_out: float = 1.5


def music_filters(k: int, music: MusicMix, duration: float, speech: str) -> tuple[list[str], str, str]:
    """Filter musik dari input `k`. Kembalikan (filter, label suara yang dipakai setelahnya, label musik)."""
    length = max(duration - music.start, 0.1)
    fade_in = min(music.fade_in, length / 3)
    fade_out = min(music.fade_out, length / 3)
    fx = (f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{length:.3f},asetpts=PTS-STARTPTS,"
          f"volume={music.gain_db:.2f}dB,afade=t=in:d={fade_in:.3f},"
          f"afade=t=out:st={max(length - fade_out, 0):.3f}:d={fade_out:.3f}")
    if music.start > 0.001:
        fx += f",adelay={int(round(music.start * 1000))}:all=1"
    chain = [fx + "[mu]"]
    if not music.duck:
        return chain, speech, "[mu]"
    # suara klip memicu kompresor musik: musik turun +-10 dB saat orang bicara, naik lagi di jeda
    chain.append(f"[{speech}]asplit=2[sp][key]")
    chain.append("[mu][key]sidechaincompress=threshold=0.015:ratio=6:attack=40:release=600:knee=4[mud]")
    return chain, "sp", "[mud]"


@dataclass
class Part:
    """Satu potongan video sumber dengan rencana crop-nya sendiri."""
    start: float
    end: float
    plan: CropPlan
    zoom: float = 1.0          # zoom statis
    push: float = 0.0          # zoom pelan selama potongan: 0.12 = 100% -> 112% (teaser)
    kind: str = "main"         # teaser | main
    contiguous: bool = False   # lanjutan langsung dari potongan sebelumnya (shot lain, waktu sumber sama)

    @property
    def duration(self) -> float:
        return self.end - self.start


def render_clip(src: Path, info: VideoInfo, parts: list[Part], spec: OutputSpec,
                ass_path: Path | None, watermark: WatermarkSettings, out_path: Path,
                progress: Callable[[float], None] | None = None,
                transition: str = "flash", flash_duration: float = 0.3,
                sfx: list[tuple[Path, float, float, float]] | None = None,
                audio_gain_db: float = 0.0, overlay_path: Path | None = None,
                music: MusicMix | None = None) -> Path:
    """Render satu klip dari beberapa potongan: [teaser ...] + [shot klip utama ...].

    Sambungan:
      teaser -> teaser       : potong langsung (montase cepat)
      teaser -> klip utama   : `transition` (flash = kilatan putih, dip = memudar lewat putih, cut, atau
                               salah satu XFADE), lama `flash_duration`
      shot -> shot berurutan : potong langsung tanpa fade audio (waktu sumbernya bersambung)
    `sfx`: efek suara yang dicampur ke audio, tiap item (file, mulai_detik_output, lewati_detik, volume).
    `audio_gain_db`: penguatan akhir (normalisasi loudness); puncak dibatasi -1 dBFS.
    `music`: musik latar, diulang bila lebih pendek dari klip (`-stream_loop -1`).
    """
    duration = sum(p.duration for p in parts)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    inputs: list[str] = []
    chain: list[str] = []
    parts_v: list[str] = []
    n = len(parts)
    fps = spec.fps or info.fps
    # indeks potongan klip utama pertama: titik transisi dari teaser
    first_main = next((i for i, p in enumerate(parts) if p.kind == "main"), 0)
    for i, part in enumerate(parts):
        inputs += ["-ss", f"{part.start:.3f}", "-t", f"{part.duration:.3f}", "-i", str(src)]
        label = f"pv{i}"
        chain.append(build_video_filter(part.plan, info, spec.width, spec.height, f"{i}:v", label,
                                        zoom=part.zoom))
        fx = []
        if part.push > 0.001 and effective_zoom(part.plan, info, spec.width, spec.height, 1.0 + part.push) > 1:
            frames = max(int(part.duration * fps), 1)
            # zoompan menghasilkan 1 frame per frame masuk: samakan dulu fps-nya dengan output, kalau tidak
            # sumber 25 fps di output 30 fps kehabisan frame dan gambar membeku ±0,5 dtk sebelum sambungan.
            # Diperbesar 2x dulu supaya pembulatan posisi zoom tidak membuat gambar bergetar.
            up = 2 if spec.width <= 1440 else 1  # 4K: tanpa upscale (terlalu berat, getarnya sudah kecil)
            fx.append(f"fps={fps:g},scale={spec.width * up}:{spec.height * up}:flags=bicubic,"
                      f"zoompan=z='1+{part.push:.4f}*on/{frames}':d=1:x='iw/2-(iw/zoom/2)':"
                      f"y='(ih-ih/zoom)*0.2':s={spec.width}x{spec.height}:fps={fps:g}")
        if transition == "dip" and first_main > 0:
            if i == first_main - 1:
                fx.append(f"fade=t=out:st={max(part.duration - 0.09, 0):.3f}:d=0.09:color=white")
            if i == first_main:
                fx.append("fade=t=in:st=0:d=0.14:color=white")
        if fx:
            chain.append(f"[{label}]{','.join(fx)}[{label}f]")
            label = f"{label}f"
        parts_v.append(label)
        if info.has_audio:
            nxt = parts[i + 1] if i + 1 < n else None
            into_main = i == first_main - 1 and first_main > 0
            out_d = 0.0 if (nxt is not None and nxt.contiguous) else (
                0.10 if into_main and transition != "cut" else 0.02)
            in_d = 0.0 if part.contiguous else (0.05 if i == first_main and first_main > 0 else 0.02)
            afx = ["aresample=48000"]
            if in_d:
                afx.append(f"afade=t=in:d={in_d}")
            if out_d:
                afx.append(f"afade=t=out:st={max(part.duration - out_d, 0):.3f}:d={out_d}")
            chain.append(f"[{i}:a]{','.join(afx)}[pa{i}]")
    if n > 1 and transition in XFADE and first_main > 0:
        # xfade (issue #68): frame terakhir teaser ditahan selama transisi lalu dibaurkan ke awal klip utama,
        # sehingga klip utama (judul, subtitle, efek suara) tetap mulai tepat di detik sambungan
        t = sum(p.duration for p in parts[:first_main])
        d = min(max(flash_duration, 0.1), 1.0, parts[first_main].duration)
        norm = f"fps={fps:g},format=yuv420p,settb=AVTB"
        teaser = "".join(f"[{parts_v[i]}]" for i in range(first_main))
        main = "".join(f"[{parts_v[i]}]" for i in range(first_main, n))
        chain.append(f"{teaser}concat=n={first_main}:v=1:a=0,{norm},"
                     f"tpad=stop_mode=clone:stop_duration={d:.3f}[vt]")
        chain.append(f"{main}concat=n={n - first_main}:v=1:a=0,{norm}[vm]")
        chain.append(f"[vt][vm]xfade=transition={XFADE[transition]}:duration={d:.3f}:offset={t:.3f}[vc]")
        if info.has_audio:
            chain.append("".join(f"[pa{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]")
        last, audio = "vc", "ac"
    elif n > 1:
        pairs = "".join(f"[{parts_v[i]}]" + (f"[pa{i}]" if info.has_audio else "") for i in range(n))
        chain.append(f"{pairs}concat=n={n}:v=1:a={1 if info.has_audio else 0}[vc]"
                     + ("[ac]" if info.has_audio else ""))
        last, audio = "vc", "ac"
        if transition == "flash" and first_main > 0:
            t = sum(p.duration for p in parts[:first_main])
            # putih penuh sesaat di sambungan, lalu memudar (lapisan putih beralfa yang digeser ke t)
            fd = max(flash_duration, 0.08)
            hold = min(0.06, fd / 3)
            t0 = max(t - 0.04, 0.0)
            chain.append(f"color=c=white:s={spec.width}x{spec.height}:r={fps:g}:d={fd + 0.04:.3f},"
                         f"format=yuva420p,fade=t=out:st={hold + 0.04:.3f}:d={fd - hold:.3f}:alpha=1,"
                         f"setpts=PTS+{t0:.3f}/TB[fl]")
            chain.append(f"[{last}][fl]overlay=eof_action=pass:"
                         f"enable='between(t,{t0:.3f},{t + fd:.3f})'[flash]")
            last = "flash"
    else:
        last, audio = parts_v[0], "pa0"

    if overlay_path is not None:
        # lapisan caption transparan dari Remotion (subtitles/motion.py), di bawah judul ASS
        k = inputs.count("-i")
        inputs += ["-i", str(overlay_path)]
        chain.append(f"[{k}:v]fps={fps:g},format=yuva444p[ov]")
        chain.append(f"[{last}][ov]overlay=0:0:eof_action=pass:format=auto[vo]")
        last = "vo"
    if ass_path is not None:
        chain.append(f"[{last}]ass={_filter_path(ass_path)}:fontsdir={_filter_path(FONTS_DIR)}[v1]")
        last = "v1"
    wm_path = Path(watermark.image_path) if watermark.image_path else None
    if watermark.enabled and wm_path and wm_path.exists():
        wm_index = inputs.count("-i")
        inputs += ["-i", str(wm_path)]
        logo_w = max(2, int(spec.width * watermark.scale))
        m = watermark.margin
        pos = {
            "top-left": (f"{m}", f"{m}"),
            "top-right": (f"W-w-{m}", f"{m}"),
            "bottom-left": (f"{m}", f"H-h-{m}"),
            "bottom-right": (f"W-w-{m}", f"H-h-{m}"),
        }[watermark.position]
        chain.append(f"[{wm_index}:v]scale={logo_w}:-1,format=rgba,"
                     f"colorchannelmixer=aa={watermark.opacity:.2f}[wm]")
        chain.append(f"[{last}][wm]overlay={pos[0]}:{pos[1]}[v2]")
        last = "v2"
    if spec.fps:
        chain.append(f"[{last}]fps={spec.fps:g}[v3]")
        last = "v3"
    if info.has_audio and (sfx or music):
        mix = []
        for j, (path, start, offset, volume) in enumerate(sfx or []):
            k = inputs.count("-i")
            inputs += ["-i", str(path)]
            chain.append(f"[{k}:a]atrim=start={offset:.3f},asetpts=PTS-STARTPTS,"
                         f"aformat=sample_rates=48000:channel_layouts=stereo,volume={volume:.3f},"
                         f"adelay={int(round(start * 1000))}:all=1[sx{j}]")
            mix.append(f"[sx{j}]")
        chain.append(f"[{audio}]aformat=sample_rates=48000:channel_layouts=stereo[am]")
        speech = "am"
        if music:
            k = inputs.count("-i")
            inputs += ["-stream_loop", "-1", "-i", str(music.path)]
            mfx, speech, label = music_filters(k, music, duration, speech)
            chain += mfx
            mix.append(label)
        chain.append(f"[{speech}]{''.join(mix)}amix=inputs={len(mix) + 1}:duration=first:normalize=0:"
                     f"dropout_transition=0[amx]")
        audio = "amx"
    if info.has_audio and (sfx or music or abs(audio_gain_db) > 0.05):
        # level=0: limiter TIDAK menaikkan volume sendiri; latency=1: tanpa geser 5 ms terhadap gambar
        chain.append(f"[{audio}]volume={audio_gain_db:.2f}dB,"
                     f"alimiter=limit=0.891:level=0:latency=1:attack=3:release=60[afin]")
        audio = "afin"

    cmd = [ffmpeg_bin(), "-y", "-v", "error", "-progress", "pipe:1", "-nostats", *inputs,
           "-filter_complex", ";".join(chain), "-map", f"[{last}]"]
    if info.has_audio:
        cmd += ["-map", f"[{audio}]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += _encoder_args(spec) + ["-movflags", "+faststart", str(out_path)]

    _run_ffmpeg(cmd, duration, progress, out_path)
    return out_path


def _run_ffmpeg(cmd: list[str], duration: float, progress, out_path: Path) -> None:
    """Jalankan FFmpeg dengan `-progress pipe:1`, laporkan persen. Bila dibatalkan (progress melempar
    exception, mis. tombol Batal di web app), proses FFmpeg dihentikan dan file setengah jadi dihapus."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            if progress and line.startswith("out_time_us="):
                try:
                    frac = min(int(line.split("=")[1]) / 1e6 / duration, 1.0)
                except ValueError:
                    continue
                progress(frac)
    except BaseException:
        proc.kill()
        proc.wait()
        Path(out_path).unlink(missing_ok=True)
        raise
    stderr = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        tail = "\n".join(stderr.strip().splitlines()[-15:])
        raise MediaError(f"Render gagal:\n{tail}")
