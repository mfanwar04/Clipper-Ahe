"""Pengaturan aplikasi. Disimpan sebagai JSON di folder data lokal (tidak masuk Git)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


def default_data_dir() -> Path:
    """CLIPPER_DATA_DIR > lokasi pilihan pengguna (lokasi-data.json, issue #88) > <folder app>/data."""
    from .datalocation import resolve

    return resolve()


class TranscriptionSettings(BaseModel):
    engine: Literal["local", "openai", "groq"] = "local"
    local_model: str = "large-v3-turbo"
    # "auto" = pakai GPU jika ada, kalau tidak CPU
    device: Literal["auto", "cuda", "cpu"] = "auto"
    # mode hitung Whisper; "auto" = pilihan bawaan app. Ganti jika GPU bermasalah (lihat tes-gpu.bat)
    compute_type: Literal["auto", "int8_float16", "int8", "float16", "float32"] = "auto"
    openai_model: str = "whisper-1"
    groq_model: str = "whisper-large-v3-turbo"
    # kosong = deteksi otomatis (id/en)
    language: str = ""
    # koreksi kata hasil transkripsi (cocok persis, huruf besar/kecil dibedakan).
    # Untuk nama brand yang sering salah dengar.
    # Penulisan resmi "Ahe" (A besar, h dan e kecil; Buku Hebat - Panduan Merek Ahe). "AHE" dari transkrip
    # lama ikut dibetulkan saat render.
    replacements: dict[str, str] = Field(default_factory=lambda: {
        "AAH": "Ahe", "AH": "Ahe", "AHI": "Ahe", "AE": "Ahe", "AHE": "Ahe", "AhE": "Ahe", "Ahi": "Ahe",
    })


class LLMSettings(BaseModel):
    provider: Literal["anthropic", "openai", "gemini"] = "anthropic"
    anthropic_model: str = "claude-opus-5-5"
    openai_model: str = "gpt-5"
    gemini_model: str = "gemini-3.5-flash-lite"  # gemini-2.5-flash: 404 untuk kunci API baru (Des 2026)


# Pilihan model di Pengaturan > AI (nama model, keterangan id, keterangan en). Model lain tetap bisa
# diketik lewat "Lainnya". Tarif tiap model diambil dari usage.PRICES (+ harga yang diubah pengguna).
LLM_MODELS: dict[str, list[tuple[str, str, str]]] = {
    "anthropic": [
        ("claude-opus-5-5", "Claude Opus 5.5 (terbaik, bawaan)", "Claude Opus 5.5 (best, default)"),
        ("claude-sonnet-5-5", "Claude Sonnet 5.5 (lebih murah)", "Claude Sonnet 5.5 (cheaper)"),
        ("claude-haiku-5-5", "Claude Haiku 5.5 (paling murah)", "Claude Haiku 5.5 (cheapest)"),
    ],
    "openai": [
        ("gpt-5", "GPT-5 (bawaan)", "GPT-5 (default)"),
        ("gpt-5-mini", "GPT-5 mini (lebih murah)", "GPT-5 mini (cheaper)"),
        ("gpt-5-nano", "GPT-5 nano (paling murah)", "GPT-5 nano (cheapest)"),
    ],
    "gemini": [
        ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite (bawaan)", "Gemini 3.5 Flash-Lite (default)"),
        ("gemini-2.5-pro", "Gemini 2.5 Pro", "Gemini 2.5 Pro"),
    ],
}


class ApiKeys(BaseModel):
    anthropic: str = ""
    openai: str = ""
    gemini: str = ""
    groq: str = ""


DEFAULT_CRITERIA = """\
Kamu adalah editor video pendek profesional untuk TikTok, Instagram Reels, dan YouTube Shorts.
Pilih bagian dari transkrip yang paling berpotensi viral. Kriteria klip yang bagus:
- Bisa berdiri sendiri: penonton paham tanpa menonton video lengkapnya.
- Hook kuat di 3 detik pertama (pernyataan berani, pertanyaan, angka mengejutkan, konflik).
- Punya isi yang jelas: insight, tips praktis, cerita, punchline, atau opini kuat.
- Diakhiri di titik yang tuntas (bukan terpotong di tengah pemikiran).
- Hindari bagian basa-basi, perkenalan, iklan, atau penutup.
"""


class SelectionSettings(BaseModel):
    max_clips: int = 10
    min_duration: float = 30.0
    max_duration: float = 90.0
    criteria_prompt: str = DEFAULT_CRITERIA
    # bahasa metadata (judul/caption/hashtag): auto | id | en
    metadata_language: Literal["auto", "id", "en"] = "auto"


class ReframeSettings(BaseModel):
    # layout untuk video berisi 2 orang:
    #   auto   = satu orang di layar saat bicara panjang, atas-bawah saat saling sahut (seperti video acuan)
    #   switch = selalu satu orang (gantian), stack = selalu atas-bawah
    two_person_layout: Literal["auto", "switch", "stack"] = "auto"
    # jeda minimal sebelum kamera boleh pindah pembicara (detik)
    min_shot_seconds: float = 1.5
    # pilih pembicara dari suara (diarisasi) bila tersedia; jika mati/gagal, pakai gerak mulut
    use_voice: bool = True
    # sampel analisis wajah per detik
    analysis_fps: float = 5.0
    # jika tidak ada wajah: crop tengah atau blur background
    no_face_fallback: Literal["center", "blur"] = "blur"


class SubtitleStyle(BaseModel):
    enabled: bool = True
    template: Literal["karaoke", "pop", "highlight", "minimal", "slide", "bounce", "box", "word"] = "pop"
    # mesin: ass = cepat, tanpa instalasi; remotion = motion graphics (pegas, pil bersudut bulat), butuh
    # Node.js + Remotion (dipasang dari Pengaturan), render subtitle ±6x lebih lambat
    engine: Literal["ass", "remotion"] = "ass"
    # gaya untuk mesin remotion (lihat remotion/src/Captions.tsx)
    motion_template: Literal["pill", "spring", "sweep", "bigword", "underline", "card"] = "pill"
    font: str = "Poppins"
    bold: bool = True
    font_size: int = 96  # pada lebar output 1080
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FFD400"
    outline_color: str = "#000000"
    outline_width: float = 6.0
    shadow: float = 0.0
    position: Literal["bottom", "middle", "center", "top"] = "middle"
    margin_v: int = 0  # 0 = otomatis
    words_per_line: int = 3
    uppercase: bool = True


class HookSettings(BaseModel):
    # TEASER: montase 1-3 potongan pendek dari LUAR rentang klip, diputar sebelum klip.
    # Tidak ada kalimat yang terdengar dua kali (pelajaran dari video acuan).
    spoken: bool = True
    # teaser hanya dipakai jika skor "juri dingin" (1-10) minimal segini
    min_score: int = 5
    # setiap klip tetap diberi teaser terbaik yang ada walau skor juri di bawah min_score
    always_teaser: bool = True
    max_pieces: int = 3
    # zoom pelan (push-in) selama teaser: 1.12 = membesar sampai 112% (1.0 = mati)
    punch_in: float = 1.12
    # perpindahan dari teaser ke klip: flash = kilatan putih, dip = memudar lewat putih, cut = langsung;
    # dengan xfade FFmpeg (render.XFADE, issue #68): black = gelap sesaat, zoom, slide = geser,
    # circle = lingkaran membuka, blur = kabur
    transition: Literal["dip", "flash", "cut", "black", "zoom", "slide", "circle", "blur"] = "flash"
    # lama transisi (detik); untuk flash: putih penuh sesaat lalu memudar
    flash_duration: float = 0.3
    # efek suara buatan app: whoosh di kilatan, hit saat judul muncul, swish antar-potongan teaser
    sfx: bool = True
    sfx_volume: float = 1.0  # 0 = mati, 1 = normal, 1.5 = lebih keras
    # set efek suara (sfx.py, issue #70): classic = sejak awal, soft = lembut, punchy = tegas,
    # digital = elektronik/glitch, cinematic = riser panjang + dentuman besar
    sfx_set: Literal["classic", "soft", "punchy", "digital", "cinematic"] = "classic"
    # JUDUL besar di tengah layar, muncul tepat setelah teaser (atau di awal jika tanpa teaser)
    enabled: bool = True
    duration: float = 2.6
    # sembunyikan subtitle selama judul tampil (agar tidak bertumpuk)
    hide_subtitles: bool = True
    # gaya headline: huruf kapital tebal-sempit (Anton) yang memenuhi ±85% lebar layar
    font: str = "Anton"
    font_size: int = 165  # pada lebar output 1080
    color: str = "#FFFFFF"
    outline_color: str = "#851a87"  # Ungu Ahe (Buku Hebat - Panduan Merek Ahe, hal. 15)
    # gaya judul (subtitles/ass.py AssEngine._title_event):
    #   headline = huruf besar bergaris tepi tebal (video acuan), box = tiap baris di atas kotak warna,
    #   dim = layar digelapkan selama judul tampil, accent = separuh akhir kata berwarna aksen,
    #   clean = tanpa garis tepi tebal, bayangan lembut
    style: Literal["headline", "box", "dim", "accent", "clean"] = "headline"
    # posisi judul (tetap bergeser menjauhi wajah)
    position: Literal["center", "upper", "lower"] = "center"
    uppercase: bool = True
    # animasi judul (issue #68): masuk pop = menghentak (video acuan), slide = naik dari bawah, zoom = membesar
    # dari kecil, type = muncul per kata, drop = jatuh dari atas, fade = memudar; keluar fade/zoom/shrink/none
    title_in: Literal["pop", "slide", "zoom", "type", "drop", "fade"] = "pop"
    title_out: Literal["fade", "zoom", "shrink", "none"] = "fade"
    box_color: str = "#851a87"     # warna kotak untuk gaya box (Ungu Ahe)
    accent_color: str = "#ef851a"  # warna aksen untuk gaya accent (Oranye Ahe)


class WatermarkSettings(BaseModel):
    enabled: bool = False
    image_path: str = ""
    position: Literal["top-left", "top-right", "bottom-left", "bottom-right"] = "top-right"
    opacity: float = 0.8
    scale: float = 0.18  # lebar logo relatif terhadap lebar video
    margin: int = 40


class ExportSettings(BaseModel):
    aspect: Literal["9:16", "1:1", "4:5"] = "9:16"
    resolution: Literal["720p", "1080p", "2k", "4k"] = "1080p"
    fps: Literal["source", "24", "25", "30", "50", "60"] = "30"
    bitrate: Literal["low", "recommended", "high", "custom"] = "recommended"
    custom_bitrate_mbps: float = 10.0
    codec: Literal["h264", "hevc"] = "h264"
    # auto = NVENC jika tersedia
    encoder: Literal["auto", "gpu", "cpu"] = "auto"
    # kerasnya suara klip (LUFS) seperti standar TikTok/Reels/Shorts; 0 = ikut video sumber
    loudness_target: float = -14.0
    # versi render yang disimpan per klip (render ulang = versi baru); yang tertua dibuang, kecuali yang dipakai
    max_versions: int = Field(default=5, ge=1, le=20)


class MusicSettings(BaseModel):
    # musik latar (issue #111, clipper/music.py): lagu bawaan CC0 + lagu yang diimpor ke data/music/
    enabled: bool = False
    volume: int = Field(default=30, ge=0, le=100)  # 0-100: kerasnya musik relatif terhadap suara orang
    ducking: bool = True                           # musik mengecil otomatis saat ada suara orang
    start: Literal["all", "main"] = "all"          # all = sejak teaser; main = mulai di klip utama
    # lagu yang ikut bergiliran (id "bawaan:<nama>" / "saya:<file>"); kosong = semua lagu di pustaka
    tracks: list[str] = Field(default_factory=list)


class BrandSettings(BaseModel):
    # Profil brand (Pengaturan > Profil brand). Nama + keterangan masuk ke prompt AI untuk ejaan dan
    # mengenali sebutan brand, BUKAN untuk menyisipkan promosi. Kosongkan nama = tanpa brand di prompt.
    name: str = "Ahe"  # penulisan resmi (Buku Hebat - Panduan Merek Ahe): A besar, h dan e kecil
    description: str = "lembaga bimbingan belajar (bimbel)"
    # selalu ditambahkan ke hashtag setiap klip baru (tanpa dobel)
    hashtags: list[str] = Field(default_factory=list)


class UiSettings(BaseModel):
    # bahasa tampilan web app; "auto" = ikut bahasa Windows (dibaca browser). CLI tetap bahasa Indonesia.
    language: Literal["auto", "id", "en"] = "auto"


class NotifySettings(BaseModel):
    # notifikasi Windows (pop-up) dan bunyi saat pekerjaan antrian selesai atau gagal (clipper/notify.py)
    popup: bool = True
    sound: bool = True


class UsageSettings(BaseModel):
    # harga yang diubah pengguna (USD): {"model": {"input": per 1 jt token, "output": ...} atau {"minute": ...}}.
    # Hanya perubahan; harga bawaan ada di clipper/usage.py PRICES dan ikut diperbarui lewat update.
    prices: dict[str, dict[str, float]] = Field(default_factory=dict)


class UpdateSettings(BaseModel):
    # update satu klik (clipper/updater.py): "stable" = rilis biasa (tim), "beta" = juga pre-release (pemilik)
    channel: Literal["stable", "beta"] = "stable"
    auto_check: bool = True  # periksa rilis baru di GitHub tiap app dibuka (jeda minimum 10 menit, #42)


SETTINGS_VERSION = 2


class Preset(BaseModel):
    """Preset gaya video buatan pengguna (issue #72): nilai tampilan judul/animasi/efek suara + subtitle.
    Logika (preset bawaan, terapkan, per proyek) di clipper/presets.py."""
    name: str
    hook: dict = Field(default_factory=dict)
    subtitle: dict = Field(default_factory=dict)


class Settings(BaseModel):
    version: int = SETTINGS_VERSION
    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    api_keys: ApiKeys = Field(default_factory=ApiKeys)
    selection: SelectionSettings = Field(default_factory=SelectionSettings)
    reframe: ReframeSettings = Field(default_factory=ReframeSettings)
    subtitle: SubtitleStyle = Field(default_factory=SubtitleStyle)
    hook: HookSettings = Field(default_factory=HookSettings)
    watermark: WatermarkSettings = Field(default_factory=WatermarkSettings)
    export: ExportSettings = Field(default_factory=ExportSettings)
    music: MusicSettings = Field(default_factory=MusicSettings)
    brand: BrandSettings = Field(default_factory=BrandSettings)
    ui:UiSettings = Field(default_factory=UiSettings)
    notify: NotifySettings = Field(default_factory=NotifySettings)
    usage: UsageSettings = Field(default_factory=UsageSettings)
    update: UpdateSettings = Field(default_factory=UpdateSettings)
    presets: list[Preset] = Field(default_factory=list)

    @classmethod
    def load(cls, data_dir: Path | None = None) -> "Settings":
        path = (data_dir or default_data_dir()) / "settings.json"
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("version") != SETTINGS_VERSION:
            # berkas lama menyimpan SEMUA nilai bawaan lama; hanya API key dan pilihan AI yang dipertahankan
            raw = {k: raw[k] for k in ("api_keys", "llm") if k in raw}
        return cls.model_validate(raw)

    def save(self, data_dir: Path | None = None) -> Path:
        d = data_dir or default_data_dir()
        d.mkdir(parents=True, exist_ok=True)
        path = d / "settings.json"
        # hanya nilai yang diubah pengguna yang disimpan, agar perbaikan default ikut berlaku
        data = self.model_dump(exclude_defaults=True)
        data["version"] = SETTINGS_VERSION
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def api_key(self, name: str) -> str:
        """Kunci dari pengaturan, atau dari variabel lingkungan sebagai cadangan."""
        value = getattr(self.api_keys, name, "")
        if value:
            return value
        env = {
            "anthropic": "ANTHROPIC_API_KEY",
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "groq": "GROQ_API_KEY",
        }[name]
        return os.environ.get(env, "")
