"""Hook "cold open": potongan paling kuat dari dalam klip yang diputar PERTAMA.

Tiga tahap supaya hook benar-benar punya stopping power, bukan sekadar "baris yang bagus":

1. Penyusun  : AI mengajukan sampai 4 kandidat per klip memakai rubrik stopping power.
2. Validator : kode menolak kandidat yang cacat secara teknis (diawali kata sambung, rujukan
               tak jelas, terlalu dekat dengan awal klip, terpotong, terlalu pendek/panjang).
3. Juri dingin: panggilan AI TERPISAH yang hanya melihat teks hook tanpa konteks, persis seperti
               penonton yang sedang scroll. Hook di bawah skor minimal dibuang. Lebih baik
               tanpa cold open daripada memakai hook yang lemah.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ..config import Settings
from ..models import ClipCandidate, Sentence, Transcript, Word
from .common import language_rule
from .llm import LLMError, complete_json
from .sentences import END_PUNCT, fmt_time, format_for_llm, pad_range

log = logging.getLogger(__name__)

HOOK_MIN, HOOK_MAX = 2.0, 8.0
MIN_WORDS = 4
MAX_CANDIDATES = 4

# kalimat yang diawali kata sambung/pengisi terdengar seperti potongan di tengah pembicaraan
FILLER_STARTS = {
    "jadi", "nah", "terus", "trus", "lalu", "kemudian", "dan", "tapi", "tetapi", "namun", "karena",
    "soalnya", "makanya", "sehingga", "oke", "okay", "ok", "ya", "iya", "kan", "sih", "dong",
    "and", "but", "so", "because", "well", "then", "also", "anyway", "um", "uh",
}
# kata rujukan yang tidak jelas bagi penonton yang belum tahu konteks
DANGLING_STARTS = {"itu", "dia", "mereka", "tersebut", "ia", "beliau", "it", "they", "he", "she"}

GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "candidates": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "start_line": {"type": "integer"},
                                "end_line": {"type": "integer"},
                                "type": {"type": "string"},
                                "screen_text": {"type": "string"},
                                "why": {"type": "string"},
                            },
                            "required": ["start_line", "end_line", "type", "screen_text", "why"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["id", "candidates"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "stop_score": {"type": "integer"},
                    "clear": {"type": "boolean"},
                    "problem": {"type": "string"},
                    "better_screen_text": {"type": "string"},
                },
                "required": ["id", "stop_score", "clear", "problem", "better_screen_text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}

GEN_PROMPT = """\
Kamu adalah editor video pendek kelas dunia yang spesialis membuat HOOK: potongan "cold open"
yang diputar PERTAMA, sebelum klip diputar dari awal. Tugasmu memilih potongan itu dari DALAM
setiap klip. Penonton yang melihat hook ini belum tahu apa pun tentang videonya, dan jempolnya
sudah siap menggeser ke video berikutnya.

Hook punya stopping power jika memenuhi sebagian besar hal ini:
1. Hasil atau klaim yang berani dan spesifik (angka, durasi, transformasi: "dari 7 murid jadi 162").
2. Open loop: membuat penonton bertanya "kok bisa?", dan jawabannya baru ada di klip.
3. Emosi atau konflik yang nyata: ragu, takut, gagal, menangis, tidak percaya, lega.
4. Menyentuh masalah penonton atau bicara langsung kepadanya ("kamu", "kita").
5. Pernyataan tegas yang berlawanan dengan dugaan umum (kontra-intuisi).

Syarat WAJIB:
- Harus utuh dan jelas bagi orang yang tidak tahu konteks. Hindari rujukan kabur (itu, dia,
  mereka, tersebut) dan jangan diawali kata sambung atau pengisi (jadi, nah, terus, dan, tapi,
  karena, oke, ya).
- Durasi 2–8 detik (1–3 baris berurutan), berakhir di akhir sebuah pikiran. Satu baris yang
  sendirian lebih dari 8 detik tidak bisa dipakai.
- Letaknya minimal {min_distance:.0f} detik setelah awal klip, supaya tidak terdengar dua kali
  berdekatan.
- JANGAN pilih salam, perkenalan nama, basa-basi, ucapan terima kasih, atau kalimat setengah jadi.
- Jika tidak ada kalimat yang benar-benar kuat di sebuah klip, kembalikan candidates kosong untuk
  klip itu. Tanpa hook lebih baik daripada hook lemah.

Beri sampai {max_candidates} kandidat per klip, urut dari yang terbaik. Isi tiap kandidat:
- start_line, end_line: nomor baris (inklusif) di dalam klip itu.
- type: claim | open_loop | emotion | pain_point | contrarian | number.
- screen_text: judul besar di layar selama hook diputar, maksimal 8 kata, memancing rasa
  penasaran, tidak menyalin kalimat hook, tanpa emoji, dan tetap BENAR menurut isi klip
  (jangan clickbait palsu).
- why: satu kalimat, kenapa penonton akan berhenti scroll.

Transkrip tiap klip diberikan per baris dengan format: [nomor_baris] menit:detik teks.
{language}
"""

JUDGE_PROMPT = """\
Kamu penonton TikTok/Reels yang scroll sangat cepat dan sulit terkesan. Kamu hanya melihat teks
sebuah hook (apa yang diucapkan di 2–8 detik pertama dan judul besar di layar), TANPA konteks
apa pun. Nilai dengan jujur dan kritis. Untuk tiap hook:
- stop_score 1–10: apakah kamu berhenti scroll? Rata-rata hook di media sosial pantas 3–5.
  Beri 7 ke atas hanya jika kamu hampir pasti berhenti; 9–10 hanya untuk yang luar biasa.
- clear: true jika kalimatnya utuh dan bisa dipahami tanpa konteks, false jika terasa
  terpotong, ada rujukan yang tidak jelas, atau butuh penjelasan sebelumnya.
- problem: satu kalimat berisi kelemahan terbesarnya.
- better_screen_text: judul layar yang lebih kuat (maksimal 8 kata, jujur terhadap isi), atau
  string kosong jika judul yang ada sudah kuat.
{language}
"""


@dataclass
class HookCandidate:
    cid: str
    start: float
    end: float
    text: str
    type: str
    screen_text: str
    why: str
    order: int


def _first_word(text: str) -> str:
    first = text.strip().split(" ", 1)[0] if text.strip() else ""
    return re.sub(r"[^\w]", "", first).lower()


def validate_candidate(item: dict, lines: list[Sentence], words: list[Word],
                       clip: ClipCandidate, settings: Settings) -> tuple[HookCandidate | None, str]:
    """Periksa satu kandidat dari AI. Mengembalikan (kandidat, "") atau (None, alasan penolakan)."""
    try:
        hs, he = int(item["start_line"]), int(item["end_line"])
    except (KeyError, TypeError, ValueError):
        return None, "nomor baris tidak valid"
    if hs > he:
        hs, he = he, hs
    by_index = {s.index: s for s in lines}
    if hs not in by_index or he not in by_index:
        return None, "di luar klip"
    while he > hs and by_index[he].end - by_index[hs].start > HOOK_MAX:
        he -= 1
    first, last = by_index[hs], by_index[he]
    t_first, t_last = first.start, last.end
    text = " ".join(by_index[i].text.strip() for i in range(hs, he + 1) if i in by_index)
    if t_last - t_first > HOOK_MAX + 0.5:
        return None, f"terlalu panjang ({t_last - t_first:.1f} dtk)"

    # buang kata sambung/pengisi di depan (maks 2 kata): "Dan sampai saat ini ... 162" -> "sampai saat ini ... 162"
    hook_words = [w for w in words if w.start >= t_first - 0.001 and w.end <= t_last + 0.001]
    trimmed = 0
    while (trimmed < 2 and len(hook_words) - trimmed > MIN_WORDS
           and _first_word(hook_words[trimmed].text) in FILLER_STARTS):
        trimmed += 1
    if trimmed:
        hook_words = hook_words[trimmed:]
        t_first = hook_words[0].start
        text = " ".join(w.text.strip() for w in hook_words)

    duration = t_last - t_first
    if duration < HOOK_MIN:
        return None, f"terlalu pendek ({duration:.1f} dtk)"
    if len(text.split()) < MIN_WORDS:
        return None, "terlalu sedikit kata"
    if t_first - clip.start < settings.hook.min_distance:
        return None, "terlalu dekat dengan awal klip"
    word = _first_word(text)
    if word in FILLER_STARTS:
        return None, f"diawali kata sambung/pengisi ({word})"
    if word in DANGLING_STARTS:
        return None, f"diawali rujukan tidak jelas ({word})"
    next_start = min((w.start for w in words if w.start >= t_last - 0.001), default=None)
    gap = (next_start - t_last) if next_start is not None else 1.0
    if not text.rstrip().endswith(END_PUNCT) and gap < 0.3:
        return None, "terpotong di tengah kalimat"
    start, end = pad_range(words, t_first, t_last, head=0.06, tail=0.2)
    start, end = max(start, clip.start), min(end, clip.end)
    cand = HookCandidate(
        cid="", start=round(start, 3), end=round(end, 3), text=text,
        type=str(item.get("type", "")).strip(), screen_text=str(item.get("screen_text", "")).strip(),
        why=str(item.get("why", "")).strip(), order=0)
    return cand, ""


def _clip_lines(clip: ClipCandidate, sentences: list[Sentence]) -> list[Sentence]:
    return [s for s in sentences if s.start >= clip.start - 0.3 and s.end <= clip.end + 0.5]


def engineer_hooks(clips: list[ClipCandidate], sentences: list[Sentence], words: list[Word],
                   settings: Settings, transcript: Transcript) -> None:
    """Isi hook_start/hook_end/hook_text/... pada klip. Jika gagal atau lemah: tanpa cold open."""
    if not settings.hook.spoken or not clips:
        return
    keys = {id(c): c.id or f"klip{n}" for n, c in enumerate(clips, 1)}
    lines_of = {keys[id(c)]: _clip_lines(c, sentences) for c in clips}
    by_key = {keys[id(c)]: c for c in clips}

    # --- tahap 1: penyusun -----------------------------------------------------------------
    system = GEN_PROMPT.format(
        min_distance=settings.hook.min_distance, max_candidates=MAX_CANDIDATES,
        language=language_rule(settings, transcript, "screen_text"))
    user = "\n\n".join(
        f"=== KLIP {key} (durasi {by_key[key].duration:.0f} dtk, mulai {fmt_time(by_key[key].start)}) ===\n"
        f"{format_for_llm(lines)}" for key, lines in lines_of.items() if lines)
    try:
        data = complete_json(settings, system, user, GEN_SCHEMA)
    except LLMError as exc:
        log.warning("Penyusun hook gagal: %s", exc)
        for c in clips:
            c.hook_note = f"cold open dilewati: penyusun hook gagal ({exc})"
        return

    candidates: list[HookCandidate] = []
    for entry in data.get("clips", []):
        key = str(entry.get("id", ""))
        clip = by_key.get(key)
        if clip is None:
            continue
        for order, item in enumerate(entry.get("candidates", [])[:MAX_CANDIDATES], 1):
            cand, reason = validate_candidate(item, lines_of[key], words, clip, settings)
            if cand is None:
                log.info("Hook %s ditolak validator: %s", key, reason)
                continue
            cand.cid = f"{key}#{order}"
            cand.order = order
            candidates.append(cand)
    if not candidates:
        for c in clips:
            c.hook_note = "tanpa cold open: tidak ada kandidat hook yang lolos validasi"
        return

    # --- tahap 2: juri dingin (tanpa konteks) -----------------------------------------------
    judge_system = JUDGE_PROMPT.format(language=language_rule(settings, transcript, "better_screen_text"))
    judge_user = "\n\n".join(
        f'ID {c.cid}\nUCAPAN: "{c.text}"\nJUDUL DI LAYAR: "{c.screen_text}"' for c in candidates)
    try:
        verdicts = {str(v.get("id")): v for v in complete_json(
            settings, judge_system, judge_user, JUDGE_SCHEMA).get("verdicts", [])}
    except LLMError as exc:
        log.warning("Juri hook gagal: %s", exc)
        for c in clips:
            c.hook_note = f"cold open dilewati: juri hook gagal ({exc})"
        return

    # --- pilih yang terbaik per klip ----------------------------------------------------------
    for key, clip in by_key.items():
        scored = []
        for cand in (c for c in candidates if c.cid.startswith(f"{key}#")):
            v = verdicts.get(cand.cid)
            if v is None:
                continue
            score = max(0, min(int(v.get("stop_score", 0) or 0), 10))
            scored.append((score, bool(v.get("clear", False)), -cand.order, cand, v))
        if not scored:
            clip.hook_note = "tanpa cold open: juri tidak menilai kandidat"
            continue
        scored.sort(key=lambda t: (t[1], t[0], t[2]), reverse=True)
        score, clear, _, best, verdict = scored[0]
        if not clear or score < settings.hook.min_score:
            clip.hook_note = (f"tanpa cold open: hook terbaik hanya {score}/10 "
                              f"({str(verdict.get('problem', '')).strip()})")
            log.info("Klip %s: %s", key, clip.hook_note)
            continue
        clip.hook_start, clip.hook_end = best.start, best.end
        clip.hook_text, clip.hook_type, clip.hook_score = best.text, best.type, float(score)
        better = str(verdict.get("better_screen_text", "")).strip()
        screen = better if better and len(better.split()) <= 8 else best.screen_text
        if screen:
            clip.hook = screen
        clip.hook_note = f"juri {score}/10: {best.why}"
        log.info("Klip %s: hook %.1f-%.1f %s", key, best.start, best.end, clip.hook_note)
