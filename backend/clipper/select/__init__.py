"""Pemilihan klip: mode Auto, Arahan, dan Manual."""
from __future__ import annotations

import logging

from ..config import Settings
from ..models import ClipCandidate, Sentence, Transcript, Word
from .common import LANG_NAMES, add_brand_hashtags, brand_rule, language_rule
from .hooks import engineer_hooks
from .llm import LLMError, complete_json
from .sentences import build_sentences, fmt_time, format_for_llm, pad_range, snap_range

log = logging.getLogger(__name__)

PAD_START = 0.08
PAD_END = 0.3

CLIP_SCHEMA = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                    "title": {"type": "string"},
                    "hook": {"type": "string"},
                    "score": {"type": "integer"},
                    "reason": {"type": "string"},
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["start_line", "end_line", "title", "hook", "score", "reason",
                             "caption", "hashtags"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}

META_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "hook": {"type": "string"},
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "hook", "caption", "hashtags"],
    "additionalProperties": False,
}


def _language_rule(settings: Settings, transcript: Transcript) -> str:
    return language_rule(settings, transcript, "title, hook, caption, dan hashtags")


def _system_prompt(settings: Settings, transcript: Transcript) -> str:
    sel = settings.selection
    return (
        f"{sel.criteria_prompt.strip()}\n\n"
        "Transkrip diberikan per baris dengan format: [nomor_baris] menit:detik teks.\n"
        "Untuk setiap klip, tentukan start_line dan end_line (nomor baris, inklusif).\n"
        f"Durasi setiap klip harus {sel.min_duration:.0f}–{sel.max_duration:.0f} detik "
        "(hitung dari waktu baris awal sampai baris setelah baris akhir).\n"
        f"Pilih paling banyak {sel.max_clips} klip, urutkan dari skor tertinggi. "
        "Jika momen yang benar-benar bagus lebih sedikit, kembalikan lebih sedikit. "
        "Jangan memaksakan klip yang membosankan. Klip tidak boleh tumpang tindih.\n"
        "Klip HARUS dimulai tepat pada kalimat yang kuat dan utuh. Jangan mulai dari salam, "
        "perkenalan, basa-basi, atau kata pengisi/sambung (jadi, nah, oke, ya, terus). Jangan "
        "berakhir di tengah pemikiran atau sebelum punchline/kesimpulan.\n"
        "score: 1–100, perkiraan potensi viral.\n"
        "title: judul pendek yang memancing klik (maks 60 karakter).\n"
        "hook: teks singkat untuk ditampilkan besar di awal video (maks 8 kata).\n"
        "reason: 1 kalimat alasan kenapa bagian ini menarik.\n"
        "caption: caption siap posting 1–3 kalimat.\n"
        "hashtags: 3–6 hashtag relevan, diawali #.\n"
        f"{_language_rule(settings, transcript)}{brand_rule(settings)}"
    )


def select_clips(transcript: Transcript, settings: Settings, hint: str = "",
                 time_range: tuple[float, float] | None = None) -> list[ClipCandidate]:
    """Mode Auto (tanpa hint/rentang) atau Arahan (dengan hint dan/atau rentang waktu)."""
    sentences = build_sentences(transcript)
    pool = sentences
    if time_range:
        lo, hi = time_range
        pool = [s for s in sentences if s.end > lo and s.start < hi]
    if not pool:
        raise LLMError("Tidak ada ucapan di rentang waktu tersebut.")

    user = "TRANSKRIP:\n" + format_for_llm(pool)
    if hint.strip():
        user += f"\n\nARAHAN DARI PENGGUNA (prioritaskan ini): {hint.strip()}"
    if time_range:
        user += f"\n\nHanya pilih klip di antara {fmt_time(time_range[0])} dan {fmt_time(time_range[1])}."

    data = complete_json(settings, _system_prompt(settings, transcript), user, CLIP_SCHEMA, kind="select")
    source = "guided" if (hint.strip() or time_range) else "auto"
    clips = validate_candidates(data.get("clips", []), sentences, settings, transcript.duration,
                                source, transcript.words)
    try:
        engineer_hooks(clips, sentences, transcript.words, settings, transcript)
    except LLMError as exc:  # cold open hanya tambahan; klip tetap dipakai
        log.warning("Cold open dilewati: %s", exc)
    return clips


def validate_candidates(raw: list[dict], sentences: list[Sentence], settings: Settings,
                        duration: float, source: str = "auto",
                        words: list[Word] | None = None) -> list[ClipCandidate]:
    sel = settings.selection
    by_index = {s.index: s for s in sentences}
    last = sentences[-1].index if sentences else 0
    results: list[ClipCandidate] = []
    for item in raw:
        try:
            a, b = int(item["start_line"]), int(item["end_line"])
        except (KeyError, TypeError, ValueError):
            continue
        a, b = max(0, min(a, last)), max(0, min(b, last))
        if a > b:
            a, b = b, a
        a, b = _fit_duration(sentences, a, b, sel.min_duration, sel.max_duration)
        if a is None:
            log.info("Kandidat dibuang karena durasi tidak sesuai: %s", item.get("title"))
            continue
        if words:
            start, end = pad_range(words, by_index[a].start, by_index[b].end, PAD_START, PAD_END)
        else:
            start, end = by_index[a].start - PAD_START, by_index[b].end + PAD_END
        start = max(start, 0.0)
        end = min(end, duration) if duration else end
        results.append(ClipCandidate(
            id="", start=round(start, 2), end=round(end, 2),
            title=str(item.get("title", "")).strip(),
            hook=str(item.get("hook", "")).strip(),
            score=max(0, min(int(item.get("score", 0) or 0), 100)),
            reason=str(item.get("reason", "")).strip(),
            caption=str(item.get("caption", "")).strip(),
            hashtags=add_brand_hashtags(_clean_tags(item.get("hashtags", [])), settings),
            source=source,
        ))
    results = _drop_overlaps(sorted(results, key=lambda c: -c.score))[: sel.max_clips]
    for n, clip in enumerate(results, 1):
        clip.id = f"clip{n:02d}"
    return results


def _fit_duration(sentences: list[Sentence], a: int, b: int, lo: float, hi: float):
    """Perpanjang/pendekkan per kalimat agar durasi masuk rentang. (None, None) jika mustahil."""
    tolerance = 3.0

    def dur(i: int, j: int) -> float:
        return sentences[j].end - sentences[i].start

    while dur(a, b) > hi + tolerance and b > a:
        b -= 1
    while dur(a, b) < lo - tolerance and b + 1 < len(sentences) and dur(a, b + 1) <= hi + tolerance:
        b += 1
    if lo - tolerance <= dur(a, b) <= hi + tolerance:
        return a, b
    return None, None


def _drop_overlaps(clips: list[ClipCandidate]) -> list[ClipCandidate]:
    kept: list[ClipCandidate] = []
    for c in clips:
        overlap = any(min(c.end, k.end) - max(c.start, k.start) > 0.5 * min(c.duration, k.duration)
                      for k in kept)
        if not overlap:
            kept.append(c)
    return kept


def _clean_tags(tags) -> list[str]:
    out = []
    for t in tags or []:
        t = str(t).strip().replace(" ", "")
        if t:
            out.append(t if t.startswith("#") else f"#{t}")
    return out


def manual_clip(transcript: Transcript, settings: Settings, start: float, end: float,
                with_metadata: bool = True, run_hooks: bool = True, context: str = "") -> ClipCandidate:
    """Mode Manual: rentang dari pengguna, diselaraskan ke batas kalimat dan kata.
    `context`: keterangan tambahan untuk AI (mis. judul dan nama pembicara dari tim)."""
    sentences = build_sentences(transcript)
    if sentences:
        a, b = snap_range(sentences, start, end)
        s_start, s_end = pad_range(transcript.words, sentences[a].start, sentences[b].end,
                                   PAD_START, PAD_END)
        text = format_for_llm(sentences[a: b + 1])
    else:
        s_start, s_end, text = start, end, ""
    clip = ClipCandidate(id="", start=round(s_start, 2), end=round(s_end, 2),
                         title=f"Klip {fmt_time(s_start)}", source="manual")
    if with_metadata and text:
        try:
            meta = complete_json(
                settings,
                "Kamu adalah editor video pendek. Buat metadata untuk klip berikut.\n"
                "title: judul pendek memancing klik (maks 60 karakter). "
                "hook: teks pembuka maks 8 kata. caption: 1–3 kalimat. hashtags: 3–6, diawali #.\n"
                + _language_rule(settings, transcript) + brand_rule(settings),
                (f"{context}\n\n" if context else "") + f"TRANSKRIP KLIP:\n{text}",
                META_SCHEMA,
                kind="meta",
            )
            clip.title = str(meta.get("title") or clip.title).strip()
            clip.hook = str(meta.get("hook", "")).strip()
            clip.caption = str(meta.get("caption", "")).strip()
            clip.hashtags = add_brand_hashtags(_clean_tags(meta.get("hashtags", [])), settings)
            if run_hooks:
                engineer_hooks([clip], sentences, transcript.words, settings, transcript)
        except LLMError as exc:
            log.warning("Metadata klip manual gagal dibuat: %s", exc)
    return clip


def request_clips(transcript: Transcript, settings: Settings, requests, progress=None) -> list[ClipCandidate]:
    """Daftar permintaan klip (lihat clipper.requests): rentang + judul dari tim.

    Judul dari tim dipakai APA ADANYA sebagai judul besar (AI tidak boleh menggantinya); AI tetap
    membuat caption, hashtag, dan teaser. Teaser semua klip disusun dalam satu panggilan sehingga
    satu potongan tidak dipakai di dua klip."""
    clips = []
    for i, req in enumerate(requests):
        if progress:
            progress(i / max(len(requests), 1), "Menyiapkan klip permintaan (AI)")
        ctx = "\n".join(x for x in (
            f"Judul dari tim (wajib dipakai, jangan diganti): {req.title}" if req.title else "",
            f"Pembicara: {req.name}" if req.name else "") if x)
        clip = manual_clip(transcript, settings, req.start, req.end, run_hooks=False, context=ctx)
        clip.source = "request"
        if req.title:
            clip.title = clip.hook = req.title
        clip.reason = "Permintaan tim" + (f" ({req.name})" if req.name else "") + (
            f": {req.title}" if req.title else "")
        clips.append(clip)
    fixed = {id(c): c.hook for c, r in zip(clips, requests) if r.title}
    if progress:
        progress(0.9, "Menyiapkan klip permintaan (AI)")
    try:
        engineer_hooks(clips, build_sentences(transcript), transcript.words, settings, transcript)
    except LLMError as exc:
        log.warning("Teaser klip permintaan gagal dibuat: %s", exc)
    for c in clips:  # juri boleh menyarankan judul lain, tapi judul dari tim yang dipakai
        if id(c) in fixed:
            c.hook = fixed[id(c)]
    if progress:
        progress(1.0, "Menyiapkan klip permintaan (AI)")
    return clips
