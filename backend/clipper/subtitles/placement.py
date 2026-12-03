"""Penempatan teks di layar yang menghindari wajah.

Posisi wajah di video keluaran bergantung pada sumbernya (crop, layar penuh, layar terbelah atas-bawah),
jadi posisi teks yang tetap bisa menutupi wajah. Modul ini mengubah posisi wajah dari video sumber ke
koordinat video keluaran (tinggi dinormalisasi 0..1) lalu memilih pita horizontal yang bebas wajah.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..media import VideoInfo
from ..reframe import CropPlan, FrameFaces, effective_zoom


@dataclass
class Obstacle:
    """Area yang tidak boleh ditutup teks, pada garis waktu video keluaran."""
    t0: float
    t1: float
    y0: float  # 0 = atas, 1 = bawah
    y1: float


def face_obstacles(frames: list[FrameFaces], plan: CropPlan, info: VideoInfo, out_w: int, out_h: int,
                   zoom: float, t_offset: float) -> list[Obstacle]:
    """Kotak wajah (diperluas ke rambut dan leher) dalam koordinat video keluaran."""
    if not frames:
        return []
    step = (frames[1].t - frames[0].t) if len(frames) > 1 else 0.2
    z = effective_zoom(plan, info, out_w, out_h, zoom)
    out: list[Obstacle] = []
    for fr in frames:
        for face in fr.faces:
            y0 = face.cy - face.h / 2 - 0.6 * face.h   # rambut
            y1 = face.cy + face.h / 2 + 0.35 * face.h  # dagu dan leher
            if plan.mode == "stack" and plan.panels:
                idx = min(range(len(plan.panels)),
                          key=lambda i: abs((plan.panels[i][0] + plan.panels[i][2] / 2) / info.width - face.cx))
                px, py, pw, ph = plan.panels[idx]
                to_panel = lambda y: (y * info.height - py) / ph  # noqa: E731
                a = idx * 0.5 + to_panel(y0) * 0.5
                b = idx * 0.5 + to_panel(y1) * 0.5
                a, b = max(a, idx * 0.5), min(b, idx * 0.5 + 0.5)
            elif plan.mode == "fit":
                s = min(out_w / info.width, out_h / info.height)
                fg = info.height * s
                top = (out_h - fg) / 2
                a, b = (top + y0 * fg) / out_h, (top + y1 * fg) / out_h
            else:
                a, b = y0, y1
            if z > 1.001:
                a, b = a * z - 0.2 * (z - 1), b * z - 0.2 * (z - 1)
            if b > a:
                out.append(Obstacle(t_offset + fr.t - step / 2, t_offset + fr.t + step / 2, a, b))
    return out


def choose_band(obstacles: list[Obstacle], t0: float, t1: float, preferred: float, half: float,
                prev: float | None = None, lo: float = 0.38, hi: float = 0.84, pad: float = 0.012) -> float:
    """Pusat pita teks (0..1) yang paling dekat dengan `preferred` dan tidak menutupi wajah.

    Urutan: posisi pilihan jika bebas; lalu posisi sebelumnya jika bebas (agar tidak melompat-lompat);
    lalu posisi bebas terdekat; terakhir posisi yang paling sedikit menutupi.
    """
    relevant = [o for o in obstacles if o.t1 > t0 - 0.15 and o.t0 < t1 + 0.15]

    def overlap(c: float) -> float:
        a, b = c - half, c + half
        return sum(max(0.0, min(b, o.y1 + pad) - max(a, o.y0 - pad)) for o in relevant)

    if not relevant or overlap(preferred) == 0:
        return preferred
    if prev is not None and overlap(prev) == 0:
        return prev
    steps = int(round((hi - lo) / 0.02)) + 1
    candidates = [round(lo + i * 0.02, 3) for i in range(steps)]
    free = [c for c in candidates if overlap(c) == 0]
    if free:
        anchor = prev if prev is not None else preferred
        return min(free, key=lambda c: abs(c - anchor))
    # cadangan: posisi dengan tumpang tindih paling kecil, tetapi pita teks (tinggi 2*half) harus
    # SELURUHNYA di dalam bingkai. Dulu cadangan boleh sampai 0.08: judul 3 baris (half 0.16)
    # terpotong di atas layar (clip09 video Pak Giyas).
    edge = 0.01
    top, bottom = half + edge, 1.0 - half - edge
    fallback = sorted({min(max(c, top), bottom)
                       for c in candidates + [round(0.08 + i * 0.02, 3) for i in range(15)]})
    return min(fallback, key=lambda c: (overlap(c), abs(c - preferred)))
