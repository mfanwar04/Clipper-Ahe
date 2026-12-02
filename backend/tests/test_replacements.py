from clipper.models import Segment, Transcript, Word
from clipper.transcribe import apply_replacements

R = {"AAH": "AHE", "AH": "AHE", "AE": "AHE", "Ahe": "AHE"}


def make(text):
    words = [Word(start=i, end=i + 0.5, text=w) for i, w in enumerate(text.split())]
    return Transcript(segments=[Segment(start=0, end=len(words), text=text, words=words)])


def test_brand_fixed_but_normal_words_kept():
    t = apply_replacements(make("Kenapa saya tidak tahu AAH dari dulu, bimbel Ahe Madani, tentang AH, ah sudahlah"), R)
    assert t.segments[0].text == "Kenapa saya tidak tahu AHE dari dulu, bimbel AHE Madani, tentang AHE, ah sudahlah"
    assert "AHE" in [w.text for w in t.words]


def test_no_partial_word_replacement():
    t = apply_replacements(make("AHA AHLI AERO Ahead"), R)
    assert t.segments[0].text == "AHA AHLI AERO Ahead"


def test_punctuated_word_and_empty_map():
    t = apply_replacements(make("dengan AH, itu"), R)
    assert [w.text for w in t.words] == ["dengan", "AHE,", "itu"]
    assert apply_replacements(make("AH"), {}).segments[0].text == "AH"
