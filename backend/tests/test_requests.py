from helpers import make_transcript

from clipper.config import Settings
from clipper.requests import parse_requests, summary

PAK_GIYAS = """Pak Giyas

11.55-13.26

Ahe, ekosistem terbaik untuk pembelajaran di setiap permukiman\t

Pak Giyas

9.54 - 10-15 support dari istri hebat

Pak Giyas

10.34 - 11.54

Dari 15 murid menjadi 250 murid dalam 4 tahun.

Pak Giyas

11.55-13.26

Ahe, ekosistem terbaik untuk pembelajaran di setiap permukiman

Pak Giyas

13.52 - 14.20

Tanpa riba suasana rumah jadi indah
"""


def test_parse_team_request_format():
    reqs, warnings = parse_requests(PAK_GIYAS, video_duration=1500)
    assert [(r.start, r.end) for r in reqs] == [(715, 806), (594, 615), (634, 714), (832, 860)]
    assert [r.title for r in reqs] == [
        "Ahe, ekosistem terbaik untuk pembelajaran di setiap permukiman",
        "support dari istri hebat",                       # judul di baris yang sama
        "Dari 15 murid menjadi 250 murid dalam 4 tahun.",
        "Tanpa riba suasana rumah jadi indah",
    ]
    assert all(r.name == "Pak Giyas" for r in reqs)
    assert any("10:15" in n for n in reqs[1].notes)        # salah ketik "10-15"
    assert len(warnings) == 1 and "sama dengan permintaan sebelumnya" in warnings[0]
    assert "4 permintaan klip" in summary(reqs, warnings)


def test_parse_other_time_formats_and_bad_ranges():
    text = "1:02:03 - 1:03:10\nJudul panjang\n\n5:00-4:00\nTerbalik\n\n30.00-31.00\nDi luar video\n12:00 sampai 12:40\n"
    reqs, warnings = parse_requests(text, video_duration=1200)
    assert [(r.start, r.end, r.title) for r in reqs] == [(720, 760, "")]
    assert any("tanpa judul" in n for n in reqs[0].notes)
    # 1:02:03 dan 30.00 setelah video berakhir (20 menit); 5:00-4:00 terbalik
    assert len(warnings) == 3


def test_request_clips_keep_team_title_and_share_one_teaser_call(monkeypatch):
    from clipper.select import __init__ as sel_mod  # noqa: F401
    import clipper.select as sel

    tr = make_transcript(n_sentences=60)
    calls = []

    def fake_meta(settings, system, user, schema, **_):
        calls.append("meta")
        return {"title": "Judul AI", "hook": "HOOK AI", "caption": "cap", "hashtags": ["a", "#b"]}

    def fake_hooks(clips, sentences, words, settings, transcript):
        calls.append(("hooks", len(clips)))
        for c in clips:
            c.hook = "JUDUL SARAN JURI"

    monkeypatch.setattr(sel, "complete_json", fake_meta)
    monkeypatch.setattr(sel, "engineer_hooks", fake_hooks)
    reqs, _ = parse_requests("Pak A\n0.10-0.40\nJudul dari tim\n\n1.00-1.30\n", video_duration=tr.duration)
    clips = sel.request_clips(tr, Settings(), reqs)
    assert calls == ["meta", "meta", ("hooks", 2)]          # teaser untuk semua klip sekaligus
    assert clips[0].hook == "Judul dari tim" and clips[0].title == "Judul dari tim"
    assert clips[1].hook == "JUDUL SARAN JURI"              # tanpa judul dari tim: saran AI dipakai
    assert all(c.source == "request" for c in clips) and "Pak A" in clips[0].reason


def test_app_template_format_with_empty_blocks():
    text = """VIDEO: Bikin Podcast (durasi 00:16:30)

MENIT: 00:01:10 - 00:02:05
JUDUL: Judul satu

menit: 00:03:00-00:03:45
JUDUL:

MENIT: 00:00:00 - 00:00:00
JUDUL:

MENIT: 00:00:00 - 00:00:00
JUDUL: sisa judul yang tidak dipakai
"""
    reqs, warnings = parse_requests(text, 990)
    assert [(r.start, r.end, r.title, r.name) for r in reqs] == [(70, 125, "Judul satu", ""), (180, 225, "", "")]
    assert warnings == []

def test_empty_title_label_does_not_take_the_next_name():
    """Issue #79: baris nama setelah "JUDUL:" kosong terbaca sebagai judul blok itu, nama berikutnya salah."""
    text = """Klip permintaan 1
MENIT: 00:01:10 - 00:02:05
JUDUL: Judul satu

Klip permintaan 2
MENIT: 00:00:00 - 00:00:00
JUDUL:

Klip permintaan 3
8.10 - 8.55
JUDUL: Judul tiga

Klip permintaan 4
MENIT: 00:10:00 - 00:11:00
JUDUL:

Klip permintaan 5
12.00 - 12.40 judul lima
"""
    reqs, warnings = parse_requests(text, 990)
    assert [(r.name, r.title) for r in reqs] == [
        ("Klip permintaan 1", "Judul satu"),
        ("Klip permintaan 3", "Judul tiga"),
        ("Klip permintaan 4", ""),
        ("Klip permintaan 5", "judul lima"),
    ]
    assert warnings == []
