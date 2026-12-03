"""Efek suara buatan sendiri (tanpa file luar, tanpa urusan lisensi).

Disintesis dengan numpy lalu disimpan sebagai WAV stereo 48 kHz. Tiap set (issue #70) punya tiga efek:
- whoosh : desir yang memuncak tepat di sambungan teaser -> judul
- hit    : dentuman saat judul besar muncul
- swish  : desir pendek dan pelan di antara potongan teaser
Set: classic (sejak awal, disetujui pengguna), soft, punchy, digital, cinematic.
Puncak (PEAKS) tiap efek dipakai render agar efek "kena" tepat di titik sambungan.
"""
from __future__ import annotations

import io
import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RATE = 48000
SFX_VERSION = 1  # naikkan bila suara diubah, supaya file cache dibuat ulang

SETS = ("classic", "soft", "punchy", "digital", "cinematic")
NAMES = ("whoosh", "hit", "swish")
# detik dari awal file sampai puncaknya, per set
PEAKS = {
    "classic": {"whoosh": 0.36, "hit": 0.0, "swish": 0.09},
    "soft": {"whoosh": 0.5, "hit": 0.0, "swish": 0.1},
    "punchy": {"whoosh": 0.26, "hit": 0.0, "swish": 0.06},
    "digital": {"whoosh": 0.3, "hit": 0.0, "swish": 0.0},
    "cinematic": {"whoosh": 1.0, "hit": 0.0, "swish": 0.12},
}
PEAK = PEAKS["classic"]  # nama lama
# Level LEVEL disetel (dan disetujui pengguna) pada podcast Bikin Podcast: RMS rentang klip ±-18 dBFS. Video yang lebih pelan/keras
# disesuaikan (`speech_gain`) supaya efek selalu terdengar sedikit di atas suara bicara, tidak mengagetkan.
REF_SPEECH_DB = -18.0
# volume dasar tiap efek (dikali hook.sfx_volume dan SET_GAIN)
LEVEL = {"whoosh": 0.45, "hit": 0.6, "swish": 0.25}
SET_GAIN = {"classic": 1.0, "soft": 0.8, "punchy": 1.0, "digital": 0.75, "cinematic": 0.9}


@dataclass
class SfxEvent:
    name: str     # whoosh | hit | swish
    at: float     # detik di video output, tempat puncak efek
    volume: float = 1.0
    sfx_set: str = "classic"

    @property
    def peak(self) -> float:
        return PEAKS.get(self.sfx_set, PEAK)[self.name]

    @property
    def start(self) -> float:
        return max(self.at - self.peak, 0.0)

    @property
    def offset(self) -> float:
        """Bagian awal file yang dilewati bila puncaknya terlalu dekat awal video."""
        return max(self.peak - self.at, 0.0)


# --- bahan dasar ---------------------------------------------------------------------------------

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


def _tone(freq: np.ndarray, kind: str = "sine") -> np.ndarray:
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    if kind == "square":
        return np.sign(np.sin(phase))
    if kind == "saw":
        return 2 * ((phase / (2 * np.pi)) % 1.0) - 1
    return np.sin(phase)


def _lowpass(sig: np.ndarray, cutoff: float) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / RATE)
    out = np.empty_like(sig)
    y = 0.0
    for i, x in enumerate(sig):
        y = (1 - a) * x + a * y
        out[i] = y
    return out


def _crush(sig: np.ndarray, bits: int, hold: int) -> np.ndarray:
    """Bitcrush: resolusi rendah + sampel ditahan (suara "digital")."""
    held = np.repeat(sig[::hold], hold)[: len(sig)]
    steps = 2 ** (bits - 1)
    return np.round(held * steps) / steps


def _rise_fall(t: np.ndarray, peak: float, power: float, decay: float) -> np.ndarray:
    return np.where(t < peak, (t / peak) ** power, np.exp(-(t - peak) / decay))


def _time(dur: float) -> tuple[int, np.ndarray]:
    n = int(dur * RATE)
    return n, np.arange(n) / RATE


# --- classic (sejak awal; jangan diubah, sudah disetujui pengguna) ----------------------------------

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


# --- soft: lembut, cocok untuk konten edukasi yang tenang --------------------------------------------

def _soft_whoosh(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["soft"]["whoosh"]
    n, t = _time(0.85)
    k = int(peak * RATE)
    sig = np.concatenate([_sweep_noise(k, 300, 1800, rng, q=1.0), _sweep_noise(n - k, 1800, 600, rng, q=1.0)])
    return _lowpass(sig, 2500) * _rise_fall(t, peak, 1.5, 0.15)


def _soft_hit(rng: np.random.Generator) -> np.ndarray:
    n, t = _time(0.7)
    body = _tone(55 + 25 * np.exp(-t / 0.04)) * np.exp(-t / 0.16)
    return body * np.minimum(t / 0.004, 1.0)


def _soft_swish(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["soft"]["swish"]
    n, t = _time(0.28)
    return _sweep_noise(n, 1200, 3000, rng, q=1.0) * _rise_fall(t, peak, 1.3, 0.05)


# --- punchy: tegas dan cepat ---------------------------------------------------------------------------

def _punchy_whoosh(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["punchy"]["whoosh"]
    n, t = _time(0.4)
    k = int(peak * RATE)
    sig = np.concatenate([_sweep_noise(k, 400, 5000, rng, q=0.5), _sweep_noise(n - k, 5000, 1500, rng, q=0.5)])
    return sig * _rise_fall(t, peak, 3.0, 0.045)


def _punchy_hit(rng: np.random.Generator) -> np.ndarray:
    n, t = _time(1.0)
    body = _tone(38 + 90 * np.exp(-t / 0.03)) * np.exp(-t / 0.3)
    click = _sweep_noise(n, 5000, 1500, rng, q=1.4) * np.exp(-t / 0.008)
    sig = np.tanh(2.6 * (body + 0.6 * click / (np.abs(click).max() + 1e-9)))
    return sig * np.minimum(t / 0.001, 1.0)


def _punchy_swish(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["punchy"]["swish"]
    n, t = _time(0.15)
    return _sweep_noise(n, 2500, 8000, rng, q=0.6) * _rise_fall(t, peak, 1.5, 0.025)


# --- digital: bunyi elektronik/glitch ------------------------------------------------------------------

def _digital_whoosh(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["digital"]["whoosh"]
    n, t = _time(0.42)
    zap = _tone(200 * (10 ** (np.minimum(t, peak) / peak)), "saw")  # naik 200 -> 2000 Hz lalu tertahan
    sig = _crush(zap, 4, 6) * _rise_fall(t, peak, 1.2, 0.04)
    return sig


def _digital_hit(rng: np.random.Generator) -> np.ndarray:
    n, t = _time(0.5)
    body = _tone(80 * np.ones(n), "square") * np.exp(-t / 0.09)
    gate = ((t * 1000) % 60 < 30) | (t < 0.03)  # "gagap" 3 kali di awal
    noise = rng.standard_normal(n) * np.exp(-t / 0.05) * gate
    return _crush(0.7 * body + 0.4 * noise, 5, 4) * np.minimum(t / 0.001, 1.0)


def _digital_swish(rng: np.random.Generator) -> np.ndarray:
    n, t = _time(0.08)
    blip = _tone(1800 + 1400 * t / 0.08, "square") * np.exp(-t / 0.025)
    return _crush(blip, 4, 3)


# --- cinematic: riser panjang ke dentuman besar --------------------------------------------------------

def _cinematic_whoosh(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["cinematic"]["whoosh"]
    n, t = _time(1.25)
    k = int(peak * RATE)
    noise = np.concatenate([_sweep_noise(k, 150, 4000, rng, q=0.7), _sweep_noise(n - k, 4000, 800, rng, q=0.7)])
    noise /= np.abs(noise).max() + 1e-9
    riser = _tone(100 + 300 * np.minimum(t / peak, 1.0) ** 2)
    return (0.8 * noise + 0.35 * riser) * _rise_fall(t, peak, 2.5, 0.09)


def _cinematic_hit(rng: np.random.Generator) -> np.ndarray:
    n, t = _time(2.0)
    boom = _tone(32 + 30 * np.exp(-t / 0.08)) * np.exp(-t / 0.6)
    burst = _lowpass(rng.standard_normal(n), 900) * np.exp(-t / 0.12)
    burst /= np.abs(burst).max() + 1e-9
    return np.tanh(1.6 * (boom + 0.5 * burst)) * np.minimum(t / 0.002, 1.0)


def _cinematic_swish(rng: np.random.Generator) -> np.ndarray:
    peak = PEAKS["cinematic"]["swish"]
    n, t = _time(0.38)
    shimmer = sum(_tone(f * np.ones(n)) for f in (3100, 4300, 5600)) * (0.6 + 0.4 * np.sin(2 * np.pi * 28 * t))
    air = _sweep_noise(n, 2000, 7000, rng, q=0.9)
    air /= np.abs(air).max() + 1e-9
    return (0.25 * shimmer + air) * _rise_fall(t, peak, 1.4, 0.07)


_MAKERS = {
    "classic": {"whoosh": _whoosh, "hit": _hit, "swish": _swish},
    "soft": {"whoosh": _soft_whoosh, "hit": _soft_hit, "swish": _soft_swish},
    "punchy": {"whoosh": _punchy_whoosh, "hit": _punchy_hit, "swish": _punchy_swish},
    "digital": {"whoosh": _digital_whoosh, "hit": _digital_hit, "swish": _digital_swish},
    "cinematic": {"whoosh": _cinematic_whoosh, "hit": _cinematic_hit, "swish": _cinematic_swish},
}


def synth(name: str, sfx_set: str = "classic") -> np.ndarray:
    """Sinyal mono float (-1..1), puncak dinormalisasi ke -1 dBFS."""
    sig = _MAKERS.get(sfx_set, _MAKERS["classic"])[name](np.random.default_rng(7))
    return sig / (np.abs(sig).max() + 1e-9) * 0.89


def _wav_bytes(sig: np.ndarray) -> bytes:
    pcm = (np.clip(sig, -1, 1) * 32767).astype(np.int16)
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(stereo.tobytes())
    return buf.getvalue()


def write_wav(sig: np.ndarray, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_wav_bytes(sig))
    return path


def ensure_sfx(folder: Path, sfx_set: str = "classic") -> dict[str, Path]:
    """Buat (sekali) file WAV efek satu set di `folder`, kembalikan {nama: path}."""
    sfx_set = sfx_set if sfx_set in _MAKERS else "classic"
    prefix = "" if sfx_set == "classic" else f"{sfx_set}-"  # nama file lama untuk classic tetap dipakai
    paths = {}
    for name in NAMES:
        path = folder / f"{prefix}{name}-v{SFX_VERSION}.wav"
        if not path.exists():
            write_wav(synth(name, sfx_set), path)
        paths[name] = path
    return paths


def demo_wav(sfx_set: str, volume: float = 1.0) -> bytes:
    """Contoh untuk tombol "Dengarkan": swish, swish, whoosh, lalu hit (urutan seperti di klip)."""
    gain = SET_GAIN.get(sfx_set, 1.0) * volume
    plan = [("swish", 0.35), ("swish", 0.9), ("whoosh", 1.9), ("hit", 1.95)]  # (efek, detik puncak)
    sigs = {name: synth(name, sfx_set) * LEVEL[name] * gain for name in NAMES}
    peaks = PEAKS.get(sfx_set, PEAK)
    out = np.zeros(int(4.2 * RATE))
    for name, at in plan:
        sig = sigs[name]
        start = int((at - peaks[name]) * RATE)
        skip = max(-start, 0)
        start = max(start, 0)
        part = sig[skip: skip + len(out) - start]
        out[start: start + len(part)] += part
    return _wav_bytes(out / max(np.abs(out).max() / 0.89, 1.0))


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


def plan_events(part_kinds: list[tuple[str, float, bool]], title_shown: bool, volume: float = 1.0,
                sfx_set: str = "classic") -> list[SfxEvent]:
    """Tentukan efek dari daftar potongan (kind, durasi, contiguous) berurutan.

    - whoosh di sambungan teaser -> klip utama (tempat kilatan)
    - swish di sambungan antar-potongan teaser
    - hit saat judul muncul (awal klip utama)
    """
    if volume <= 0:
        return []
    sfx_set = sfx_set if sfx_set in _MAKERS else "classic"
    volume *= SET_GAIN[sfx_set]
    events: list[SfxEvent] = []
    t = 0.0
    title_at = None
    for i, (kind, dur, contiguous) in enumerate(part_kinds):
        if i and not contiguous:
            prev = part_kinds[i - 1][0]
            if prev == "teaser" and kind == "teaser":
                events.append(SfxEvent("swish", t, LEVEL["swish"] * volume, sfx_set))
            elif prev == "teaser" and kind == "main":
                events.append(SfxEvent("whoosh", t, LEVEL["whoosh"] * volume, sfx_set))
        if kind == "main" and title_at is None:
            title_at = t
        t += dur
    if title_shown and title_at is not None:
        events.append(SfxEvent("hit", title_at, LEVEL["hit"] * volume, sfx_set))
    return events
