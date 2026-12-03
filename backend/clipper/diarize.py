"""Diarisasi suara (siapa yang bicara dari audio) memakai sherpa-onnx: tanpa PyTorch, jalan di CPU.

Dipakai untuk 2 orang ketika bacaan mulut gagal pada salah satu wajah. Hasilnya segmen
(mulai, selesai, id_pembicara); id lalu dipetakan ke sisi kiri/kanan lewat korelasi dengan wajah
yang bacaannya masih hidup (`assign_sides`).

Saat render, yang dianalisis HANYA rentang klip/potongan 2 orang (plus sedikit jeda di kedua sisi),
dengan anggapan tepat 2 suara. Jauh lebih cepat daripada seluruh video (video 50 menit: ±26 menit,
dan suaranya malah terpecah jadi puluhan "orang"), dan tidak bergantung pada panjang video.
"""
from __future__ import annotations

import json
import logging
import subprocess
import tarfile
import urllib.request
import wave
from collections import defaultdict
from pathlib import Path

import numpy as np

from .config import default_data_dir
from .media import ffmpeg_bin

log = logging.getLogger(__name__)

_BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
SEG_URL = _BASE + "speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
EMB_URL = _BASE + "speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx"
SEG_DIR = "sherpa-onnx-pyannote-segmentation-3-0"


def model_dir() -> Path:
    return default_data_dir() / "models" / "diarization"


def ensure_models() -> tuple[Path, Path]:
    d = model_dir()
    d.mkdir(parents=True, exist_ok=True)
    seg, emb = d / SEG_DIR / "model.onnx", d / "emb.onnx"
    if not seg.exists():
        print("Mengunduh model segmentasi suara (±7 MB, sekali saja)...")
        tmp = d / "seg.tar.bz2"
        urllib.request.urlretrieve(SEG_URL, tmp)
        with tarfile.open(tmp) as t:
            t.extractall(d)
        tmp.unlink()
    if not emb.exists():
        print("Mengunduh model pengenal suara (±40 MB, sekali saja)...")
        urllib.request.urlretrieve(EMB_URL, emb)
    return seg, emb


def extract_audio(source: Path, out: Path, start: float = 0.0, end: float | None = None) -> Path:
    rng = (["-ss", f"{start:.3f}"] if start > 0 else []) + (["-t", f"{end - start:.3f}"] if end else [])
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", *rng, "-i", str(source), "-vn", "-ac", "1",
                    "-ar", "16000", str(out)], check=True)
    return out


def diarize(source: Path, threshold: float = 0.5, start: float = 0.0, end: float | None = None,
            num_speakers: int = -1, quiet: bool = False) -> list[tuple[float, float, int]]:
    """Segmen (mulai, selesai, id) dalam detik sumber. `start`/`end` membatasi rentang audio;
    `num_speakers` > 0 memaksa jumlah suara (lebih stabil daripada ambang untuk rentang pendek)."""
    try:
        import sherpa_onnx
    except ImportError as e:  # pragma: no cover
        raise SystemExit("Paket sherpa-onnx belum terpasang. Jalankan setup.bat lagi.") from e
    import os

    threads = max(1, min(8, (os.cpu_count() or 2) - 1))
    seg, emb = ensure_models()
    wav = source.parent / "diarize-16k.wav"
    try:
        extract_audio(source, wav, start, end)
        with wave.open(str(wav)) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    finally:
        wav.unlink(missing_ok=True)
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)),
            num_threads=threads),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(emb), num_threads=threads),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=num_speakers, threshold=threshold),
        min_duration_on=0.2, min_duration_off=0.3)
    import time

    t0, last = time.time(), [0.0]

    def progress(done: int, total: int) -> int:
        """Cetak persen dan perkiraan sisa waktu (paling sering tiap 5 detik)."""
        now = time.time()
        if not quiet and total > 0 and (now - last[0] >= 5 or done >= total):
            last[0] = now
            frac = done / total
            left = (now - t0) * (1 - frac) / frac if frac > 0.02 else None
            eta = f", sisa sekitar {max(1, round(left / 60))} menit" if left is not None else ""
            print(f"\r  Analisis suara: {frac * 100:.0f}%{eta}      ", end="", flush=True)
        return 0

    if len(audio) < 16000:  # < 1 detik: tidak ada yang bisa dianalisis
        return []
    res = sherpa_onnx.OfflineSpeakerDiarization(cfg).process(audio, callback=progress).sort_by_start_time()
    if not quiet:
        print()
    return [(float(r.start) + start, float(r.end) + start, int(r.speaker)) for r in res]


def save(segs, path: Path) -> None:
    path.write_text(json.dumps({"segments": segs, "stats": {}}), encoding="utf-8")


def load(path: Path) -> list[tuple[float, float, int]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw["segments"]
    return [(a, b, int(s)) for a, b, s in raw]


def _speakers_at(segs, t: float) -> list[int]:
    return [s for a, b, s in segs if a <= t < b]


def accumulate_stats(stats: dict[int, list[float]], segs, times, mouth: np.ndarray, seen: np.ndarray) -> None:
    """Tambahkan (jumlah sampel, jumlah bacaan mulut kiri) per id pembicara; hanya saat satu suara
    aktif dan kedua wajah terlihat."""
    for i, t in enumerate(times):
        spk = _speakers_at(segs, t)
        if len(spk) != 1 or not seen[i].all():
            continue
        st = stats.setdefault(spk[0], [0, 0.0])
        st[0] += 1
        st[1] += float(mouth[i, 0])


def sides_from_stats(stats: dict[int, list[float]]) -> dict[int, int]:
    """Petakan id pembicara -> 0 (kiri) / 1 (kanan). Wajah kiri hampir selalu terbaca MediaPipe, jadi
    orang yang mulut kirinya jarang terbuka saat ia bicara dianggap orang di kanan."""
    means = {k: v[1] / v[0] for k, v in stats.items() if v[0] >= 5}
    if not means:
        return {}
    # orang yang mulut kirinya paling hidup = orang di kiri. Lantai MIN_LEFT_MOUTH: bila mulut kiri
    # nyaris diam untuk SEMUA suara (mis. jendela pendek yang hanya berisi orang kanan, dipecah jadi
    # 2 suara), semuanya dianggap orang kanan, bukan salah satunya dipaksa jadi "kiri".
    ref = max(max(means.values()), MIN_LEFT_MOUTH)
    return {k: (0 if m >= 0.5 * ref else 1) for k, m in means.items()}


def assign_sides(segs, parts) -> dict[int, int]:
    stats: dict[int, list[float]] = {}
    for part in parts:
        accumulate_stats(stats, segs, part.times, part.mouth, part.seen)
    return sides_from_stats(stats)


MIN_LEFT_MOUTH = 0.05  # median bacaan mulut orang yang sedang bicara ±0,09
WINDOW_PAD = 5.0     # detik audio tambahan di kiri-kanan rentang yang dianalisis
ID_STRIDE = 100      # id suara jendela ke-k = k*ID_STRIDE + id lokal (unik antar-jendela)


class Voice:
    """Pemilih pembicara dari suara untuk satu proyek.

    Tiap rentang 2 orang (klip atau potongan teaser) dianalisis sendiri sebagai satu "jendela"
    (rentang + WINDOW_PAD), dengan anggapan 2 suara, lalu disimpan di diarization.json sehingga
    render ulang tidak menganalisis lagi. Id suara unik per jendela; pemetaan id -> sisi memakai
    statistik mulut kiri (sama seperti sebelumnya), jadi tiap jendela dipetakan sendiri.
    Berkas lama hasil analisis seluruh video (tanpa "windows") diabaikan dan diganti."""

    def __init__(self, project_dir: Path, source: Path, threshold: float = 0.5, num_speakers: int = 2):
        self.path = project_dir / "diarization.json"
        self.source, self.threshold, self.num_speakers = source, threshold, num_speakers
        self.windows: list[list[float]] = []            # [mulai, selesai] per jendela
        self.segs: list[tuple[float, float, int]] = []  # semua jendela; id = k*ID_STRIDE + lokal
        self.stats: dict[int, list[float]] = {}
        self.failed = False
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict) and "windows" in raw:
            self.windows = [list(map(float, w)) for w in raw["windows"]]
            self.segs = [(a, b, int(s)) for a, b, s in raw["segments"]]
            self.stats = {int(k): v for k, v in raw.get("stats", {}).items()}
        else:
            log.info("diarization.json lama (seluruh video) diganti analisis per klip")

    def _window_for(self, t0: float, t1: float) -> int | None:
        """Indeks jendela yang mencakup [t0, t1]; dianalisis dulu bila belum ada. None bila gagal."""
        self._load()
        for k, (a, b) in enumerate(self.windows):
            if a <= t0 + 0.01 and t1 - 0.01 <= b:
                return k
        if self.failed:
            return None
        a, b = max(t0 - WINDOW_PAD, 0.0), t1 + WINDOW_PAD
        try:
            import time

            t_start = time.time()
            print(f"  Analisis suara {b - a:.0f} dtk audio (perkiraan {max(5, round((b - a) * 0.4))} dtk)...",
                  end="", flush=True)
            local = diarize(self.source, self.threshold, start=a, end=b,
                            num_speakers=self.num_speakers, quiet=True)
            print(f" selesai {time.time() - t_start:.0f} dtk")
        except (Exception, SystemExit) as e:  # model tak bisa diunduh, paket belum ada, dll.
            print()
            log.warning("Diarisasi suara dilewati: %s", e)
            self.failed = True
            return None
        k = len(self.windows)
        self.windows.append([a, b])
        self.segs += [(s0, s1, k * ID_STRIDE + spk) for s0, s1, spk in local]
        self._save()
        return k

    def _save(self) -> None:
        try:
            self.path.write_text(json.dumps({"windows": self.windows, "segments": self.segs,
                                             "stats": {str(k): v for k, v in self.stats.items()}}),
                                 encoding="utf-8")
        except OSError:
            pass

    def choose(self, abs_times: list[float], mouth: np.ndarray, seen: np.ndarray,
               min_shot: float) -> list[int] | None:
        """Pilihan per sampel (0 kiri / 1 kanan) atau None bila suara tak bisa dipakai di rentang ini."""
        if not abs_times:
            return None
        k = self._window_for(min(abs_times), max(abs_times))
        if k is None:
            return None
        segs = [sg for sg in self.segs if sg[2] // ID_STRIDE == k]
        accumulate_stats(self.stats, segs, abs_times, mouth, seen)
        sides = sides_from_stats(self.stats)
        if not sides or not any(s in sides for t in abs_times for s in _speakers_at(segs, t)):
            return None
        self._save()
        return pick_by_voice(abs_times, segs, sides, min_shot)


def pick_by_voice(times: list[float], segs, sides: dict[int, int], min_shot: float = 1.5) -> list[int]:
    """Pilihan per sampel dari segmen suara; saat hening/tak dikenal bertahan di pilihan sebelumnya.
    Pergantian butuh minimal `min_shot` detik sejak pergantian sebelumnya (sama seperti pick_speakers)."""
    out, current, shot_start = [], 0, times[0] if times else 0.0
    for t in times:
        sides_now = {sides[s] for s in _speakers_at(segs, t) if s in sides}
        if len(sides_now) == 1:
            want = sides_now.pop()
            if want != current and t - shot_start >= min_shot:
                current, shot_start = want, t
        out.append(current)
    return out
