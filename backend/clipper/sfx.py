"""Efek suara buatan sendiri (tanpa file luar, tanpa urusan lisensi).

Disintesis dengan numpy lalu disimpan sebagai WAV stereo 48 kHz:
- whoosh : desir naik yang memuncak tepat di kilatan teaser -> judul
- hit    : dentuman rendah + klik saat judul besar muncul
- swish  : desir pendek dan pelan di antara potongan teaser
Puncak (PEAK) tiap efek dipakai render agar efek "kena" tepat di titik sambungan.
"""
from __future__ import annotations

import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RATE = 48000
SFX_VERSION = 1  # naikkan bila suara diubah, supaya file cache dibuat ulang

# detik dari awal file sampai puncaknya
PEAK = {"whoosh": 0.36, "hit": 0.0, "swish": 0.09}
# Level LEVEL disetel (dan disetujui pengguna) pada podcast Bikin Podcast: RMS rentang klip ±-18 dBFS. Video yang lebih pelan/keras
# disesuaikan (`speech_gain`) supaya efek selalu terdengar sedikit di atas suara bicara, tidak mengagetkan.
REF_SPEECH_DB = -18.0
# volume dasar tiap efek (dikali hook.sfx_volume)
LEVEL = {"whoosh": 0.45, "hit": 0.6, "swish": 0.25}


@dataclass
class SfxEvent:
    name: str     # whoosh | hit | swish
    at: float     # detik di video output, tempat puncak efek
    volume: float = 1.0

    @property
    def start(self) -> float:
        return max(self.at - PEAK[self.name], 0.0)

    @property
    def offset(self) -> float:
        """Bagian awal file yang dilewati bila puncaknya terlalu dekat awal video."""
        return max(PEAK[self.name] - self.at, 0.0)


def _sweep_noise(n: int, f0: float, f1: float, rng: np.random.Generator, q: float = 0.6) -> np.ndarray:
    """Noise lewat band-pass (state-variable filter) yang frekuensinya bergeser f0 -> f1 (log)."""
    noise = rng.standard_normal(n)
    freqs = np.geomspace(f0, f1, n)
    coef = 2 * np.sin(np.pi * np.minimum(freqs, RATE / 6) / RATE)
    low = band = 0.0
    out = np.empty(n)
    for i in range(n):
        f = coef[i]
        high = noise[i] - low - q * band
        band += f * high
        low += f * band
        out[i] = band
    return out


def _whoosh(rng: np.random.Generator) -> np.ndarray:
    dur, peak = 0.62, PEAK["whoosh"]
    n = int(dur * RATE)
    t = np.arange(n) / RATE
    k = int(peak * RATE)
    sig = np.concatenate([_sweep_noise(k, 250, 3200, rng), _sweep_noise(n - k, 3200, 900, rng)])
    env = np.where(t < peak, (t / peak) ** 2.2, np.exp(-(t - peak) / 0.08))
    return sig * env


def _hit(rng: np.random.Generator) -> np.ndarray:
    dur = 0.9
    n = int(dur * RATE)
    t = np.arange(n) / RATE
    freq = 42 + 70 * np.exp(-t / 0.05)               # nada turun cepat: "dum"
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    body = np.sin(phase) * np.exp(-t / 0.22)
    click = _sweep_noise(n, 3500, 1200, rng, q=1.2) * np.exp(-t / 0.012)
    sig = np.tanh(2.2 * (body + 0.5 * click / (np.abs(click).max() + 1e-9)))  # sedikit saturasi = "tebal"
    fade_in = np.minimum(t / 0.002, 1.0)
    return sig * fade_in


def _swish(rng: np.random.Generator) -> np.ndarray:
    dur, peak = 0.22, PEAK["swish"]
    n = int(dur * RATE)
    t = np.arange(n) / RATE
    sig = _sweep_noise(n, 1800, 6000, rng, q=0.8)
    env = np.where(t < peak, (t / peak) ** 1.5, np.exp(-(t - peak) / 0.03))
    return sig * env


_MAKERS = {"whoosh": _whoosh, "hit": _hit, "swish": _swish}


def synth(name: str) -> np.ndarray:
    """Sinyal mono float (-1..1), puncak dinormalisasi ke -1 dBFS."""
    sig = _MAKERS[name](np.random.default_rng(7))
    return sig / (np.abs(sig).max() + 1e-9) * 0.89


def write_wav(sig: np.ndarray, path: Path) -> Path:
    pcm = (np.clip(sig, -1, 1) * 32767).astype(np.int16)
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(stereo.tobytes())
    return path


def ensure_sfx(folder: Path) -> dict[str, Path]:
    """Buat (sekali) file WAV semua efek di `folder`, kembalikan {nama: path}."""
    paths = {}
    for name in _MAKERS:
        path = folder / f"{name}-v{SFX_VERSION}.wav"
        if not path.exists():
            write_wav(synth(name), path)
        paths[name] = path
    return paths


def speech_gain(source: Path, start: float, end: float) -> float:
    """Pengali volume efek dari kerasnya suara bicara di rentang klip (1,0 bila gagal diukur)."""
    from .media import ffmpeg_bin

    try:
        out = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-ss", f"{start:.3f}", "-t", f"{max(end - start, 0.5):.3f}",
             "-i", str(source), "-vn", "-af", "astats=measure_overall=RMS_level:measure_perchannel=none",
             "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120).stderr
        m = re.findall(r"RMS level dB:\s*(-?[\d.]+|-inf)", out)
        level = float(m[-1]) if m and m[-1] != "-inf" else None
    except (OSError, subprocess.SubprocessError, ValueError):
        level = None
    if level is None:
        return 1.0
    return float(min(max(10 ** ((level - REF_SPEECH_DB) / 20), 0.3), 1.5))


def plan_events(part_kinds: list[tuple[str, float, bool]], title_shown: bool, volume: float = 1.0) -> list[SfxEvent]:
    """Tentukan efek dari daftar potongan (kind, durasi, contiguous) berurutan.

    - whoosh di sambungan teaser -> klip utama (tempat kilatan)
    - swish di sambungan antar-potongan teaser
    - hit saat judul muncul (awal klip utama)
    """
    if volume <= 0:
        return []
    events: list[SfxEvent] = []
    t = 0.0
    title_at = None
    for i, (kind, dur, contiguous) in enumerate(part_kinds):
        if i and not contiguous:
            prev = part_kinds[i - 1][0]
            if prev == "teaser" and kind == "teaser":
                events.append(SfxEvent("swish", t, LEVEL["swish"] * volume))
            elif prev == "teaser" and kind == "main":
                events.append(SfxEvent("whoosh", t, LEVEL["whoosh"] * volume))
        if kind == "main" and title_at is None:
            title_at = t
        t += dur
    if title_shown and title_at is not None:
        events.append(SfxEvent("hit", title_at, LEVEL["hit"] * volume))
    return events
