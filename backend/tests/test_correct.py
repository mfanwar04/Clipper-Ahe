"""Koreksi transkrip: ubah kata, cari & ganti, kamus frasa, usulan AI (AI disimulasikan)."""
from clipper.config import Settings
from clipper.models import Segment, Transcript, Word
from clipper.transcribe import apply_replacements
from clipper.transcribe import correct
from clipper.transcribe.correct import apply_word_edits, find_phrase, replace_all, revision, suggest_fixes


def make(*sentences):
    segs, t = [], 0.0
    for text in sentences:
        words = []
        for w in text.split():
            words.append(Word(start=t, end=t + 0.4, text=w, prob=0.9))
            t += 0.5
        segs.append(Segment(start=words[0].start, end=words[-1].end, text=text, words=words))
    return Transcript(language="id", duration=t, segments=segs)


def texts(t):
    return [w.text for w in t.words]


def test_edit_keeps_timing_and_original():
    t = make("saya mau buka akhir di kota", "terima kasih.")
    times = [(w.start, w.end) for w in t.words]
    assert apply_word_edits(t, [(3, "Ahe")]) == 1
    w = t.words[3]
    assert (w.text, w.orig, w.prob) == ("Ahe", "akhir", None)
    assert [(w.start, w.end) for w in t.words] == times
    assert t.segments[0].text == "saya mau buka Ahe di kota"
    # kembali ke teks asli = tidak lagi ditandai dibetulkan
    apply_word_edits(t, [(3, "akhir")])
    assert t.words[3].orig is None


def test_empty_text_removes_word_and_empty_sentence():
    t = make("eh", "saya datang")
    apply_word_edits(t, [(0, "")])
    assert len(t.segments) == 1 and texts(t) == ["saya", "datang"]


def test_edit_index_out_of_range():
    t = make("satu dua")
    try:
        apply_word_edits(t, [(5, "x")])
    except IndexError:
        pass
    else:
        raise AssertionError("harus gagal")


def test_replace_all_multiword_keeps_punctuation():
    t = make("mau buka akhir, ya", "Buka Akhir lagi.", "buka akhir.")
    assert replace_all(t, "buka akhir", "buka Ahe") == 3
    assert t.segments[0].text == "mau buka Ahe, ya"
    assert t.segments[1].text == "buka Ahe lagi."
    assert t.segments[2].text == "buka Ahe."


def test_replace_shorter_and_longer():
    t = make("kontra an itu", "istiaroh dulu")
    replace_all(t, "kontra an", "kontrakan")
    replace_all(t, "istiaroh", "salat istikharah")
    assert t.segments[0].text == "kontrakan itu"
    assert t.segments[1].text == "salat istikharah dulu"
    assert len(t.segments[1].words) == 2  # waktu kata tetap: satu kata berisi dua kata


def test_find_phrase_ignores_case_and_punct_unless_exact():
    words = make("Pelak itu, pelak.").words
    assert find_phrase(words, "pelak") == [0, 2]
    assert find_phrase(words, "pelak", exact_case=True) == [2]


def test_dictionary_phrase_across_words():
    t = make("saya mau buka akhir, kak")
    apply_replacements(t, {"buka akhir": "buka Ahe"})
    assert texts(t) == ["saya", "mau", "buka", "Ahe,", "kak"]
    assert t.segments[0].text == "saya mau buka Ahe, kak"


def test_revision_changes_with_edit():
    t = make("satu dua")
    r = revision(t)
    apply_word_edits(t, [(0, "Satu")])
    assert revision(t) != r


def test_ai_suggestions_are_mapped_not_applied(monkeypatch):
    t = make("bimbel buka akhir di Madani", "pelak gigi itu", "biasa saja")
    before = t.model_dump()
    seen = {}

    def fake(settings, system, user, schema, **_):
        seen["system"], seen["user"] = system, user
        return {"fixes": [
            {"line": 0, "wrong": "akhir", "right": "Ahe", "reason": "kamus: nama brand"},
            {"line": 1, "wrong": "pelak", "right": "plak", "reason": "istilah gigi"},
            {"line": 2, "wrong": "tidak ada", "right": "x", "reason": "tidak ditemukan"},
            {"line": 9, "wrong": "biasa", "right": "x", "reason": "baris tidak ada"},
            {"line": 2, "wrong": "biasa", "right": "biasa", "reason": "sama saja"},
        ]}

    monkeypatch.setattr("clipper.select.llm.complete_json", fake)
    s = Settings()
    s.transcription.replacements = {"akhir": "Ahe"}
    out = suggest_fixes(t, s)
    assert t.model_dump() == before  # usulan saja, transkrip tidak berubah
    assert [(x["wrong"], x["right"], x["i"]) for x in out] == [("akhir", "Ahe", 2), ("pelak", "plak", 5)]
    assert out[0]["edits"] == [[2, "Ahe"]] and out[1]["context"] == "pelak gigi itu"
    assert '"akhir" -> "Ahe"' in seen["system"] and "[1] 00:02 pelak gigi itu" in seen["user"]
    apply_word_edits(t, [tuple(e) for x in out for e in x["edits"]])
    assert t.segments[1].text == "plak gigi itu"


def test_ai_suggestions_in_chunks(monkeypatch):
    monkeypatch.setattr(correct, "CHUNK_LINES", 2)
    t = make("satu", "dua", "tiga", "empat", "lima")
    calls = []

    def fake(settings, system, user, schema, **_):
        calls.append(user)
        return {"fixes": []}

    monkeypatch.setattr("clipper.select.llm.complete_json", fake)
    assert suggest_fixes(t, Settings()) == []
    assert len(calls) == 3 and "[4]" in calls[2]
