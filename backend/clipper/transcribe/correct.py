"""Koreksi transkrip setelah transkripsi: ubah kata, cari & ganti, dan usulan AI yang harus disetujui.

Waktu tiap kata tidak pernah berubah: hanya teksnya. Kata yang dikosongkan dibuang (waktunya ikut hilang,
jadi subtitle tidak menampilkannya). Kata yang dibetulkan menyimpan teks asli Whisper di `orig`.
Indeks kata = urutan kata di seluruh transkrip (`Transcript.words`).
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Callable

from ..config import Settings
from ..models import Transcript, Word

log = logging.getLogger(__name__)

PUNCT = ".,?!;:…\"'()"
DOUBT_PROB = 0.5  # di bawah ini kata ditandai "ragu" di web app


def revision(t: Transcript) -> str:
    """Sidik transkrip: koreksi yang dibuat dari versi lama ditolak (indeks kata bisa sudah bergeser)."""
    return hashlib.sha1(t.model_dump_json().encode("utf-8")).hexdigest()[:12]


def _norm(text: str) -> str:
    return text.strip(PUNCT).lower()


def _tokens(phrase: str) -> list[str]:
    return [t for t in (_norm(x) for x in phrase.split()) if t]


def find_phrase(words: list[Word], phrase: str, exact_case: bool = False) -> list[int]:
    """Indeks kata pertama tiap kemunculan `phrase` (beberapa kata), tanpa tanda baca;
    huruf besar/kecil diabaikan kecuali exact_case. Kemunculan tidak saling tumpang."""
    if exact_case:
        toks = [t for t in (x.strip(PUNCT) for x in phrase.split()) if t]
        key = lambda w: w.text.strip(PUNCT)  # noqa: E731
    else:
        toks = _tokens(phrase)
        key = lambda w: _norm(w.text)  # noqa: E731
    out, n, i = [], len(toks), 0
    if not n:
        return out
    while i + n <= len(words):
        if all(key(words[i + k]) == toks[k] for k in range(n)):
            out.append(i)
            i += n
        else:
            i += 1
    return out


def phrase_edits(words: list[Word], at: int, n: int, replacement: str) -> list[tuple[int, str]]:
    """Ganti n kata mulai `at` dengan `replacement`, kata demi kata (waktu tetap).
    Pengganti lebih panjang: sisa kata menempel di kata terakhir; lebih pendek: kata sisanya dikosongkan.
    Tanda baca di depan kata pertama dan di belakang kata terakhir dipertahankan."""
    new = replacement.split()
    first, last = words[at].text, words[at + n - 1].text
    lead = first[: len(first) - len(first.lstrip(PUNCT))]
    trail = last[len(last.rstrip(PUNCT)):]
    edits = []
    for k in range(n):
        if k < len(new):
            text = " ".join(new[k:]) if k == n - 1 else new[k]
        else:
            text = ""
        edits.append([at + k, text])
    filled = [e for e in edits if e[1]]
    if filled:
        filled[0][1] = lead + filled[0][1] if not filled[0][1].startswith(lead) else filled[0][1]
        filled[-1][1] = filled[-1][1] + trail if trail and not filled[-1][1].endswith(trail) else filled[-1][1]
    return [(i, t) for i, t in edits]


def apply_word_edits(t: Transcript, edits: list[tuple[int, str]]) -> int:
    """Terapkan [(indeks_kata, teks_baru)]. Teks kosong = kata dibuang. Mengembalikan jumlah kata berubah."""
    flat = [(si, wi) for si, s in enumerate(t.segments) for wi in range(len(s.words))]
    changed, touched = 0, set()
    for i, text in edits:
        if not 0 <= i < len(flat):
            raise IndexError(f"Kata nomor {i} tidak ada di transkrip.")
        si, wi = flat[i]
        w = t.segments[si].words[wi]
        text = " ".join(str(text).split())
        if text == w.text:
            continue
        if w.orig is None:
            w.orig = w.text
        w.text, w.prob = text, None
        if w.text == w.orig:
            w.orig = None
        changed += 1
        touched.add(si)
    _rebuild(t, touched)
    return changed


def _rebuild(t: Transcript, touched: set[int]) -> None:
    """Buang kata kosong dan susun ulang teks kalimat yang berubah; kalimat tanpa kata dibuang."""
    for si in touched:
        seg = t.segments[si]
        seg.words = [w for w in seg.words if w.text]
        seg.text = " ".join(w.text for w in seg.words)
    t.segments = [s for s in t.segments if s.words or s.text]


def replace_all(t: Transcript, find: str, replacement: str, exact_case: bool = False) -> int:
    """Cari & ganti di seluruh transkrip. Mengembalikan jumlah tempat yang diganti."""
    words = t.words
    n = len(find.split())
    hits = find_phrase(words, find, exact_case)
    edits = [e for at in hits for e in phrase_edits(words, at, n, replacement)]
    apply_word_edits(t, edits)
    return len(hits)


# --- usulan AI --------------------------------------------------------------------------------------
CHUNK_LINES = 120

FIX_SCHEMA = {
    "type": "object",
    "properties": {
        "fixes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "line": {"type": "integer"},
                    "wrong": {"type": "string"},
                    "right": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["line", "wrong", "right", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["fixes"],
    "additionalProperties": False,
}


def _system_prompt(replacements: dict[str, str], brand: str = "") -> str:
    kamus = "\n".join(f"- \"{a}\" -> \"{b}\"" for a, b in replacements.items()) or "(kosong)"
    return (
        "Kamu memeriksa transkrip otomatis (Whisper) dari video bahasa Indonesia/Inggris untuk mencari kata yang "
        "SALAH DENGAR. Transkrip diberikan per baris: [nomor_baris] menit:detik teks.\n"
        "Urutan sumber koreksi: (1) KAMUS KOREKSI milik pengguna di bawah, lalu (2) pengetahuanmu sendiri dari "
        "konteks kalimat: nama orang/tempat/merek, istilah, angka, kata yang jelas tidak masuk akal di kalimat itu.\n"
        "Aturan:\n"
        "- Hanya usulkan perbaikan salah dengar yang kamu yakin. Jangan memperbaiki tata bahasa, gaya bicara, "
        "kata santai/gaul, kata pengisi (eh, ya, kan), atau ejaan yang sekadar tidak baku.\n"
        "- wrong = kata atau frasa PERSIS seperti tertulis di baris itu (1-4 kata berurutan, tanpa mengubah huruf).\n"
        "- right = penggantinya. Jumlah kata boleh beda, tapi usahakan sama.\n"
        "- reason = alasan singkat bahasa Indonesia (maks 12 kata), mis. 'kamus: nama brand' atau 'nama istilah'.\n"
        "- Kata yang sama salah di beberapa baris: buat satu usulan per baris.\n"
        "- Tidak ada yang salah: kembalikan fixes kosong.\n\n"
        f"KAMUS KOREKSI:\n{kamus}"
        + (f"\n\nNAMA BRAND (ejaan resmi): \"{brand}\"" if brand else "")
    )


def suggest_fixes(t: Transcript, settings: Settings,
                  progress: Callable[[float, str], None] | None = None) -> list[dict]:
    """Minta AI mengusulkan perbaikan kata. Tidak mengubah transkrip: hasilnya usulan yang harus disetujui.

    Setiap usulan: id, line (nomor kalimat), start (detik), i (indeks kata pertama), n (jumlah kata),
    wrong, right, reason, context (kalimat aslinya), edits [[indeks, teks], ...]."""
    from ..progress import waiting
    from ..select.llm import complete_json
    from ..select.sentences import fmt_time

    words = t.words
    offsets, k = [], 0
    for s in t.segments:
        offsets.append(k)
        k += len(s.words)
    lines = [i for i, s in enumerate(t.segments) if s.words]
    chunks = [lines[a:a + CHUNK_LINES] for a in range(0, len(lines), CHUNK_LINES)] or [[]]
    system = _system_prompt(settings.transcription.replacements, settings.brand.name.strip())
    out: list[dict] = []
    used: set[int] = set()
    for ci, chunk in enumerate(chunks):
        if not chunk:
            break
        user = "TRANSKRIP:\n" + "\n".join(
            f"[{i}] {fmt_time(t.segments[i].start)} {t.segments[i].text}" for i in chunk)
        part = _part(progress, ci / len(chunks), (ci + 1) / len(chunks))
        label = f"AI memeriksa transkrip ({ci + 1}/{len(chunks)})" if len(chunks) > 1 else "AI memeriksa transkrip"
        if part is not None:
            with waiting(part, label, "fix_s_per_line", len(chunk), 0.2):
                data = complete_json(settings, system, user, FIX_SCHEMA, kind="fix")
        else:
            data = complete_json(settings, system, user, FIX_SCHEMA, kind="fix")
        allowed = set(chunk)
        for fx in data.get("fixes", []):
            try:
                line = int(fx["line"])
                wrong, right = str(fx["wrong"]).strip(), str(fx["right"]).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if line not in allowed or not wrong or not right or _tokens(wrong) == _tokens(right) and \
                    wrong.strip(PUNCT) == right.strip(PUNCT):
                continue
            seg_words = t.segments[line].words
            hits = find_phrase(seg_words, wrong, exact_case=True) or find_phrase(seg_words, wrong)
            n = len(wrong.split())
            at = next((offsets[line] + h for h in hits
                       if not any(offsets[line] + h + q in used for q in range(n))), None)
            if at is None:
                log.info("Usulan AI dilewati (tidak ditemukan di baris %s): %r", line, wrong)
                continue
            edits = phrase_edits(words, at, n, right)
            if all(words[i].text == text for i, text in edits):
                continue
            used.update(range(at, at + n))
            out.append({"id": len(out), "line": line, "start": words[at].start, "i": at, "n": n,
                        "wrong": " ".join(words[at + q].text for q in range(n)), "right": right,
                        "reason": str(fx.get("reason", "")).strip()[:120],
                        "context": t.segments[line].text, "edits": [list(e) for e in edits]})
    out.sort(key=lambda s: s["i"])
    for n, s in enumerate(out):
        s["id"] = n
    return out


def _part(progress, lo: float, hi: float):
    """Sebagian progres (lo..hi) bila progress mendukung part() (Reporter antrian), selain itu None."""
    if progress is None:
        return None
    if hasattr(progress, "part"):
        return progress.part(lo, hi)
    return progress if hasattr(progress, "approximate") else None
