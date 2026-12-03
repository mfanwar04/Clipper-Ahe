"""Diarisasi suara (siapa yang bicara dari audio) memakai sherpa-onnx: tanpa PyTorch, jalan di CPU.

Dipakai untuk 2 orang ketika bacaan mulut gagal pada salah satu wajah. Hasilnya segmen
(mulai, selesai, id_pembicara) untuk seluruh audio; id lalu dipetakan ke sisi kiri/kanan lewat
korelasi dengan wajah yang bacaannya masih hidup (`assign_sides`).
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


def extract_audio(source: Path, out: Path) -> Path:
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
                    str(out)], check=True)
    return out


def diarize(source: Path, threshold: float = 0.5) -> list[tuple[float, float, int]]:
    try:
        import sherpa_onnx
    except ImportError as e:  # pragma: no cover
        raise SystemExit("Paket sherpa-onnx belum terpasang. Jalankan setup.bat lagi.") from e
    import os

    threads = max(1, min(8, (os.cpu_count() or 2) - 1))
    seg, emb = ensure_models()
    wav = source.parent / "diarize-16k.wav"
    try:
        extract_audio(source, wav)
        with wave.open(str(wav)) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    finally:
        wav.unlink(missing_ok=True)
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)),
            num_threads=threads),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(emb), num_threads=threads),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=threshold),
        min_duration_on=0.2, min_duration_off=0.3)
    import time

    t0, last = time.time(), [0.0]

    def progress(done: int, total: int) -> int:
        """Cetak persen dan perkiraan sisa waktu (paling sering tiap 5 detik)."""
        now = time.time()
        if total > 0 and (now - last[0] >= 5 or done >= total):
            last[0] = now
            frac = done / total
            left = (now - t0) * (1 - frac) / frac if frac > 0.02 else None
            eta = f", sisa sekitar {max(1, round(left / 60))} menit" if left is not None else ""
            print(f"\r  Analisis suara: {frac * 100:.0f}%{eta}      ", end="", flush=True)
        return 0

    res = sherpa_onnx.OfflineSpeakerDiarization(cfg).process(audio, callback=progress).sort_by_start_time()
    print()
    return [(float(r.start), float(r.end), int(r.speaker)) for r in res]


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
    ref = max(means.values())  # orang yang mulut kirinya paling hidup = orang di kiri
    return {k: (0 if m >= 0.5 * ref else 1) for k, m in means.items()}


def assign_sides(segs, parts) -> dict[int, int]:
    stats: dict[int, list[float]] = {}
    for part in parts:
        accumulate_stats(stats, segs, part.times, part.mouth, part.seen)
    return sides_from_stats(stats)


class Voice:
    """Pemilih pembicara dari suara untuk satu proyek. Analisis suara seluruh video dijalankan sekali
    (lambat, ±5 menit untuk 13 menit video) saat pertama dibutuhkan, lalu disimpan di diarization.json.
    Statistik pemetaan id->sisi ikut disimpan supaya makin stabil setiap klip baru."""

    def __init__(self, project_dir: Path, source: Path, threshold: float = 0.5):
        self.path = project_dir / "diarization.json"
        self.source, self.threshold = source, threshold
        self.segs: list[tuple[float, float, int]] | None = None
        self.stats: dict[int, list[float]] = {}
        self.failed = False

    def _ensure(self) -> bool:
        if self.failed:
            return False
        if self.segs is None:
            try:
                if self.path.exists():
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self.segs = [(a, b, int(s)) for a, b, s in raw["segments"]]
                        self.stats = {int(k): v for k, v in raw.get("stats", {}).items()}
                    else:  # format lama: hanya daftar segmen
                        self.segs = [(a, b, int(s)) for a, b, s in raw]
                else:
                    print("Menganalisis suara untuk menentukan siapa yang bicara "
                          "(sekali per video, bisa beberapa menit)...")
                    self.segs = diarize(self.source, self.threshold)
                    self._save()
            except (Exception, SystemExit) as e:  # model tak bisa diunduh, paket belum ada, dll.
                log.warning("Diarisasi suara dilewati: %s", e)
                self.failed = True
                return False
        return True

    def _save(self) -> None:
        self.path.write_text(json.dumps({"segments": self.segs,
                                         "stats": {str(k): v for k, v in self.stats.items()}}), encoding="utf-8")

    def choose(self, abs_times: list[float], mouth: np.ndarray, seen: np.ndarray,
               min_shot: float) -> list[int] | None:
        """Pilihan per sampel (0 kiri / 1 kanan) atau None bila suara tak bisa dipakai di rentang ini."""
        if not abs_times or not self._ensure():
            return None
        accumulate_stats(self.stats, self.segs, abs_times, mouth, seen)
        sides = sides_from_stats(self.stats)
        if not sides or not any(s in sides for t in abs_times for s in _speakers_at(self.segs, t)):
            return None
        try:
            self._save()
        except OSError:
            pass
        return pick_by_voice(abs_times, self.segs, sides, min_shot)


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
