"""Pemakaian AI + kurs (issue #23). Tanpa internet dan tanpa AI sungguhan."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from clipper import usage
from clipper.config import Settings
from clipper.select import llm
from clipper.server import create_app


@pytest.fixture
def keyed(monkeypatch):
    s = Settings()
    s.api_keys.anthropic = "kunci-tes"
    return s


def fake_provider(monkeypatch, reply):
    calls = []

    def fn(key, model, system, user, schema):
        calls.append(model)
        return reply

    monkeypatch.setattr(llm, "_anthropic", fn)
    return calls


# --- harga -------------------------------------------------------------------------------------------
def test_price_lookup_dated_names_and_user_changes():
    s = Settings()
    table = usage.price_table(s)
    assert usage.find_price("gpt-5-2025-08-07", table) == usage.PRICES["gpt-5"]
    assert usage.find_price("gpt-5-mini-2025-08-07", table) == usage.PRICES["gpt-5-mini"]  # nama terpanjang
    assert usage.find_price("model-tak-dikenal", table) is None
    # Opus 5.5: 4 USD / 20 USD per 1 juta token
    assert usage.cost_usd("claude-opus-5-5", table, 1_000_000, 100_000) == pytest.approx(6.0)
    assert usage.cost_usd("whisper-1", table, audio_seconds=600) == pytest.approx(0.06)
    s.usage.prices = {"claude-opus-5-5": {"input": 1.0, "output": 2.0}, "model-baru": {"input": 3.0, "output": 3.0}}
    table = usage.price_table(s)
    assert usage.cost_usd("claude-opus-5-5", table, 1_000_000, 1_000_000) == pytest.approx(3.0)
    assert usage.cost_usd("model-baru", table, 1_000_000, 0) == pytest.approx(3.0)
    assert usage.PRICES["claude-opus-5-5"]["input"] == 4.0  # harga bawaan tidak ikut berubah


# --- pencatatan --------------------------------------------------------------------------------------
def test_llm_call_is_recorded_for_its_project(tmp_path, monkeypatch, keyed):
    (tmp_path / usage.FX_FILE).write_text(json.dumps(
        {"rate": 16000, "date": "2026-12-02", "fetched": date.today().isoformat(), "source": "tes"}))
    fake_provider(monkeypatch, llm.Reply('{"ok": 1}', "claude-opus-5-5", 200_000, 10_000))
    with usage.scope("proyek-a", tmp_path):
        assert llm.complete_json(keyed, "sys", "user", {}, kind="select") == {"ok": 1}
    [row] = usage.load_rows(tmp_path)
    assert row["project"] == "proyek-a" and row["kind"] == "select" and row["provider"] == "anthropic"
    assert row["input_tokens"] == 200_000 and row["output_tokens"] == 10_000 and row["ok"]
    assert row["usd"] == pytest.approx(1.0)  # 0,2 x 4 + 0,01 x 20
    assert row["rate"] == 16000 and row["rate_date"] == "2026-12-02"
    assert row["idr"] == pytest.approx(16000)


def test_billed_but_unusable_reply_is_recorded_then_fails(tmp_path, monkeypatch, keyed):
    fake_provider(monkeypatch, llm.Reply("{", "claude-opus-5-5", 1000, 32000, "Jawaban AI terpotong"))
    with usage.scope("p", tmp_path), pytest.raises(llm.LLMError, match="terpotong"):
        llm.complete_json(keyed, "s", "u", {}, kind="teaser")
    [row] = usage.load_rows(tmp_path)
    assert row["ok"] is False and row["output_tokens"] == 32000 and row["usd"] > 0


def test_fallback_model_is_the_one_priced(tmp_path, monkeypatch, keyed):
    fake_provider(monkeypatch, llm.Reply("{}", "claude-opus-4-8", 1_000_000, 0))
    with usage.scope("p", tmp_path):
        llm.complete_json(keyed, "s", "u", {})
    [row] = usage.load_rows(tmp_path)
    assert row["model"] == "claude-opus-4-8" and row["usd"] == pytest.approx(5.0)
    assert row["kind"] == "other"


def test_unknown_model_is_recorded_without_price(tmp_path):
    with usage.scope("", tmp_path):
        row = usage.record(Settings(), kind="select", provider="openai", model="gpt-99", input_tokens=5)
    assert row["usd"] is None and row["idr"] is None
    assert usage.summary(usage.load_rows(tmp_path))["total"]["unpriced"] == 1


def test_project_methods_record_under_project_id(tmp_path, monkeypatch, keyed):
    """Pilih klip lewat Project: semua panggilan AI (pilih + teaser + juri) tercatat atas nama proyeknya."""
    from test_server import make_project

    proj = make_project(tmp_path)
    keyed.save(tmp_path)
    answers = iter([
        llm.Reply('{"clips": []}', "claude-opus-5-5", 100, 10),
    ])
    monkeypatch.setattr(llm, "_anthropic", lambda *a: next(answers))
    proj.select(Settings.load(tmp_path))
    rows = usage.load_rows(tmp_path)
    assert rows and all(r["project"] == proj.info.id for r in rows)
    assert rows[0]["kind"] == "select"


def test_api_transcription_records_audio_minutes(tmp_path, monkeypatch):
    import openai

    from clipper.transcribe import api

    class FakeClient:
        def __init__(self, **_):
            self.audio = self
            self.transcriptions = self

        def create(self, file, **kw):
            return {"language": "indonesian", "words": [{"start": 0, "end": 1, "word": "halo"}],
                    "segments": [{"start": 0, "end": 1, "text": "halo"}]}

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setattr(api, "probe_audio_duration", lambda p: 300.0)
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"x")
    with usage.scope("p", tmp_path):
        api.transcribe_api(audio, "k", "whisper-1", None, None, settings=Settings(), provider="openai")
    [row] = usage.load_rows(tmp_path)
    assert row["kind"] == "transcribe" and row["audio_seconds"] == 300.0
    assert row["usd"] == pytest.approx(0.03)


def test_recording_never_breaks_the_step(tmp_path, monkeypatch, keyed):
    monkeypatch.setattr(usage, "price_table", lambda s: 1 / 0)
    fake_provider(monkeypatch, llm.Reply('{"a": 1}', "claude-opus-5-5", 1, 1))
    with usage.scope("p", tmp_path):
        assert llm.complete_json(keyed, "s", "u", {}) == {"a": 1}


# --- kurs --------------------------------------------------------------------------------------------
def test_rate_refreshes_once_a_day_and_keeps_last_when_offline(tmp_path, no_network_rate, monkeypatch):
    assert usage.load_rate(tmp_path)["source"] == "default"
    no_network_rate["value"] = (16234.5, "2026-12-03", "frankfurter.dev")
    got = usage.refresh_rate(tmp_path)
    assert got["rate"] == 16234.5 and got["fetched"] == date.today().isoformat()
    fetches = []
    monkeypatch.setattr(usage, "_fetch_rate", lambda: fetches.append(1) or (1.0, "x", "y"))
    assert usage.refresh_rate(tmp_path)["rate"] == 16234.5 and not fetches  # sudah diambil hari ini
    monkeypatch.setattr(usage, "_fetch_rate", lambda: None)  # offline
    got = usage.refresh_rate(tmp_path, force=True)
    assert got["rate"] == 16234.5 and got["date"] == "2026-12-03" and got["error"]


# --- laporan -----------------------------------------------------------------------------------------
def rows_for_report():
    return [
        {"time": "2026-11-30T10:00:00", "project": "a", "kind": "select", "model": "m",
         "input_tokens": 10, "output_tokens": 1, "usd": 0.5, "idr": 8000.0},
        {"time": "2026-12-01T10:00:00", "project": "a", "kind": "teaser", "model": "m",
         "input_tokens": 20, "output_tokens": 2, "usd": 0.25, "idr": 4000.0},
        {"time": "2026-12-02T10:00:00", "project": "b", "kind": "select", "model": "m",
         "input_tokens": 30, "output_tokens": 3, "usd": 1.0, "idr": 16000.0},
    ]


def test_summary_per_month_and_project():
    rep = usage.summary(rows_for_report(), "2026-12")
    assert [m["month"] for m in rep["months"]] == ["2026-12", "2026-11"]
    assert rep["months"][0]["usd"] == pytest.approx(1.25)
    assert rep["total"]["calls"] == 2 and rep["total"]["idr"] == pytest.approx(20000)
    assert [p["project"] for p in rep["projects"]] == ["b", "a"]
    assert rep["calls"][0]["time"].startswith("2026-12-02")  # terbaru dulu
    assert usage.summary(rows_for_report())["total"]["calls"] == 3


def test_csv_for_indonesian_excel():
    text = usage.to_csv(rows_for_report()[:1] + [{**rows_for_report()[1], "usd": None, "ok": False}])
    assert text.startswith("﻿")
    lines = text[1:].split("\r\n")
    assert lines[0].startswith("time;project;kind")
    assert ";0,5;" in lines[1] and ";8000;" in lines[1]
    assert lines[2].split(";")[usage.CSV_FIELDS.index("usd")] == ""
    assert lines[2].split(";")[usage.CSV_FIELDS.index("ok")] == "tidak"


# --- server ------------------------------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    yield TestClient(app, base_url="http://127.0.0.1:8765"), tmp_path
    app.state.jobs.stop()


def test_usage_endpoints(client, no_network_rate):
    c, data = client
    with open(data / usage.USAGE_FILE, "w", encoding="utf-8") as fh:
        for r in rows_for_report():
            fh.write(json.dumps(r) + "\n")
        fh.write("{rusak\n")  # baris rusak dilewati
    rep = c.get("/api/usage", params={"month": "2026-12"}).json()
    assert rep["total"]["calls"] == 2 and len(rep["calls"]) == 2
    assert rep["rate"]["rate"] > 0
    opus = next(p for p in rep["prices"] if p["model"] == "claude-opus-5-5")
    assert opus["input"] == 4.0 and opus["builtin"] and not opus["changed"]
    assert c.get("/api/usage", params={"month": "12-2026"}).status_code == 422

    r = c.get("/api/usage.csv", params={"month": "2026-11"})
    assert r.status_code == 200 and "pemakaian-ai-2026-11.csv" in r.headers["content-disposition"]
    assert r.text.count("\r\n") == 2  # judul + satu baris

    no_network_rate["value"] = (16500.0, "2026-12-03", "frankfurter.dev")
    assert c.post("/api/usage/rate").json()["rate"] == 16500.0


def test_price_changes_replace_whole_list(client):
    c, data = client
    c.patch("/api/settings", json={"usage": {"prices": {"claude-opus-5-5": {"input": 1, "output": 2},
                                                         "gpt-5": {"input": 1, "output": 1}}}})
    c.patch("/api/settings", json={"usage": {"prices": {"gpt-5": {"input": 1, "output": 1}}}})
    s = Settings.load(data)
    assert s.usage.prices == {"gpt-5": {"input": 1.0, "output": 1.0}}  # opus kembali ke harga bawaan
    opus = next(p for p in c.get("/api/usage").json()["prices"] if p["model"] == "claude-opus-5-5")
    assert opus["input"] == 4.0 and not opus["changed"]


# --- kurs dari Google Finance (#124) -------------------------------------------------------------------
REAL_FETCH_RATE = usage._fetch_rate  # conftest memalsukannya per tes; ini fungsi aslinya


def test_google_rate_is_read_from_the_quote_page():
    page = ('<div class="gO24Ff">United States Dollar / Indonesian Rupiah</div></div><div class="LhDNu">'
            '<span jsname="Pdsbrc" class=""><span>18,410.9847</span></span><span>-389.30</span>')
    assert usage.parse_google_rate(page) == 18410.9847
    assert usage.parse_google_rate('<div data-last-price="18411.0" data-x="1">') == 18411.0  # format lama
    assert usage.parse_google_rate("<html>halaman lain</html>") is None
    # angka tidak wajar = salah baca
    assert usage.parse_google_rate("United States Dollar / Indonesian Rupiah <b>1,234.5</b>") is None


def test_rate_prefers_google_then_falls_back(monkeypatch):
    monkeypatch.setattr(usage, "_google_rate", lambda: 18420.15)
    rate, day, source = REAL_FETCH_RATE()
    assert (rate, source) == (18420.15, "google.com/finance") and len(day) == 10

    class Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.body

    def blocked():
        raise OSError("429 diblokir")

    monkeypatch.setattr(usage, "_google_rate", blocked)
    monkeypatch.setattr(usage.urllib.request, "urlopen",
                        lambda req, timeout: Resp(b'{"date": "2026-12-03", "rates": {"IDR": 18405.0}}'))
    assert REAL_FETCH_RATE() == (18405.0, "2026-12-03", "frankfurter.dev")
    monkeypatch.setattr(usage, "_google_rate", lambda: None)  # format halaman berubah
    assert REAL_FETCH_RATE()[2] == "frankfurter.dev"
