"""TEASER + JUDUL: pembuka klip yang meniru gaya video acuan.

Struktur hasil:  [teaser 1-3 potongan cepat] -> kilatan -> [JUDUL besar + klip dari awal]

Pelajaran dari video acuan: pembukanya tidak mengulang kalimat dari dalam klip. Karena itu potongan
teaser diambil dari LUAR rentang klip (bagian lain video yang topiknya nyambung), sehingga tidak
ada kalimat yang terdengar dua kali.

Tiga tahap supaya teaser punya stopping power:
1. Penyusun  : AI mengajukan kandidat teaser (1-3 potongan) + JUDUL per klip.
2. Validator : kode menolak potongan yang cacat (di dalam klip, diawali kata sambung/rujukan kabur,
               terpotong, terlalu pendek/panjang). Kata sambung di depan dipangkas otomatis.
3. Juri dingin: panggilan AI terpisah yang hanya melihat teks teaser + judul tanpa konteks.
               Di bawah skor minimal: tanpa teaser (judul tetap tampil).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from ..config import Settings
from ..models import ClipCandidate, Sentence, Transcript, Word
from .common import brand_rule, language_rule
from .llm import LLMError, complete_json
from .sentences import END_PUNCT, SOFT_PUNCT, fmt_time, format_for_llm, pad_range

log = logging.getLogger(__name__)

PIECE_MIN, PIECE_MAX = 1.0, 4.5
TEASER_MIN, TEASER_MAX = 2.0, 9.0
MIN_WORDS = 3
MAX_CANDIDATES = 3
CLIP_GAP = 1.0  # potongan teaser harus berjarak dari rentang klip

FILLER_STARTS = {
    "jadi", "nah", "terus", "trus", "lalu", "kemudian", "dan", "tapi", "tetapi", "namun", "karena",
    "soalnya", "makanya", "sehingga", "oke", "okay", "ok", "ya", "iya", "kan", "sih", "dong",
    "and", "but", "so", "because", "well", "then", "also", "anyway", "um", "uh",
}
DANGLING_STARTS = {"itu", "dia", "mereka", "tersebut", "ia", "beliau", "it", "they", "he", "she"}

_PIECE = {
    "type": "object",
    "properties": {"start_line": {"type": "integer"}, "end_line": {"type": "integer"},
                   "quote": {"type": "string"}},
    "required": ["start_line", "end_line", "quote"],
    "additionalProperties": False,
}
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
                                "pieces": {"type": "array", "items": _PIECE},
                                "type": {"type": "string"},
                                "screen_text": {"type": "string"},
                                "why": {"type": "string"},
                            },
                            "required": ["pieces", "type", "screen_text", "why"],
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
Kamu adalah editor video pendek kelas dunia. Untuk setiap klip, buat PEMBUKA dengan struktur:
  TEASER (montase 1-{max_pieces} potongan ucapan pendek, dipotong cepat)  ->  JUDUL besar di layar
  ->  klip diputar dari awal.

TEASER (tugasnya: HOOK kuat di detik pertama, lalu klip memberi KONTEKS PENUH):
- Ambil potongan dari BAGIAN LAIN video, DI LUAR rentang baris klip, supaya tidak ada kalimat yang
  terdengar dua kali.
- Teaser = PERTANYAAN, klip = JAWABANNYA. Potongan harus memancing rasa penasaran yang baru
  terjawab dengan menonton klip ini (topik sama). Jangan bocorkan jawabannya, dan jangan pilih
  potongan yang topiknya lebih cocok untuk klip lain.
- SETIAP KLIP PUNYA TEASER BERBEDA: satu baris transkrip hanya boleh dipakai sebagai potongan
  untuk SATU klip. Jangan memakai baris yang sama atau tumpang tindih di klip lain, walau baris
  itu paling kuat; carikan potongan lain yang paling pas untuk klip tersebut.
- Tiap potongan 1-4 detik (kira-kira 3-12 kata), total semua potongan 3-8 detik.
- Baris yang panjang (lihat selisih waktu ke baris berikutnya) BOLEH dipakai sebagian: isi quote
  dengan kata-kata PERSIS dari baris itu (bagian yang paling kuat, 3-12 kata, utuh sebagai
  ucapan). Kosongkan quote hanya bila seluruh baris dipakai dan barisnya memang pendek.
- Pilih ucapan dengan stopping power: hasil atau klaim berani yang spesifik (angka, pencapaian,
  transformasi), emosi nyata (kaget, tidak percaya, tertawa, takut), konflik, pernyataan
  kontra-intuisi, atau pertanyaan yang memancing rasa penasaran.
- Harus bisa dipahami ORANG ASING yang baru melihat video. Menyapa nama orang di video
  (mis. "Mas Radit", "dok") BOLEH dan terasa natural, asalkan isi kalimatnya tetap jelas tanpa
  konteks. Hindari potongan yang maknanya bergantung pada siapa "dia", "itu", atau "kita".
- Tiap potongan harus terdengar utuh. Jangan diawali kata sambung atau pengisi (jadi, nah, terus,
  dan, tapi, karena, oke, ya) dan jangan diawali rujukan kabur (itu, dia, mereka, tersebut).
- Jangan pakai salam, perkenalan nama, basa-basi, atau kalimat setengah jadi.
- Transkrip dibuat otomatis dan kadang salah eja; nilai dari maknanya. Hindari baris yang
  transkripnya rusak sampai tidak bermakna (kemungkinan ucapannya juga tidak jelas).
- Jika tidak ada potongan yang benar-benar kuat, isi pieces dengan array kosong (judul saja).

JUDUL (screen_text):
- 4-9 kata, akan ditampilkan HURUF BESAR di tengah layar setelah teaser.
- Merangkum janji atau isi klip secara spesifik dan memancing penasaran, jujur terhadap isi klip.
  Contoh gaya: "FINISH 14 BESAR BENTANG JAWA, DENGAN COACH DARI AI" (pencapaian spesifik +
  kejutan). Tanpa emoji, tanpa clickbait palsu.

Beri sampai {max_candidates} kandidat per klip, urut dari yang terbaik. Isi:
- pieces: daftar {{start_line, end_line, quote}} (nomor baris transkrip, inklusif; quote = kata-kata
  persis yang dipakai bila hanya sebagian baris, atau ""), urut sesuai urutan putar.
- type: claim | open_loop | emotion | pain_point | contrarian | number.
- screen_text: judul.
- why: satu kalimat, kenapa penonton akan berhenti scroll.

Transkrip diberikan per baris: [nomor_baris] menit:detik teks.
{language}
"""

JUDGE_PROMPT = """\
Kamu penonton TikTok/Reels yang scroll sangat cepat dan sulit terkesan. Kamu hanya melihat teks
pembuka sebuah video: potongan ucapan teaser (dipisah " / ") yang diputar di detik-detik pertama,
lalu JUDUL besar di layar. Kamu TIDAK tahu konteks apa pun. Teks teaser adalah transkrip otomatis
dari ucapan yang kamu DENGAR: salah eja kecil (istilah medis, merek, nama) jangan dihukum, nilai
maknanya. Sapaan nama orang (mis. "Mas Radit", "dok") wajar dan bukan masalah; yang masalah adalah
isi yang maknanya bergantung pada rujukan tak jelas ("dia", "itu", "kita") bagi orang asing.
Nilai dengan jujur dan kritis:
- stop_score 1-10: apakah kamu berhenti scroll? Rata-rata pembuka di media sosial pantas 3-5.
  Beri 7 ke atas hanya jika kamu hampir pasti berhenti; 9-10 hanya untuk yang luar biasa.
- clear: true jika tiap potongan terdengar utuh dan bisa dipahami tanpa konteks; false jika ada
  yang terpotong, rujukannya tidak jelas, atau butuh penjelasan sebelumnya.
- problem: satu kalimat berisi kelemahan terbesarnya.
- better_screen_text: judul yang lebih kuat (4-9 kata, jujur terhadap isi), atau string kosong
  jika judul yang ada sudah kuat.
{language}
"""


@dataclass
class Piece:
    start: float
    end: float
    text: str


@dataclass
class TeaserCandidate:
    cid: str
    pieces: list[Piece] = field(default_factory=list)
    type: str = ""
    screen_text: str = ""
    why: str = ""
    order: int = 0
    rejected: list[str] = field(default_factory=list)  # alasan potongan usulan AI yang ditolak

    @property
    def text(self) -> str:
        return " / ".join(p.text for p in self.pieces)

    @property
    def duration(self) -> float:
        return sum(p.end - p.start for p in self.pieces)


def _first_word(text: str) -> str:
    first = text.strip().split(" ", 1)[0] if text.strip() else ""
    return re.sub(r"[^\w]", "", first).lower()


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _find_quote(span: list[Word], quote: str) -> list[Word] | None:
    """Kata-kata `quote` (kutipan AI) di dalam `span`, dicocokkan per token tanpa tanda baca dan huruf
    besar ("benar-benar" cocok dengan "benar -benar"). None bila tidak ditemukan persis."""
    want = _tokens(quote)
    if not want:
        return None
    flat = [(tok, i) for i, w in enumerate(span) for tok in _tokens(w.text)]
    toks = [t for t, _ in flat]
    for k in range(len(toks) - len(want) + 1):
        if toks[k:k + len(want)] == want:
            return span[flat[k][1]:flat[k + len(want) - 1][1] + 1]
    return None


def _cut_long(span: list[Word], words: list[Word]) -> list[Word]:
    """Ambil bagian awal `span` yang muat PIECE_MAX dan berhenti di batas alami: akhir kalimat, koma,
    atau jeda >= 0,3 dtk. Kalimat panjang tanpa tanda baca (umum di transkrip podcast) jadi tetap bisa
    dipakai sebagian, bukan dibuang utuh."""
    start = span[0].start
    after = {id(w): nxt for w, nxt in zip(words, words[1:])}
    best = None
    for i, w in enumerate(span):
        if w.end - start > PIECE_MAX:
            break
        nxt = after.get(id(w))
        pause = (nxt.start - w.end) if nxt is not None else 1.0
        if i + 1 >= MIN_WORDS and w.end - start >= PIECE_MIN and (
                w.text.rstrip().endswith(END_PUNCT + SOFT_PUNCT) or pause >= 0.3):
            best = i
    if best is None:  # tanpa batas alami: kembalikan apa adanya, aturan di bawah memberi alasannya
        return span
    return span[:best + 1]


def validate_piece(piece: dict, by_index: dict[int, Sentence], words: list[Word],
                   clip: ClipCandidate) -> tuple[Piece | None, str]:
    """Periksa satu potongan teaser. Mengembalikan (Piece, "") atau (None, alasan).

    Potongan = baris start_line..end_line, atau hanya kata-kata `quote` di dalamnya bila AI mengutip
    sebagian baris. Bagian yang lebih dari PIECE_MAX dipotong di batas alami (`_cut_long`)."""
    try:
        hs, he = int(piece["start_line"]), int(piece["end_line"])
    except (KeyError, TypeError, ValueError):
        return None, "nomor baris tidak valid"
    if hs > he:
        hs, he = he, hs
    if hs not in by_index or he not in by_index:
        return None, "baris tidak ada"

    def span_of(a: int, b: int) -> list[Word]:
        lo, hi = by_index[a].start, by_index[b].end
        return [w for w in words if w.start >= lo - 0.001 and w.end <= hi + 0.001]

    span = _find_quote(span_of(hs, he), str(piece.get("quote") or "")) or []
    if not span:  # tanpa kutipan (atau kutipan tidak cocok): baris utuh, buang baris akhir yang tak muat
        while he > hs and by_index[he].end - by_index[hs].start > PIECE_MAX:
            he -= 1
        span = span_of(hs, he)
    if span and span[-1].end - span[0].start > PIECE_MAX + 0.5:
        span = _cut_long(span, words)
    if span and len(span) < len(span_of(hs, he)):  # sebagian baris: teks dari kata-katanya
        t_first, t_last = span[0].start, span[-1].end
        text = " ".join(w.text.strip() for w in span)
    else:
        t_first, t_last = by_index[hs].start, by_index[he].end
        text = " ".join(by_index[i].text.strip() for i in range(hs, he + 1) if i in by_index)
    if t_last > clip.start - CLIP_GAP and t_first < clip.end + CLIP_GAP:
        return None, "di dalam klip (akan terdengar dua kali)"
    if t_last - t_first > PIECE_MAX + 0.5:
        return None, f"terlalu panjang ({t_last - t_first:.1f} dtk)"

    # buang kata sambung/pengisi di depan (maks 2 kata)
    piece_words = [w for w in words if w.start >= t_first - 0.001 and w.end <= t_last + 0.001]
    trimmed = 0
    while (trimmed < 2 and len(piece_words) - trimmed > MIN_WORDS
           and _first_word(piece_words[trimmed].text) in FILLER_STARTS):
        trimmed += 1
    if trimmed:
        piece_words = piece_words[trimmed:]
        t_first = piece_words[0].start
        text = " ".join(w.text.strip() for w in piece_words)

    if t_last - t_first < PIECE_MIN:
        return None, f"terlalu pendek ({t_last - t_first:.1f} dtk)"
    if len(text.split()) < MIN_WORDS:
        return None, "terlalu sedikit kata"
    word = _first_word(text)
    if word in FILLER_STARTS:
        return None, f"diawali kata sambung/pengisi ({word})"
    if word in DANGLING_STARTS:
        return None, f"diawali rujukan tidak jelas ({word})"
    next_start = min((w.start for w in words if w.start >= t_last - 0.001), default=None)
    gap = (next_start - t_last) if next_start is not None else 1.0
    if not text.rstrip().endswith(END_PUNCT + SOFT_PUNCT) and gap < 0.3:
        return None, "terpotong di tengah kalimat"
    start, end = pad_range(words, t_first, t_last, head=0.05, tail=0.15)
    return Piece(round(start, 3), round(end, 3), text), ""


def validate_candidate(item: dict, by_index: dict[int, Sentence], words: list[Word],
                       clip: ClipCandidate, settings: Settings) -> tuple[TeaserCandidate | None, str]:
    """Periksa satu kandidat (teaser + judul). Teaser kosong = kandidat judul saja (tetap valid)."""
    cand = TeaserCandidate(cid="", type=str(item.get("type", "")).strip(),
                           screen_text=str(item.get("screen_text", "")).strip(),
                           why=str(item.get("why", "")).strip())
    for raw in list(item.get("pieces", []))[: settings.hook.max_pieces]:
        piece, reason = validate_piece(raw, by_index, words, clip)
        if piece is None:
            log.info("Potongan teaser %s ditolak: %s", clip.id, reason)
            cand.rejected.append(reason)
            continue
        if any(piece.start < p.end and p.start < piece.end for p in cand.pieces):
            continue  # tumpang tindih dengan potongan lain
        cand.pieces.append(piece)
    if cand.pieces:
        total = cand.duration
        while cand.pieces and total > TEASER_MAX:
            total -= cand.pieces[-1].end - cand.pieces[-1].start
            cand.pieces.pop()
        if cand.pieces and cand.duration < TEASER_MIN:
            log.info("Teaser %s terlalu pendek (%.1f dtk), judul saja", clip.id, cand.duration)
            cand.rejected.append(f"teaser total terlalu pendek ({cand.duration:.1f} dtk)")
            cand.pieces = []
    if not cand.pieces and not cand.screen_text:
        return None, "tidak ada potongan valid dan tidak ada judul"
    return cand, ""


def engineer_hooks(clips: list[ClipCandidate], sentences: list[Sentence], words: list[Word],
                   settings: Settings, transcript: Transcript,
                   taken: list[tuple[float, float]] | None = None, require_pieces: bool = False) -> None:
    """Isi teaser/hook_text/hook (judul)/... pada klip. Gagal atau lemah: tanpa teaser.

    `taken` = rentang waktu yang tidak boleh dipakai lagi sebagai teaser (teaser klip lain, atau teaser
    sekarang saat pengguna meminta teaser lain untuk satu klip). `require_pieces`: pengguna sendiri
    meminta teaser, jadi kandidat "judul saja" tidak diminta."""
    if not settings.hook.spoken or not clips:
        return
    keys = {id(c): c.id or f"klip{n}" for n, c in enumerate(clips, 1)}
    by_key = {keys[id(c)]: c for c in clips}
    by_index = {s.index: s for s in sentences}

    def clip_lines(c: ClipCandidate) -> str:
        inside = [s.index for s in sentences if s.start >= c.start - 0.3 and s.end <= c.end + 0.5]
        if not inside:
            return "(kosong)"
        return f"baris {inside[0]}–{inside[-1]} ({fmt_time(c.start)}–{fmt_time(c.end)})"

    # --- tahap 1: penyusun -----------------------------------------------------------------
    system = GEN_PROMPT.format(max_pieces=settings.hook.max_pieces, max_candidates=MAX_CANDIDATES,
                               language=language_rule(settings, transcript, "screen_text")) + brand_rule(settings)
    listing = "\n".join(
        f"- {key}: {clip_lines(c)}. Judul sementara: \"{c.title}\". Isi: {c.reason}"
        for key, c in by_key.items())
    user = f"TRANSKRIP LENGKAP:\n{format_for_llm(sentences)}\n\nKLIP YANG BUTUH PEMBUKA:\n{listing}"
    taken = [(float(a), float(b)) for a, b in (taken or [])]
    blocked = [s.index for s in sentences if any(s.start < b and a < s.end for a, b in taken)]
    if blocked:
        user += ("\n\nBARIS YANG SUDAH DIPAKAI SEBAGAI TEASER (jangan dipakai lagi untuk potongan teaser): "
                 + ", ".join(str(i) for i in blocked))
    if require_pieces:
        user += ("\n\nPENGGUNA MEMINTA TEASER untuk klip ini: setiap kandidat WAJIB punya 1-3 potongan dari "
                 "luar rentang baris klip (jangan kandidat judul saja). Pakai quote untuk mengambil "
                 "sebagian baris yang panjang.")
    try:
        data = complete_json(settings, system, user, GEN_SCHEMA, kind="teaser")
    except LLMError as exc:
        log.warning("Penyusun teaser gagal: %s", exc)
        for c in clips:
            c.hook_note = f"teaser dilewati: penyusun gagal ({exc})"
        return

    candidates: list[TeaserCandidate] = []
    for entry in data.get("clips", []):
        key = str(entry.get("id", ""))
        clip = by_key.get(key)
        if clip is None:
            continue
        for order, item in enumerate(entry.get("candidates", [])[:MAX_CANDIDATES], 1):
            cand, reason = validate_candidate(item, by_index, words, clip, settings)
            if cand is None:
                log.info("Kandidat %s#%d ditolak: %s", key, order, reason)
                continue
            cand.cid, cand.order = f"{key}#{order}", order
            candidates.append(cand)
    if not candidates:
        for c in clips:
            c.hook_note = "tanpa teaser: tidak ada kandidat yang lolos validasi"
        return

    # --- tahap 2: juri dingin (tanpa konteks) -----------------------------------------------
    judge_system = JUDGE_PROMPT.format(language=language_rule(settings, transcript, "better_screen_text"))
    judge_user = "\n\n".join(
        f'ID {c.cid}\nTEASER: "{c.text or "(tanpa teaser)"}"\nJUDUL: "{c.screen_text}"' for c in candidates)
    try:
        verdicts = {str(v.get("id")): v for v in complete_json(
            settings, judge_system, judge_user, JUDGE_SCHEMA, kind="judge").get("verdicts", [])}
    except LLMError as exc:
        log.warning("Juri teaser gagal: %s", exc)
        for c in clips:
            c.hook_note = f"teaser dilewati: juri gagal ({exc})"
        return

    # --- pilih per klip -----------------------------------------------------------------------
    # Tiap potongan teaser hanya boleh dipakai satu klip. Klip dengan teaser terbaik memilih duluan;
    # klip berikutnya memakai kandidat lain yang tidak bertumpuk dengan potongan yang sudah terpakai.
    scored_by: dict[str, list] = {}
    for key in by_key:
        scored = []
        for cand in (c for c in candidates if c.cid.startswith(f"{key}#")):
            v = verdicts.get(cand.cid)
            if v is not None:
                score = max(0, min(int(v.get("stop_score", 0) or 0), 10))
                scored.append((cand, v, score, bool(v.get("clear", False))))
        scored_by[key] = scored
    order = sorted(by_key, key=lambda k: -max((t[2] for t in scored_by[k] if t[0].pieces), default=-1))
    used: list[tuple[float, float]] = list(taken)

    def reused(cand: TeaserCandidate) -> bool:
        return any(p.start < e and s < p.end for p in cand.pieces for s, e in used)

    def title_of(cand: TeaserCandidate, v: dict) -> str:
        better = str(v.get("better_screen_text", "")).strip()
        return better if better and len(better.split()) <= 10 else cand.screen_text

    for key in order:
        clip, scored = by_key[key], scored_by[key]
        if not scored:
            clip.hook_note = "tanpa teaser: juri tidak menilai kandidat"
            continue

        # judul terbaik menurut juri (dipakai juga jika tidak ada teaser yang lolos)
        best_title = max(scored, key=lambda t: (t[2], -t[0].order))
        if title_of(best_title[0], best_title[1]):
            clip.hook = title_of(best_title[0], best_title[1])

        all_pieces = [t for t in scored if t[0].pieces]
        with_pieces = [t for t in all_pieces if not reused(t[0])]
        teasers = [t for t in with_pieces if t[3] and t[2] >= settings.hook.min_score]
        forced = False
        if not teasers and with_pieces and settings.hook.always_teaser:
            # pengguna ingin setiap video punya teaser: pakai yang terbaik walau juri kurang puas
            teasers, forced = [max(with_pieces, key=lambda t: (t[2], -t[0].order))], True
        if not teasers:
            rejected = [r for t in scored for r in t[0].rejected]
            if all_pieces and not with_pieces:
                clip.hook_note = "tanpa teaser: semua kandidatnya sudah dipakai klip lain"
            elif not all_pieces and rejected:
                # bukan juri yang menolak: semua potongan usulan AI gugur di aturan potongan
                kinds = list(dict.fromkeys(re.sub(r"\s*\(.*?\)", "", r) for r in rejected))
                clip.hook_note = (f"tanpa teaser: AI tidak menemukan potongan yang memenuhi aturan "
                                  f"({len(rejected)} usulan ditolak: {', '.join(kinds[:3])})")
            elif not all_pieces and require_pieces:
                clip.hook_note = "tanpa teaser: AI tidak mengusulkan potongan teaser (judul saja)"
            else:
                top = max(with_pieces or scored, key=lambda t: t[2])
                clip.hook_note = (f"tanpa teaser: terbaik hanya {top[2]}/10 "
                                  f"({str(top[1].get('problem', '')).strip()})")
            log.info("Klip %s: %s", key, clip.hook_note)
            continue
        cand, v, score, _ = max(teasers, key=lambda t: (t[2], -t[0].order))
        used += [(p.start, p.end) for p in cand.pieces]
        clip.teaser = [[p.start, p.end] for p in cand.pieces]
        clip.hook_text, clip.hook_type, clip.hook_score = cand.text, cand.type, float(score)
        if title_of(cand, v):
            clip.hook = title_of(cand, v)
        clip.hook_note = (f"teaser dipaksa, juri hanya {score}/10: {v.get('problem', '')}" if forced
                          else f"juri {score}/10: {cand.why}")
        log.info("Klip %s: teaser %d potongan %.1f dtk, %s", key, len(cand.pieces), cand.duration,
                 clip.hook_note)
