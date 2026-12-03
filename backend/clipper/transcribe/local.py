"""Transkripsi lokal memakai faster-whisper (GPU NVIDIA jika ada, kalau tidak CPU)."""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from typing import Callable

from ..config import default_data_dir
from ..models import Segment, Transcript, Word

log = logging.getLogger(__name__)

# Windows tanpa Developer Mode tidak mendukung symlink; cache tetap jalan, jadi peringatannya dibisukan
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def _register_cuda_dlls() -> None:
    """Di Windows, library CUDA dari paket pip nvidia-* perlu didaftarkan agar bisa dimuat."""
    if sys.platform != "win32":
        return
    try:
        import nvidia  # type: ignore
    except ImportError:
        return
    for base in getattr(nvidia, "__path__", []):
        for sub in Path(base).iterdir():
            bin_dir = sub / "bin"
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def _load_model(model_name: str, device: str, compute_type: str = "auto"):
    from faster_whisper import WhisperModel

    _register_cuda_dlls()
    root = str(default_data_dir() / "models" / "whisper")
    attempts = []
    if device in ("auto", "cuda"):
        # int8_float16 muat di GPU 4 GB (GTX 1650)
        attempts.append(("cuda", "int8_float16" if compute_type == "auto" else compute_type))
    if device in ("auto", "cpu"):
        cpu_compute = compute_type if compute_type in ("int8", "float32") else "int8"
        attempts.append(("cpu", cpu_compute))
    last_error: Exception | None = None
    for dev, compute in attempts:
        try:
            model = WhisperModel(model_name, device=dev, compute_type=compute, download_root=root)
            log.info("Whisper %s dimuat di %s (%s)", model_name, dev, compute)
            return model, f"{dev}/{compute}"
        except Exception as exc:  # CUDA tidak tersedia, driver lama, dll.
            log.warning("Gagal memuat Whisper di %s: %s", dev, exc)
            last_error = exc
    raise RuntimeError(f"Tidak bisa memuat model Whisper: {last_error}")


def load_wav_16k(path: Path):
    """Baca WAV mono 16 kHz (hasil ekstrak FFmpeg) menjadi array float32.

    Dilakukan sendiri agar faster-whisper tidak memakai PyAV, yang versi barunya
    tidak cocok dengan pemanggilan di faster-whisper.
    """
    import wave

    import numpy as np

    with wave.open(str(path), "rb") as wf:
        if wf.getframerate() != 16000 or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            raise RuntimeError("Audio harus WAV mono 16 kHz 16-bit.")
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def fmt_time(t: float) -> str:
    m, s = divmod(int(max(t, 0)), 60)
    return f"{m:02d}:{s:02d}"


def iterate_with_heartbeat(segments, audio_len: float, echo, interval: float = 10.0,
                           quiet: bool = False):
    """Mengiterasi segmen Whisper sambil mencetak penanda jika satu segmen lama tidak muncul.

    quiet=True: hanya cetak penanda macet, tidak mencetak setiap kalimat.
    """
    import queue
    import threading

    q: queue.Queue = queue.Queue()
    done = object()

    def worker() -> None:
        try:
            for seg in segments:
                q.put(seg)
        except Exception as exc:  # noqa: BLE001
            q.put(exc)
        q.put(done)

    threading.Thread(target=worker, daemon=True).start()
    start = last = time.time()
    last_pos = 0.0
    while True:
        try:
            item = q.get(timeout=interval)
        except queue.Empty:
            echo(f"   ... masih memproses, {time.time() - last:.0f} dtk tanpa kalimat baru "
                 f"(terakhir di menit {fmt_time(last_pos)} dari {fmt_time(audio_len)})")
            continue
        if item is done:
            return
        if isinstance(item, Exception):
            raise item
        last, last_pos = time.time(), item.end
        if not quiet:
            echo(f"[{fmt_time(item.start)}] +{time.time() - start:4.0f}s  {item.text.strip()[:90]}")
        yield item


def transcribe_local(audio: Path, model_name: str, device: str, language: str | None,
                     progress: Callable[[float, str], None] | None = None,
                     compute_type: str = "auto") -> Transcript:
    if progress:
        progress(0.0, "Memuat model Whisper")
    model, used_device = _load_model(model_name, device, compute_type)
    segments_iter, info = model.transcribe(
        load_wav_16k(audio),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,  # mengurangi halusinasi berulang
    )
    duration = float(info.duration or 0)
    segments: list[Segment] = []
    def stalled(line: str) -> None:
        from ..progress import note

        note("  " + line.strip())

    for seg in iterate_with_heartbeat(segments_iter, duration, stalled, interval=20.0, quiet=True):
        words = [
            Word(start=float(w.start), end=float(w.end), text=w.word.strip(),
                 prob=round(float(w.probability), 3) if w.probability is not None else None)
            for w in (seg.words or [])
            if w.word.strip()
        ]
        segments.append(Segment(start=float(seg.start), end=float(seg.end),
                                text=seg.text.strip(), words=words))
        if progress and duration:
            progress(min(seg.end / duration, 1.0), f"Transkripsi ({used_device.upper()})")
        log.info("[%.0f-%.0f] %s", seg.start, seg.end, seg.text.strip()[:70])
    return Transcript(language=info.language or (language or ""), duration=duration, segments=segments)
