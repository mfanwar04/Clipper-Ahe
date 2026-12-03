"""Reframe 16:9 -> vertikal: face-tracking 1 orang, gantian pembicara atau atas-bawah untuk 2 orang.

Hasil analisis berupa rencana crop yang diterjemahkan menjadi filter FFmpeg, sehingga render
tetap dilakukan sepenuhnya oleh FFmpeg (cepat, bisa NVENC).
"""
from __future__ import annotations

import contextlib
import logging
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import ReframeSettings
from .media import VideoInfo, ffmpeg_bin

log = logging.getLogger(__name__)

# bungkam peringatan internal MediaPipe/TensorFlow Lite di layar
os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")


@contextlib.contextmanager
def _quiet_native_stderr():
    """Library C++ (MediaPipe, OpenCV) menulis peringatan langsung ke stderr; alihkan sementara."""
    import sys

    try:
        sys.stderr.flush()
        saved = os.dup(2)
    except (OSError, ValueError):
        yield
        return
    devnull = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(devnull, 2)
        yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)
        os.close(devnull)

MODELS_DIR = Path(__file__).resolve().parent / "assets" / "models"
ANALYSIS_WIDTH = 960


# ---------------------------------------------------------------------------
# Analisis wajah
# ---------------------------------------------------------------------------

@dataclass
class Face:
    cx: float  # pusat x (0..1 relatif lebar frame)
    cy: float  # pusat y (0..1)
    w: float   # lebar wajah (0..1)
    h: float
    mouth: float  # keterbukaan mulut (0..1)
    motion: float = 0.0  # gerak piksel di area mulut vs frame sebelumnya (cadangan bila MediaPipe gagal)


@dataclass
class FrameFaces:
    t: float
    faces: list[Face]


def _iter_frames(src: Path, start: float, duration: float, fps: float, info: VideoInfo):
    w = ANALYSIS_WIDTH
    h = int(round(info.height * w / info.width / 2)) * 2
    cmd = [
        ffmpeg_bin(), "-v", "error", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src),
        "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = w * h * 3
    n = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            yield n / fps, np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            n += 1
    finally:
        proc.stdout.close()
        proc.wait()


def analyze_faces(src: Path, start: float, end: float, info: VideoInfo,
                  fps: float = 5.0, progress=None) -> list[FrameFaces]:
    """Deteksi wajah (YuNet, kuat untuk wajah kecil) + bukaan mulut (MediaPipe pada crop wajah).
    `progress(frac)` dipanggil per frame (0..1 dari rentang ini)."""
    with _quiet_native_stderr():
        return _analyze_faces(src, start, end, info, fps, progress)


def _analyze_faces(src: Path, start: float, end: float, info: VideoInfo,
                   fps: float, progress=None) -> list[FrameFaces]:
    import cv2

    detector = None
    mouth_reader = _MouthReader()
    results: list[FrameFaces] = []
    prev_gray = None
    try:
        span = max(end - start, 1e-6)
        for t, frame in _iter_frames(src, start, end - start, fps, info):
            if progress is not None:
                progress(min(t / span, 1.0))
            h, w = frame.shape[:2]
            gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (3, 3), 0).astype(np.float32)
            if detector is None:
                detector = cv2.FaceDetectorYN.create(
                    str(MODELS_DIR / "face_detection_yunet_2023mar.onnx"), "", (w, h),
                    score_threshold=0.75, nms_threshold=0.3, top_k=20)
            _, dets = detector.detect(frame)  # frame dalam format BGR
            faces = []
            for d in (dets if dets is not None else []):
                x, y, fw, fh = (float(v) for v in d[:4])
                if fw / w < 0.03:  # abaikan wajah sangat kecil (penonton, poster, dll.)
                    continue
                faces.append(Face(cx=(x + fw / 2) / w, cy=(y + fh / 2) / h, w=fw / w, h=fh / h,
                                  mouth=mouth_reader.read(frame, x, y, fw, fh),
                                  motion=mouth_motion(prev_gray, gray, x, y, fw, fh)))
            faces.sort(key=lambda f: -f.w)
            results.append(FrameFaces(t=t, faces=faces[:3]))
            prev_gray = gray
    finally:
        mouth_reader.close()
    return results


def mouth_motion(prev: np.ndarray | None, cur: np.ndarray, x: float, y: float, w: float, h: float) -> float:
    """Selisih rata-rata piksel di area mulut (bagian bawah wajah) antar dua frame, skala 0..1.
    Tidak butuh MediaPipe, jadi tetap bekerja untuk wajah kecil/miring yang gagal terbaca."""
    if prev is None or prev.shape != cur.shape:
        return 0.0
    H, W = cur.shape
    x0, x1 = int(max(x + 0.2 * w, 0)), int(min(x + 0.8 * w, W))
    y0, y1 = int(max(y + 0.6 * h, 0)), int(min(y + 1.05 * h, H))
    if x1 - x0 < 3 or y1 - y0 < 3:
        return 0.0
    return float(np.abs(cur[y0:y1, x0:x1] - prev[y0:y1, x0:x1]).mean() / 255.0)


class _MouthReader:
    """Membaca skor 'jawOpen' dari crop wajah memakai MediaPipe FaceLandmarker."""

    def __init__(self) -> None:
        self._landmarker = None
        self._failed = False

    def _get(self):
        if self._landmarker is None and not self._failed:
            try:
                from mediapipe.tasks import python as mp_python
                from mediapipe.tasks.python import vision

                options = vision.FaceLandmarkerOptions(
                    base_options=mp_python.BaseOptions(
                        model_asset_path=str(MODELS_DIR / "face_landmarker.task")),
                    running_mode=vision.RunningMode.IMAGE,
                    num_faces=1,
                    min_face_detection_confidence=0.3,
                    output_face_blendshapes=True,
                )
                self._landmarker = vision.FaceLandmarker.create_from_options(options)
            except Exception as exc:  # tanpa MediaPipe: tetap jalan, hanya tanpa deteksi pembicara
                log.warning("MediaPipe tidak tersedia, deteksi pembicara dimatikan: %s", exc)
                self._failed = True
        return self._landmarker

    def read(self, frame_bgr: np.ndarray, x: float, y: float, w: float, h: float) -> float:
        landmarker = self._get()
        if landmarker is None:
            return 0.0
        import cv2
        import mediapipe as mp

        H, W = frame_bgr.shape[:2]
        size = max(w, h) * 1.8
        cx, cy = x + w / 2, y + h / 2
        x0, y0 = int(max(cx - size / 2, 0)), int(max(cy - size / 2, 0))
        x1, y1 = int(min(cx + size / 2, W)), int(min(cy + size / 2, H))
        if x1 - x0 < 16 or y1 - y0 < 16:
            return 0.0
        crop = cv2.resize(frame_bgr[y0:y1, x0:x1], (256, 256))
        rgb = np.ascontiguousarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
        res = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not res.face_blendshapes:
            return 0.0
        for b in res.face_blendshapes[0]:
            if b.category_name == "jawOpen":
                return float(b.score)
        return 0.0

    def close(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()


def dead_edges(frames: list[FrameFaces], speech: list[tuple[float, float]], duration: float,
               min_run: int = 3, max_trim: float = 8.0) -> tuple[float, float]:
    """Detik yang bisa dipangkas di awal/akhir klip karena tidak ada wajah DAN hampir tanpa ucapan.

    Menangkap kartu pertanyaan/judul yang tampil beberapa detik di tepi klip. Konservatif:
    hanya memangkas jika wajah baru muncul setelah >= 0.8 dtk, dan ucapan di bagian itu paling banyak
    2 kata (supaya pembicara yang menoleh tidak ikut terpotong).
    """
    n = len(frames)
    if n < min_run + 2:
        return 0.0, 0.0
    step = frames[1].t - frames[0].t
    present = [bool(f.faces) for f in frames]

    def words_between(a: float, b: float) -> int:
        return sum(1 for s, e in speech if a <= (s + e) / 2 < b)

    head = tail = 0.0
    first = next((i for i in range(n - min_run + 1) if all(present[i:i + min_run])), None)
    if first is not None:
        t_face = frames[first].t
        if 0.8 <= t_face <= max_trim and words_between(0.0, t_face) <= 2:
            head = t_face
    last = next((i for i in range(n - 1, min_run - 2, -1) if all(present[i - min_run + 1:i + 1])), None)
    if last is not None:
        t_end = frames[last].t + step
        if 0.8 <= duration - t_end <= max_trim and words_between(t_end, duration) <= 2:
            tail = duration - t_end
    return head, tail


# ---------------------------------------------------------------------------
# Rencana crop
# ---------------------------------------------------------------------------

@dataclass
class Segment:
    """Potongan waktu dengan posisi crop bergerak linear dari x0 ke x1 (piksel sumber)."""
    t0: float
    t1: float
    x0: float
    x1: float


@dataclass
class CropPlan:
    mode: str  # track | switch | stack | fit | center
    crop_w: int = 0
    crop_h: int = 0
    y: int = 0
    segments: list[Segment] = field(default_factory=list)
    # untuk mode stack: dua crop statis (x, y, w, h)
    panels: list[tuple[int, int, int, int]] = field(default_factory=list)
    note: str = ""
    # data untuk diagnosis (disimpan ke berkas .reframe.json)
    debug: dict = field(default_factory=dict)


def _even(v: float) -> int:
    return max(2, int(round(v / 2)) * 2)


def _ratio(aspect: str) -> float:
    a, b = aspect.split(":")
    return float(a) / float(b)


def plan_reframe(frames: list[FrameFaces], info: VideoInfo, aspect: str,
                 settings: ReframeSettings, duration: float, voice=None) -> CropPlan:
    """`voice(times, mouth, seen, min_shot) -> list[int] | None` (opsional): pilihan pembicara dari suara,
    dengan `times` relatif terhadap awal `frames`. None = pakai gerak mulut."""
    target = _ratio(aspect)
    src_ratio = info.width / info.height
    if src_ratio <= target * 1.02:
        return CropPlan(mode="fit", note="Sumber sudah vertikal/sempit, tidak perlu crop.")

    crop_h = _even(info.height)
    crop_w = _even(info.height * target)
    with_faces = [f for f in frames if f.faces]
    if len(with_faces) < max(2, 0.15 * len(frames)):
        mode = "fit" if settings.no_face_fallback == "blur" else "center"
        return CropPlan(mode=mode, crop_w=crop_w, crop_h=crop_h,
                        segments=[Segment(0, duration, (info.width - crop_w) / 2, (info.width - crop_w) / 2)],
                        note="Wajah tidak terdeteksi.")

    two_share = sum(1 for f in frames if len(f.faces) >= 2) / len(frames)
    tracks = _cluster_tracks(frames) if two_share >= 0.35 else None

    if tracks is not None:
        if settings.two_person_layout == "stack":
            return _plan_stack(tracks, info, aspect)
        segs, speaker = _plan_switch(frames, tracks, info, crop_w, duration, settings.min_shot_seconds,
                                     voice if settings.use_voice else None)
        return CropPlan(mode="switch", crop_w=crop_w, crop_h=crop_h, segments=segs,
                        note="2 orang: gantian pembicara.",
                        debug={"tracks": tracks, "speaker": [int(k) for k in speaker]})

    segs = _plan_track(frames, info, crop_w, duration)
    return CropPlan(mode="track", crop_w=crop_w, crop_h=crop_h, segments=segs,
                    note="1 orang: mengikuti wajah.")


def exchange_windows(times: list[float], speaker: list[int], duration: float,
                     max_turn: float = 3.5, pad: float = 1.0, min_stack: float = 4.0,
                     min_single: float = 3.0) -> list[tuple[float, float]]:
    """Rentang waktu "saling sahut" (giliran bicara pendek) yang cocok ditampilkan atas-bawah."""
    switches = [times[i] for i in range(1, len(speaker)) if speaker[i] != speaker[i - 1]]
    raw = [(a - pad, b + pad) for a, b in zip(switches, switches[1:]) if b - a <= max_turn]
    merged: list[list[float]] = []
    for a, b in sorted(raw):
        a, b = max(a, 0.0), min(b, duration)
        if merged and a - merged[-1][1] < min_single:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out = [(a, b) for a, b in merged if b - a >= min_stack]
    # potongan satu orang yang terlalu pendek di awal/akhir ikut digabung
    out = [((0.0 if a < min_single else a), (duration if duration - b < min_single else b)) for a, b in out]
    return out


def plan_layout(frames: list[FrameFaces], info: VideoInfo, aspect: str, settings: ReframeSettings,
                duration: float, voice=None) -> list[tuple[float, float, CropPlan]]:
    """Daftar shot (awal, akhir, rencana crop) relatif terhadap awal rentang.

    Mode "auto" (2 orang): satu orang di layar saat bicara panjang, atas-bawah saat saling sahut.
    Mode lain: satu shot untuk seluruh rentang.
    """
    if settings.two_person_layout != "auto":
        return [(0.0, duration, plan_reframe(frames, info, aspect, settings, duration, voice))]
    single = settings.model_copy(update={"two_person_layout": "switch"})
    base = plan_reframe(frames, info, aspect, single, duration, voice)
    if base.mode != "switch" or "speaker" not in base.debug:
        return [(0.0, duration, base)]
    windows = exchange_windows([f.t for f in frames], base.debug["speaker"], duration)
    if not windows:
        return [(0.0, duration, base)]
    stack = settings.model_copy(update={"two_person_layout": "stack"})
    bounds: list[tuple[float, float, bool]] = []
    t = 0.0
    for a, b in windows:
        if a > t:
            bounds.append((t, a, False))
        bounds.append((a, b, True))
        t = b
    if t < duration:
        bounds.append((t, duration, False))
    shots = []
    for a, b, is_stack in bounds:
        sub = [FrameFaces(t=f.t - a, faces=f.faces) for f in frames if a <= f.t < b]
        sub_voice = (lambda ts, m, s, ms, a=a: voice([t + a for t in ts], m, s, ms)) if voice else None
        plan = plan_reframe(sub, info, aspect, stack if is_stack else single, b - a, sub_voice)
        shots.append((a, b, plan))
    return shots


# --- kamera per bagian (issue #37): pilihan pengguna di editor --------------------------------------------
CAMERA_MODES = ("auto", "track", "switch", "stack", "fit")
MIN_CHOICE = 0.5  # detik; bagian lebih pendek dari ini ikut bagian sebelumnya
MANUAL = "Dipilih manual: "


def plan_forced(frames: list[FrameFaces], info: VideoInfo, aspect: str, settings: ReframeSettings,
                duration: float, mode: str, voice=None) -> CropPlan:
    """Rencana crop dengan mode pilihan pengguna untuk seluruh rentang. "auto" = `plan_reframe`.

    Bila pilihan tidak mungkin (tidak ada wajah, atau hanya satu orang untuk gantian/atas-bawah),
    dipakai yang paling dekat dan `note` menjelaskannya."""
    if mode == "auto":
        return plan_reframe(frames, info, aspect, settings, duration, voice)
    target = _ratio(aspect)
    if info.width / info.height <= target * 1.02:
        return CropPlan(mode="fit", note="Sumber sudah vertikal/sempit: video tampil penuh apa pun pilihannya.")
    crop_h, crop_w = _even(info.height), _even(info.height * target)
    if mode == "fit":
        return CropPlan(mode="fit", crop_w=crop_w, crop_h=crop_h, note=MANUAL + "tampil penuh.")
    if not any(f.faces for f in frames):
        plan = plan_reframe(frames, info, aspect, settings, duration, voice)
        plan.note = "Pilihan kamera tidak bisa dipakai: wajah tidak terdeteksi. " + plan.note
        return plan
    if mode in ("switch", "stack"):
        tracks = _cluster_tracks(frames)  # tanpa syarat 35% bingkai berdua: pengguna yang memilih
        if tracks is None:
            segs = _plan_track(frames, info, crop_w, duration)
            return CropPlan(mode="track", crop_w=crop_w, crop_h=crop_h, segments=segs,
                            note="Hanya 1 orang terlihat: mengikuti satu wajah.")
        if mode == "stack":
            plan = _plan_stack(tracks, info, aspect)
            plan.note = MANUAL + "atas-bawah."
            return plan
        segs, speaker = _plan_switch(frames, tracks, info, crop_w, duration, settings.min_shot_seconds,
                                     voice if settings.use_voice else None)
        return CropPlan(mode="switch", crop_w=crop_w, crop_h=crop_h, segments=segs,
                        note=MANUAL + "gantian pembicara.",
                        debug={"tracks": tracks, "speaker": [int(k) for k in speaker]})
    segs = _plan_track(frames, info, crop_w, duration)
    return CropPlan(mode="track", crop_w=crop_w, crop_h=crop_h, segments=segs, note=MANUAL + "ikuti satu wajah.")


def cover_choices(choices: list[tuple[float, float, str]], duration: float) -> list[tuple[float, float, str]]:
    """Bagian pilihan pengguna (relatif terhadap awal rentang) dirapikan menjadi rangkaian tanpa celah
    yang menutup [0, duration]: dipotong ke rentang (klip bisa sudah digeser di editor), bagian sangat
    pendek dibuang, celah diisi bagian sesudahnya, bagian bersebelahan dengan mode sama digabung.
    Tanpa pilihan = satu bagian "auto"."""
    spans = sorted((max(a, 0.0), min(b, duration), m if m in CAMERA_MODES else "auto") for a, b, m in choices)
    spans = [s for s in spans if s[1] - s[0] >= MIN_CHOICE]
    if not spans:
        return [(0.0, duration, "auto")]
    out: list[list] = []
    for a, b, m in spans:
        if out and b <= out[-1][1]:
            continue  # tertutup bagian sebelumnya
        start = out[-1][1] if out else 0.0
        if out and out[-1][2] == m:
            out[-1][1] = b
        else:
            out.append([start, b, m])
    out[-1][1] = duration
    return [(a, b, m) for a, b, m in out if b - a > 1e-6]


def plan_choices(frames: list[FrameFaces], info: VideoInfo, aspect: str, settings: ReframeSettings,
                 duration: float, choices: list[tuple[float, float, str]],
                 voice=None) -> list[tuple[float, float, CropPlan, str]]:
    """Shot klip utama dengan pilihan kamera pengguna: (awal, akhir, rencana, pilihan).
    Bagian "auto" memakai `plan_layout` seperti biasa; semua "auto" = persis `plan_layout`."""
    spans = cover_choices(choices, duration)
    if all(m == "auto" for _, _, m in spans):
        return [(a, b, p, "auto") for a, b, p in plan_layout(frames, info, aspect, settings, duration, voice)]
    shots = []
    for a, b, mode in spans:
        sub = [FrameFaces(t=f.t - a, faces=f.faces) for f in frames if a <= f.t < b]
        sub_voice = (lambda ts, m, s, ms, a=a: voice([t + a for t in ts], m, s, ms)) if voice else None
        if mode == "auto":
            shots += [(a + s0, a + s1, p, "auto")
                      for s0, s1, p in plan_layout(sub, info, aspect, settings, b - a, sub_voice)]
        else:
            shots.append((a, b, plan_forced(sub, info, aspect, settings, b - a, mode, sub_voice), mode))
    return shots


def _cluster_tracks(frames: list[FrameFaces]) -> list[float] | None:
    """Kelompokkan wajah menjadi 2 orang berdasarkan posisi x (k-means 1 dimensi)."""
    xs = np.array([f.cx for fr in frames for f in fr.faces])
    if len(xs) < 4:
        return None
    c = np.array([np.percentile(xs, 20), np.percentile(xs, 80)])
    for _ in range(20):
        labels = np.abs(xs[:, None] - c[None, :]).argmin(axis=1)
        new = np.array([xs[labels == k].mean() if np.any(labels == k) else c[k] for k in range(2)])
        if np.allclose(new, c):
            break
        c = new
    if abs(c[1] - c[0]) < 0.15:  # terlalu dekat: sebenarnya 1 orang
        return None
    return sorted(c.tolist())


def _assign(face: Face, tracks: list[float]) -> int:
    return int(np.argmin([abs(face.cx - t) for t in tracks]))


def _plan_track(frames: list[FrameFaces], info: VideoInfo, crop_w: int,
                duration: float) -> list[Segment]:
    W = info.width
    # posisi target: wajah terbesar, isi kekosongan dengan nilai terakhir
    times, targets = [], []
    last = None
    for fr in frames:
        if fr.faces:
            face = max(fr.faces, key=lambda f: f.w)
            if last is not None and len(fr.faces) > 1:
                # utamakan wajah yang dekat dengan posisi sebelumnya agar tidak loncat
                face = min(fr.faces, key=lambda f: abs(f.cx - last) - f.w)
            last = face.cx
        if last is not None:
            times.append(fr.t)
            targets.append(last)
    if not targets:
        x = (W - crop_w) / 2
        return [Segment(0, duration, x, x)]

    return _smooth_segments(times, targets, W, crop_w, 0.0, duration)


def _smooth_segments(times: list[float], targets: list[float], W: int, crop_w: int,
                     t_start: float, t_end: float) -> list[Segment]:
    """Jalur kamera halus untuk satu shot: median filter + deadzone, lalu disederhanakan."""
    arr = np.array(targets)
    k = 2
    med = np.array([np.median(arr[max(0, i - k): i + k + 1]) for i in range(len(arr))])

    # kamera dengan "deadzone": hanya bergerak jika wajah keluar zona tengah
    dead = 0.035
    cam = med[0]
    cams = []
    for v in med:
        diff = v - cam
        if abs(diff) > dead:
            cam += (diff - np.sign(diff) * dead) * 0.6
        cams.append(cam)

    pts = [(t, _clamp_x(c * W - crop_w / 2, W, crop_w)) for t, c in zip(times, cams)]
    pts = [(t_start, pts[0][1])] + pts + [(t_end, pts[-1][1])]
    pts = _simplify(pts, tolerance=6.0)
    return [Segment(a[0], b[0], a[1], b[1]) for a, b in zip(pts, pts[1:]) if b[0] > a[0]]


def _plan_switch(frames: list[FrameFaces], tracks: list[float], info: VideoInfo, crop_w: int,
                 duration: float, min_shot: float, voice=None) -> tuple[list[Segment], list[int]]:
    W = info.width
    n = len(frames)
    mouth = np.zeros((n, 2))
    motion = np.zeros((n, 2))
    seen = np.zeros((n, 2), dtype=bool)
    pos = np.array([[tracks[0], tracks[1]]] * n, dtype=float)
    for i, fr in enumerate(frames):
        for f in fr.faces:
            k = _assign(f, tracks)
            if not seen[i, k] or f.mouth > mouth[i, k]:
                pos[i, k] = f.cx
            mouth[i, k] = max(mouth[i, k], f.mouth)
            motion[i, k] = max(motion[i, k], f.motion)
            seen[i, k] = True
    # isi posisi yang hilang dengan posisi terakhir yang terlihat
    for k in range(2):
        last = tracks[k]
        for i in range(n):
            if seen[i, k]:
                last = pos[i, k]
            else:
                pos[i, k] = last

    times = [fr.t for fr in frames]
    speaker = voice(times, mouth, seen, min_shot) if voice else None
    if speaker is None:
        speaker = pick_speakers(mouth, seen, times, min_shot, motion)

    # pecah menjadi shot (potongan per pembicara), tiap shot mengikuti wajah pembicaranya
    segs: list[Segment] = []
    i0 = 0
    for i in range(1, n + 1):
        if i == n or speaker[i] != speaker[i0]:
            k = speaker[i0]
            t_start = 0.0 if i0 == 0 else times[i0]
            t_end = duration if i == n else times[i]
            segs += _smooth_segments(times[i0:i], list(pos[i0:i, k]), W, crop_w, t_start, t_end)
            i0 = i
    return segs, speaker


def _activity(signal: np.ndarray, half: int) -> np.ndarray:
    n = len(signal)
    act = np.zeros_like(signal)
    for i in range(n):
        window = signal[max(0, i - half): min(n, i + half + 1)]
        act[i] = window.std(axis=0) + 0.3 * window.mean(axis=0)
    return act


def suppress_cut_motion(motion: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Potongan kamera/guncangan membuat gerak piksel melonjak pada KEDUA orang sekaligus, sedangkan
    orang bicara hanya menggerakkan satu mulut. Sampel seperti itu dinolkan (beserta tetangganya)."""
    out = motion.copy()
    both = seen.all(axis=1)
    if both.sum() < 5:
        return out
    floor = np.median(motion[both]) * 4 + 0.01
    cut = both & (motion.min(axis=1) > floor)
    cut = cut | np.roll(cut, 1) | np.roll(cut, -1)
    out[cut] = 0.0
    return out


def merge_signals(mouth: np.ndarray, seen: np.ndarray, motion: np.ndarray | None,
                  half: int) -> np.ndarray:
    """Aktivitas bicara per orang. MediaPipe kadang gagal total pada satu wajah (kecil/miring):
    bacaannya terkunci ~0 padahal orangnya bicara. Untuk orang seperti itu pakai gerak piksel mulut,
    diskalakan agar sebanding dengan orang yang bacaan MediaPipe-nya normal."""
    if os.environ.get("CLIPPER_SPEAKER_SIGNAL") == "motion" and motion is not None and motion.any():
        # percobaan: hanya gerak piksel mulut untuk kedua orang (tanpa MediaPipe), garis dasar per orang
        clean = suppress_cut_motion(motion, seen)
        base = np.array([np.percentile(clean[seen[:, k], k], 25) if seen[:, k].any() else 0.0 for k in range(2)])
        act = _activity(np.clip(clean - base, 0, None), half)
        act[~seen] = 0.0
        return act
    act = _activity(mouth, half)
    if motion is not None and motion.any():
        alive = [k for k in range(2) if np.percentile(mouth[seen[:, k], k], 95) > 0.03] if seen.any() else []
        if len(alive) == 1:  # persis satu orang bacaannya hidup; yang lain dianggap mati
            ref, dead = alive[0], 1 - alive[0]
            if seen[:, dead].sum() >= 5 and seen[:, ref].sum() >= 5:
                # gerak dikurangi garis dasar orang itu sendiri (ada yang memang gelisah/banyak bergerak)
                base = np.percentile(motion[seen[:, dead], dead], 25)
                mact_dead = _activity(np.clip(suppress_cut_motion(motion, seen) - base, 0, None), half)[:, dead]
                mact_ref = _activity(suppress_cut_motion(motion, seen), half)[seen[:, ref], ref].mean()
                if mact_ref > 1e-6:
                    scale = act[seen[:, ref], ref].mean() / mact_ref
                    cand = mact_dead * scale
                    # orang yang bacaan mulutnya mati hanya boleh menang saat lawannya sedang diam
                    quiet = act[:, ref] < 0.5 * np.median(act[seen[:, ref], ref])
                    act[:, dead] = np.where(quiet, cand, 0.0)
    act[~seen] = 0.0
    return act


def pick_speakers(mouth: np.ndarray, seen: np.ndarray, times: list[float],
                  min_shot: float, motion: np.ndarray | None = None) -> list[int]:
    """Tentukan siapa yang bicara per sampel berdasarkan gerakan mulut, dengan jeda minimal per shot."""
    n = len(times)
    if n == 0:
        return []
    step = (times[1] - times[0]) if n > 1 else 0.2
    half = max(1, int(round(0.6 / step)))
    activity = merge_signals(mouth, seen, motion, half)

    current = int(np.argmax(activity[: max(1, half * 2)].sum(axis=0)))
    shot_start = times[0]
    challenger_since: float | None = None
    out = []
    for i in range(n):
        other = 1 - current
        dominant = activity[i, other] > activity[i, current] * 1.3 + 0.01
        if dominant:
            if challenger_since is None:
                challenger_since = times[i]
            if times[i] - shot_start >= min_shot and times[i] - challenger_since >= 0.4:
                current = other
                shot_start = times[i]
                challenger_since = None
        else:
            challenger_since = None
        out.append(current)
    return out


def _plan_stack(tracks: list[float], info: VideoInfo, aspect: str) -> CropPlan:
    W, H = info.width, info.height
    panel_ratio = _ratio(aspect) * 2  # setiap panel setengah tinggi output
    crop_h = min(H, (W / 2) / panel_ratio)
    crop_w = crop_h * panel_ratio
    crop_w, crop_h = _even(crop_w), _even(crop_h)
    y = _even((H - crop_h) * 0.35)  # wajah biasanya di sepertiga atas
    panels = [(_even(_clamp_x(t * W - crop_w / 2, W, crop_w)), y, crop_w, crop_h) for t in tracks]
    return CropPlan(mode="stack", panels=panels, note="2 orang: atas-bawah.")


def _clamp_x(x: float, W: int, crop_w: int) -> float:
    return float(min(max(x, 0.0), W - crop_w))


def _simplify(pts: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Ramer–Douglas–Peucker: kurangi titik kunci agar ekspresi FFmpeg tetap pendek."""
    if len(pts) < 3:
        return pts
    (t0, x0), (t1, x1) = pts[0], pts[-1]
    best, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        t, x = pts[i]
        expected = x0 + (x1 - x0) * ((t - t0) / (t1 - t0) if t1 > t0 else 0)
        d = abs(x - expected)
        if d > best:
            best, idx = d, i
    if best <= tolerance:
        return [pts[0], pts[-1]]
    left = _simplify(pts[: idx + 1], tolerance)
    right = _simplify(pts[idx:], tolerance)
    return left[:-1] + right


# ---------------------------------------------------------------------------
# Filter FFmpeg
# ---------------------------------------------------------------------------

def _x_expression(segments: list[Segment]) -> str:
    def lerp(s: Segment) -> str:
        if abs(s.x1 - s.x0) < 0.5 or s.t1 <= s.t0:
            return f"{s.x0:.1f}"
        return f"({s.x0:.1f}+({s.x1 - s.x0:.1f})*(t-{s.t0:.3f})/{s.t1 - s.t0:.3f})"

    segments = segments[:200]
    expr = lerp(segments[-1])
    for s in reversed(segments[:-1]):
        expr = f"if(lt(t,{s.t1:.3f}),{lerp(s)},{expr})"
    return expr


def _fills_frame(info: VideoInfo, out_w: int, out_h: int) -> bool:
    """True jika video sumber berbentuk sama dengan keluaran (mis. sumber sudah 9:16), tanpa bilah blur."""
    return abs(info.width / info.height - out_w / out_h) < 0.02


def effective_zoom(plan: CropPlan, info: VideoInfo, out_w: int, out_h: int, zoom: float) -> float:
    """Zoom yang benar-benar diterapkan: tidak untuk layout atas-bawah dan latar blur."""
    if plan.mode in ("track", "switch", "center"):
        return zoom
    if plan.mode == "fit" and _fills_frame(info, out_w, out_h):
        return zoom
    return 1.0


def build_video_filter(plan: CropPlan, info: VideoInfo, out_w: int, out_h: int,
                       in_label: str = "0:v", out_label: str = "vr", zoom: float = 1.0) -> str:
    """Rantai filter dari video sumber ke frame vertikal berukuran out_w x out_h.

    zoom > 1 memperbesar gambar (punch-in) agar potongan hook tampak sebagai "shot" berbeda.
    Tidak berlaku untuk layout atas-bawah dan latar blur.
    """
    if plan.mode == "stack":
        (x1, y1, w1, h1), (x2, y2, w2, h2) = plan.panels
        ph = _even(out_h / 2)
        return (
            f"[{in_label}]split=2[s1][s2];"
            f"[s1]crop={w1}:{h1}:{x1}:{y1},scale={out_w}:{ph}[p1];"
            f"[s2]crop={w2}:{h2}:{x2}:{y2},scale={out_w}:{out_h - ph}[p2];"
            f"[p1][p2]vstack=inputs=2,setsar=1[{out_label}]"
        )
    if plan.mode == "fit" and _fills_frame(info, out_w, out_h):
        # sumber sudah berbentuk sama dengan keluaran: cukup skala (dan zoom bila diminta), tanpa blur
        z = effective_zoom(plan, info, out_w, out_h, zoom)
        zoom_part = ""
        if z > 1.001:
            zw, zh = _even(out_w * z), _even(out_h * z)
            zoom_part = (f",scale={zw}:{zh}:flags=lanczos,"
                         f"crop={out_w}:{out_h}:(iw-{out_w})/2:(ih-{out_h})*0.2")
        return f"[{in_label}]scale={out_w}:{out_h}{zoom_part},setsar=1[{out_label}]"
    if plan.mode == "fit":
        # video utuh di tengah, latar belakang versi blur dari video yang sama
        return (
            f"[{in_label}]split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},boxblur=20:2[bgb];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[{out_label}]"
        )
    x = _x_expression(plan.segments) if plan.segments else f"{(info.width - plan.crop_w) / 2:.1f}"
    zoom_part = ""
    if zoom > 1.001:
        zw, zh = _even(out_w * zoom), _even(out_h * zoom)
        # wajah biasanya di sepertiga atas: geser jendela zoom ke atas agar wajah tidak terpotong
        zoom_part = (f",scale={zw}:{zh}:flags=lanczos,"
                     f"crop={out_w}:{out_h}:(iw-{out_w})/2:(ih-{out_h})*0.2")
    return (
        f"[{in_label}]crop=w={plan.crop_w}:h={plan.crop_h}:x='{x}':y={plan.y},"
        f"scale={out_w}:{out_h}{zoom_part},setsar=1[{out_label}]"
    )
