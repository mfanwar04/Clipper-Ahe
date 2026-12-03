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
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg))),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(emb)),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=threshold),
        min_duration_on=0.2, min_duration_off=0.3)
    res = sherpa_onnx.OfflineSpeakerDiarization(cfg).process(audio).sort_by_start_time()
    return [(float(r.start), float(r.end), int(r.speaker)) for r in res]


def save(segs, path: Path) -> None:
    path.write_text(json.dumps(segs), encoding="utf-8")


def load(path: Path) -> list[tuple[float, float, int]]:
    return [(a, b, int(s)) for a, b, s in json.loads(path.read_text(encoding="utf-8"))]


def _speakers_at(segs, t: float) -> list[int]:
    return [s for a, b, s in segs if a <= t < b]


def assign_sides(segs, parts) -> dict[int, int]:
    """Petakan id pembicara -> 0 (kiri) / 1 (kanan). Wajah kiri hampir selalu terbaca MediaPipe, jadi
    orang yang mulut kirinya jarang terbuka saat ia bicara dianggap orang di kanan."""
    acc: dict[int, list[float]] = defaultdict(lambda: [0, 0.0])
    for part in parts:
        for i, t in enumerate(part.times):
            spk = _speakers_at(segs, t)
            if len(spk) != 1 or not part.seen[i].all():
                continue
            acc[spk[0]][0] += 1
            acc[spk[0]][1] += part.mouth[i, 0]
    stats = {k: v[1] / v[0] for k, v in acc.items() if v[0] >= 5}
    if not stats:
        return {}
    ref = max(stats.values())  # orang yang mulut kirinya paling hidup = orang di kiri
    return {k: (0 if m >= 0.5 * ref else 1) for k, m in stats.items()}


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
