from clipper.config import Settings
from clipper.models import Segment, Transcript, Word
from clipper.select import manual_clip, select_clips, validate_candidates
from clipper.select import llm as llm_module
from clipper.select.sentences import build_sentences, parse_time, snap_range


def make_transcript(n_sentences=40, words_per=8, word_len=0.5):
    """Transkrip sintetis: setiap kalimat 8 kata x 0.5 detik = 4 detik, jeda 0.3 detik."""
    segments, t = [], 0.0
    for i in range(n_sentences):
        words = []
        for j in range(words_per):
            text = f"kata{i}_{j}" + ("." if j == words_per - 1 else "")
            words.append(Word(start=t, end=t + word_len * 0.9, text=text))
            t += word_len
        segments.append(Segment(start=words[0].start, end=words[-1].end,
                                text=" ".join(w.text for w in words), words=words))
        t += 0.3
    return Transcript(language="id", duration=t, segments=segments)


def test_parse_time():
    assert parse_time("12:30") == 750
    assert parse_time("1:02:03") == 3723
    assert parse_time("95") == 95
    assert parse_time("12.30") == 750


def test_build_sentences_splits_on_punctuation():
    sentences = build_sentences(make_transcript(5))
    assert len(sentences) == 5
    assert sentences[0].text.endswith(".")
    assert sentences[1].start > sentences[0].end


def test_snap_range_aligns_to_sentence_boundaries():
    sentences = build_sentences(make_transcript(20))
    i, j = snap_range(sentences, 9.0, 30.0)  # di tengah kalimat ke-2 s.d. ke-7
    assert sentences[i].start <= 9.0 <= sentences[i].end + 0.3
    assert sentences[j].start <= 30.0


def test_validate_candidates_fits_duration_and_drops_overlap():
    tr = make_transcript(60)
    sentences = build_sentences(tr)
    st = Settings()
    raw = [
        # ~10 kalimat x 4.3 detik ≈ 43 detik: valid
        {"start_line": 0, "end_line": 9, "title": "A", "hook": "h", "score": 80, "reason": "r",
         "caption": "c", "hashtags": ["bisnis", "#tips"]},
        # tumpang tindih dengan A, skor lebih rendah: dibuang
        {"start_line": 2, "end_line": 11, "title": "B", "hook": "", "score": 50, "reason": "",
         "caption": "", "hashtags": []},
        # terlalu pendek (1 kalimat) -> diperpanjang otomatis sampai >= 30 detik
        {"start_line": 30, "end_line": 30, "title": "C", "hook": "", "score": 70, "reason": "",
         "caption": "", "hashtags": []},
        # terlalu panjang (40 kalimat ≈ 170 detik) -> dipendekkan sampai <= 90 detik
        {"start_line": 15, "end_line": 55, "title": "D", "hook": "", "score": 60, "reason": "",
         "caption": "", "hashtags": []},
        # nomor baris di luar jangkauan: dijepit, bukan crash
        {"start_line": 500, "end_line": 900, "title": "E", "hook": "", "score": 10, "reason": "",
         "caption": "", "hashtags": []},
    ]
    clips = validate_candidates(raw, sentences, st, tr.duration)
    titles = [c.title for c in clips]
    assert titles[0] == "A"
    assert "B" not in titles
    for c in clips:
        assert 27 <= c.duration <= 93, (c.title, c.duration)
    assert clips[0].hashtags == ["#bisnis", "#tips"]
    assert [c.id for c in clips] == [f"clip{i:02d}" for i in range(1, len(clips) + 1)]


def test_select_clips_uses_llm_json(monkeypatch):
    tr = make_transcript(40)
    captured = {}

    def fake(settings, system, user, schema):
        captured["system"], captured["user"] = system, user
        return {"clips": [{"start_line": 3, "end_line": 12, "title": "Judul", "hook": "Hook",
                           "score": 91, "reason": "Menarik", "caption": "Cap", "hashtags": ["#a"]}]}

    monkeypatch.setattr("clipper.select.complete_json", fake)
    clips = select_clips(tr, Settings(), hint="bahas harga", time_range=(10, 80))
    assert len(clips) == 1 and clips[0].source == "guided" and clips[0].score == 91
    assert "bahas harga" in captured["user"]
    assert "[0]" not in captured["user"]  # baris di luar rentang tidak dikirim
    assert "Bahasa Indonesia" in captured["system"]


def test_manual_clip_without_llm_key_still_works():
    tr = make_transcript(30)
    clip = manual_clip(tr, Settings(), 20.0, 60.0)  # tidak ada API key -> metadata dilewati
    assert clip.source == "manual"
    assert clip.start <= 20.0 + 0.5 and clip.end >= 59.0


def test_parse_json_handles_code_fences():
    assert llm_module.parse_json('```json\n{"clips": []}\n```') == {"clips": []}


def test_validate_candidates_picks_cold_open_hook():
    tr = make_transcript(60)
    sentences = build_sentences(tr)
    base = {"title": "A", "hook": "h", "score": 80, "reason": "", "caption": "", "hashtags": []}
    clips = validate_candidates([
        dict(base, start_line=0, end_line=9, hook_start_line=5, hook_end_line=5),
        dict(base, title="B", start_line=20, end_line=29, hook_start_line=-1, hook_end_line=-1),
        # hook di baris pertama klip -> tidak dipakai
        dict(base, title="C", start_line=40, end_line=49, hook_start_line=40, hook_end_line=40),
    ], sentences, Settings(), tr.duration)
    by = {c.title: c for c in clips}
    a = by["A"]
    assert a.has_spoken_hook and a.start < a.hook_start < a.hook_end <= a.end
    assert 1.5 <= a.hook_end - a.hook_start <= 10.5
    assert not by["B"].has_spoken_hook and not by["C"].has_spoken_hook


def test_hook_too_long_is_trimmed():
    tr = make_transcript(60)
    sentences = build_sentences(tr)
    item = {"start_line": 0, "end_line": 12, "hook_start_line": 3, "hook_end_line": 10,
            "title": "A", "hook": "", "score": 50, "reason": "", "caption": "", "hashtags": []}
    clip = validate_candidates([item], sentences, Settings(), tr.duration)[0]
    assert clip.has_spoken_hook and clip.hook_end - clip.hook_start <= 10.5
