from helpers import make_transcript

from clipper.config import Settings
from clipper.models import ClipCandidate, Segment, Transcript, Word
from clipper.select import hooks
from clipper.select.hooks import engineer_hooks, validate_candidate, validate_piece
from clipper.select.sentences import build_sentences, pad_range, speech_bounds


def transcript_with(texts, sentence_secs=3.0):
    """Kalimat dengan teks tertentu, tiap kalimat `sentence_secs` detik, jeda 0.4 detik."""
    segments, t = [], 0.0
    for text in texts:
        toks = text.split()
        step = sentence_secs / len(toks)
        words = [Word(start=t + i * step, end=t + i * step + step * 0.9, text=w) for i, w in enumerate(toks)]
        segments.append(Segment(start=words[0].start, end=words[-1].end, text=text, words=words))
        t += sentence_secs + 0.4
    return Transcript(language="id", duration=t, segments=segments)


TEXTS = (
    ["Dari tujuh murid, sekarang kami punya seratus enam puluh dua murid."]   # 0 kuat (luar klip)
    + ["Jadi itu yang membuat kami terus bertahan sampai sekarang ini."]        # 1 'Jadi' + 'itu'
    + ["Dan saya hampir menyerah, bahkan sempat menangis di depan orang."]      # 2 'Dan' dipangkas
    + ["Dia tidak pernah menyangka hasilnya akan seperti ini sama sekali."]     # 3 rujukan kabur
    + [f"Isi klip kalimat nomor {i} yang menjelaskan ceritanya." for i in range(4, 14)]  # 4-13 = klip
    + ["Ternyata anak itu bisa membaca lancar dalam satu tahun saja."]          # 14 kuat (luar klip)
)


def setup():
    tr = transcript_with(TEXTS)
    sentences = build_sentences(tr)
    # klip = baris 5-12; baris 4 dan 13 jadi jarak aman antara klip dan potongan teaser
    clip = ClipCandidate(id="clip01", start=sentences[5].start - 0.05, end=sentences[12].end + 0.2,
                         title="Cerita", reason="perjalanan bimbel")
    return tr, sentences, clip, Settings(), {s.index: s for s in sentences}


def piece(a, b=None):
    return {"start_line": a, "end_line": a if b is None else b}


def cand(pieces, title="DARI 7 MURID JADI 162", **kw):
    return dict(pieces=pieces, type="number", screen_text=title, why="w", **kw)


def test_piece_from_outside_clip_is_accepted_and_word_aligned():
    tr, sentences, clip, st, by = setup()
    p, reason = validate_piece(piece(0), by, tr.words, clip)
    assert p is not None, reason
    assert "seratus enam puluh dua" in p.text
    assert sentences[0].start - 0.06 <= p.start <= sentences[0].start + 1e-6


def test_piece_inside_clip_is_rejected_so_nothing_is_heard_twice():
    tr, sentences, clip, st, by = setup()
    assert "di dalam klip" in validate_piece(piece(6), by, tr.words, clip)[1]
    # bersebelahan langsung dengan tepi klip (< 1 dtk) juga ditolak
    tight = clip.model_copy(update={"start": sentences[4].start - 0.05})
    assert "di dalam klip" in validate_piece(piece(3), by, tr.words, tight)[1]


def test_piece_rules_filler_trim_dangling_and_bounds():
    tr, sentences, clip, st, by = setup()
    p, _ = validate_piece(piece(2), by, tr.words, clip)       # "Dan ..." -> dipangkas
    assert p is not None and p.text.lower().startswith("saya hampir menyerah")
    assert "rujukan" in validate_piece(piece(1), by, tr.words, clip)[1]  # "Jadi itu ..." -> "itu"
    assert "rujukan" in validate_piece(piece(3), by, tr.words, clip)[1]
    assert "tidak ada" in validate_piece(piece(99), by, tr.words, clip)[1]


def test_candidate_montage_of_pieces_and_title_only_fallback():
    tr, sentences, clip, st, by = setup()
    c, _ = validate_candidate(cand([piece(0), piece(14), piece(6)]), by, tr.words, clip, st)
    assert c is not None and len(c.pieces) == 2       # potongan di dalam klip dibuang
    assert 2.0 <= c.duration <= 9.0
    title_only, _ = validate_candidate(cand([piece(6)]), by, tr.words, clip, st)
    assert title_only is not None and not title_only.pieces and title_only.screen_text
    none, reason = validate_candidate(cand([piece(6)], title=""), by, tr.words, clip, st)
    assert none is None


def fake_llm(monkeypatch, gen, judge):
    def fake(settings, system, user, schema, **_):
        return gen if "pieces" in str(schema) else judge
    monkeypatch.setattr(hooks, "complete_json", fake)


def test_engineer_picks_best_judged_teaser_and_title(monkeypatch):
    tr, sentences, clip, st, by = setup()
    fake_llm(monkeypatch,
             {"clips": [{"id": "clip01", "candidates": [
                 cand([piece(2)], title="Hampir menyerah"),
                 cand([piece(0), piece(14)], title="7 murid jadi 162"),
             ]}]},
             {"verdicts": [
                 {"id": "clip01#1", "stop_score": 6, "clear": True, "problem": "biasa", "better_screen_text": ""},
                 {"id": "clip01#2", "stop_score": 9, "clear": True, "problem": "",
                  "better_screen_text": "Dari 7 murid jadi 162 dalam 2 tahun"},
             ]})
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert clip.has_teaser and len(clip.teaser) == 2
    assert all(b <= clip.start or a >= clip.end for a, b in clip.teaser)  # semua dari luar klip
    assert clip.hook_score == 9 and clip.hook == "Dari 7 murid jadi 162 dalam 2 tahun"
    assert " / " in clip.hook_text


def test_engineer_keeps_title_but_drops_weak_teaser(monkeypatch):
    tr, sentences, clip, st, by = setup()
    fake_llm(monkeypatch, {"clips": [{"id": "clip01", "candidates": [cand([piece(0)], title="Judul kuat")]}]},
             {"verdicts": [{"id": "clip01#1", "stop_score": 4, "clear": True, "problem": "datar",
                            "better_screen_text": ""}]})
    st.hook.always_teaser = False
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_teaser and clip.hook == "Judul kuat" and "tanpa teaser" in clip.hook_note


def test_engineer_forces_best_teaser_when_always_teaser(monkeypatch):
    tr, sentences, clip, st, by = setup()
    fake_llm(monkeypatch, {"clips": [{"id": "clip01", "candidates": [
                 cand([piece(0)], title="Judul kuat")]}]},
             {"verdicts": [{"id": "clip01#1", "stop_score": 4, "clear": False, "problem": "datar",
                            "better_screen_text": ""}]})
    assert st.hook.always_teaser  # bawaan
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert clip.has_teaser and "dipaksa" in clip.hook_note and clip.hook == "Judul kuat"


def test_engineer_survives_llm_failure_and_respects_off(monkeypatch):
    tr, sentences, clip, st, by = setup()

    def boom(*a, **k):
        raise hooks.LLMError("jaringan putus")

    monkeypatch.setattr(hooks, "complete_json", boom)
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_teaser and "dilewati" in clip.hook_note
    st.hook.spoken = False
    monkeypatch.setattr(hooks, "complete_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError()))
    engineer_hooks([clip], sentences, tr.words, st, tr)  # tidak memanggil AI


def test_pad_range_never_touches_neighbour_words():
    words = [Word(start=1.0, end=1.5, text="a"), Word(start=1.55, end=2.0, text="b"),
             Word(start=2.05, end=2.5, text="c"), Word(start=5.0, end=5.4, text="d")]
    s, e = pad_range(words, 1.55, 2.5, head=0.2, tail=0.5)
    assert 1.5 < s <= 1.55
    assert abs(e - 3.0) < 1e-6
    s2, e2 = pad_range(words, 1.0, 1.5, head=0.2, tail=0.5)
    assert 1.5 < e2 < 1.55


def test_speech_bounds():
    tr = make_transcript(5)
    a, b = speech_bounds(tr.words, 4.0, 12.0)
    assert 4.0 <= a < 6 and 9 < b <= 12.5


def test_same_teaser_piece_is_not_reused_across_clips(monkeypatch):
    tr, sentences, clip, st, by = setup()
    other = clip.model_copy(update={"id": "clip02", "title": "Lain"})
    fake_llm(monkeypatch,
             {"clips": [
                 {"id": "clip01", "candidates": [cand([piece(0)], title="A"), cand([piece(14)], title="A2")]},
                 {"id": "clip02", "candidates": [cand([piece(0)], title="B")]},
             ]},
             {"verdicts": [
                 {"id": "clip01#1", "stop_score": 6, "clear": True, "problem": "", "better_screen_text": ""},
                 {"id": "clip01#2", "stop_score": 5, "clear": True, "problem": "", "better_screen_text": ""},
                 {"id": "clip02#1", "stop_score": 8, "clear": True, "problem": "", "better_screen_text": ""},
             ]})
    engineer_hooks([clip, other], sentences, tr.words, st, tr)
    # clip02 skornya lebih tinggi untuk baris 0, jadi clip01 memakai kandidat lainnya (baris 14)
    assert other.has_teaser and clip.has_teaser
    assert other.teaser[0][0] < sentences[1].start and clip.teaser[0][0] > sentences[13].start


def test_taken_ranges_are_not_reused_and_are_named_to_the_generator(monkeypatch):
    """Teaser lain untuk satu klip (#36): potongan yang sudah dipakai (klip lain atau teaser sekarang)
    tidak dipakai lagi, dan penyusun diberi tahu baris mana yang sudah terpakai."""
    tr, sentences, clip, st, by = setup()
    seen = {}

    def fake(settings, system, user, schema, **_):
        if "pieces" in str(schema):
            seen["user"] = user
            return {"clips": [{"id": "clip01", "candidates": [cand([piece(0)], title="A"),
                                                               cand([piece(14)], title="B")]}]}
        return {"verdicts": [
            {"id": "clip01#1", "stop_score": 9, "clear": True, "problem": "", "better_screen_text": ""},
            {"id": "clip01#2", "stop_score": 6, "clear": True, "problem": "", "better_screen_text": ""}]}

    monkeypatch.setattr(hooks, "complete_json", fake)
    engineer_hooks([clip], sentences, tr.words, st, tr, taken=[(sentences[0].start, sentences[0].end)])
    assert "SUDAH DIPAKAI" in seen["user"] and ": 0" in seen["user"]
    assert clip.has_teaser and clip.teaser[0][0] > sentences[13].start  # baris 0 terpakai -> baris 14


# --- kalimat panjang (cek 13 rilis v0.3.0: "cari teaser lain" selalu gagal di podcast) -----------------
def long_line_transcript():
    """Baris 0: satu kalimat 14 dtk tanpa titik (seperti transkrip podcast), dengan koma setelah kata
    ke-5 dan jeda 0,5 dtk setelah kata ke-9. Baris 1-6: klip."""
    toks = ("Tensinya selalu seratus lima puluh, kadang seratus enam puluh nggak pernah turun "
            "di bawah itu sama sekali sampai sekarang").split()
    words, t = [], 0.0
    for i, w in enumerate(toks):
        words.append(Word(start=t, end=t + 0.7, text=w))
        t += 0.75 + (0.5 if i == 8 else 0.0)
    words[-1].text += "."
    segs = [Segment(start=words[0].start, end=words[-1].end, text=" ".join(w.text for w in words), words=words)]
    t += 1.0
    for i in range(6):
        ws = [Word(start=t + k * 0.6, end=t + k * 0.6 + 0.5, text=x)
              for k, x in enumerate(f"Isi klip nomor {i} menjelaskan ceritanya.".split())]
        segs.append(Segment(start=ws[0].start, end=ws[-1].end, text=" ".join(w.text for w in ws), words=ws))
        t = ws[-1].end + 0.4
    tr = Transcript(language="id", duration=t, segments=segs)
    sentences = build_sentences(tr)
    clip = ClipCandidate(id="clip01", start=sentences[2].start, end=sentences[-1].end, title="T", reason="r")
    return tr, sentences, clip, {s.index: s for s in sentences}


def test_long_line_is_cut_at_a_natural_break_instead_of_rejected():
    tr, sentences, clip, by = long_line_transcript()
    assert sentences[0].end - sentences[0].start > 10  # satu baris panjang (sebelumnya: selalu ditolak)
    p, reason = validate_piece(piece(0), by, tr.words, clip)
    assert p is not None, reason
    assert p.end - p.start <= hooks.PIECE_MAX + 0.5
    assert p.text == "Tensinya selalu seratus lima puluh,"  # berhenti di koma, bukan di tengah kata


def test_quote_picks_the_exact_part_of_a_long_line():
    tr, sentences, clip, by = long_line_transcript()
    p, reason = validate_piece({"start_line": 0, "end_line": 0, "quote": "kadang seratus enam puluh"},
                               by, tr.words, clip)
    assert p is not None, reason
    assert p.text == "kadang seratus enam puluh"  # berhenti di jeda setelah "puluh"
    assert abs(p.start - (tr.words[5].start - 0.05)) < 0.06 and p.end <= tr.words[9].start
    # kutipan yang berhenti di tengah frasa (tanpa jeda/tanda baca) tetap ditolak
    assert "terpotong" in validate_piece({"start_line": 0, "end_line": 0, "quote": "kadang seratus enam"},
                                         by, tr.words, clip)[1]
    # kutipan yang tidak ada di baris itu: kembali ke pemotongan otomatis
    p2, _ = validate_piece({"start_line": 0, "end_line": 0, "quote": "kata yang tidak diucapkan"},
                           by, tr.words, clip)
    assert p2 is not None and p2.text.startswith("Tensinya")


def test_note_says_pieces_broke_the_rules_not_that_the_judge_disliked_them(monkeypatch):
    tr, sentences, clip, st, by = setup()
    fake_llm(monkeypatch, {"clips": [{"id": "clip01", "candidates": [
                 cand([piece(6)], title="Judul A"), cand([piece(8)], title="Judul B")]}]},
             {"verdicts": [{"id": f"clip01#{n}", "stop_score": 6, "clear": True, "problem": "p",
                            "better_screen_text": ""} for n in (1, 2)]})
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_teaser
    assert "AI tidak menemukan potongan yang memenuhi aturan" in clip.hook_note
    assert "2 usulan ditolak: di dalam klip" in clip.hook_note and "/10" not in clip.hook_note


def test_require_pieces_asks_for_teaser_and_names_title_only_answer(monkeypatch):
    tr, sentences, clip, st, by = setup()
    seen = {}

    def fake(settings, system, user, schema, **_):
        if "pieces" in str(schema):
            seen["user"], seen["schema"] = user, schema
            return {"clips": [{"id": "clip01", "candidates": [cand([], title="Judul saja")]}]}
        return {"verdicts": [{"id": "clip01#1", "stop_score": 6, "clear": True, "problem": "p",
                              "better_screen_text": ""}]}

    monkeypatch.setattr(hooks, "complete_json", fake)
    engineer_hooks([clip], sentences, tr.words, st, tr, require_pieces=True)
    assert "PENGGUNA MEMINTA TEASER" in seen["user"]
    assert "quote" in str(seen["schema"])
    assert clip.hook_note == "tanpa teaser: AI tidak mengusulkan potongan teaser (judul saja)"
