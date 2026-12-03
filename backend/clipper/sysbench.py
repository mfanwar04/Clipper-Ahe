"""Scan sistem + benchmark: mengenali laptop ini dan memilih pengaturan tercepat dengan kualitas maksimal.

- `scan()` (beberapa detik): Windows, CPU, RAM, kartu grafis + VRAM, sisa ruang dan kecepatan tulis disk,
  FFmpeg, encoder GPU (NVENC), CUDA, kunci API (hanya ada/tidak, nilainya tidak pernah dibaca keluar).
- `benchmark()` (2-5 menit): tes nyata transkripsi 30 detik (Whisper di GPU dan CPU, model kecil bila
  laptop lambat) dan render 5 detik GPU vs CPU. Hasilnya `recommended` = pengaturan yang dipilih.
- Hasil disimpan di `data/system.json`. Masalah ditulis sebagai kode (`issues`), diterjemahkan oleh
  web app (dua bahasa) dan CLI (`ISSUE_TEXT`).

Tiap tes Whisper berjalan di proses terpisah (`clipper bench-one`) dengan batas waktu, karena GPU yang
bermasalah bisa macet tanpa pesan; proses itu dihentikan bila pengguna menekan Batal.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from .config import Settings, default_data_dir
from .progress import waiting

RESULT_FILE = "system.json"
STATE_FILE = "system-state.json"  # benchmark pernah dimulai + hardware yang sudah dikonfirmasi (issue #41)
NOTES_FILE = "catatan-benchmark.txt"
RESULT_VERSION = 1

# spek minimal (PLAN.md bagian 12)
MIN_RAM_GB = 8.0
MIN_FREE_GB = 15.0
# transkripsi minimal 2x lebih cepat dari durasi audio: video 60 menit selesai dalam <= 30 menit
FAST_ENOUGH = 2.0

BEST_MODEL = "large-v3-turbo"  # cepat dan akurat (bawaan app)
SMALL_MODEL = "small"          # cadangan untuk laptop lambat (kurang akurat untuk bahasa Indonesia)
SAMPLE_SECONDS = 30
MIN_SAMPLE_SECONDS = 10  # audio uji lebih pendek membuat waktu muat/pemanasan mendominasi hasil
RENDER_SECONDS = 5

# kode masalah -> teks CLI (web app punya terjemahan sendiri di Settings.tsx)
ISSUE_TEXT = {
    "os_old": "Windows bukan 10/11 64-bit: app mungkin tidak berjalan baik.",
    "ram_low": "RAM kurang dari 8 GB: proses bisa sangat lambat atau gagal.",
    "disk_low": "Ruang kosong kurang dari 15 GB: video dan model butuh ruang.",
    "no_ffmpeg": "FFmpeg tidak ditemukan: jalankan setup.bat.",
    "no_gpu": "Tidak ada kartu grafis NVIDIA yang bisa dipakai: transkripsi di laptop ini lambat. "
              "Saran: transkripsi lewat internet (Groq, berbayar kecil).",
    "gpu_failed": "Kartu grafis ada tetapi gagal/macet saat tes transkripsi: transkripsi memakai prosesor.",
    "slow_transcribe": "Transkripsi di laptop ini lambat. Saran: transkripsi lewat internet (Groq, berbayar kecil).",
    "no_llm_key": "Kunci API untuk AI pemilih klip belum diisi (Pengaturan > AI & kunci API).",
    "no_sample": "Tidak ada audio uji untuk tes transkripsi: pengaturan transkripsi tidak diubah.",
}

Check = Callable[[], None]


# --- scan --------------------------------------------------------------------------------------------
def _quiet_run(cmd: list[str], timeout: float = 20.0, env: dict | None = None) -> str:
    """Jalankan perintah kecil; "" bila tidak ada/gagal (scan tidak boleh gagal karena satu bagian)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, creationflags=flags, env={**os.environ, **env} if env else None)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout if out.returncode == 0 else ""


def _ram_gb() -> tuple[float | None, float | None]:
    if sys.platform == "win32":
        import ctypes

        class MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = MemStatus()
        st.dwLength = ctypes.sizeof(MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return st.ullTotalPhys / 2**30, st.ullAvailPhys / 2**30
        return None, None
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        return (os.sysconf("SC_PHYS_PAGES") * page / 2**30, os.sysconf("SC_AVPHYS_PAGES") * page / 2**30)
    except (ValueError, OSError, AttributeError):
        return None, None


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "?"


def _nvidia_gpus() -> list[dict]:
    exe = shutil.which("nvidia-smi") or r"C:\Windows\System32\nvidia-smi.exe"
    out = _quiet_run([exe, "--query-gpu=name,memory.total,memory.free,driver_version",
                      "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 4:
            try:
                gpus.append({"name": parts[0], "vram_gb": round(float(parts[1]) / 1024, 1),
                             "vram_free_gb": round(float(parts[2]) / 1024, 1), "driver": parts[3],
                             "nvidia": True})
            except ValueError:
                continue
    return gpus


def _other_gpus(known: list[str]) -> list[dict]:
    """Kartu grafis lain (Intel/AMD): hanya nama, tidak dipakai Whisper/NVENC."""
    if sys.platform != "win32":
        return []
    out = _quiet_run(["powershell", "-NoProfile", "-Command",
                      "Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }"])
    names = [n.strip() for n in out.splitlines() if n.strip()]
    return [{"name": n, "nvidia": False} for n in names if n not in known and "nvidia" not in n.lower()]


def _cuda_devices() -> int:
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count())
    except Exception:  # noqa: BLE001 - library CUDA tidak ada/rusak
        return 0


def _disk(path: Path, test_mb: int) -> dict:
    path.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(path)
    d = {"path": str(path), "free_gb": round(usage.free / 2**30, 1), "total_gb": round(usage.total / 2**30, 1),
         "write_mb_s": None}
    if test_mb <= 0:
        return d
    tmp = path / ".disk-test.tmp"
    chunk = os.urandom(4 * 2**20)
    try:
        t0 = time.perf_counter()
        with open(tmp, "wb") as f:
            for _ in range(max(test_mb // 4, 1)):
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
        d["write_mb_s"] = round(max(test_mb // 4, 1) * 4 / max(time.perf_counter() - t0, 1e-3))
    except OSError:
        pass
    finally:
        tmp.unlink(missing_ok=True)
    return d


def _ffmpeg() -> dict:
    from .media import MediaError, encoder_available, ffmpeg_bin

    try:
        path = ffmpeg_bin()
    except MediaError:
        return {"path": None, "version": None, "nvenc_h264": False, "nvenc_hevc": False}
    first = (_quiet_run([path, "-hide_banner", "-version"]).splitlines() or [""])[0]
    m = re.search(r"ffmpeg version (\S+)", first)
    return {"path": path, "version": m.group(1) if m else None,
            "nvenc_h264": encoder_available("h264_nvenc"), "nvenc_hevc": encoder_available("hevc_nvenc")}


def scan(data_dir: Path | None = None, settings: Settings | None = None, disk_test_mb: int = 256) -> dict:
    data = data_dir or default_data_dir()
    s = settings or Settings.load(data)
    total, free = _ram_gb()
    nvidia = _nvidia_gpus()
    release = platform.release()
    is_win = sys.platform == "win32"
    bits64 = platform.machine().upper() in ("AMD64", "X86_64", "ARM64", "AARCH64")
    info = {
        "os": {"name": platform.system(), "release": release, "version": platform.version(), "bits64": bits64},
        "cpu": {"name": _cpu_name(), "threads": os.cpu_count() or 0},
        "ram": {"total_gb": None if total is None else round(total, 1),
                "free_gb": None if free is None else round(free, 1)},
        "gpus": nvidia + _other_gpus([g["name"] for g in nvidia]),
        "cuda_devices": _cuda_devices(),
        "disk": _disk(data, disk_test_mb),
        "ffmpeg": _ffmpeg(),
        "api_keys": {k: bool(s.api_key(k)) for k in ("anthropic", "openai", "gemini", "groq")},
        "llm_provider": s.llm.provider,
    }
    info["issues"] = scan_issues(info, is_windows=is_win)
    return info


def scan_issues(info: dict, is_windows: bool = True) -> list[str]:
    issues = []
    if is_windows and (info["os"]["release"] not in ("10", "11") or not info["os"]["bits64"]):
        issues.append("os_old")
    if info["ram"]["total_gb"] is not None and info["ram"]["total_gb"] < MIN_RAM_GB - 0.5:  # 8 GB terbaca ±7.8
        issues.append("ram_low")
    if info["disk"]["free_gb"] < MIN_FREE_GB:
        issues.append("disk_low")
    if not info["ffmpeg"]["path"]:
        issues.append("no_ffmpeg")
    if not info["cuda_devices"]:
        issues.append("no_gpu")
    if not info["api_keys"].get(info["llm_provider"]):
        issues.append("no_llm_key")
    return issues


# --- proses anak yang bisa dibatalkan ---------------------------------------------------------------
def run_child(cmd: list[str], timeout: float, check: Check | None = None) -> tuple[int | None, str, str]:
    """(kode keluar, stdout, stderr); kode None = melewati batas waktu (proses dihentikan).
    `check()` dipanggil tiap 0,5 dtk dan boleh melempar (Batal): proses dihentikan dulu."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            errors="replace", creationflags=flags)
    end = time.time() + timeout
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=0.5)
                return proc.returncode, out, err
            except subprocess.TimeoutExpired:
                if check:
                    check()
                if time.time() > end:
                    proc.kill()
                    out, err = proc.communicate()
                    return None, out, err
    except BaseException:
        proc.kill()
        proc.communicate()
        raise


# --- audio uji ---------------------------------------------------------------------------------------
TTS_TEXT = (
    "Welcome to the system check. This short recording is used to measure how quickly this laptop can turn "
    "speech into text. A long podcast or interview is cut into short vertical clips for TikTok, Reels and "
    "Shorts. First the speech is transcribed, then the best moments are chosen, and finally every clip is "
    "rendered with a title and subtitles. Faster hardware means shorter waiting times, so the app picks the "
    "quickest settings that still give the best quality. Thank you for waiting while the test runs."
)


def wav_seconds(path: Path) -> float:
    import wave

    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate() or 1)
    except (OSError, EOFError, wave.Error):
        return 0.0


def _project_source(data: Path) -> tuple[Path, float] | None:
    """Video proyek terbaru yang masih punya file sumber, dengan durasinya."""
    for pj in sorted((data / "projects").glob("*/project.json"), reverse=True):
        src = next(iter(sorted(pj.parent.glob("source.*"))), None)
        if src is None:
            continue
        try:
            duration = float(json.loads(pj.read_text(encoding="utf-8")).get("duration") or 0)
        except (OSError, ValueError):
            continue
        if duration >= SAMPLE_SECONDS:
            return src, duration
    return None


def make_sample(data: Path, out: Path) -> str | None:
    """WAV 16 kHz mono berisi ucapan, ±30 dtk. Dari video proyek (bagian 25%, setelah pembukaan), atau
    suara buatan Windows bila belum ada proyek. Mengembalikan asal audio ("project"/"tts") atau None."""
    from .media import MediaError, ffmpeg_bin, run

    out.parent.mkdir(parents=True, exist_ok=True)
    found = _project_source(data)
    try:
        if found:
            src, duration = found
            start = max(min(duration * 0.25, duration - SAMPLE_SECONDS), 0)
            run([ffmpeg_bin(), "-y", "-v", "error", "-ss", f"{start:.1f}", "-t", str(SAMPLE_SECONDS), "-i", str(src),
                 "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)])
            return "project" if wav_seconds(out) >= MIN_SAMPLE_SECONDS else None
        if sys.platform != "win32":
            return None
        raw = out.with_suffix(".tts.wav")
        # teks dan jalur lewat variabel lingkungan: argumen setelah -Command digabung jadi satu perintah
        # (teks terpotong per kata), dan tanda kutip di jalur tidak perlu di-escape
        script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.SetOutputToWaveFile($env:CLIPPER_TTS_OUT); $s.Speak($env:CLIPPER_TTS_TEXT); $s.Dispose()")
        _quiet_run(["powershell", "-NoProfile", "-Command", script], timeout=120,
                   env={"CLIPPER_TTS_OUT": str(raw), "CLIPPER_TTS_TEXT": TTS_TEXT})
        if not raw.exists() or raw.stat().st_size < 10_000:
            return None
        run([ffmpeg_bin(), "-y", "-v", "error", "-i", str(raw), "-t", str(SAMPLE_SECONDS), "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le", str(out)])
        raw.unlink(missing_ok=True)
        if wav_seconds(out) < MIN_SAMPLE_SECONDS:
            return None
        return "tts"
    except MediaError:
        return None


# --- tes transkripsi ---------------------------------------------------------------------------------
def model_cached(data: Path, model: str) -> bool:
    return any((data / "models" / "whisper").glob(f"models--*--faster-whisper-{model}"))


def whisper_trial(wav: Path, model: str, device: str, compute: str, language: str = "",
                  timeout: float = 300.0, check: Check | None = None) -> dict:
    """Satu tes Whisper di proses terpisah (`clipper bench-one`)."""
    t = {"model": model, "device": device, "compute": compute}
    cmd = [sys.executable, "-m", "clipper", "bench-one", str(wav), "--device", device, "--compute", compute,
           "--model", model, "--language", language]
    code, out, err = run_child(cmd, timeout, check)
    line = next((ln for ln in out.splitlines() if ln.startswith("RESULT ")), None)
    if code is None:
        return {**t, "ok": False, "error": "timeout", "timeout_s": timeout}
    if code != 0 or not line:
        return {**t, "ok": False, "error": ((err.strip().splitlines() or ["?"])[-1])[:200]}
    r = json.loads(line[7:])
    # bench-one jatuh ke CPU sendiri bila GPU gagal dimuat: itu bukan hasil tes GPU
    if not str(r.get("label", "")).startswith(device):
        return {**t, "ok": False, "error": f"dimuat di {r.get('label')}"}
    speed = r["audio_s"] / r["run_s"] if r["run_s"] else 0.0
    return {**t, "ok": True, "load_s": r["load_s"], "run_s": r["run_s"], "audio_s": r["audio_s"],
            "speed": round(speed, 2), "words": len(str(r.get("sample", "")).split())}


def whisper_plan(cuda: bool) -> list[tuple[str, str, str]]:
    """Tes yang dijalankan: model terbaik di GPU (2 mode hitung) dan di CPU."""
    plan = []
    if cuda:
        plan += [(BEST_MODEL, "cuda", "int8_float16"), (BEST_MODEL, "cuda", "int8")]
    plan.append((BEST_MODEL, "cpu", "int8"))
    return plan


def fastest(trials: list[dict], model: str | None = None) -> dict | None:
    ok = [t for t in trials if t.get("ok") and (model is None or t["model"] == model)]
    return max(ok, key=lambda t: t["speed"]) if ok else None


# --- tes render --------------------------------------------------------------------------------------
def render_trial(data: Path, encoder: str, bitrate_mbps: float, check: Check | None = None) -> dict:
    """Render 5 dtk video buatan (1080p -> crop vertikal 1080x1920) dengan pengaturan encoder yang sama
    dengan render klip."""
    from .media import ffmpeg_bin
    from .render import OutputSpec, _encoder_args

    out = data / "bench-render.mp4"
    spec = OutputSpec(1080, 1920, 30.0, bitrate_mbps, encoder, [])
    cmd = [ffmpeg_bin(), "-y", "-v", "error", "-f", "lavfi",
           "-i", f"testsrc2=size=1920x1080:rate=30:duration={RENDER_SECONDS}",
           "-vf", "crop=608:1080,scale=1080:1920:flags=lanczos", *_encoder_args(spec), str(out)]
    t0 = time.time()
    code, _, err = run_child(cmd, 180, check)
    took = time.time() - t0
    out.unlink(missing_ok=True)
    if code != 0:
        return {"encoder": encoder, "ok": False,
                "error": "timeout" if code is None else ((err.strip().splitlines() or ["?"])[-1])[:200]}
    return {"encoder": encoder, "ok": True, "seconds": round(took, 2),
            "speed": round(RENDER_SECONDS / max(took, 1e-3), 2)}


# --- pilihan pengaturan ------------------------------------------------------------------------------
def recommend(info: dict, whisper: list[dict], render: list[dict], sample: str | None) -> tuple[dict, list[str]]:
    """Pengaturan yang dipilih + masalah tambahan. Hanya kunci yang dibahas benchmark yang muncul."""
    rec: dict = {}
    issues: list[str] = []
    best = fastest(whisper, BEST_MODEL)
    if sample is None:
        issues.append("no_sample")
    elif whisper:
        if info.get("cuda_devices") and not any(t.get("ok") and t["device"] == "cuda" for t in whisper):
            issues.append("gpu_failed")
        pick = best
        if best is None or best["speed"] < FAST_ENOUGH:
            small = fastest(whisper, SMALL_MODEL)
            if small and (best is None or small["speed"] > best["speed"]):
                pick = small
            issues.append("slow_transcribe")
        if pick:
            tr = {"local_model": pick["model"]}
            if pick["device"] == "cuda":
                # "auto" mencoba GPU dulu lalu CPU (tetap jalan bila driver berubah)
                tr["device"] = "auto"
                tr["compute_type"] = "auto" if pick["compute"] == "int8_float16" else pick["compute"]
            else:
                tr["device"], tr["compute_type"] = "cpu", "auto"
            rec["transcription"] = tr
    ok = {r["encoder"]: r for r in render if r.get("ok")}
    gpu = next((r for e, r in ok.items() if e.endswith("_nvenc")), None)
    cpu = next((r for e, r in ok.items() if not e.endswith("_nvenc")), None)
    if gpu or cpu:
        # auto = NVENC bila ada; CPU hanya dipilih bila benar-benar lebih cepat
        rec["export"] = {"encoder": "cpu" if cpu and gpu and cpu["seconds"] < gpu["seconds"] * 0.9 else "auto"}
    return rec, issues


def changes(settings: Settings, rec: dict) -> list[dict]:
    """Perbedaan pengaturan sekarang dengan pilihan benchmark."""
    cur = settings.model_dump()
    return [{"section": sec, "key": k, "current": cur[sec][k], "recommended": v}
            for sec, vals in rec.items() for k, v in vals.items() if cur.get(sec, {}).get(k) != v]


def apply(rec: dict, data_dir: Path | None = None) -> list[dict]:
    """Terapkan pilihan benchmark ke pengaturan; mengembalikan yang berubah."""
    s = Settings.load(data_dir)
    diff = changes(s, rec)
    if diff:
        raw = s.model_dump()
        for c in diff:
            raw[c["section"]][c["key"]] = c["recommended"]
        Settings.model_validate(raw).save(data_dir)
    return diff


def load_result(data_dir: Path | None = None) -> dict | None:
    path = (data_dir or default_data_dir()) / RESULT_FILE
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if raw.get("version") == RESULT_VERSION else None


# --- sekali saja + hardware berubah + catatan (issue #41) ----------------------------------------------
def load_state(data_dir: Path | None = None) -> dict:
    try:
        raw = json.loads(((data_dir or default_data_dir()) / STATE_FILE).read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data_dir: Path | None = None, **changes) -> dict:
    data = data_dir or default_data_dir()
    state = {**load_state(data), **changes}
    data.mkdir(parents=True, exist_ok=True)
    (data / STATE_FILE).write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    return state


def mark_started(data_dir: Path | None = None) -> None:
    """Dicatat saat benchmark dimasukkan ke antrian: app tidak pernah memulainya otomatis lagi, juga bila
    yang ini dibatalkan/gagal, riwayat antrian sudah terpangkas, atau format system.json berubah."""
    save_state(data_dir, started=time.time())


def fingerprint(info: dict) -> dict:
    """Ciri hardware yang menentukan hasil benchmark: prosesor, kartu grafis NVIDIA, RAM."""
    ram = (info.get("ram") or {}).get("total_gb")
    return {"cpu": (info.get("cpu") or {}).get("name") or "",
            "gpus": sorted(g["name"] for g in info.get("gpus") or [] if g.get("nvidia")),
            "ram_gb": None if ram is None else round(float(ram))}


def current_fingerprint() -> dict:
    """Ciri hardware sekarang, cepat (tanpa tes disk/CUDA): dipakai sekali per jalannya server."""
    total, _ = _ram_gb()
    return fingerprint({"cpu": {"name": _cpu_name()}, "gpus": _nvidia_gpus(),
                        "ram": {"total_gb": total}})


def hardware_changes(before: dict, now: dict) -> list[dict]:
    """Bagian hardware yang berbeda dari saat benchmark. Nilai kosong (gagal dibaca) tidak dihitung."""
    out = []
    if before.get("cpu") and now.get("cpu") and before["cpu"] != now["cpu"]:
        out.append({"what": "cpu", "before": before["cpu"], "now": now["cpu"]})
    if before.get("gpus") != now.get("gpus") and before.get("gpus") is not None and now.get("gpus") is not None:
        out.append({"what": "gpu", "before": ", ".join(before["gpus"]) or "-", "now": ", ".join(now["gpus"]) or "-"})
    if before.get("ram_gb") and now.get("ram_gb") and abs(before["ram_gb"] - now["ram_gb"]) >= 2:
        out.append({"what": "ram", "before": f"{before['ram_gb']} GB", "now": f"{now['ram_gb']} GB"})
    return out


def pending_hardware_change(result: dict | None, now: dict, data_dir: Path | None = None) -> list[dict]:
    """Perubahan hardware yang perlu ditanyakan ke pengguna (kosong bila sama atau sudah dijawab)."""
    if not result:
        return []
    if load_state(data_dir).get("hardware_ok") == now:
        return []
    return hardware_changes(fingerprint(result.get("scan") or {}), now)


def _num(v: float, lang: str) -> str:
    s = f"{v:.1f}"
    return s.replace(".", ",") if lang == "id" else s


def notes(result: dict, lang: str = "id") -> str:
    """Catatan hasil benchmark yang mudah dibaca: spek, kecepatan, pengaturan terpilih dan alasannya."""
    def T(i: str, e: str) -> str:
        return i if lang == "id" else e

    sc = result.get("scan") or {}
    when = time.strftime("%d-%m-%Y %H:%M", time.localtime(result.get("when", 0)))
    gpus = [g for g in sc.get("gpus") or []]
    gpu_txt = ", ".join(f"{g['name']}" + (f" ({_num(g['vram_gb'], lang)} GB)" if g.get("vram_gb") else "") for g in gpus) or "-"
    ram = (sc.get("ram") or {}).get("total_gb")
    disk = sc.get("disk") or {}
    lines = [T(f"Catatan benchmark Clipper Hebat - {when}", f"Clipper Hebat benchmark notes - {when}"), "",
             T("Laptop", "Laptop"),
             f"- {T('Prosesor', 'Processor')}: {(sc.get('cpu') or {}).get('name') or '?'} ({(sc.get('cpu') or {}).get('threads', '?')} {T('thread', 'threads')})",
             f"- RAM: {_num(ram, lang) + ' GB' if ram is not None else '?'}",
             f"- {T('Kartu grafis', 'Graphics card')}: {gpu_txt}",
             f"- {T('Ruang kosong', 'Free space')}: {_num(disk['free_gb'], lang) + ' GB' if disk.get('free_gb') is not None else '?'}",
             f"- Windows {(sc.get('os') or {}).get('release', '?')}", "",
             T("Kecepatan transkripsi (berapa kali lebih cepat dari durasi video)", "Transcription speed (times faster than the video's length)")]
    where = {"cuda": T("kartu grafis", "graphics card"), "cpu": T("prosesor", "processor")}
    whisper = result.get("whisper") or []
    for w in whisper:
        name = f"{w['model']} {T('di', 'on')} {where.get(w['device'], w['device'])} ({w['compute']})"
        lines.append(f"- {name}: " + (f"{_num(w['speed'], lang)}x" if w.get("ok") else T("gagal", "failed") + f" ({w.get('error', '?')})"))
    if not whisper:
        lines.append("- " + T("tidak dites (tidak ada audio uji)", "not tested (no test audio)"))
    lines += ["", T("Kecepatan render 5 detik video", "Rendering 5 seconds of video")]
    for r in result.get("render") or []:
        name = f"{where['cuda'] if r['encoder'].endswith('_nvenc') else where['cpu']} ({r['encoder']})"
        lines.append(f"- {name}: " + (f"{_num(r['seconds'], lang)} {T('detik', 'seconds')}" if r.get("ok") else T("gagal", "failed")))
    rec = result.get("recommended") or {}
    lines += ["", T("Pengaturan yang dipilih dan alasannya", "Settings chosen and why")]
    tr = rec.get("transcription")
    best = fastest(whisper, tr["local_model"]) if tr else None
    if tr and best:
        dev = where.get(best["device"], best["device"])
        cpu_best = max((w["speed"] for w in whisper if w.get("ok") and w["device"] == "cpu"), default=None)
        why = T(f"paling cepat: {_num(best['speed'], lang)}x", f"fastest: {_num(best['speed'], lang)}x")
        if best["device"] == "cuda" and cpu_best:
            why += T(f", prosesor hanya {_num(cpu_best, lang)}x", f", processor only {_num(cpu_best, lang)}x")
        if tr["local_model"] != BEST_MODEL:
            why += T(f"; model {BEST_MODEL} terlalu lambat di laptop ini", f"; the {BEST_MODEL} model is too slow on this laptop")
        lines.append(f"- {T('Transkripsi', 'Transcription')}: {tr['local_model']} {T('di', 'on')} {dev} ({why})")
        if tr.get("device") == "auto":
            lines.append("  " + T("Mode otomatis: bila kartu grafis bermasalah, app pindah ke prosesor sendiri.",
                                  "Automatic mode: if the graphics card fails, the app falls back to the processor."))
    else:
        lines.append(f"- {T('Transkripsi', 'Transcription')}: {T('tidak diubah', 'unchanged')}")
    ex = rec.get("export")
    ok = {r["encoder"]: r for r in result.get("render") or [] if r.get("ok")}
    gpu = next((r for e, r in ok.items() if e.endswith("_nvenc")), None)
    cpu = next((r for e, r in ok.items() if not e.endswith("_nvenc")), None)
    if ex:
        if gpu and cpu:
            why = T(f"kartu grafis {_num(gpu['seconds'], lang)} dtk, prosesor {_num(cpu['seconds'], lang)} dtk",
                    f"graphics card {_num(gpu['seconds'], lang)} s, processor {_num(cpu['seconds'], lang)} s")
        else:
            why = T("satu-satunya yang berhasil", "the only one that worked")
        pick = where["cpu"] if ex["encoder"] == "cpu" else (where["cuda"] if gpu else where["cpu"])
        lines.append(f"- Render: {pick} ({why})")
    applied = result.get("applied") or []
    lines += ["", T("Diterapkan ke pengaturan", "Applied to the settings") + ": " +
              (", ".join(f"{c['section']}.{c['key']} {c['current']} -> {c['recommended']}" for c in applied)
               or T("tidak ada perubahan (pengaturan sudah sesuai atau dipilih manual)", "no changes (settings already matched, or chosen by hand)"))]
    if result.get("issues"):
        lines += ["", T("Catatan masalah (kode)", "Issues (codes)") + ": " + ", ".join(result["issues"])]
    lines += ["", T("Benchmark hanya dijalankan sekali. Jalankan lagi dari Pengaturan > Laptop ini bila hardware berganti.",
                    "The benchmark runs only once. Run it again from Settings > This laptop if the hardware changes.")]
    return "\n".join(lines) + "\n"


# --- benchmark lengkap -------------------------------------------------------------------------------
def benchmark(progress, data_dir: Path | None = None, do_apply: bool = False) -> dict:
    """Scan + tes transkripsi + tes render -> data/system.json. `progress` = ConsoleProgress (CLI) atau
    Reporter antrian (punya `part` dan `check`)."""
    data = data_dir or default_data_dir()
    t_start = time.time()
    settings = Settings.load(data)
    check: Check | None = getattr(progress, "check", None)

    def part(lo: float, hi: float):
        return progress.part(lo, hi) if hasattr(progress, "part") else progress

    # 1) scan (beberapa detik; tulis 256 MB untuk kecepatan disk)
    with waiting(part(0.0, 0.08), "Scan sistem", "sysbench_scan_s", 1.0, 8.0):
        info = scan(data, settings)
    cuda = info["cuda_devices"] > 0

    # 2) audio uji
    wav = data / "bench-sample.wav"
    with waiting(part(0.08, 0.12), "Menyiapkan audio uji", "sysbench_sample_s", 1.0, 5.0):
        sample = make_sample(data, wav)

    # 3) transkripsi; slot terakhir untuk model kecil bila model terbaik terlalu lambat
    whisper: list[dict] = []
    if sample:
        plan = whisper_plan(cuda)
        slots = len(plan) + 1
        span = 0.12, 0.82
        step = (span[1] - span[0]) / slots
        lang = settings.transcription.language or ""
        for i, (model, device, compute) in enumerate(plan):
            first_use = not model_cached(data, model)  # unduhan model ±1,6 GB sekali saja
            label = f"Tes transkripsi: {model} di {'GPU' if device == 'cuda' else 'CPU'} ({compute})"
            key = f"sysbench_whisper_{device}_s" if not first_use else "sysbench_whisper_download_s"
            with waiting(part(span[0] + i * step, span[0] + (i + 1) * step), label, key, 1.0,
                         240.0 if first_use else (25.0 if device == "cuda" else 90.0)):
                whisper.append(whisper_trial(wav, model, device, compute, lang,
                                             timeout=1800 if first_use else 300, check=check))
        best = fastest(whisper, BEST_MODEL)
        if best is None or best["speed"] < FAST_ENOUGH:
            device, compute = (best["device"], best["compute"]) if best else ("cpu", "int8")
            label = f"Tes transkripsi: {SMALL_MODEL} di {'GPU' if device == 'cuda' else 'CPU'} ({compute})"
            with waiting(part(span[1] - step, span[1]), label, "sysbench_whisper_small_s", 1.0, 60.0):
                whisper.append(whisper_trial(wav, SMALL_MODEL, device, compute, lang,
                                             timeout=900 if not model_cached(data, SMALL_MODEL) else 300,
                                             check=check))
    wav.unlink(missing_ok=True)

    # 4) render 5 dtk: GPU vs CPU
    from .render import BITRATE_1080

    codec = settings.export.codec
    encoders = []
    if info["ffmpeg"]["path"]:
        if info["ffmpeg"].get(f"nvenc_{codec}"):
            encoders.append({"h264": "h264_nvenc", "hevc": "hevc_nvenc"}[codec])
        encoders.append({"h264": "libx264", "hevc": "libx265"}[codec])
    render: list[dict] = []
    for i, enc in enumerate(encoders):
        label = f"Tes render {RENDER_SECONDS} dtk: {'GPU' if enc.endswith('_nvenc') else 'CPU'}"
        lo = 0.82 + i * 0.17 / len(encoders)
        with waiting(part(lo, lo + 0.17 / len(encoders)), label, f"sysbench_render_{enc}_s", 1.0, 10.0):
            render.append(render_trial(data, enc, BITRATE_1080["recommended"], check))

    # 5) pilihan
    progress(0.99, "Memilih pengaturan")
    rec, more = recommend(info, whisper, render, sample)
    result = {
        "version": RESULT_VERSION, "when": time.time(), "duration_s": round(time.time() - t_start, 1),
        "scan": info, "sample": sample, "whisper": whisper, "render": render, "recommended": rec,
        "issues": info["issues"] + [i for i in more if i not in info["issues"]],
        "applied": apply(rec, data) if do_apply else [],
    }
    (data / RESULT_FILE).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    (data / NOTES_FILE).write_text(notes(result, "id"), encoding="utf-8")
    save_state(data, started=load_state(data).get("started") or t_start, hardware_ok=fingerprint(info))
    progress(1.0, "Memilih pengaturan")
    return result
