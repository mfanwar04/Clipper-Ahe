"""Notifikasi Windows + bunyi saat pekerjaan antrian selesai atau gagal (PLAN.md bagian 12, issue #20).

- Pop-up: notifikasi Windows (toast) bernama "Clipper Hebat" dengan ikon app. Dikirim oleh server, jadi tetap
  muncul walau jendela app diperkecil atau ditutup. Lewat PowerShell bawaan Windows (WinRT), tanpa paket
  tambahan; teks dikirim lewat variabel lingkungan (bukan argumen: pelajaran dari suara SAPI yang terpotong).
- Bunyi: dibuat app sendiri (numpy), nada naik = selesai, nada turun = gagal; pop-up selalu tanpa bunyi
  Windows supaya bunyinya tidak dobel. Keduanya bisa dimatikan sendiri-sendiri (`notify.popup`, `notify.sound`).
- Pekerjaan yang dibatalkan pengguna tidak diberi notifikasi (pengguna sendiri yang menekan Batal).
- Teks mengikuti bahasa tampilan (`ui.language`; "auto" = bahasa Windows). Pesan galat pipeline masih
  berbahasa Indonesia saja.
- Gagal mengirim notifikasi tidak pernah menggagalkan pekerjaan (hanya dicatat di log).
"""
from __future__ import annotations

import io
import logging
import os
import subprocess
import sys
import threading
import wave
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape

import numpy as np

from .config import Settings

log = logging.getLogger(__name__)

APP_ID = "ClipperHebat"
APP_NAME = "Clipper Hebat"
ICON = Path(__file__).parent / "assets" / "app-icon.png"
RATE = 44100
MAX_ERROR_CHARS = 180

# (judul selesai id, en), (judul gagal id, en) per jenis pekerjaan antrian (server/handlers.py)
TITLES: dict[str, tuple[tuple[str, str], tuple[str, str]]] = {
    "import": (("Video siap: transkrip selesai", "Video ready: transcript done"),
               ("Video baru gagal diproses", "New video could not be processed")),
    "transcribe": (("Transkripsi selesai", "Transcription finished"), ("Transkripsi gagal", "Transcription failed")),
    "select": (("Pilihan klip dari AI siap", "AI clip picks are ready"), ("AI gagal memilih klip", "AI could not pick clips")),
    "manual": (("Klip manual siap", "Manual clip ready"), ("Klip manual gagal dibuat", "Manual clip could not be made")),
    "requests": (("Klip permintaan siap", "Requested clips ready"), ("Klip permintaan gagal dibuat", "Requested clips could not be made")),
    "rehook": (("Teaser baru dari AI siap", "New AI teaser ready"), ("AI gagal mencari teaser", "AI could not find a teaser")),
    "render": (("Render selesai", "Render finished"), ("Render gagal", "Render failed")),
    "fix_transcript": (("Saran koreksi transkrip siap", "Transcript fix suggestions ready"),
                       ("Saran koreksi transkrip gagal", "Transcript fix suggestions failed")),
    "benchmark": (("Scan sistem selesai", "System scan finished"), ("Scan sistem gagal", "System scan failed")),
    "ytdlp": (("yt-dlp sudah diperbarui", "yt-dlp is up to date"), ("Update yt-dlp gagal", "yt-dlp update failed")),
    "remotion": (("Subtitle Remotion siap dipakai", "Remotion subtitles are ready"),
                 ("Pemasangan Remotion gagal", "Remotion setup failed")),
    "galeri": (("Contoh gaya Remotion siap", "Remotion style samples are ready"),
               ("Contoh gaya Remotion gagal dibuat", "Remotion style samples could not be made")),
}


def windows_lang() -> str:
    """Bahasa tampilan Windows: "id" untuk Bahasa Indonesia, selain itu "en"."""
    if sys.platform != "win32":
        return "id"
    try:
        import ctypes

        return "id" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x21 else "en"
    except Exception:  # noqa: BLE001
        return "id"


def ui_lang(settings: Settings) -> str:
    lang = settings.ui.language
    return windows_lang() if lang == "auto" else lang


def message(kind: str, status: str, title: str, error: str, result: dict, lang: str) -> tuple[str, str] | None:
    """(judul, isi) notifikasi untuk pekerjaan yang berakhir, atau None bila tidak perlu notifikasi."""
    if status not in ("done", "failed"):
        return None
    en = lang == "en"
    ok_t, fail_t = TITLES.get(kind, (("Pekerjaan selesai", "Job finished"), ("Pekerjaan gagal", "Job failed")))
    head = (ok_t if status == "done" else fail_t)[1 if en else 0]
    # judul pekerjaan tersimpan dalam bahasa Indonesia ("Render semua klip: <nama proyek>"); nama proyeknya saja
    name = title.split(": ", 1)[1] if ": " in title else ("" if kind in ("benchmark", "ytdlp", "remotion", "galeri") else title)
    lines = [name] if name else []
    if status == "done":
        n = len(result.get("clips") or [])
        if kind == "render" and n:
            lines.append(f"{n} clip{'s' if n != 1 else ''} rendered" if en else f"{n} klip dirender")
        elif kind in ("select", "requests") and n:
            lines.append(f"{n} clip{'s' if n != 1 else ''} to review" if en else f"{n} klip siap ditinjau")
        elif kind == "fix_transcript":
            k = len(result.get("suggestions") or [])
            lines.append(f"{k} suggestion{'s' if k != 1 else ''}" if en else f"{k} usulan")
        elif kind == "ytdlp" and result.get("after"):
            v, old = result["after"], result.get("before")
            if result.get("updated"):
                lines.append(f"Version {old} -> {v}" if en else f"Versi {old} -> {v}")
            else:
                lines.append(f"Already the latest version ({v})" if en else f"Sudah versi terbaru ({v})")
    else:
        err = " ".join((error or "").split())
        if len(err) > MAX_ERROR_CHARS:
            err = err[:MAX_ERROR_CHARS - 3].rstrip() + "..."
        if err:
            lines.append(err)
    return head, "\n".join(lines)


# --- bunyi --------------------------------------------------------------------------------------------
def _note(freq: float, dur: float, gain: float) -> np.ndarray:
    t = np.arange(int(RATE * dur)) / RATE
    env = np.minimum(t / 0.008, 1.0) * np.exp(-t * 5.5)  # serangan cepat, peluruhan lembut (bel)
    tone = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t) + 0.12 * np.sin(6 * np.pi * freq * t)
    return gain * env * tone / 1.47


def chime(ok: bool) -> bytes:
    """WAV mono 16-bit: dua nada naik (selesai, C6 -> G6) atau dua nada turun (gagal, E5 -> A4)."""
    first, second = (1046.5, 1568.0) if ok else (659.3, 440.0)
    gap, dur = 0.14, 0.55
    out = np.zeros(int(RATE * (gap + dur)) + 1)
    a, b = _note(first, dur, 0.5), _note(second, dur, 0.55)
    out[:len(a)] += a
    out[int(RATE * gap):int(RATE * gap) + len(b)] += b
    pcm = (np.clip(out, -1, 1) * 32767 * 0.8).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def play_sound(ok: bool) -> None:
    if sys.platform != "win32":
        return
    import winsound

    data = chime(ok)
    # SND_MEMORY tidak bisa SND_ASYNC: putar di thread sendiri supaya antrian tidak menunggu
    threading.Thread(target=winsound.PlaySound, args=(data, winsound.SND_MEMORY), daemon=True,
                     name="clipper-sound").start()


# --- pop-up -------------------------------------------------------------------------------------------
_TOAST_PS = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($env:CLIPPER_TOAST_XML)
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:CLIPPER_TOAST_APP).Show($toast)
"""


def toast_xml(title: str, body: str) -> str:
    texts = "".join(f"<text>{escape(line)}</text>" for line in [title, *body.split("\n")[:2]] if line)
    icon = f'<image placement="appLogoOverride" src="{escape(str(ICON))}"/>' if ICON.exists() else ""
    return (f'<toast><visual><binding template="ToastGeneric">{texts}{icon}</binding></visual>'
            f'<audio silent="true"/></toast>')


def register_app_id() -> None:
    """Nama "Clipper Hebat" + ikon di pop-up Windows (HKCU, tanpa hak admin; ditulis ulang tiap kali)."""
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}") as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        if ICON.exists():
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(ICON))


def show_toast(title: str, body: str) -> None:
    if sys.platform != "win32":
        return
    register_app_id()
    env = {**os.environ, "CLIPPER_TOAST_XML": toast_xml(title, body), "CLIPPER_TOAST_APP": APP_ID}
    out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-Command", _TOAST_PS], env=env, capture_output=True, text=True,
                         creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or "PowerShell gagal").strip().splitlines()[-1])


# --- dipakai antrian dan API --------------------------------------------------------------------------
def send(title: str, body: str, ok: bool, popup: bool = True, sound: bool = True,
         toast: Callable[[str, str], None] | None = None, beep: Callable[[bool], None] | None = None) -> dict:
    """Kirim pop-up dan/atau bunyi. Mengembalikan apa yang terkirim; galat dicatat, tidak dilempar."""
    sent = {"popup": False, "sound": False, "error": ""}
    if sound:
        try:
            (beep or play_sound)(ok)
            sent["sound"] = True
        except Exception as exc:  # noqa: BLE001
            log.warning("Bunyi notifikasi gagal: %s", exc)
            sent["error"] = str(exc)
    if popup:
        try:
            (toast or show_toast)(title, body)
            sent["popup"] = True
        except Exception as exc:  # noqa: BLE001
            log.warning("Notifikasi Windows gagal: %s", exc)
            sent["error"] = str(exc)
    return sent


def job_finished(job, settings: Settings, **kw) -> dict | None:
    """Dipanggil antrian setelah pekerjaan berakhir. None = tidak ada notifikasi (dibatalkan/dimatikan)."""
    n = settings.notify
    if not (n.popup or n.sound):
        return None
    msg = message(job.kind, job.status, job.title, job.error, job.result, ui_lang(settings))
    if msg is None:
        return None
    return send(*msg, ok=job.status == "done", popup=n.popup, sound=n.sound, **kw)
