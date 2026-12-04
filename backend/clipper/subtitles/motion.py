"""Mesin subtitle motion graphics (Remotion): pegas sungguhan, pil sorot bersudut bulat, gradasi.

Remotion (proyek React di `<app>/remotion`) hanya merender **lapisan caption transparan** (ProRes 4444
beralfa). FFmpeg menumpuknya di atas video di `render.py`; judul, reframe, efek suara dan encoder tetap
sama dengan mesin ASS. Frasa, waktu kata, dan posisi bebas wajah dihitung di sini dengan aturan yang sama
dengan mesin ASS, jadi kedua mesin menempatkan teks di tempat yang sama.

Butuh Node.js (portabel di `tools/node`, atau Node di PATH) + `remotion/node_modules` + bundle
`remotion/build`; semuanya dipasang oleh `clipper.remotion_setup`. Belum terpasang atau gagal = pipeline
kembali ke mesin ASS dengan peringatan (render tidak pernah gagal karena Remotion).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from ..config import HookSettings, SubtitleStyle
from ..models import Word
from .ass import AssEngine, group_phrases, title_band
from .placement import Obstacle, choose_band

APP_ROOT = Path(__file__).resolve().parents[3]
REMOTION_DIR = APP_ROOT / "remotion"
NODE_DIR = APP_ROOT / "tools" / "node"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# font subtitle (nama di pengaturan) -> file di assets/fonts
FONT_FILES = {"poppins": "Poppins-ExtraBold.ttf", "anton": "Anton-Regular.ttf", "bebas neue": "BebasNeue-Regular.ttf"}


# gradasi kartu gaya "card": Ungu Ahe -> Oranye (warna brand)
CARD_FROM, CARD_TO = "#851A87", "#EF851A"


class MotionError(RuntimeError):
    pass


def node_exe() -> str | None:
    local = NODE_DIR / ("node.exe" if sys.platform == "win32" else "bin/node")
    if local.exists():
        return str(local)
    return shutil.which("node")


def cli_js() -> Path:
    return REMOTION_DIR / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"


def bundle_dir() -> Path:
    return REMOTION_DIR / "build"


def available() -> bool:
    return bool(node_exe()) and cli_js().exists() and (bundle_dir() / "index.html").exists()


def layout_phrases(words: list[Word], duration: float, style: SubtitleStyle, hook_text: str, hook: HookSettings,
                   out_h: int, breaks: list[float] | tuple = (), title_start: float = 0.0,
                   obstacles: list[Obstacle] | None = None) -> list[dict]:
    """Frasa + posisi vertikal (piksel) dengan aturan yang sama dengan mesin ASS."""
    obstacles = list(obstacles) if obstacles is not None else None
    if hook.enabled and hook_text.strip() and title_start < duration:
        t1 = title_start + min(hook.duration, duration - title_start)
        title_band(obstacles, title_start, t1, hook)  # judul jadi penghalang, seperti AssEngine._title_event
        if hook.hide_subtitles:
            words = [w for w in words if w.end <= title_start or w.start >= t1]
    preferred = AssEngine._PREFERRED[style.position]
    per_phrase = 1 if style.motion_template == "bigword" else max(1, style.words_per_line)
    smart = obstacles is not None and not style.margin_v
    out, prev = [], None
    for p in group_phrases(words, per_phrase, breaks=breaks):
        end = min(p.end, duration)
        if end <= p.start:
            continue
        if smart:
            prev = choose_band(obstacles, p.start, end, preferred, 0.045, prev=prev)
            y = prev * out_h
        elif style.margin_v:
            y = {"top": style.margin_v}.get(style.position, out_h - style.margin_v)
        else:
            y = preferred * out_h
        out.append({"start": round(p.start, 3), "end": round(end, 3), "y": int(y),
                    "words": [{"text": w.text, "start": round(w.start, 3), "end": round(w.end, 3)}
                              for w in p.words]})
    return out


def build_props(phrases: list[dict], duration: float, style: SubtitleStyle, out_w: int, out_h: int,
                fps: float) -> dict:
    scale = out_w / 1080
    return {
        "width": out_w, "height": out_h, "fps": round(fps, 3), "duration": round(duration, 3),
        "template": style.motion_template,
        "font": FONT_FILES.get(style.font.lower(), FONT_FILES["poppins"]),
        # ukuran ASS = tinggi baris; di CSS = tinggi huruf: 0,96 menyamakan kesan ukurannya
        "fontSize": round(style.font_size * scale * 0.96),
        "color": style.primary_color, "highlight": style.highlight_color, "outline": style.outline_color,
        "cardFrom": CARD_FROM, "cardTo": CARD_TO,
        "uppercase": style.uppercase, "phrases": phrases,
    }


_RENDERED = re.compile(r"Rendered (\d+)/(\d+)")
_ERROR_LINE = re.compile(r"\b\w*Error\b:")
_ANSI = re.compile(r"\x1b\[[0-9;]*m|\[(?:\d{1,3};)*\d{1,3}m")


def render_overlay(props: dict, out_path: Path, progress: Callable[[float], None] | None = None) -> Path:
    """Render lapisan caption transparan (.mov ProRes 4444). `progress` boleh melempar (Batal): proses
    Node dihentikan dan file setengah jadi dihapus."""
    node = node_exe()
    if not available() or node is None:
        raise MotionError("Remotion belum terpasang (Pengaturan > Subtitle > Pasang Remotion).")
    props_path = out_path.with_suffix(".props.json")
    props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    cmd = [node, str(cli_js()), "render", str(bundle_dir()), "Captions", str(out_path),
           f"--props={props_path}", "--codec=prores", "--prores-profile=4444", "--image-format=png",
           "--pixel-format=yuva444p10le", "--overwrite", "--log=info"]
    proc = subprocess.Popen(cmd, cwd=REMOTION_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    assert proc.stdout is not None
    tail: list[str] = []
    first_error = ""  # baris "Error: ..." sering tergeser keluar ekor oleh kutipan kode + stack (issue #77)
    try:
        for line in proc.stdout:
            line = _ANSI.sub("", line)  # kode warna terminal tampil sebagai sampah di peringatan app
            tail = (tail + [line.rstrip()])[-15:]
            if not first_error and _ERROR_LINE.search(line):
                first_error = line.strip()
            m = _RENDERED.search(line)
            if m and progress:
                progress(int(m.group(1)) / max(int(m.group(2)), 1))
    except BaseException:
        proc.kill()
        proc.wait()
        out_path.unlink(missing_ok=True)
        raise
    finally:
        props_path.unlink(missing_ok=True)
    if proc.wait() != 0 or not out_path.exists():
        head = [first_error] if first_error and first_error not in tail else []
        raise MotionError("Render Remotion gagal:\n" + "\n".join(head + tail))
    return out_path
