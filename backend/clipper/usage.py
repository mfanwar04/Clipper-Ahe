"""Pemakaian AI: setiap panggilan berbayar dicatat dengan perkiraan biaya USD dan Rp (issue #23).

- Catatan: `data/ai-usage.jsonl`, satu baris JSON per panggilan (LLM atau transkripsi lewat API).
- Proyek pemilik panggilan diambil dari `scope(...)` (contextvar), dipasang oleh `Project`; jenis panggilan
  (`kind`) diberikan pemanggil `complete_json`.
- Harga: `PRICES` dibawa app (diperbarui lewat update) + perubahan pengguna di `Settings.usage.prices`.
  Biaya dihitung saat panggilan terjadi dan disimpan, jadi mengubah harga tidak mengubah catatan lama.
- Kurs USD->IDR: `data/fx.json`, diperbarui paling banyak sekali sehari dari layanan kurs gratis (hanya
  meminta kurs; tidak ada data pengguna yang dikirim). Offline = kurs terakhir beserta tanggalnya.
"""
from __future__ import annotations

import contextlib
import contextvars
import csv
import io
import json
import logging
import re
import threading
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Iterator

from .config import Settings, default_data_dir

log = logging.getLogger(__name__)

USAGE_FILE = "ai-usage.jsonl"
FX_FILE = "fx.json"

# Harga USD. LLM: per 1 juta token (input, output). Transkripsi: per menit audio.
# Perkiraan dari halaman harga resmi tiap penyedia; bisa diubah pengguna di Pengaturan > Pemakaian AI.
PRICES: dict[str, dict[str, float]] = {
    # Anthropic
    "claude-fable-5-2": {"input": 8.0, "output": 40.0},
    "claude-fable-5-1": {"input": 10.0, "output": 50.0},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0},
    "claude-opus-5": {"input": 5.0, "output": 25.0},
    "claude-opus-4-8": {"input": 5.0, "output": 25.0},
    "claude-opus-4-7": {"input": 5.0, "output": 25.0},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
    "claude-sonnet-5": {"input": 2.0, "output": 10.0},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-haiku-4-5": {"input": 1.0, "output": 5.0},
    # OpenAI
    "gpt-5": {"input": 1.25, "output": 10.0},
    "gpt-5-mini": {"input": 0.25, "output": 2.0},
    "gpt-5-nano": {"input": 0.05, "output": 0.40},
    # Google Gemini
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.0},
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
    "gemini-2.5-flash-lite": {"input": 0.10, "output": 0.40},
    # transkripsi lewat API (per menit audio)
    "whisper-1": {"minute": 0.006},
    "gpt-4o-transcribe": {"minute": 0.006},
    "gpt-4o-mini-transcribe": {"minute": 0.003},
    "whisper-large-v3-turbo": {"minute": 0.04 / 60},  # Groq: 0,04 USD per jam
    "whisper-large-v3": {"minute": 0.111 / 60},
}

# kurs cadangan bila belum pernah berhasil mengambil kurs (mis. laptop baru dan offline)
DEFAULT_RATE = 16500.0
FX_SOURCES = (
    ("frankfurter.dev", "https://api.frankfurter.dev/v1/latest?base=USD&symbols=IDR",
     lambda d: d["rates"]["IDR"]),
    ("open.er-api.com", "https://open.er-api.com/v6/latest/USD", lambda d: d["rates"]["IDR"]),
)
# #124: patokan utama = kurs di Google Finance (pilihan pemilik). Google tidak punya API kurs resmi, jadi
# halamannya dibaca; format berubah / diblokir / offline = sumber JSON di atas seperti sebelumnya.
GOOGLE_URL = "https://www.google.com/finance/quote/USD-IDR?hl=en"
GOOGLE_NAME = "google.com/finance"
GOOGLE_LABEL = "United States Dollar / Indonesian Rupiah"
RATE_RANGE = (5_000.0, 50_000.0)  # angka di luar ini = salah baca, bukan kurs

_scope: contextvars.ContextVar[dict] = contextvars.ContextVar("clipper_usage_scope", default={})
_lock = threading.Lock()
_fx_lock = threading.Lock()


# --- siapa pemilik panggilan -----------------------------------------------------------------------
@contextlib.contextmanager
def scope(project: str = "", data_dir: Path | None = None) -> Iterator[None]:
    """Panggilan AI di dalam blok ini dicatat atas nama proyek `project` di folder data `data_dir`."""
    token = _scope.set({**_scope.get(), "project": project, "data_dir": data_dir})
    try:
        yield
    finally:
        _scope.reset(token)


def _data_dir() -> Path:
    return _scope.get().get("data_dir") or default_data_dir()


# --- harga -------------------------------------------------------------------------------------------
def price_table(settings: Settings) -> dict[str, dict[str, float]]:
    """Harga bawaan app digabung dengan harga yang diubah pengguna."""
    table = {k: dict(v) for k, v in PRICES.items()}
    for model, p in settings.usage.prices.items():
        table[model] = {k: float(v) for k, v in p.items()}
    return table


def find_price(model: str, table: dict[str, dict[str, float]]) -> dict[str, float] | None:
    """Harga model; nama bertanggal (mis. gpt-5-2025-08-07) memakai harga nama terpanjang yang cocok."""
    if model in table:
        return table[model]
    hits = [k for k in table if model.startswith(k + "-")]
    return table[max(hits, key=len)] if hits else None


def cost_usd(model: str, table: dict[str, dict[str, float]], input_tokens: int = 0,
             output_tokens: int = 0, audio_seconds: float = 0.0) -> float | None:
    p = find_price(model, table)
    if p is None:
        return None
    if audio_seconds:
        return p.get("minute", 0.0) * audio_seconds / 60
    return (p.get("input", 0.0) * input_tokens + p.get("output", 0.0) * output_tokens) / 1_000_000


# --- kurs --------------------------------------------------------------------------------------------
def load_rate(data_dir: Path | None = None) -> dict:
    """Kurs tersimpan: {rate, date (tanggal kurs dari sumber), fetched (tanggal diambil), source}."""
    path = (data_dir or _data_dir()) / FX_FILE
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        if float(d.get("rate", 0)) > 0:
            return d
    except (OSError, ValueError, TypeError):
        pass
    return {"rate": DEFAULT_RATE, "date": None, "fetched": None, "source": "default"}


def parse_google_rate(html: str) -> float | None:
    """Kurs USD-IDR dari halaman Google Finance: angka pertama sesudah nama pasangan mata uang (format
    "18,410.9847"), atau atribut `data-last-price` (format lama). None = tidak ketemu / tidak wajar."""
    found = re.search(r'data-last-price="([0-9.]+)"', html)
    text = found.group(1) if found else None
    if text is None:
        at = html.find(GOOGLE_LABEL)
        found = re.search(r">\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)\s*<", html[at:at + 3000]) if at >= 0 else None
        text = found.group(1).replace(",", "") if found else None
    try:
        rate = float(text) if text else None
    except ValueError:
        return None
    return rate if rate and RATE_RANGE[0] <= rate <= RATE_RANGE[1] else None


def _google_rate() -> float | None:
    req = urllib.request.Request(GOOGLE_URL, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0 Safari/537.36", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 (alamat https tetap)
        return parse_google_rate(resp.read().decode("utf-8", "replace"))


def _fetch_rate() -> tuple[float, str, str] | None:
    """(kurs, tanggal kurs, sumber): Google Finance dulu (#124), lalu layanan kurs gratis pertama yang
    menjawab; None bila offline."""
    try:
        rate = _google_rate()
        if rate:
            return rate, date.today().isoformat(), GOOGLE_NAME
        log.info("Kurs dari %s tidak terbaca (format halaman berubah?); memakai sumber cadangan", GOOGLE_NAME)
    except Exception as exc:  # noqa: BLE001 - offline, diblokir, dll.
        log.info("Kurs dari %s gagal: %s", GOOGLE_NAME, exc)
    for name, url, pick in FX_SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ClipperHebat"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            rate = float(pick(d))
            if rate > 0:
                day = str(d.get("date") or d.get("time_last_update_utc") or date.today().isoformat())
                try:  # open.er-api memberi "Wed, 03 Dec 2026 00:00:01 +0000"
                    day = datetime.strptime(day[:16], "%a, %d %b %Y").date().isoformat()
                except ValueError:
                    day = day[:10]
                return rate, day, name
        except Exception as exc:  # noqa: BLE001 - offline, layanan berubah, dll.
            log.info("Kurs dari %s gagal: %s", name, exc)
    return None


def refresh_rate(data_dir: Path | None = None, force: bool = False) -> dict:
    """Ambil kurs baru bila belum diambil hari ini (atau `force`). Gagal = kurs lama tetap dipakai."""
    d = data_dir or _data_dir()
    with _fx_lock:
        cur = load_rate(d)
        today = date.today().isoformat()
        if not force and cur.get("fetched") == today:
            return cur
        got = _fetch_rate()
        if got is None:
            return {**cur, "error": True}
        rate, day, source = got
        new = {"rate": round(rate, 2), "date": day, "fetched": today, "source": source}
        d.mkdir(parents=True, exist_ok=True)
        (d / FX_FILE).write_text(json.dumps(new, indent=2), encoding="utf-8")
        return new


def refresh_rate_later(data_dir: Path | None = None) -> None:
    """Perbarui kurs di belakang layar (tidak membuat app menunggu internet)."""
    d = data_dir or _data_dir()
    if load_rate(d).get("fetched") == date.today().isoformat():
        return
    threading.Thread(target=refresh_rate, args=(d,), daemon=True, name="kurs").start()


# --- pencatatan --------------------------------------------------------------------------------------
def record(settings: Settings, *, kind: str, provider: str, model: str, input_tokens: int = 0,
           output_tokens: int = 0, audio_seconds: float = 0.0, seconds: float = 0.0,
           ok: bool = True) -> dict | None:
    """Catat satu panggilan berbayar. Tidak pernah membuat langkah gagal (kesalahan hanya di-log)."""
    try:
        d = _data_dir()
        usd = cost_usd(model, price_table(settings), input_tokens, output_tokens, audio_seconds)
        fx = load_rate(d)
        rate = float(fx["rate"])
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "project": _scope.get().get("project") or "",
            "kind": kind, "provider": provider, "model": model,
            "input_tokens": int(input_tokens), "output_tokens": int(output_tokens),
            "audio_seconds": round(float(audio_seconds), 1), "seconds": round(float(seconds), 1),
            "usd": None if usd is None else round(usd, 6),
            "rate": rate, "rate_date": fx.get("date"),
            "idr": None if usd is None else round(usd * rate, 2),
            "ok": ok,
        }
        d.mkdir(parents=True, exist_ok=True)
        with _lock, open(d / USAGE_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        refresh_rate_later(d)
        return row
    except Exception as exc:  # noqa: BLE001
        log.warning("Pemakaian AI tidak tercatat: %s", exc)
        return None


@contextlib.contextmanager
def timer() -> Iterator[list[float]]:
    """`with timer() as t: ...` lalu t[0] = lama dalam detik."""
    t = [0.0]
    start = time.monotonic()
    try:
        yield t
    finally:
        t[0] = time.monotonic() - start


# --- laporan -----------------------------------------------------------------------------------------
def load_rows(data_dir: Path | None = None) -> list[dict]:
    path = (data_dir or _data_dir()) / USAGE_FILE
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue  # baris rusak (mis. listrik mati saat menulis) dilewati
    return rows


def _add(total: dict, r: dict) -> None:
    total["calls"] += 1
    total["input_tokens"] += r.get("input_tokens") or 0
    total["output_tokens"] += r.get("output_tokens") or 0
    total["audio_seconds"] += r.get("audio_seconds") or 0
    total["usd"] += r.get("usd") or 0
    total["idr"] += r.get("idr") or 0
    if r.get("usd") is None:
        total["unpriced"] += 1


def _zero() -> dict:
    return {"calls": 0, "input_tokens": 0, "output_tokens": 0, "audio_seconds": 0.0,
            "usd": 0.0, "idr": 0.0, "unpriced": 0}


def summary(rows: list[dict], month: str = "") -> dict:
    """Total per bulan (semua bulan) dan, untuk `month` (YYYY-MM; kosong = semua), total per proyek,
    per jenis, dan daftar panggilannya (terbaru dulu)."""
    months: dict[str, dict] = {}
    for r in rows:
        _add(months.setdefault(str(r.get("time", ""))[:7], _zero()), r)
    picked = [r for r in rows if not month or str(r.get("time", "")).startswith(month)]
    projects: dict[str, dict] = {}
    kinds: dict[str, dict] = {}
    total = _zero()
    for r in picked:
        _add(projects.setdefault(r.get("project") or "", _zero()), r)
        _add(kinds.setdefault(r.get("kind") or "", _zero()), r)
        _add(total, r)
    return {
        "month": month,
        "total": total,
        "months": [{"month": m, **v} for m, v in sorted(months.items(), reverse=True)],
        "projects": [{"project": p, **v} for p, v in sorted(projects.items(), key=lambda kv: -kv[1]["usd"])],
        "kinds": [{"kind": k, **v} for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]["usd"])],
        "calls": sorted(picked, key=lambda r: str(r.get("time", "")), reverse=True),
    }


CSV_FIELDS = ("time", "project", "kind", "provider", "model", "input_tokens", "output_tokens",
              "audio_seconds", "seconds", "usd", "rate", "rate_date", "idr", "ok")


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ya" if v else "tidak"
    if isinstance(v, float):
        return f"{v:.6f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(v)


def to_csv(rows: list[dict]) -> str:
    """CSV untuk Excel berbahasa Indonesia: pemisah titik koma, koma desimal, dan BOM (huruf terbaca benar)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(CSV_FIELDS)
    for r in sorted(rows, key=lambda r: str(r.get("time", ""))):
        w.writerow([_cell(r.get(k)) for k in CSV_FIELDS])
    return "﻿" + buf.getvalue()
