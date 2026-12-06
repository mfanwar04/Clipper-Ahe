"""Mesin subtitle ASS: subtitle animasi kata per kata yang dirender libass di dalam FFmpeg.

Template:
- karaoke   : seluruh frasa tampil, kata yang sedang diucapkan berganti warna.
- pop       : kata aktif membesar sebentar (efek "pop") dan berganti warna.
- highlight : kata aktif diberi blok warna di belakangnya.
- minimal   : frasa tampil dengan fade, tanpa efek per kata.
- slide     : frasa masuk dari bawah sambil fade.
- bounce    : kata muncul satu per satu saat diucapkan; kata aktif memantul masuk dan berganti warna.
- box       : frasa di atas kotak gelap transparan, kata aktif berganti warna (mudah dibaca di video ramai).
- word      : satu kata besar per layar, muncul dengan pop.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .. import fonts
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


# posisi judul -> (pusat yang diinginkan, batas atas, batas bawah) dalam tinggi layar 0..1
TITLE_BANDS = {"center": (0.5, 0.24, 0.72), "upper": (0.3, 0.18, 0.6), "lower": (0.7, 0.4, 0.8)}
TITLE_HALF = 0.16  # judul headline 2-4 baris besar


def title_band(obstacles: list[Obstacle] | None, start: float, end: float, hook: HookSettings) -> float:
    """Pusat vertikal judul (0..1). Dengan `obstacles` (wajah), pilih pita bebas wajah dan catat judul sebagai
    penghalang agar subtitle menghindarinya."""
    preferred, lo, hi = TITLE_BANDS.get(hook.position, TITLE_BANDS["center"])
    if obstacles is None:
        return preferred
    c = choose_band(obstacles, start, end, preferred=preferred, half=TITLE_HALF, lo=lo, hi=hi)
    obstacles.append(Obstacle(start, end, c - TITLE_HALF, c + TITLE_HALF))
    return c


TITLE_OUT_MS = 220  # lama animasi keluar judul (zoom/shrink); pudar biasa 180 ms
TYPE_STEP_MS = 90   # jeda antar-kata untuk animasi masuk "type"


def title_animation(hook: HookSettings, x: int, y: int, dur_ms: int, scale: float) -> str:
    """Tag ASS posisi + animasi masuk/keluar judul (issue #68). Waktu \\t relatif terhadap awal judul."""
    pos = f"\\pos({x},{y})"
    fade_in = 60
    if hook.title_in == "slide":  # naik dari bawah
        tags, fade_in = f"\\move({x},{y + int(140 * scale)},{x},{y},0,260)", 140
    elif hook.title_in == "drop":  # jatuh dari atas lalu memantul sedikit
        tags = (f"\\move({x},{y - int(220 * scale)},{x},{y},0,220)"
                "\\t(220,290,\\fscx106\\fscy90)\\t(290,380,\\fscx100\\fscy100)")
        fade_in = 80
    elif hook.title_in == "zoom":  # membesar dari kecil
        tags, fade_in = pos + "\\fscx35\\fscy35\\t(0,280,0.5,\\fscx100\\fscy100)", 120
    elif hook.title_in == "fade":
        tags, fade_in = pos, 320
    elif hook.title_in == "type":  # per kata: lihat type_words
        tags, fade_in = pos, 0
    else:  # pop: "menghentak", jatuh dari besar ke ukuran normal bersamaan dengan efek suara hit
        tags = pos + ("\\fscx125\\fscy125\\t(0,130,0.6,\\fscx94\\fscy94)"
                      "\\t(130,230,\\fscx102\\fscy102)\\t(230,300,\\fscx100\\fscy100)")
    out_ms = 180
    a = max(dur_ms - TITLE_OUT_MS, 0)
    if hook.title_out == "zoom":
        tags += f"\\t({a},{dur_ms},1.6,\\fscx135\\fscy135)"
        out_ms = TITLE_OUT_MS
    elif hook.title_out == "shrink":
        tags += f"\\t({a},{dur_ms},0.6,\\fscx20\\fscy20)"
        out_ms = TITLE_OUT_MS
    elif hook.title_out == "none":
        out_ms = 0
    return f"{tags}\\fad({fade_in},{out_ms})"


def type_words(words: list[str], hook: HookSettings) -> list[str]:
    """Animasi masuk "type": kata ke-i tak terlihat sampai i*TYPE_STEP_MS (tetap memakan tempat, baris tidak
    bergeser). Alfa garis tepi dikembalikan ke nilai gaya (clean = bayangan transparan)."""
    a3 = "&H70&" if hook.style == "clean" else "&H00&"
    step = min(TYPE_STEP_MS, 900 // max(len(words), 1))
    out = []
    for i, w in enumerate(words):
        t = i * step
        out.append(f"{{\\1a&HFF&\\3a&HFF&\\4a&HFF&\\t({t},{t + 1},\\1a&H00&\\3a{a3}\\4a&H90&)}}{w}")
    return out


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
              breaks: list[float] | tuple = (), title_start: float = 0.0,
              obstacles: list[Obstacle] | None = None) -> Path:
        """Judul (hook_text) tampil mulai `title_start` selama hook.duration detik.

        obstacles: area wajah di layar. Jika diberikan, teks ditempatkan di pita yang bebas wajah.
        """
        scale = out_w / 1080  # ukuran relatif terhadap lebar (sama untuk 9:16, 1:1, 4:5)
        obstacles = list(obstacles) if obstacles is not None else None
        lines = [self._header(style, hook, out_w, out_h, scale)]
        if hook.enabled and hook_text.strip() and title_start < duration:
            t_len = min(hook.duration, duration - title_start)
            lines.append(self._title_event(hook_text, title_start, t_len, hook, out_w, out_h, scale, obstacles))
            if hook.hide_subtitles:  # seperti video acuan: saat judul tampil, tidak ada subtitle
                t0, t1 = title_start, title_start + t_len
                words = [w for w in words if w.end <= t0 or w.start >= t1]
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
        bold = fonts.ass_bold(style.font, style.bold)
        sub_font, hook_font = fonts.get(style.font).family, fonts.get(hook.font).family
        primary = ass_color(style.primary_color)
        outline = ass_color(style.outline_color)
        shadow_col = ass_color("#000000", 0x80)
        hook_size = int(fonts.title_size(hook.font, hook.font_size) * scale)
        # judul gaya headline: dibungkus ±85% lebar layar menjadi 2-4 baris besar
        title_lr = int(out_w * 0.075)
        fields = ("Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
                  "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
                  "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")
        sub = (f"Style: Sub,{sub_font},{size},{primary},{primary},{outline},{shadow_col},{bold},0,0,0,"
               f"100,100,0,0,1,{style.outline_width * scale:.1f},{style.shadow * scale:.1f},{align},"
               f"{margin_lr},{margin_lr},{margin_v},1")
        hook_style = (f"Style: Hook,{hook_font},{hook_size},{ass_color(hook.color)},"
                      f"{ass_color(hook.color)},{ass_color(hook.outline_color)},{ass_color('#000000', 0x90)},"
                      f"0,0,0,0,100,100,1,0,1,{10 * scale:.1f},{3 * scale:.1f},5,{title_lr},{title_lr},"
                      f"0,1")
        # kotak gelap untuk template "box" (BorderStyle 3: kotak di belakang tiap baris)
        pad = max(style.outline_width, 6.0) * 2.2 * scale
        box_col = ass_color("#000000", 0x50)
        box = (f"Style: SubBox,{sub_font},{size},{primary},{primary},{box_col},{box_col},{bold},0,0,0,"
               f"100,100,0,0,3,{pad:.1f},0,{align},{margin_lr},{margin_lr},{margin_v},1")
        # gaya judul "box": tiap baris di atas kotak berwarna (BorderStyle 3, warna kotak = OutlineColour)
        hook_box = (f"Style: HookBox,{hook_font},{hook_size},{ass_color(hook.color)},"
                    f"{ass_color(hook.color)},{ass_color(hook.box_color)},{ass_color(hook.box_color)},"
                    f"0,0,0,0,100,100,1,0,3,{18 * scale:.1f},0,5,{title_lr},{title_lr},0,1")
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
            box,
            hook_style,
            hook_box,
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ])

    # -- events ---------------------------------------------------------------

    def _title_event(self, text: str, start: float, duration: float, hook: HookSettings, out_w: int,
                     out_h: int, scale: float, obstacles: list[Obstacle] | None) -> str:
        """JUDUL besar di tengah (gaya video acuan): kapital putih, garis tepi tebal, muncul dengan pop."""
        if duration <= 0.05:
            return ""
        words = [escape(w) for w in text.split()]
        if hook.uppercase:
            words = [w.upper() for w in words]
        c = title_band(obstacles, start, start + duration, hook)
        x, y = out_w // 2, int(c * out_h)
        anim = title_animation(hook, x, y, int(duration * 1000), scale)
        t0, t1 = ass_time(start), ass_time(start + duration)
        style, extra, lines = "Hook", "", []
        if hook.style == "box":
            style = "HookBox"
        elif hook.style == "clean":
            # tanpa garis tepi tebal: garis tepi hitam transparan yang dikaburkan = bayangan lembut
            extra = f"\\3c&H000000&\\3a&H70&\\bord{9 * scale:.1f}\\blur{9 * scale:.1f}\\shad0"
        elif hook.style == "accent" and len(words) > 1:
            half = (len(words) + 1) // 2  # separuh akhir kata berwarna aksen
            words = words[:half] + [f"{{\\c{ass_color(hook.accent_color)}}}{words[half]}"] + words[half + 1:]
        elif hook.style == "dim":
            # seluruh layar digelapkan selama judul tampil (gambar ASS di lapisan bawah judul)
            rect = f"m 0 0 l {out_w} 0 {out_w} {out_h} 0 {out_h}"
            lines.append(f"Dialogue: 1,{t0},{t1},Hook,,0,0,0,,{{\\an7\\pos(0,0)\\bord0\\shad0\\1c&H000000&"
                         f"\\1a&H48&\\fad(120,180)\\p1}}{rect}")
        if hook.title_in == "type":
            words = type_words(words, hook)
        lines.append(f"Dialogue: 2,{t0},{t1},{style},,0,0,0,,{{\\an5{extra}{anim}}}{' '.join(words)}")
        return "\n".join(lines)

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
        per_phrase = 1 if style.template == "word" else max(1, style.words_per_line)
        phrases = group_phrases(words, per_phrase, breaks=breaks)
        sty = "SubBox" if style.template == "box" else "Sub"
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
                    elif j > i and style.template == "bounce":
                        # belum diucapkan: tak terlihat tetapi tetap memakan tempat (baris tidak bergeser)
                        parts.append(f"{{\\alpha&HFF&}}{word}{{\\r}}")
                    else:
                        parts.append(word)
                prefix = f"{{{pos}}}" if pos else ""
                events.append(
                    f"Dialogue: 0,{ass_time(w_start)},{ass_time(w_end)},{sty},,0,0,0,,{prefix}{' '.join(parts)}"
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
        if style.template == "bounce":
            # memantul: kecil -> lewat sedikit (118%) -> kembali, seperti pegas
            return (f"{{\\c{hl}\\fscx60\\fscy60\\t(0,110,0.7,\\fscx118\\fscy118)"
                    f"\\t(110,190,\\fscx96\\fscy96)\\t(190,250,\\fscx100\\fscy100)}}{word}{reset}")
        if style.template == "box":
            return f"{{\\c{hl}}}{word}{reset}"
        if style.template == "word":
            # satu kata besar (135%) yang muncul dengan pop
            return (f"{{\\fscx80\\fscy80\\t(0,90,0.7,\\fscx145\\fscy145)\\t(90,170,\\fscx135\\fscy135)}}"
                    f"{word}{reset}")
        return word
