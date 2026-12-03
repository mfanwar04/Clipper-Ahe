"""Scan sistem + benchmark: pilihan pengaturan dari hasil tes, penerapan, dan proses anak yang bisa dibatalkan.
Tanpa GPU, Whisper, atau FFmpeg: hasil tes dipalsukan."""
import json
import sys
import time

import pytest

from clipper import sysbench
from clipper.config import Settings


def scan_info(cuda=1, nvenc=True):
    return {"os": {"name": "Windows", "release": "11", "version": "10.0", "bits64": True},
            "cpu": {"name": "CPU tes", "threads": 8}, "ram": {"total_gb": 16.0, "free_gb": 8.0},
            "gpus": [], "cuda_devices": cuda,
            "disk": {"path": "x", "free_gb": 100.0, "total_gb": 200.0, "write_mb_s": 500},
            "ffmpeg": {"path": "ffmpeg", "version": "7", "nvenc_h264": nvenc, "nvenc_hevc": nvenc},
            "api_keys": {"anthropic": True, "openai": False, "gemini": False, "groq": False},
            "llm_provider": "anthropic", "issues": []}


def w(model, device, compute, speed=None):
    if speed is None:
        return {"model": model, "device": device, "compute": compute, "ok": False, "error": "timeout"}
    return {"model": model, "device": device, "compute": compute, "ok": True, "speed": speed, "run_s": 30 / speed}


def r(encoder, seconds):
    return {"encoder": encoder, "ok": True, "seconds": seconds, "speed": 5 / seconds}


TURBO = sysbench.BEST_MODEL


def test_fast_gpu_keeps_best_model_and_automatic_device():
    whisper = [w(TURBO, "cuda", "int8_float16", 9.0), w(TURBO, "cuda", "int8", 7.5), w(TURBO, "cpu", "int8", 1.1)]
    rec, issues = sysbench.recommend(scan_info(), whisper, [r("h264_nvenc", 1.0), r("libx264", 4.0)], "project")
    assert rec == {"transcription": {"local_model": TURBO, "device": "auto", "compute_type": "auto"},
                   "export": {"encoder": "auto"}}
    assert issues == []


def test_gpu_with_other_compute_mode_is_kept_explicitly():
    whisper = [w(TURBO, "cuda", "int8_float16", 4.0), w(TURBO, "cuda", "int8", 6.0), w(TURBO, "cpu", "int8", 1.0)]
    rec, _ = sysbench.recommend(scan_info(), whisper, [], "project")
    assert rec["transcription"]["compute_type"] == "int8" and rec["transcription"]["device"] == "auto"
    assert "export" not in rec


def test_hanging_gpu_falls_back_to_cpu_and_small_model_when_slow():
    """GPU ada tapi macet (seperti masalah lama GTX 1650): CPU dipakai; model besar terlalu lambat di CPU
    sehingga model kecil dipilih, dengan saran transkripsi lewat internet."""
    whisper = [w(TURBO, "cuda", "int8_float16"), w(TURBO, "cuda", "int8"), w(TURBO, "cpu", "int8", 0.8),
               w(sysbench.SMALL_MODEL, "cpu", "int8", 3.5)]
    rec, issues = sysbench.recommend(scan_info(), whisper, [], "tts")
    assert rec["transcription"] == {"local_model": "small", "device": "cpu", "compute_type": "auto"}
    assert "gpu_failed" in issues and "slow_transcribe" in issues


def test_slow_but_small_model_not_faster_keeps_best_model():
    whisper = [w(TURBO, "cpu", "int8", 1.5), w(sysbench.SMALL_MODEL, "cpu", "int8", 1.2)]
    rec, issues = sysbench.recommend(scan_info(cuda=0), whisper, [], "tts")
    assert rec["transcription"]["local_model"] == TURBO
    assert issues == ["slow_transcribe"]


def test_no_sample_changes_no_transcription_setting():
    rec, issues = sysbench.recommend(scan_info(), [], [r("libx264", 3.0)], None)
    assert "transcription" not in rec and issues == ["no_sample"]
    assert rec["export"] == {"encoder": "auto"}


def test_cpu_encoder_only_when_clearly_faster():
    assert sysbench.recommend(scan_info(), [], [r("h264_nvenc", 2.0), r("libx264", 1.0)], None)[0]["export"] == {"encoder": "cpu"}
    assert sysbench.recommend(scan_info(), [], [r("h264_nvenc", 2.0), r("libx264", 1.9)], None)[0]["export"] == {"encoder": "auto"}


def test_scan_issues_for_minimum_spec():
    info = scan_info(cuda=0)
    info["ram"]["total_gb"] = 3.9
    info["disk"]["free_gb"] = 9.0
    info["os"]["release"] = "7"
    info["ffmpeg"]["path"] = None
    info["api_keys"]["anthropic"] = False
    assert sysbench.scan_issues(info) == ["os_old", "ram_low", "disk_low", "no_ffmpeg", "no_gpu", "no_llm_key"]
    ok = scan_info()
    ok["ram"]["total_gb"] = 7.8  # "8 GB" terbaca sedikit di bawah 8
    assert sysbench.scan_issues(ok) == []
    assert all(code in sysbench.ISSUE_TEXT for code in
               ["os_old", "ram_low", "disk_low", "no_ffmpeg", "no_gpu", "no_llm_key", "gpu_failed",
                "slow_transcribe", "no_sample"])


def test_apply_changes_only_differences_and_keeps_saved_file_small(tmp_path):
    s = Settings()
    s.subtitle.template = "karaoke"  # pilihan pengguna lain tetap ada
    s.save(tmp_path)
    rec = {"transcription": {"local_model": "small", "device": "cpu", "compute_type": "auto"},
           "export": {"encoder": "auto"}}
    diff = sysbench.apply(rec, tmp_path)
    assert {(c["key"], c["recommended"]) for c in diff} == {("local_model", "small"), ("device", "cpu")}
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert saved["transcription"] == {"local_model": "small", "device": "cpu"}
    assert saved["subtitle"] == {"template": "karaoke"} and "export" not in saved
    assert sysbench.apply(rec, tmp_path) == []  # sudah sesuai


class FakeProgress:
    def __init__(self):
        self.labels = []

    def __call__(self, frac, label=""):
        self.labels.append(label)

    def approximate(self, frac, label):
        pass

    def done(self):
        pass


def fake_tests(monkeypatch, whisper_speed, cuda=1):
    calls = []
    monkeypatch.setattr(sysbench, "scan", lambda data, s: scan_info(cuda=cuda))
    monkeypatch.setattr(sysbench, "make_sample", lambda data, out: "tts")

    def trial(wav, model, device, compute, language="", timeout=0, check=None):
        calls.append((model, device, compute))
        speed = whisper_speed.get((model, device))
        return w(model, device, compute, speed)

    monkeypatch.setattr(sysbench, "whisper_trial", trial)
    monkeypatch.setattr(sysbench, "render_trial", lambda data, enc, mbps, check=None:
                        r(enc, 1.0 if enc.endswith("_nvenc") else 3.0))
    return calls


def test_benchmark_writes_result_and_applies(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path))
    calls = fake_tests(monkeypatch, {(TURBO, "cuda"): 8.0, (TURBO, "cpu"): 1.0})
    prog = FakeProgress()
    res = sysbench.benchmark(prog, tmp_path, do_apply=True)
    assert calls == [(TURBO, "cuda", "int8_float16"), (TURBO, "cuda", "int8"), (TURBO, "cpu", "int8")]
    assert [t["encoder"] for t in res["render"]] == ["h264_nvenc", "libx264"]
    assert res["recommended"]["transcription"]["device"] == "auto"
    assert res["applied"] == []  # bawaan app sudah pilihan terbaik: settings.json tidak perlu ditulis
    assert sysbench.load_result(tmp_path)["recommended"] == res["recommended"]
    assert prog.labels[-1] == "Memilih pengaturan"
    assert not list(tmp_path.glob("bench-*"))  # file uji dibersihkan


def test_benchmark_slow_laptop_tries_small_model(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path))
    calls = fake_tests(monkeypatch, {(TURBO, "cpu"): 0.7, ("small", "cpu"): 2.6}, cuda=0)
    res = sysbench.benchmark(FakeProgress(), tmp_path, do_apply=True)
    assert calls == [(TURBO, "cpu", "int8"), ("small", "cpu", "int8")]
    assert {(c["key"], c["recommended"]) for c in res["applied"]} == {("local_model", "small"), ("device", "cpu")}
    assert Settings.load(tmp_path).transcription.local_model == "small"
    assert res["issues"] == ["slow_transcribe"]  # scan palsu tanpa masalah: hanya masalah dari tes


def test_run_child_times_out_and_cancels(tmp_path):
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    t0 = time.time()
    code, _, _ = sysbench.run_child(sleeper, timeout=0.6)
    assert code is None and time.time() - t0 < 10

    class Stop(Exception):
        pass

    def cancel():
        raise Stop()

    t0 = time.time()
    with pytest.raises(Stop):
        sysbench.run_child(sleeper, timeout=60, check=cancel)
    assert time.time() - t0 < 10
    code, out, _ = sysbench.run_child([sys.executable, "-c", "print('RESULT {}')"], timeout=30)
    assert code == 0 and out.startswith("RESULT")


# --- sekali saja, hardware berubah, catatan (issue #41) --------------------------------------------------
def test_benchmark_writes_readable_notes_and_hardware(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path))
    fake_tests(monkeypatch, {(TURBO, "cuda"): 3.9, (TURBO, "cpu"): 0.5})
    res = sysbench.benchmark(FakeProgress(), tmp_path, do_apply=True)
    text = (tmp_path / sysbench.NOTES_FILE).read_text(encoding="utf-8")
    assert "CPU tes" in text and "3,9x" in text and "prosesor hanya 0,5x" in text
    assert "Render: kartu grafis (kartu grafis 1,0 dtk, prosesor 3,0 dtk)" in text
    en = sysbench.notes(res, "en")
    assert "fastest: 3.9x, processor only 0.5x" in en and "8 threads" in en
    state = sysbench.load_state(tmp_path)
    assert state["started"] and state["hardware_ok"] == {"cpu": "CPU tes", "gpus": [], "ram_gb": 16}


def test_hardware_change_detected_and_ignored_after_answer(tmp_path):
    info = scan_info()
    info["gpus"] = [{"name": "NVIDIA GeForce GTX 1650", "nvidia": True}]
    result = {"scan": info}
    same = {"cpu": "CPU tes", "gpus": ["NVIDIA GeForce GTX 1650"], "ram_gb": 16}
    assert sysbench.pending_hardware_change(result, same, tmp_path) == []
    assert sysbench.pending_hardware_change(result, {**same, "ram_gb": 17}, tmp_path) == []  # beda kecil
    other = {**same, "gpus": ["NVIDIA GeForce RTX 4060"]}
    assert sysbench.pending_hardware_change(result, other, tmp_path) == [
        {"what": "gpu", "before": "NVIDIA GeForce GTX 1650", "now": "NVIDIA GeForce RTX 4060"}]
    assert sysbench.pending_hardware_change(result, {**same, "cpu": ""}, tmp_path) == []  # gagal dibaca
    sysbench.save_state(tmp_path, hardware_ok=other)  # pengguna menjawab "tidak usah"
    assert sysbench.pending_hardware_change(result, other, tmp_path) == []
