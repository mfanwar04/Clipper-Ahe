from clipper.models import Segment, Transcript, Word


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
