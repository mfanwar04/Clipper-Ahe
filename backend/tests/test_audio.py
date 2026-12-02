import wave

import numpy as np

from clipper.transcribe.local import load_wav_16k


def test_load_wav_16k_roundtrip(tmp_path):
    t = np.arange(16000) / 16000
    samples = (np.sin(2 * np.pi * 440 * t) * 0.5 * 32767).astype(np.int16)
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(samples.tobytes())
    audio = load_wav_16k(path)
    assert audio.dtype == np.float32 and len(audio) == 16000
    assert abs(float(audio.max()) - 0.5) < 0.01
