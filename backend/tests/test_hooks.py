from helpers import make_transcript

from clipper.config import Settings
from clipper.models import ClipCandidate, Segment, Transcript, Word
from clipper.select import hooks
from clipper.select.hooks import engineer_hooks, validate_candidate
from clipper.select.sentences import build_sentences, pad_range, speech_bounds


def transcript_with(texts, sentence_secs=4.0):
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
    ["Selamat datang di channel kami hari ini yang sangat menarik."]          # 0 salam
    + [f"Kalimat pengisi nomor {i} yang biasa saja dan datar." for i in range(1, 6)]   # 1-5
    + ["Dari tujuh murid, sekarang kami punya seratus enam puluh dua murid."]  # 6 kuat
    + ["Jadi itu yang membuat kami terus bertahan sampai sekarang ini."]       # 7 diawali 'Jadi'
    + ["Dia tidak pernah menyangka hasilnya akan seperti ini sama sekali."]    # 8 diawali 'Dia'
    + ["Saya hampir menyerah, bahkan sempat menangis di depan semua orang."]   # 9 emosi
    + ["Kalimat penutup yang biasa saja untuk menutup klip ini dengan baik."]  # 10
    + ["Dan sampai hari ini murid kami sudah seratus enam puluh dua orang."]    # 11 diawali 'Dan' (dipangkas)
)


def setup(settings=None):
    tr = transcript_with(TEXTS)
    sentences = build_sentences(tr)
    clip = ClipCandidate(id="clip01", start=0.0, end=sentences[-1].end + 0.2)
    return tr, sentences, clip, settings or Settings()


def cand(a, b=None, **kw):
    return dict(start_line=a, end_line=a if b is None else b, type="claim", screen_text="Judul", why="w", **kw)


def test_validator_accepts_strong_self_contained_hook():
    tr, sentences, clip, st = setup()
    c, reason = validate_candidate(cand(6), sentences, tr.words, clip, st)
    assert c is not None, reason
    assert "seratus enam puluh dua" in c.text
    assert sentences[6].start - 0.1 <= c.start <= sentences[6].start
    assert sentences[6].end <= c.end <= sentences[6].end + 0.3


def test_validator_rejects_filler_dangling_and_too_close():
    tr, sentences, clip, st = setup()
    # "Jadi" dipangkas, tetapi sisanya diawali "itu" (rujukan tak jelas) -> tetap ditolak
    assert "rujukan" in validate_candidate(cand(7), sentences, tr.words, clip, st)[1]
    assert "rujukan" in validate_candidate(cand(8), sentences, tr.words, clip, st)[1]
    assert "terlalu dekat" in validate_candidate(cand(1), sentences, tr.words, clip, st)[1]
    assert "di luar klip" in validate_candidate(cand(99), sentences, tr.words, clip, st)[1]


def test_validator_trims_overlong_and_rejects_too_short():
    tr, sentences, clip, st = setup()
    c, _ = validate_candidate(cand(6, 9), sentences, tr.words, clip, st)  # 4 kalimat ≈ 17 dtk
    assert c is not None and c.end - c.start <= hooks.HOOK_MAX + 0.4
    short = transcript_with(["Satu dua tiga empat."] * 6, sentence_secs=1.0)
    ss = build_sentences(short)
    cl = ClipCandidate(id="x", start=0, end=ss[-1].end)
    assert "pendek" in validate_candidate(cand(5), ss, short.words, cl, st)[1]


def fake_llm(monkeypatch, gen, judge):
    def fake(settings, system, user, schema):
        return gen if "candidates" in str(schema) else judge
    monkeypatch.setattr(hooks, "complete_json", fake)


def test_engineer_picks_best_judged_hook(monkeypatch):
    tr, sentences, clip, st = setup()
    fake_llm(monkeypatch,
             {"clips": [{"id": "clip01", "candidates": [cand(9), cand(6), cand(7), cand(1)]}]},
             {"verdicts": [
                 {"id": "clip01#1", "stop_score": 6, "clear": True, "problem": "biasa", "better_screen_text": ""},
                 {"id": "clip01#2", "stop_score": 9, "clear": True, "problem": "", "better_screen_text": "7 murid jadi 162"},
             ]})
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert clip.has_spoken_hook and "seratus enam puluh dua" in clip.hook_text
    assert clip.hook_score == 9 and clip.hook == "7 murid jadi 162"


def test_engineer_drops_weak_or_unclear_hooks(monkeypatch):
    tr, sentences, clip, st = setup()
    fake_llm(monkeypatch, {"clips": [{"id": "clip01", "candidates": [cand(6), cand(9)]}]},
             {"verdicts": [
                 {"id": "clip01#1", "stop_score": 6, "clear": True, "problem": "kurang kuat", "better_screen_text": ""},
                 {"id": "clip01#2", "stop_score": 9, "clear": False, "problem": "butuh konteks", "better_screen_text": ""},
             ]})
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_spoken_hook
    assert "tanpa cold open" in clip.hook_note


def test_engineer_survives_llm_failure(monkeypatch):
    tr, sentences, clip, st = setup()

    def boom(*a, **k):
        raise hooks.LLMError("jaringan putus")

    monkeypatch.setattr(hooks, "complete_json", boom)
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_spoken_hook and "dilewati" in clip.hook_note


def test_engineer_respects_spoken_off(monkeypatch):
    tr, sentences, clip, st = setup()
    st.hook.spoken = False

    def boom(*a, **k):
        raise AssertionError("tidak boleh memanggil AI")

    monkeypatch.setattr(hooks, "complete_json", boom)
    engineer_hooks([clip], sentences, tr.words, st, tr)
    assert not clip.has_spoken_hook


def test_pad_range_never_touches_neighbour_words():
    words = [Word(start=1.0, end=1.5, text="a"), Word(start=1.55, end=2.0, text="b"),
             Word(start=2.05, end=2.5, text="c"), Word(start=5.0, end=5.4, text="d")]
    s, e = pad_range(words, 1.55, 2.5, head=0.2, tail=0.5)
    assert 1.5 < s <= 1.55          # di dalam celah, bukan memotong ujung kata "a"
    assert 2.5 < e < 5.0 and abs(e - 3.0) < 1e-6  # ekor penuh karena celah lebar
    s2, e2 = pad_range(words, 1.0, 1.5, head=0.2, tail=0.5)
    assert 1.5 < e2 < 1.55          # kata "b" dekat -> potong di tengah celah


def test_speech_bounds():
    tr = make_transcript(5)
    a, b = speech_bounds(tr.words, 4.0, 12.0)
    assert 4.0 <= a < 6 and 9 < b <= 12.5  # kata di tepi boleh melewati batas sedikit


def test_leading_filler_is_trimmed_not_rejected():
    tr, sentences, clip, st = setup()
    c, reason = validate_candidate(cand(11), sentences, tr.words, clip, st)
    assert c is not None, reason
    assert c.text.startswith("sampai hari ini") and not c.text.lower().startswith("dan")
    # awal potongan mundur melewati kata "Dan": mulai di kata kedua, bukan di awal kalimat
    assert c.start > sentences[11].start


def test_single_overlong_line_is_rejected():
    tr = transcript_with(["Kalimat biasa nomor satu yang cukup panjang untuk pengisi.",
                          "Kalimat biasa nomor dua yang cukup panjang untuk pengisi.",
                          "Kalimat biasa nomor tiga yang cukup panjang untuk pengisi.",
                          "Dari tujuh murid sekarang kami punya seratus enam puluh dua murid yang aktif "
                          "belajar setiap hari di tempat kami dengan semangat luar biasa."], sentence_secs=4.0)
    # jadikan kalimat terakhir sangat panjang (14 dtk)
    last = tr.segments[-1]
    step = 14.0 / len(last.words)
    for i, w in enumerate(last.words):
        w.start, w.end = last.start + i * step, last.start + i * step + step * 0.9
    last.end = last.words[-1].end
    sentences = build_sentences(tr)
    clip = ClipCandidate(id="c", start=0, end=sentences[-1].end)
    st = Settings()
    st.hook.min_distance = 5.0
    c, reason = validate_candidate(cand(len(sentences) - 1), sentences, tr.words, clip, st)
    assert c is None and "terlalu panjang" in reason
