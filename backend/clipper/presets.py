"""Preset gaya video (issue #72, bagian terakhir #40).

Preset = nilai tampilan judul, animasi, transisi, efek suara (bagian dari HookSettings) + subtitle.
- Bawaan (id "bawaan:<kunci>"): tidak menyentuh warna, jadi warna brand tetap; hanya bidang yang disebut.
- Buatan pengguna (id "saya:<nama>", disimpan di Settings.presets): potret lengkap pengaturan tampilan.
Terapkan = salin ke pengaturan umum. Per proyek = ProjectInfo.preset; render proyek itu memakai pengaturan
umum yang ditimpa preset (`effective`). Preset yang sudah dihapus = kembali ke pengaturan umum + catatan.
"""
from __future__ import annotations

from .config import HookSettings, Preset, Settings, SubtitleStyle

# bidang HookSettings yang termasuk "tampilan" (sisanya: teaser/AI, tidak diubah preset)
HOOK_LOOK = ("style", "position", "uppercase", "font", "font_size", "color", "outline_color", "box_color",
             "accent_color", "duration", "hide_subtitles", "title_in", "title_out", "transition",
             "flash_duration", "punch_in", "sfx", "sfx_volume", "sfx_set")
BUILTIN_PREFIX, USER_PREFIX = "bawaan:", "saya:"

# (nama Indonesia, nama Inggris, keterangan id, keterangan en, hook, subtitle)
BUILTIN: dict[str, tuple[str, str, str, str, dict, dict]] = {
    "klasik": ("Ahe Klasik", "Ahe Classic",
               "Gaya bawaan: judul headline, kilatan putih, efek suara klasik.",
               "The default look: headline title, white flash, classic sounds.",
               {"style": "headline", "font": "Anton", "font_size": 165, "position": "center", "uppercase": True,
                "title_in": "pop", "title_out": "fade", "transition": "flash", "flash_duration": 0.3,
                "punch_in": 1.12, "sfx": True, "sfx_set": "classic"},
               {"template": "pop", "position": "middle", "uppercase": True, "words_per_line": 3}),
    "tenang": ("Edukasi tenang", "Calm education",
               "Judul bersih huruf biasa, memudar, efek suara lembut, subtitle minimal.",
               "Clean mixed-case title, fades, soft sounds, minimal subtitles.",
               {"style": "clean", "font": "Poppins ExtraBold", "font_size": 130, "position": "center",
                "uppercase": False, "title_in": "fade", "title_out": "fade", "transition": "dip",
                "flash_duration": 0.4, "punch_in": 1.05, "sfx": True, "sfx_set": "soft"},
               {"template": "minimal", "position": "bottom", "uppercase": False, "words_per_line": 4}),
    "energik": ("Energik", "Energetic",
                "Judul kotak warna yang jatuh, transisi zoom, efek suara tegas, subtitle per kata.",
                "Dropping colour-box title, zoom transition, punchy sounds, word-by-word subtitles.",
                {"style": "box", "font": "Anton", "font_size": 160, "position": "center", "uppercase": True,
                 "title_in": "drop", "title_out": "zoom", "transition": "zoom", "flash_duration": 0.25,
                 "punch_in": 1.18, "sfx": True, "sfx_set": "punchy"},
                {"template": "bounce", "position": "middle", "uppercase": True, "words_per_line": 3}),
    "sinematik": ("Sinematik", "Cinematic",
                  "Layar digelapkan, judul membesar, gelap sesaat, efek suara sinematik.",
                  "Darkened screen, zooming title, dip to black, cinematic sounds.",
                  {"style": "dim", "font": "Bebas Neue", "font_size": 180, "position": "center",
                   "uppercase": True, "title_in": "zoom", "title_out": "fade", "transition": "black",
                   "flash_duration": 0.5, "punch_in": 1.08, "sfx": True, "sfx_set": "cinematic"},
                  {"template": "box", "position": "bottom", "uppercase": False, "words_per_line": 4}),
    "digital": ("Digital", "Digital",
                "Judul dua warna muncul per kata, transisi geser, efek suara digital, satu kata besar.",
                "Two-colour title typed in, slide transition, digital sounds, one big word.",
                {"style": "accent", "font": "Poppins Black", "font_size": 140, "position": "center",
                 "uppercase": True, "title_in": "type", "title_out": "shrink", "transition": "slide",
                 "flash_duration": 0.3, "punch_in": 1.12, "sfx": True, "sfx_set": "digital"},
                {"template": "word", "position": "middle", "uppercase": True, "words_per_line": 1}),
}


def snapshot(settings: Settings, name: str) -> Preset:
    """Pengaturan tampilan sekarang sebagai preset pengguna."""
    return Preset(name=name, hook=settings.hook.model_dump(include=set(HOOK_LOOK)),
                  subtitle=settings.subtitle.model_dump())


def listing(settings: Settings, lang: str = "id") -> list[dict]:
    out = []
    for key, (n_id, n_en, d_id, d_en, hook, sub) in BUILTIN.items():
        out.append({"id": BUILTIN_PREFIX + key, "name": n_id if lang == "id" else n_en,
                    "description": d_id if lang == "id" else d_en, "builtin": True, "hook": hook, "subtitle": sub})
    for p in settings.presets:
        out.append({"id": USER_PREFIX + p.name, "name": p.name, "description": "", "builtin": False,
                    "hook": p.hook, "subtitle": p.subtitle})
    return out


def find(settings: Settings, preset_id: str) -> dict | None:
    return next((p for p in listing(settings) if p["id"] == preset_id), None)


def apply(settings: Settings, preset: dict) -> Settings:
    """Salinan pengaturan dengan nilai preset (bidang yang tidak dikenal/tidak valid diabaikan)."""
    hook = {k: v for k, v in preset.get("hook", {}).items() if k in HOOK_LOOK}
    sub = {k: v for k, v in preset.get("subtitle", {}).items() if k in SubtitleStyle.model_fields}
    out = settings.model_copy(deep=True)
    out.hook = _merge(HookSettings, out.hook, hook)
    out.subtitle = _merge(SubtitleStyle, out.subtitle, sub)
    return out


def _merge(model, current, values: dict):
    merged = current.model_dump()
    for k, v in values.items():  # satu per satu: nilai rusak (preset lama) tidak menggagalkan yang lain
        try:
            model.model_validate({**merged, k: v})
            merged[k] = v
        except ValueError:
            continue
    return model.model_validate(merged)


def active_id(settings: Settings) -> str:
    """Preset yang nilainya sama persis dengan pengaturan umum sekarang ("" bila tidak ada)."""
    for p in listing(settings):
        if apply(settings, p).model_dump() == settings.model_dump():
            return p["id"]
    return ""


def effective(settings: Settings, preset_id: str) -> tuple[Settings, str]:
    """Pengaturan untuk render proyek dengan preset `preset_id` ("" = pengaturan umum). Kembalikan juga catatan
    bila preset itu sudah tidak ada."""
    if not preset_id:
        return settings, ""
    p = find(settings, preset_id)
    if p is None:
        name = preset_id.split(":", 1)[-1]
        return settings, f"Preset \"{name}\" sudah tidak ada; render memakai pengaturan umum."
    return apply(settings, p), ""


def save_user(settings: Settings, name: str) -> Settings:
    name = " ".join(name.split())[:40]
    if not name:
        raise ValueError("Nama preset kosong.")
    out = settings.model_copy(deep=True)
    out.presets = [p for p in out.presets if p.name.lower() != name.lower()] + [snapshot(settings, name)]
    return out


def delete_user(settings: Settings, preset_id: str) -> Settings:
    out = settings.model_copy(deep=True)
    name = preset_id.removeprefix(USER_PREFIX)
    out.presets = [p for p in out.presets if p.name != name]
    return out
