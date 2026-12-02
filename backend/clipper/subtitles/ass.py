"""Mesin subtitle ASS: subtitle animasi kata per kata yang dirender libass di dalam FFmpeg.

Template:
- karaoke   : seluruh frasa tampil, kata yang sedang diucapkan berganti warna.
- pop       : kata aktif membesar sebentar (efek "pop") dan berganti warna.
- highlight : kata aktif diberi blok warna di belakangnya.
- minimal   : frasa tampil dengan fade, tanpa efek per kata.
- slide     : frasa masuk dari bawah sambil fade.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..config import HookSettings, SubtitleStyle
from ..models import Word
from .placement import Obstacle, choose_band

END_PUNCT = (".", "?", "!", "…")


def ass_color(hex_color: str, alpha: int = 0) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_time(t: float) -> str:
    t = max(t, 0.0)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


@dataclass
class Phrase:
    words: list[Word]
    start: float
    end: float


def group_phrases(words: list[Word], max_words: int, max_gap: float = 0.5,
                  breaks: list[float] | tuple = ()) -> list[Phrase]:
    """Kelompokkan kata jadi frasa. `breaks`: waktu sambungan potongan, frasa tidak boleh melewatinya."""
    phrases: list[Phrase] = []
    cur: list[Word] = []
    for w in words:
        crosses = any(cur[-1].start < br <= w.start + 1e-6 for br in breaks) if cur else False
        if cur and (crosses or len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or cur[-1].text.endswith(END_PUNCT)):
            phrases.append(Phrase(cur, cur[0].start, cur[-1].end))
            cur = []
        cur.append(w)
    if cur:
        phrases.append(Phrase(cur, cur[0].start, cur[-1].end))
    # tutup celah kecil antar frasa agar subtitle tidak berkedip (kecuali di sambungan potongan)
    for a, b in zip(phrases, phrases[1:]):
        if b.start - a.end < 0.35 and not any(a.end <= br <= b.start + 1e-6 for br in breaks):
            a.end = b.start
    return phrases


class AssEngine:
    name = "ass"

    def build(self, words: list[Word], duration: float, style: SubtitleStyle, hook_text: str,
              hook: HookSettings, out_w: int, out_h: int, out_path: Path,
              breaks: list[float] | tuple = (), hook_duration: float | None = None,
              obstacles: list[Obstacle] | None = None) -> Path:
        """obstacles: area wajah di layar. Jika diberikan, teks ditempatkan di pita yang bebas wajah."""
        scale = out_w / 1080  # ukuran relatif terhadap lebar (sama untuk 9:16, 1:1, 4:5)
        obstacles = list(obstacles) if obstacles is not None else None
        lines = [self._header(style, hook, out_w, out_h, scale)]
        if hook.enabled and hook_text.strip():
            lines.append(self._hook_event(hook_text, hook_duration or hook.duration, hook, out_w, out_h,
                                          obstacles))
        if style.enabled and words:
            lines.extend(self._events(words, duration, style, out_w, out_h, scale, breaks, obstacles))
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out_path

    # -- header ---------------------------------------------------------------

    def _layout(self, style: SubtitleStyle, out_h: int) -> tuple[int, int]:
        """(alignment ASS, margin vertikal) dari pilihan posisi."""
        if style.position == "top":
            return 8, style.margin_v or int(out_h * 0.14)
        if style.position == "center":  # tepat di tengah (dipakai layout atas-bawah)
            return 5, 0
        if style.position == "middle":
            return 2, style.margin_v or int(out_h * 0.30)
        return 2, style.margin_v or int(out_h * 0.16)

    def _header(self, style: SubtitleStyle, hook: HookSettings, out_w: int, out_h: int,
                scale: float) -> str:
        align, margin_v = self._layout(style, out_h)
        margin_lr = int(out_w * 0.08)
        size = int(style.font_size * scale)
        bold = -1 if style.bold else 0
        primary = ass_color(style.primary_color)
        outline = ass_color(style.outline_color)
        shadow_col = ass_color("#000000", 0x80)
        hook_size = int(hook.font_size * scale)
        fields = ("Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
                  "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
                  "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")
        sub = (f"Style: Sub,{style.font},{size},{primary},{primary},{outline},{shadow_col},{bold},0,0,0,"
               f"100,100,0,0,1,{style.outline_width * scale:.1f},{style.shadow * scale:.1f},{align},"
               f"{margin_lr},{margin_lr},{margin_v},1")
        hook_style = (f"Style: Hook,{style.font},{hook_size},{ass_color(hook.color)},"
                      f"{ass_color(hook.color)},{ass_color(hook.box_color)},{ass_color(hook.box_color)},"
                      f"-1,0,0,0,100,100,0,0,3,{18 * scale:.1f},0,8,{margin_lr},{margin_lr},"
                      f"{int(out_h * 0.12)},1")
        return "\n".join([
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {out_w}",
            f"PlayResY: {out_h}",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "YCbCr Matrix: TV.709",
            "",
            "[V4+ Styles]",
            f"Format: {fields}",
            sub,
            hook_style,
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ])

    # -- events ---------------------------------------------------------------

    def _hook_event(self, text: str, duration: float, hook: HookSettings | None = None, out_w: int = 1080,
                    out_h: int = 1920, obstacles: list[Obstacle] | None = None) -> str:
        text = escape(text.strip())
        pos = ""
        if obstacles is not None and hook is not None:
            half = 0.065  # kotak teks hook bisa 2 baris
            c = choose_band(obstacles, 0.0, duration, preferred=0.15, half=half, lo=0.06, hi=0.62)
            # subtitle harus menghindari kotak hook selama hook tampil
            obstacles.append(Obstacle(0.0, duration, c - half, c + half))
            pos = f"\\an5\\pos({out_w // 2},{int(c * out_h)})"
        return (f"Dialogue: 2,{ass_time(0)},{ass_time(duration)},Hook,,0,0,0,,"
                f"{{{pos}\\fad(150,250)}}{text}")

    # pusat vertikal (0..1) tiap pilihan posisi, dipakai sebagai posisi awal penempatan bebas-wajah
    _PREFERRED = {"bottom": 0.80, "middle": 0.665, "center": 0.50, "top": 0.175}

    def _events(self, words: list[Word], duration: float, style: SubtitleStyle, out_w: int,
                out_h: int, scale: float, breaks: list[float] | tuple = (),
                obstacles: list[Obstacle] | None = None) -> list[str]:
        def fmt(w: Word) -> str:
            t = escape(w.text)
            return t.upper() if style.uppercase else t

        hl = ass_color(style.highlight_color)
        base = ass_color(style.primary_color)
        events: list[str] = []
        phrases = group_phrases(words, max(1, style.words_per_line), breaks=breaks)
        smart = obstacles is not None and not style.margin_v  # margin manual = pengguna menentukan sendiri
        prev_c: float | None = None

        for p in phrases:
            end = min(p.end, duration)
            pos_y: int | None = None
            if smart:
                prev_c = choose_band(obstacles, p.start, end, self._PREFERRED[style.position], 0.045,
                                     prev=prev_c)
                pos_y = int(prev_c * out_h)
            pos = f"\\an5\\pos({out_w // 2},{pos_y})" if pos_y is not None else ""
            if style.template in ("minimal", "slide"):
                text = " ".join(fmt(w) for w in p.words)
                if style.template == "minimal":
                    tag = f"{{{pos}\\fad(80,60)}}"
                elif pos_y is not None:
                    rise = int(40 * scale)
                    tag = f"{{\\an5\\move({out_w // 2},{pos_y + rise},{out_w // 2},{pos_y},0,160)\\fad(120,60)}}"
                else:
                    align, margin_v = self._layout(style, out_h)
                    x = out_w // 2
                    y = {8: margin_v, 5: out_h // 2}.get(align, out_h - margin_v)
                    rise = int(40 * scale)
                    an = align
                    tag = f"{{\\an{an}\\move({x},{y + rise},{x},{y},0,160)\\fad(120,60)}}"
                events.append(f"Dialogue: 0,{ass_time(p.start)},{ass_time(end)},Sub,,0,0,0,,{tag}{text}")
                continue

            # template per kata: satu event untuk setiap kata aktif
            for i, active in enumerate(p.words):
                w_start = p.start if i == 0 else active.start
                w_end = p.words[i + 1].start if i + 1 < len(p.words) else end
                if w_end - w_start < 0.02:
                    continue
                parts = []
                for j, w in enumerate(p.words):
                    word = fmt(w)
                    if j == i:
                        parts.append(self._active(word, style, hl, base, scale))
                    else:
                        parts.append(word)
                prefix = f"{{{pos}}}" if pos else ""
                events.append(
                    f"Dialogue: 0,{ass_time(w_start)},{ass_time(w_end)},Sub,,0,0,0,,{prefix}{' '.join(parts)}"
                )
        return events

    def _active(self, word: str, style: SubtitleStyle, hl: str, base: str, scale: float) -> str:
        reset = f"{{\\r}}"
        if style.template == "karaoke":
            return f"{{\\c{hl}}}{word}{reset}"
        if style.template == "pop":
            return (f"{{\\c{hl}\\fscx88\\fscy88\\t(0,90,\\fscx118\\fscy118)"
                    f"\\t(90,170,\\fscx108\\fscy108)}}{word}{reset}")
        if style.template == "highlight":
            # blok warna: outline tebal berwarna highlight, teks berwarna utama
            bord = max(style.outline_width * scale * 2.2, 10 * scale)
            return f"{{\\3c{hl}\\bord{bord:.1f}\\c{base}}}{word}{reset}"
        return word
