# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read `HANDOFF.md` first for current status and next steps, and `PLAN.md` for the agreed product decisions.
Details live in `docs/claude/` (see the index below): read the file for the area you are about to touch
before changing it, and keep it up to date in the same PR.

## What this is

**Clipper Hebat** (formerly Clipper-Ahe): local Windows app that turns a long video (podcast, interview, YouTube you own) into short vertical clips (30–90 s) for TikTok/Reels/Shorts. Semi-automatic: AI proposes clips, the user reviews, FFmpeg renders. Open source on GitHub, used by the owner and an internal team: **one user per laptop**, each installs it on their own PC, no login, opened only from that PC (no LAN/phone access). Must run on low to high-end PCs (owner's laptop: Windows 11, GTX 1650 4 GB, 16 GB RAM). The user is **not a programmer** and works through `.bat` files; the web UI (FastAPI + React) is stage 2, **decided in `PLAN.md` section 12** (clickable mockup: `frontend/mockup/`, opened with `lihat-mockup.bat`). CLI output, errors and docs are Indonesian; the web app UI is **bilingual: English (UK) and Bahasa Indonesia**.

## Commands

All Python lives in `backend/` (Python 3.12, managed by `uv`; `requires-python <3.13`).

```bash
cd backend
uv sync --extra dev                              # install (creates backend/.venv)
.venv/bin/python -m pytest -q                    # all tests
.venv/bin/python -m pytest -q tests/test_hooks.py::test_engineer_picks_best_judged_teaser_and_title   # one test
.venv/bin/python -m clipper <command>            # CLI; commands: run, reselect, render, bench, transcribe-test,
                                                 #   compare-transitions, bundle, clean, check, set-key, update-ytdlp,
                                                 #   label-speaker, check-speaker, diarize, request, serve, scan
```

## Rules that always apply

- Reply to the owner in Indonesian. CLI output, errors and docs are Indonesian; the web app UI is bilingual
  (`t("Indonesian", "English (UK)")`, details in `docs/claude/webapp.md`).
- Every change: GitHub Issue -> own branch -> PR `Closes #N` -> merge when local tests and CI are green
  (standing permission). Publishing a release needs the owner's approval. Full rules: `docs/claude/workflow.md`.
- Code work happens in the worktree `D:\Clipper-Hebat-versi-render`, never in the app folder (it stays on a
  release tag). Merge PRs from a neutral folder with `-R mfanwar04/Clipper-Ahe`, not from inside the worktree.
  Never overwrite the whole `backend` (holds `.venv`) or touch `data/`, `tools/`, videos.
- Use `CLIPPER_DATA_DIR=<dir>` for any experiment; tests must not depend on the user's `data/` or network.
- Every fixed bug gets a regression test. LLM calls in tests are always faked.
- **Every progress display must show percent, elapsed, remaining and finish clock time, to the second** (user requirement): use `clipper/progress.py` — `ConsoleProgress` (the CLI's `_progress`; redraws every second via a ticker thread; labels `clip01 - phase` keep one clock per clip; speed measured from the first movement so setup pauses don't inflate the ETA), `waiting(...)` for steps without real progress (LLM calls: `~` percent from durations learned in `data/timings.json`, capped at 95%), `Overall` for multi-clip totals, and `note()` to print a message without breaking the progress line. Output must be ASCII only (the Windows console shows `±`/`·` as `?`). Example: `clip01 - render video:  60.0% | berjalan 00:30 | sisa ~00:17 | selesai ~13:15:11`. When reporting on a running step in chat, also give elapsed, expected total and finish clock time. When reporting on a running step in chat, also give elapsed, expected total and finish clock time.

## Pipeline in one line

`clipper/pipeline.py` (`Project`, one folder per video under `data/projects/<id>/`):
`source -> transcribe -> select (LLM) -> candidates.json -> render per clip`; each step persists JSON so later steps
rerun without redoing earlier ones.

## Index of docs/claude

| File | Read it before touching |
|---|---|
| `docs/claude/workflow.md` | git/GitHub flow, releases, laptop paths, `.bat` files, sandbox limits, test rules |
| `docs/claude/pipeline.md` | `transcribe/`, `select/` (incl. teasers/hooks), request lists, clip structure |
| `docs/claude/video.md` | `reframe.py`, speaker detection/diarization, `render.py`, camera per section, render versions |
| `docs/claude/look.md` | `subtitles/` (ASS, Remotion), title styles, fonts, style galleries, presets/preview, music, brand |
| `docs/claude/webapp.md` | `server/`, clip editor, React frontend + i18n, desktop window, notifications, reports, deleting projects |
| `docs/claude/system.md` | data location, system scan/benchmark, AI usage + exchange rate, updater, installer, yt-dlp, `config.py` |
