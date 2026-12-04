"""Daftar permintaan klip: teks bebas berisi nama, rentang menit, dan judul per klip.

Contoh (format yang biasa dikirim tim):

    Pak Giyas
    11.55-13.26
    Ahe, ekosistem terbaik untuk pembelajaran di setiap permukiman

    Pak Giyas
    9.54 - 10-15 support dari istri hebat

Aturan baca:
- Baris rentang: dua waktu dipisah tanda hubung. Waktu boleh "11.55", "11:55", "1:02:03";
  salah ketik "10-15" di waktu kedua dibaca 10:15.
- Judul: sisa teks di baris rentang, atau baris teks pertama sesudahnya.
- Nama: baris teks terakhir sebelum rentang (setelah judul klip sebelumnya).
- Entri ganda (rentang sama) dibuang dengan peringatan.
- Template app (tombol "Salin template", format 00:00:00):

    VIDEO: <judul video> (durasi 00:16:30)

    MENIT: 00:01:10 - 00:02:05
    JUDUL: judul klip

  Baris "VIDEO:" diabaikan, label "MENIT:"/"JUDUL:" dibuang, dan blok kosong 00:00:00 - 00:00:00 dilewati
  tanpa peringatan (sisa template yang belum diisi). "JUDUL:" kosong = klip tanpa judul (judul dari AI);
  baris sesudahnya tidak dianggap judulnya (bisa nama klip berikutnya).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .select.sentences import fmt_time

_T = r"\d{1,2}(?:[.:]\d{2}){1,2}"
# waktu kedua boleh memakai "-" sebagai pemisah menit-detik (salah ketik "10-15")
_T2 = r"\d{1,2}(?:[.:\-]\d{2})(?:[.:]\d{2})?"
RANGE_RE = re.compile(rf"^\s*(?P<a>{_T})\s*(?:-|–|—|s/d|sd|sampai)\s*(?P<b>{_T2})(?![\d])\s*[-–:,.]?\s*(?P<rest>.*)$",
                      re.IGNORECASE)

LABEL_RE = re.compile(r"^(?:MENIT|WAKTU|JUDUL)\s*:\s*", re.IGNORECASE)
TITLE_LABEL_RE = re.compile(r"^JUDUL\s*:", re.IGNORECASE)
VIDEO_RE = re.compile(r"^VIDEO\s*:", re.IGNORECASE)

MIN_SECONDS, MAX_SECONDS = 15.0, 180.0


@dataclass
class ClipRequest:
    start: float
    end: float
    title: str = ""
    name: str = ""
    line: int = 0  # nomor baris di teks (mulai 1)
    notes: list[str] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start

    def label(self) -> str:
        return f"{fmt_time(self.start)}-{fmt_time(self.end)}"


def _seconds(text: str) -> float:
    parts = [int(p) for p in re.split(r"[.:\-]", text)]
    total = 0
    for p in parts:
        total = total * 60 + p
    return float(total)


def parse_requests(text: str, video_duration: float | None = None) -> tuple[list[ClipRequest], list[str]]:
    """Baca teks permintaan. Mengembalikan (daftar permintaan valid, peringatan untuk pengguna)."""
    items: list[ClipRequest] = []
    warnings: list[str] = []
    name, last_text = "", ""
    current: ClipRequest | None = None  # permintaan yang masih menunggu judul
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip().strip("\t")
        if VIDEO_RE.match(line):
            continue
        is_title = TITLE_LABEL_RE.match(line) is not None
        line = LABEL_RE.sub("", line)
        if not line:
            if is_title:  # "JUDUL:" kosong: klip itu memang tanpa judul, baris berikutnya bukan judulnya
                current = None
            continue
        m = RANGE_RE.match(line)
        if m is None:
            if current is not None and not current.title:
                current.title = line
                current = None
            else:
                last_text = line
            continue
        if last_text:
            name, last_text = last_text, ""
        a, b = _seconds(m["a"]), _seconds(m["b"])
        req = ClipRequest(a, b, title=m["rest"].strip(), name=name, line=n)
        if a == 0 and b == 0:  # blok template yang belum diisi: judulnya (bila ada) ikut dibuang
            current = None if req.title else req
            continue
        if "-" in m["b"]:
            req.notes.append(f"waktu '{m['b']}' dibaca {fmt_time(b)}")
        current = None if req.title else req
        items.append(req)

    out: list[ClipRequest] = []
    seen: set[tuple[float, float]] = set()
    for req in items:
        where = f"baris {req.line} ({req.label()})"
        if req.end <= req.start:
            warnings.append(f"{where}: waktu selesai tidak setelah waktu mulai, dilewati.")
            continue
        if video_duration and req.start >= video_duration:
            warnings.append(f"{where}: mulai setelah video berakhir ({fmt_time(video_duration)}), dilewati.")
            continue
        if video_duration and req.end > video_duration:
            req.notes.append(f"dipotong sampai akhir video {fmt_time(video_duration)}")
            req.end = video_duration
        key = (req.start, req.end)
        if key in seen:
            warnings.append(f"{where}: sama dengan permintaan sebelumnya, dilewati.")
            continue
        seen.add(key)
        if req.duration < MIN_SECONDS:
            req.notes.append(f"pendek ({req.duration:.0f} dtk)")
        elif req.duration > MAX_SECONDS:
            req.notes.append(f"panjang ({req.duration:.0f} dtk)")
        if not req.title:
            req.notes.append("tanpa judul: judul dibuat AI")
        out.append(req)
    return out, warnings


def summary(requests: list[ClipRequest], warnings: list[str]) -> str:
    lines = [f"{len(requests)} permintaan klip:"]
    for i, r in enumerate(requests, 1):
        who = f"{r.name}: " if r.name else ""
        note = f"  [{'; '.join(r.notes)}]" if r.notes else ""
        lines.append(f"  {i}. {r.label()} ({r.duration:.0f} dtk) {who}{r.title or '-'}{note}")
    for w in warnings:
        lines.append(f"  ! {w}")
    return "\n".join(lines)
