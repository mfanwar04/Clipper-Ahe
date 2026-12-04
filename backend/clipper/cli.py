"""Antarmuka baris perintah untuk menguji pipeline (UI web menyusul di tahap 2)."""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from .config import Settings
from .select.sentences import fmt_time, parse_time


from .progress import ConsoleProgress, Overall, fmt_dur, waiting

# satu baris progres untuk semua langkah: persen, berjalan, sisa, jam selesai (diperbarui tiap detik)
_progress = ConsoleProgress()


def _render_all(project, clips, settings, name=None) -> None:
    """Render beberapa klip dengan progres total (ditimbang durasi klip + teaser)."""
    weights = [(c.end - c.start) + sum(b - a for a, b in (c.teaser or [])) for c in clips]
    total = Overall(weights, "Klip")
    for i, clip in enumerate(clips):
        print(f" {total.header(i, clip.id)}")
        out = project.render(clip, settings, _progress, name=name(clip) if name else None)
        total.finish(i)
        print(f"   {clip.id} -> {out}")
    print(f" {total.summary()}")


def _select_with_progress(project, settings, hint, time_range):
    minutes = max(project.info.duration / 60, 1.0)
    with waiting(_progress, "Memilih klip + teaser (AI)", "select_s_per_video_min", minutes, 3.0):
        return project.select(settings, hint, time_range)


def _range(text: str) -> tuple[float, float]:
    a, _, b = text.replace(" ", "").partition("-")
    if not b:
        raise argparse.ArgumentTypeError("Format rentang: 12:30-13:45")
    return parse_time(a), parse_time(b)


def cmd_check(_: argparse.Namespace) -> None:
    from .media import encoder_available, ffmpeg_bin

    print("FFmpeg     :", ffmpeg_bin())
    for enc in ("h264_nvenc", "hevc_nvenc"):
        print(f"{enc:11}:", "OK" if encoder_available(enc) else "tidak tersedia")
    try:
        import ctranslate2

        print("GPU CUDA   :", ctranslate2.get_cuda_device_count(), "perangkat")
    except Exception as exc:  # noqa: BLE001
        print("GPU CUDA   : tidak terdeteksi", exc)


def cmd_scan(args: argparse.Namespace) -> None:
    """Scan sistem + benchmark (sama dengan Pengaturan > Laptop ini di web app)."""
    from . import sysbench

    print("Scan sistem + benchmark: 2-5 menit (unduhan model pertama bisa lebih lama).\n")
    r = sysbench.benchmark(_progress, do_apply=args.apply)
    i = r["scan"]
    gpus = ", ".join(f"{g['name']}" + (f" {g['vram_gb']} GB" if g.get("vram_gb") else "") for g in i["gpus"]) or "-"
    print(f"\nWindows    : {i['os']['name']} {i['os']['release']} ({'64-bit' if i['os']['bits64'] else '32-bit'})")
    print(f"CPU        : {i['cpu']['name']} ({i['cpu']['threads']} thread)")
    print(f"RAM        : {i['ram']['total_gb']} GB (kosong {i['ram']['free_gb']} GB)")
    print(f"GPU        : {gpus} | CUDA {i['cuda_devices']} perangkat")
    d = i["disk"]
    print(f"Disk       : kosong {d['free_gb']} dari {d['total_gb']} GB, tulis {d['write_mb_s'] or '?'} MB/dtk")
    print(f"FFmpeg     : {i['ffmpeg']['version'] or 'TIDAK ADA'} | NVENC H.264 "
          f"{'OK' if i['ffmpeg']['nvenc_h264'] else 'tidak'}")
    print(f"Audio uji  : {r['sample'] or '-'}")
    for t in r["whisper"]:
        res = f"{t['speed']}x kecepatan putar audio" if t["ok"] else f"GAGAL ({t['error']})"
        print(f"Transkripsi: {t['model']} {t['device']}/{t['compute']}: {res}")
    for t in r["render"]:
        res = f"{t['seconds']} dtk untuk {sysbench.RENDER_SECONDS} dtk video" if t["ok"] else f"GAGAL ({t['error']})"
        print(f"Render     : {t['encoder']}: {res}")
    print("\nPilihan    :", json.dumps(r["recommended"]))
    if args.apply:
        print("Diterapkan :", ", ".join(f"{c['section']}.{c['key']} = {c['recommended']}" for c in r["applied"])
              or "pengaturan sudah sesuai")
    else:
        print("Belum diterapkan. Jalankan dengan --apply, atau tekan 'Pakai saran ini' di web app.")
    for code in r["issues"]:
        print(" PERHATIAN:", sysbench.ISSUE_TEXT.get(code, code))


BENCH_CONFIGS = [
    ("cuda", "int8_float16"),
    ("cuda", "int8"),
    ("cuda", "float32"),
    ("cpu", "int8"),
]


def cmd_bench_one(args: argparse.Namespace) -> None:
    """Dijalankan sebagai proses terpisah oleh `bench` agar macet bisa dibatalkan."""
    import json

    from .transcribe.local import _load_model, load_wav_16k

    audio = load_wav_16k(Path(args.wav))
    t0 = time.time()
    model, label = _load_model(args.model, args.device, args.compute)
    load_s = time.time() - t0
    t0 = time.time()
    segs, info = model.transcribe(audio, language=args.language or None, beam_size=5,
                                  word_timestamps=True, vad_filter=True,
                                  condition_on_previous_text=False)
    texts = [s.text.strip() for s in segs]
    print("RESULT " + json.dumps({
        "label": label, "load_s": round(load_s, 1), "run_s": round(time.time() - t0, 1),
        "audio_s": round(len(audio) / 16000, 1), "segments": len(texts),
        "language": info.language, "sample": " ".join(texts)[:140]}, ensure_ascii=False))


def cmd_transcribe_test(args: argparse.Namespace) -> None:
    """Transkripsi penuh dengan keluaran detail, untuk mencari bagian audio yang membuat macet."""
    from .config import default_data_dir
    from .media import extract_audio
    from .transcribe.local import _load_model, iterate_with_heartbeat, load_wav_16k

    settings = Settings.load()
    data = default_data_dir()
    if args.video:
        src = Path(args.video.strip('"'))
    else:
        projects = sorted((data / "projects").glob("*/project.json"))
        if not projects:
            raise SystemExit("Belum ada video. Beri path video.")
        src = next(projects[-1].parent.glob("source.*"))
    data.mkdir(parents=True, exist_ok=True)
    log_path = data / "transcribe-test.log"
    log = open(log_path, "w", encoding="utf-8")

    def echo(line: str) -> None:
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    echo(f"Video: {src.name}")
    wav = extract_audio(src, data / "transcribe-test.wav")
    audio = load_wav_16k(wav)
    offset = max(args.start, 0)
    audio = audio[int(offset * 16000):]
    total = len(audio) / 16000
    echo(f"Audio: {fmt_time(total)} (mulai dari menit {fmt_time(offset)})")
    cfg = settings.transcription
    t0 = time.time()
    model, label = _load_model(cfg.local_model, cfg.device, cfg.compute_type)
    echo(f"Model dimuat di {label} ({time.time() - t0:.0f} dtk)\n")
    segs, info = model.transcribe(audio, language=cfg.language or None, beam_size=5,
                                  word_timestamps=True, vad_filter=not args.no_vad,
                                  condition_on_previous_text=False)
    count = sum(1 for _ in iterate_with_heartbeat(segs, total, echo))
    echo(f"\nSELESAI: {count} segmen dalam {time.time() - t0:.0f} dtk. Log: {log_path}")


def cmd_bench(args: argparse.Namespace) -> None:
    """Tes kecepatan Whisper: tiap mode hitung dijalankan terpisah dengan batas waktu."""
    import json
    import subprocess

    from .config import default_data_dir
    from .media import extract_audio

    settings = Settings.load()
    projects = sorted((default_data_dir() / "projects").glob("*/project.json"))
    if args.video:
        src = Path(args.video.strip('"'))
    elif projects:
        proj = projects[-1].parent
        src = next(proj.glob("source.*"))
    else:
        raise SystemExit("Belum ada video. Jalankan proses-video.bat dulu, atau beri path video.")
    wav = default_data_dir() / "bench.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    print(f"Video uji: {src.name}")
    from .media import ffmpeg_bin, run as run_cmd

    run_cmd([ffmpeg_bin(), "-y", "-v", "error", "-i", str(src), "-t", str(args.seconds), "-vn",
             "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
    print(f"Audio uji: {args.seconds} detik pertama. Batas waktu per mode: {args.timeout} detik.\n")
    for device, compute in BENCH_CONFIGS:
        print(f"== {device} / {compute} ==", flush=True)
        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "clipper", "bench-one", str(wav), "--device", device,
                 "--compute", compute, "--model", settings.transcription.local_model],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=args.timeout)
        except subprocess.TimeoutExpired:
            print(f"   MACET (tidak selesai dalam {args.timeout} detik)\n")
            continue
        line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), None)
        if proc.returncode != 0 or not line:
            err = (proc.stderr.strip().splitlines() or ["(tanpa pesan)"])[-1]
            print(f"   GAGAL: {err[:150]}\n")
            continue
        r = json.loads(line[7:])
        speed = r["audio_s"] / r["run_s"] if r["run_s"] else 0
        print(f"   OK  muat model {r['load_s']} dtk, transkripsi {r['run_s']} dtk "
              f"({speed:.1f}x lebih cepat dari durasi audio), {r['segments']} segmen, "
              f"bahasa {r['language']}")
        print(f"   Contoh teks: {r['sample']}\n")


def cmd_update_ytdlp(_: argparse.Namespace) -> None:
    """Perbarui yt-dlp ke versi terbaru (sering perlu karena YouTube sering berubah)."""
    from .ytdlp import YtdlpError, installed_version, update

    print(f"Versi sekarang: {installed_version() or '(belum terpasang)'}")
    try:
        r = update(_progress)
    except YtdlpError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        _progress.done()
    print(f"Versi setelah diperbarui: {r['after']}" + ("" if r["updated"] else "  (sudah yang terbaru)"))


def cmd_set_key(args: argparse.Namespace) -> None:
    settings = Settings.load()
    key = args.key or input(f"Tempel API key {args.provider}: ").strip()
    setattr(settings.api_keys, args.provider, key)
    if args.provider in ("anthropic", "openai", "gemini") and key:
        settings.llm.provider = args.provider
    path = settings.save()
    print(f"API key {args.provider} disimpan di {path}")
    if args.provider != "groq":
        print(f"Provider AI pemilih klip sekarang: {settings.llm.provider}")


def cmd_run(args: argparse.Namespace) -> None:
    from .pipeline import Project

    settings = Settings.load()
    if args.provider:
        settings.llm.provider = args.provider
    if args.engine:
        settings.transcription.engine = args.engine

    print("1) Menyiapkan proyek")
    project = Project.create(args.input, args.name or "", progress=_progress)
    print("   Proyek:", project.info.id, f"({fmt_time(project.info.duration)})")

    print("2) Transkripsi")
    t0 = time.time()
    transcript = project.transcribe(settings, _progress)
    _progress.done()
    print(f"   Bahasa: {transcript.language}, {len(transcript.segments)} segmen, "
          f"{fmt_dur(time.time() - t0)}")

    print("3) Memilih klip")
    if args.manual:
        clips = [project.add_manual(settings, *r) for r in args.manual]
    else:
        clips = _select_with_progress(project, settings, args.hint or "", args.range)
    _print_clips(clips)
    if not clips:
        _no_clips_help(project, settings)
        return

    if args.no_render:
        return
    print("4) Render")
    _render_all(project, clips[: args.limit or None], settings)
    print(f"\nSelesai. Klip tersimpan di: {project.clips_dir}")
    if sys.platform == "win32":
        import os

        os.startfile(project.clips_dir)  # buka folder hasil di Explorer


def _latest_project():
    from .config import default_data_dir
    from .pipeline import Project

    found = sorted((default_data_dir() / "projects").glob("*/project.json"))
    if not found:
        raise SystemExit("Belum ada proyek. Jalankan proses-video.bat dulu.")
    return Project.open(found[-1].parent.name)


def _clip_files(project_dir) -> list:
    return sorted((project_dir / "clips").glob("*.reframe.json"))


def _pick_project(name: str | None = None):
    """Pilih proyek: --project (nama/sebagian nama) atau menu bernomor. Enter = proyek terbaru yang punya klip."""
    from .config import default_data_dir
    from .pipeline import Project

    root = default_data_dir() / "projects"
    dirs = sorted(p.parent for p in root.glob("*/project.json"))
    if not dirs:
        raise SystemExit("Belum ada proyek. Jalankan proses-video.bat dulu.")
    if name:
        hits = [d for d in dirs if d.name == name] or [d for d in dirs if name.lower() in d.name.lower()]
        if len(hits) != 1:
            raise SystemExit(f"Nama proyek '{name}' " + ("tidak ditemukan." if not hits else
                             "cocok dengan lebih dari satu proyek:\n  " + "\n  ".join(d.name for d in hits)))
        return Project.open(hits[0].name)
    with_clips = [d for d in dirs if _clip_files(d)]
    default = with_clips[-1] if with_clips else dirs[-1]
    if len(dirs) == 1 or not sys.stdin.isatty():
        return Project.open(default.name)
    print("Pilih proyek:")
    for i, d in enumerate(dirs, 1):
        two = sum("ya" in _layout_summary(f).rsplit("2 orang:", 1)[-1] for f in _clip_files(d))
        print(f"  {i}. {d.name}  ({len(_clip_files(d))} klip, {two} klip 2 orang)")
    ans = input(f"Nomor proyek (Enter = {dirs.index(default) + 1}): ").strip().strip('"')
    if not ans:
        return Project.open(default.name)
    if not ans.isdigit() or not 1 <= int(ans) <= len(dirs):
        raise SystemExit(f"Pilihan tidak valid: {ans}")
    return Project.open(dirs[int(ans) - 1].name)


def _no_clips_help(project, settings) -> None:
    sel = settings.selection
    dur = project.info.duration
    print("\nAI tidak menemukan klip yang memenuhi syarat.")
    if dur < sel.min_duration + 10:
        print(f"Video ini hanya {fmt_time(dur)}, sedangkan klip minimal {sel.min_duration:.0f} detik. "
              "Untuk video pendek (mis. Shorts), pakai mode 3 (Manual) di proses-video.bat "
              f"dan isi rentang 0:00-{fmt_time(dur)} agar seluruh video diberi hook dan subtitle.")
    else:
        print("Coba mode 2 (Arahan) dengan petunjuk topik, atau mode 3 (Manual) dengan rentang menit sendiri.")


def cmd_clean(args: argparse.Namespace) -> None:
    from .cleanup import clean, human, usage
    from .config import default_data_dir

    data = default_data_dir()
    rows = usage(data)
    if not rows:
        print("Belum ada proyek. Tidak ada yang perlu dibersihkan.")
        return
    print(f"{'Proyek':52} {'Klip':>9} {'Video sumber':>13} {'Lainnya':>9}")
    for r in rows:
        print(f"{r.name[:52]:52} {human(r.clips):>9} {human(r.source):>13} {human(r.other):>9}")
    print(f"\nTotal: {human(sum(r.total for r in rows))}   (model Whisper, pengaturan, dan API key tidak disentuh)\n")
    mode = args.mode
    if not mode:
        print("Pilih yang dihapus:")
        print("  1. Hasil klip saja, semua proyek (video sumber & transkrip dipertahankan, render-ulang tetap bisa)")
        print("  2. Semua proyek lama, sisakan proyek terakhir")
        print("  3. SEMUA proyek, termasuk video sumber")
        print("  0. Batal")
        mode = {"1": "clips", "2": "old", "3": "all"}.get(input("Ketik nomor: ").strip())
        if not mode:
            print("Dibatalkan, tidak ada yang dihapus.")
            return
    if not args.yes and input(f"Yakin hapus ({mode})? Ketik YA lalu Enter: ").strip() != "YA":
        print("Dibatalkan, tidak ada yang dihapus.")
        return
    print(f"Selesai. Ruang dibebaskan: {human(clean(data, mode))}")


def cmd_compare(args: argparse.Namespace) -> None:
    """Render satu klip dengan 3 gaya transisi agar pengguna bisa memilih yang paling disukai."""
    project = _latest_project()
    settings = Settings.load()
    clips = [c for c in project.load_candidates() if c.has_teaser]
    if not clips:
        raise SystemExit("Belum ada klip dengan teaser. Jalankan pilih-ulang.bat dulu.")
    clip = next((c for c in clips if c.id == args.clip), clips[0]) if args.clip else clips[0]
    print(f"Klip: {clip.id}  hook: {clip.hook_text[:70]}")
    for style in ("dip", "flash", "cut"):
        st = settings.model_copy(deep=True)
        st.hook.transition = style
        out = project.render(clip, st, _progress, name=f"banding_{style}")
        print(f"   {out.name}")
    print(f"\nSelesai. Bandingkan banding_dip / banding_flash / banding_cut di: {project.clips_dir}")
    if sys.platform == "win32":
        import os

        os.startfile(project.clips_dir)


def cmd_bundle(_: argparse.Namespace) -> None:
    """Kumpulkan data diagnosis (tanpa video, tanpa kunci API) menjadi satu ZIP kecil untuk dikirim ke Claude."""
    from .config import default_data_dir
    from .report import build_report

    project = _latest_project()
    out = default_data_dir() / "kirim-ke-claude.zip"
    info = build_report(default_data_dir(), "(dibuat dengan kirim-data.bat)", project.path,
                        include_transcript=True, out=out)
    print(f"Dibuat: {out}  ({info['size'] / 1024:.0f} KB, tanpa video, tanpa API key)")
    if sys.platform == "win32":
        import os

        os.startfile(out.parent)


def _layout_summary(path) -> str:
    import json

    try:
        j = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "tidak bisa dibaca"
    mains = [p for p in j.get("parts", []) if p.get("kind") == "main"]
    modes = sorted({p.get("mode", "?") for p in mains})
    two = any(p.get("tracks") for p in mains)
    return f"{len(mains)} bagian utama, mode {', '.join(modes) or '-'}, 2 orang: {'ya' if two else 'tidak'}"


def cmd_label_speaker(args: argparse.Namespace) -> None:
    """Buat halaman web untuk melabeli siapa yang bicara (kiri/kanan), lalu buka di browser."""
    from .speakercheck import write_label_page

    project = _pick_project(args.project)
    page = write_label_page(project.clips_dir, project.source)
    if page is None:
        lines = [f"Proyek yang dicek: {project.path.name}"]
        files = sorted(project.clips_dir.glob("*.reframe.json")) if project.clips_dir.exists() else []
        if not files:
            lines.append("Tidak ada file klip (*.reframe.json) di folder clips proyek ini.")
        for f in files:
            lines.append(f"  {f.name}: {_layout_summary(f)}")
        lines.append("Jalankan render-ulang.bat untuk membuat ulang data, atau kirim pesan ini ke Claude.")
        raise SystemExit("\n".join(lines))
    print(f"Halaman label: {page}")
    if sys.platform == "win32":
        import os

        os.startfile(page)
    else:
        print("Buka file itu di browser (Chrome/Edge).")


def cmd_diarize(args: argparse.Namespace) -> None:
    """Diagnosis: analisis suara SELURUH video (lambat) ke diarization-full.json. Render tidak memakainya;
    render menganalisis per klip sendiri (diarization.json)."""
    from . import diarize

    project = _pick_project(args.project)
    t0 = time.time()
    segs = diarize.diarize(project.source, args.threshold, progress=_progress)
    out = project.path / "diarization-full.json"
    diarize.save(segs, out)
    print(f"{len(segs)} segmen, {len({s for _, _, s in segs})} suara berbeda ({time.time() - t0:.0f} detik). "
          f"Tersimpan: {out}")


def cmd_check_speaker(args: argparse.Namespace) -> None:
    """Bandingkan label manual dengan hasil deteksi pembicara; cetak akurasi per klip."""
    from pathlib import Path

    from .speakercheck import evaluate, format_report, load_parts, parse_labels

    if args.reframe:
        files = [Path(f) for f in args.reframe]
        labels_path = Path(args.labels)
    else:
        project = _pick_project(args.project)
        files = sorted(project.clips_dir.glob("*.reframe.json"))
        labels_path = Path(args.labels) if args.labels else project.path / "labels.txt"
    if not labels_path.exists():
        raise SystemExit(f"File label tidak ada: {labels_path}")
    labels = parse_labels(labels_path.read_text(encoding="utf-8"))
    parts = [p for f in files for p in load_parts(f)]
    print(format_report(evaluate(parts, labels, use_saved=True), "yang dipakai saat render terakhir"))
    print()
    print(format_report(evaluate(parts, labels, use_saved=False), "kode saat ini (diputar ulang)"))
    if not args.reframe and (project.path / "diarization.json").exists():
        from . import diarize

        segs = diarize.load(project.path / "diarization.json")
        sides = diarize.assign_sides(segs, parts)
        print(f"\nPemetaan suara -> sisi: {sides}")
        print(format_report(evaluate(parts, labels, chooser=lambda p: diarize.pick_by_voice(
            [t - p.start for t in p.times], [(a - p.start, b - p.start, s) for a, b, s in segs], sides)),
            "diarisasi suara"))


def cmd_reselect(args: argparse.Namespace) -> None:
    """Pilih ulang klip dengan AI dari transkrip yang sudah ada, lalu render (tanpa transkripsi)."""
    settings = Settings.load()
    project = _latest_project()
    print("Proyek:", project.info.id)
    print("1) Memilih klip (AI)")
    clips = _select_with_progress(project, settings, args.hint or "", args.range)
    _print_clips(clips)
    if not clips:
        _no_clips_help(project, settings)
        return
    print("2) Render")
    _render_all(project, clips, settings)
    print(f"\nSelesai. Klip tersimpan di: {project.clips_dir}")
    if sys.platform == "win32":
        import os

        os.startfile(project.clips_dir)


def cmd_render(args: argparse.Namespace) -> None:
    from .pipeline import Project

    from .config import default_data_dir

    settings = Settings.load()
    if args.project:
        project = Project.open(args.project)
    else:  # default: proyek terakhir
        found = sorted((default_data_dir() / "projects").glob("*/project.json"))
        if not found:
            raise SystemExit("Belum ada proyek. Jalankan proses-video.bat dulu.")
        project = Project.open(found[-1].parent.name)
    print("Proyek:", project.info.id)
    clips = project.load_candidates()
    if args.clips:
        wanted = set(args.clips.split(","))
        clips = [c for c in clips if c.id in wanted]
    if not clips:
        _no_clips_help(project, settings)
        return
    _render_all(project, clips, settings)
    print(f"\nSelesai. Klip tersimpan di: {project.clips_dir}")
    if sys.platform == "win32" and project.clips_dir.exists():
        import os

        os.startfile(project.clips_dir)


def cmd_request(args: argparse.Namespace) -> None:
    """Daftar permintaan klip: baca teks (nama, menit, judul), tambahkan ke proyek, lalu render."""
    from .config import default_data_dir
    from .requests import parse_requests, summary

    path = Path(args.file) if args.file else default_data_dir() / "permintaan.txt"
    if not path.exists() or not path.read_text(encoding="utf-8-sig", errors="replace").strip():
        raise SystemExit(f"File permintaan kosong: {path}\n"
                         "Isi dengan daftar klip, contoh:\n  Pak Giyas\n  10.34 - 11.54\n"
                         "  Dari 15 murid menjadi 250 murid dalam 4 tahun.")
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    project = _pick_project(args.project)
    if project.load_transcript() is None:
        raise SystemExit("Proyek ini belum punya transkrip. Proses videonya dulu dengan proses-video.bat.")
    print(f"Proyek: {project.info.id} ({fmt_time(project.info.duration)})\n")
    requests, warnings = parse_requests(text, project.info.duration)
    print(summary(requests, warnings))
    if not requests:
        raise SystemExit("\nTidak ada rentang waktu yang terbaca. Contoh baris rentang: 10.34 - 11.54")
    if not args.yes and sys.stdin.isatty():
        ans = input("\nLanjut buat dan render klip ini? (Enter = ya, n = batal): ").strip().lower()
        if ans in ("n", "no", "tidak", "batal"):
            print("Dibatalkan.")
            return

    settings = Settings.load()
    print("\n1) Caption, hashtag, dan teaser (AI)")
    with waiting(_progress, "Menyiapkan klip permintaan (AI)", "request_s_per_clip", len(requests), 15.0):
        clips = project.add_requests(settings, requests)
    for req, c in zip(requests, clips):
        moved = abs(c.start - req.start) > 0.6 or abs(c.end - req.end) > 0.6
        if moved:
            print(f"   [{c.id}] diminta {req.label()}, dipakai {fmt_time(c.start)}-{fmt_time(c.end)} "
                  "(disesuaikan ke awal/akhir kalimat)")
    _print_clips(clips)
    if args.no_render:
        return
    print("\n2) Render")
    _render_all(project, clips, settings)
    print(f"\nSelesai. Klip tersimpan di: {project.clips_dir}")
    if sys.platform == "win32" and project.clips_dir.exists():
        import os

        os.startfile(project.clips_dir)


def cmd_serve(args: argparse.Namespace) -> None:
    """Jalankan server web app di laptop ini saja (127.0.0.1)."""
    import uvicorn

    from .server import create_app

    # Windows: koneksi yang diputus browser memicu "ERROR asyncio ... ConnectionResetError" yang tidak
    # berbahaya tetapi menakutkan di jendela server; sembunyikan hanya pesan itu.
    logging.getLogger("asyncio").addFilter(
        lambda r: not (r.exc_info and isinstance(r.exc_info[1], ConnectionResetError)))
    from .updater import EXIT_FOR_UPDATE

    from .datalocation import missing_text

    if missing_text():  # data dipindah ke drive yang sekarang tidak ada: jangan mulai dengan data kosong
        print(missing_text())
        sys.exit(1)
    from .install import hold_mutex

    hold_mutex()  # installer/uninstall meminta app ditutup dulu
    print(f"Clipper Hebat berjalan di http://127.0.0.1:{args.port}  (tutup jendela ini untuk berhenti)")
    app = create_app()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning"))
    updating = []

    def request_exit() -> None:  # tombol Update di web app: berhenti, pembaru di jendela lain mengambil alih
        updating.append(True)
        server.should_exit = True

    app.state.request_exit = request_exit
    server.run()
    if updating:
        print("Clipper Hebat dilanjutkan di jendela lain (update atau pindah data); jendela ini menutup sendiri.")
        sys.exit(EXIT_FOR_UPDATE)


def cmd_app(args: argparse.Namespace) -> None:
    """Jendela app sendiri: server + jendela WebView2, tanpa konsol (issue #86)."""
    from .desktop import run

    sys.exit(run(port=args.port))


def _print_clips(clips) -> None:
    for c in clips:
        print(f"   [{c.id}] {fmt_time(c.start)}-{fmt_time(c.end)} ({c.duration:.0f}s) "
              f"skor {c.score}: {c.title}")
        if c.has_teaser:
            where = ", ".join(f"{fmt_time(a)}" for a, _ in c.teaser)
            print(f"          TEASER {len(c.teaser)} potongan dari menit {where} "
                  f"({c.teaser_duration:.1f}s, juri {c.hook_score:.0f}/10): \"{c.hook_text[:90]}\"")
        elif c.hook_note:
            print(f"          {c.hook_note}")
        if c.hook:
            print(f"          JUDUL: {c.hook.upper()}")
        if c.reason:
            print(f"          {c.reason}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="clipper", description="Clipper-Ahe")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="cek FFmpeg, NVENC, dan GPU").set_defaults(func=cmd_check)

    scan = sub.add_parser("scan", help="scan sistem + benchmark, pilih pengaturan tercepat")
    scan.add_argument("--apply", action="store_true", help="langsung terapkan pengaturan pilihan")
    scan.set_defaults(func=cmd_scan)

    bench = sub.add_parser("bench", help="tes kecepatan transkripsi di GPU/CPU")
    bench.add_argument("video", nargs="?", help="default: video proyek terakhir")
    bench.add_argument("--seconds", type=int, default=60)
    bench.add_argument("--timeout", type=int, default=240)
    bench.set_defaults(func=cmd_bench)

    tt = sub.add_parser("transcribe-test", help="transkripsi penuh dengan keluaran detail")
    tt.add_argument("video", nargs="?")
    tt.add_argument("--start", type=float, default=0.0, help="mulai dari detik ke-N")
    tt.add_argument("--no-vad", action="store_true", help="matikan filter suara (VAD)")
    tt.set_defaults(func=cmd_transcribe_test)

    one = sub.add_parser("bench-one")
    one.add_argument("wav")
    one.add_argument("--device", default="cuda")
    one.add_argument("--compute", default="int8_float16")
    one.add_argument("--model", default="large-v3-turbo")
    one.add_argument("--language", default="")
    one.set_defaults(func=cmd_bench_one)

    key = sub.add_parser("set-key", help="simpan API key")
    key.add_argument("provider", choices=["anthropic", "openai", "gemini", "groq"])
    key.add_argument("key", nargs="?")
    key.set_defaults(func=cmd_set_key)

    run = sub.add_parser("run", help="proses video dari awal sampai render")
    run.add_argument("input", help="path file video atau link YouTube")
    run.add_argument("--name")
    run.add_argument("--hint", help="mode Arahan: petunjuk untuk AI")
    run.add_argument("--range", type=_range, help="mode Arahan: batasi pencarian, mis. 5:00-15:00")
    run.add_argument("--manual", type=_range, action="append",
                     help="mode Manual: rentang klip, mis. 12:30-13:45 (boleh berulang)")
    run.add_argument("--provider", choices=["anthropic", "openai", "gemini"])
    run.add_argument("--engine", choices=["local", "openai", "groq"])
    run.add_argument("--limit", type=int, help="render hanya N klip teratas")
    run.add_argument("--no-render", action="store_true")
    run.set_defaults(func=cmd_run)

    cmp_ = sub.add_parser("compare-transitions", help="render 1 klip dengan 3 gaya transisi")
    cmp_.add_argument("--clip", help="id klip, default: klip pertama yang punya cold open")
    cmp_.set_defaults(func=cmd_compare)

    sub.add_parser("update-ytdlp", help="perbarui yt-dlp").set_defaults(func=cmd_update_ytdlp)

    cl = sub.add_parser("clean", help="hapus hasil generate untuk menghemat ruang")
    cl.add_argument("--mode", choices=["clips", "old", "all"])
    cl.add_argument("--yes", action="store_true", help="lewati konfirmasi")
    cl.set_defaults(func=cmd_clean)

    ls = sub.add_parser("label-speaker", help="halaman web untuk melabeli siapa yang bicara")
    ls.add_argument("--project", help="nama proyek (atau sebagian namanya); tanpa ini muncul menu pilihan")
    ls.set_defaults(func=cmd_label_speaker)
    dz = sub.add_parser("diarize", help="analisis suara: siapa bicara kapan (untuk deteksi pembicara)")
    dz.add_argument("--project", help="nama proyek (atau sebagian namanya)")
    dz.add_argument("--threshold", type=float, default=0.5)
    dz.set_defaults(func=cmd_diarize)
    cs = sub.add_parser("check-speaker", help="hitung akurasi deteksi pembicara dari label manual")
    cs.add_argument("--project", help="nama proyek (atau sebagian namanya); tanpa ini muncul menu pilihan")
    cs.add_argument("--labels", help="file label (default: labels.txt di folder proyek terakhir)")
    cs.add_argument("--reframe", nargs="*", help="file *.reframe.json (default: proyek terakhir)")
    cs.set_defaults(func=cmd_check_speaker)
    sv = sub.add_parser("serve", help="jalankan server web app (hanya laptop ini)")
    sv.add_argument("--port", type=int, default=8765)
    sv.set_defaults(func=cmd_serve)

    ap = sub.add_parser("app", help="buka Clipper Hebat di jendela app sendiri (tanpa konsol; pakai pythonw)")
    ap.add_argument("--port", type=int, default=8765)
    ap.set_defaults(func=cmd_app)

    sub.add_parser("bundle", help="kumpulkan data diagnosis untuk Claude").set_defaults(func=cmd_bundle)

    rs = sub.add_parser("reselect", help="pilih ulang klip dengan AI dari proyek terakhir, lalu render")
    rs.add_argument("--hint")
    rs.add_argument("--range", type=_range)
    rs.set_defaults(func=cmd_reselect)

    rq = sub.add_parser("request", help="daftar permintaan klip (nama, menit, judul) ke proyek yang ada")
    rq.add_argument("--file", help="file teks permintaan (default: data/permintaan.txt)")
    rq.add_argument("--project", help="nama/sebagian nama proyek; tanpa ini muncul menu")
    rq.add_argument("--yes", action="store_true", help="tanpa konfirmasi")
    rq.add_argument("--no-render", action="store_true", help="hanya buat kandidat, tanpa render")
    rq.set_defaults(func=cmd_request)

    render = sub.add_parser("render", help="render ulang klip dari proyek yang ada")
    render.add_argument("project", nargs="?", help="default: proyek terakhir")
    render.add_argument("--clips", help="daftar id dipisah koma, mis. clip01,clip03")
    render.set_defaults(func=cmd_render)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    try:  # log harian data/logs/ (dilampirkan ke "Laporkan masalah")
        from .config import default_data_dir
        from .datalocation import missing_text
        from .report import setup_daily_log

        if not missing_text():  # folder data hilang (drive dicabut): jangan buat folder kosong di sana
            setup_daily_log(default_data_dir())
    except Exception:  # noqa: BLE001 - log tidak boleh mencegah app berjalan
        pass
    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\nDibatalkan.")
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001 - tampilkan pesan ramah, detail hanya di mode -v
        if args.verbose:
            raise
        print(f"\nGAGAL: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
