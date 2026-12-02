"""Antarmuka baris perintah untuk menguji pipeline (UI web menyusul di tahap 2)."""
from __future__ import annotations

import argparse
import logging
import sys
import time

from .config import Settings
from .select.sentences import fmt_time, parse_time


def _progress(frac: float, label: str) -> None:
    sys.stdout.write(f"\r  {label}: {frac * 100:5.1f}%   ")
    sys.stdout.flush()
    if frac >= 1.0:
        sys.stdout.write("\n")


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
    print(f"   Bahasa: {transcript.language}, {len(transcript.segments)} segmen, "
          f"{time.time() - t0:.0f} detik")

    print("3) Memilih klip")
    if args.manual:
        clips = [project.add_manual(settings, *r) for r in args.manual]
    else:
        clips = project.select(settings, args.hint or "", args.range)
    _print_clips(clips)

    if args.no_render:
        return
    print("4) Render")
    for clip in clips[: args.limit or None]:
        t0 = time.time()
        out = project.render(clip, settings, _progress)
        print(f"   {clip.id} -> {out} ({time.time() - t0:.0f} detik)")
    print(f"\nSelesai. Klip tersimpan di: {project.clips_dir}")
    if sys.platform == "win32":
        import os

        os.startfile(project.clips_dir)  # buka folder hasil di Explorer


def cmd_render(args: argparse.Namespace) -> None:
    from .pipeline import Project

    settings = Settings.load()
    project = Project.open(args.project)
    clips = project.load_candidates()
    if args.clips:
        wanted = set(args.clips.split(","))
        clips = [c for c in clips if c.id in wanted]
    for clip in clips:
        out = project.render(clip, settings, _progress)
        print(f"   {clip.id} -> {out}")


def _print_clips(clips) -> None:
    for c in clips:
        print(f"   [{c.id}] {fmt_time(c.start)}-{fmt_time(c.end)} ({c.duration:.0f}s) "
              f"skor {c.score}: {c.title}")
        if c.reason:
            print(f"          {c.reason}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="clipper", description="Clipper-Ahe")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="cek FFmpeg, NVENC, dan GPU").set_defaults(func=cmd_check)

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

    render = sub.add_parser("render", help="render ulang klip dari proyek yang ada")
    render.add_argument("project")
    render.add_argument("--clips", help="daftar id dipisah koma, mis. clip01,clip03")
    render.set_defaults(func=cmd_render)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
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
