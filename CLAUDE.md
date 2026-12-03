# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read `HANDOFF.md` first for current status and next steps, and `PLAN.md` for the agreed product decisions.

## What this is

Local Windows app that turns a long video (podcast, interview, YouTube you own) into short vertical clips (30–90 s) for TikTok/Reels/Shorts. Semi-automatic: AI proposes clips, the user reviews, FFmpeg renders. Single user/team, runs entirely on one PC (target: Windows 11, GTX 1650 4 GB, 16 GB RAM). The user is **not a programmer** and works through `.bat` files; the web UI (FastAPI + React) is planned for stage 2 and does not exist yet. User-facing text is Indonesian; keep that style in CLI output, errors and docs.

## Commands

All Python lives in `backend/` (Python 3.12, managed by `uv`; `requires-python <3.13`).

```bash
cd backend
uv sync --extra dev                              # install (creates backend/.venv)
.venv/bin/python -m pytest -q                    # all tests
.venv/bin/python -m pytest -q tests/test_hooks.py::test_engineer_picks_best_judged_teaser_and_title   # one test
.venv/bin/python -m clipper <command>            # CLI; commands: run, reselect, render, bench, transcribe-test,
                                                 #   compare-transitions, bundle, clean, check, set-key, update-ytdlp,
                                                 #   label-speaker, check-speaker, diarize
```

On the user's Windows laptop the repo is `D:\Clipper-Ahe-claude-magical-fermat-wsq4xo` (venv at `backend\.venv\Scripts\python.exe`, `uv` and `pytest` there; `uv pip install --python .venv\Scripts\python.exe <pkg>`). Git is `C:\Program Files\Git\cmd\git.exe` (may not be on PATH in the session shell). **`git push` from a session fails (no credentials); commit locally and ask the user to press Push origin in GitHub Desktop.** Never create a PR unless asked. Commits use a generic identity set locally in the repo.

Set `CLIPPER_DATA_DIR=<dir>` to keep projects/settings out of `<repo>/data` (use it for any experiment; `data/` is git-ignored). Optional `CLIPPER_FFMPEG` / `CLIPPER_FFPROBE` override binaries (otherwise `tools/ffmpeg/bin`, then PATH).

On Linux (cloud sandbox) MediaPipe needs `apt-get install -y libegl1 libgles2`. The sandbox has no GPU/NVENC and its network blocks Hugging Face and YouTube, so Whisper models cannot be downloaded and `yt-dlp` cannot be tested there; also no LLM API keys. Transcription, real LLM calls, NVENC and the `.bat` files can only be verified on the user's laptop. Do not try mirrors/workarounds for the blocked hosts.

The `.bat` files in the repo root (`setup`, `proses-video`, `pilih-ulang`, `render-ulang`, `bandingkan-transisi`, `kirim-data`, `bersihkan`, `tes-gpu`, `tes-transkripsi`, `update-ytdlp`, `update-app` (`git pull`), `label-pembicara`, `atur-api-key`) are thin wrappers over the CLI. Keep them CRLF (`.gitattributes` enforces it) and avoid `if (...)` blocks with user input; quote/strip paths (a pasted `"Copy as path"` once closed the window).

## Architecture

Pipeline (`clipper/pipeline.py`, `Project` class; one folder per video under `data/projects/<id>/`):
`source → transcribe → select (LLM) → candidates.json → render per clip`. Each step persists JSON so later steps (`reselect`, `render`) rerun without redoing earlier ones (transcript is the expensive step; LLM calls cost money).

- **`transcribe/`**: `local` (faster-whisper; passes a numpy array loaded from a 16 kHz WAV — do not hand faster-whisper a file path, PyAV 19 breaks its `av.open(metadata_errors=…)` call), `api` (OpenAI/Groq). `apply_replacements` fixes brand words (AHE) after any engine and again at render time. `local.iterate_with_heartbeat` reports stalls.
- **`select/`**: `sentences.py` builds numbered sentences from word timestamps (the LLM sees `[n] mm:ss text`, and returns line numbers; code maps them back to times) and `pad_range` pads cuts without touching neighbouring words. `__init__.py` has Auto/Guided/Manual modes and `validate_candidates` (fits duration, drops overlaps). `llm.py` is one `complete_json` over Anthropic/OpenAI/Gemini with JSON-schema output. `hooks.py` is a 3-stage pipeline: generator proposes teaser pieces + title, rule validator, then a separate context-free "cold viewer" judge call; below `hook.min_score` → no teaser (title still shown). Prompt rules: teaser = the question this clip answers; one transcript line may serve only one clip (also enforced in code: the clip with the best judged teaser picks first, others skip overlapping pieces); host names are allowed but meaning must not depend on "dia/itu/kita"; the judge ignores small transcript misspellings.
- **Clip structure** (the reference style is the user's `dr_tirta.mp4` short): `[teaser pieces taken from OUTSIDE the clip] → white flash → big centered title → clip from its start`. Teaser pieces must never come from inside the clip (nothing may be heard twice).
- **`reframe.py`**: YuNet face detection + MediaPipe `jawOpen` speaker activity on face crops → `CropPlan` (`track`/`switch`/`stack`/`fit`/`center`) → FFmpeg filter strings. `plan_layout` splits a 2-person clip into shots (single speaker for long turns, stacked split screen for rapid exchanges). Sources already shaped like the output use `fit` with no blur.
- **`render.py`**: builds one `filter_complex` over `Part`s (teaser parts + main shots): per-part crop/zoom, push-in via `zoompan` on teaser (input first resampled to output fps and upscaled 2x: otherwise a 25 fps source at 30 fps output runs out of frames and freezes ±0.5 s per piece), flash (white overlay fading over `hook.flash_duration`)/dip/cut at the teaser→main boundary only, SFX mixed via `amix` (`sfx.py`: numpy-synthesised whoosh at the flash, hit when the title appears, swish between teaser pieces; `hook.sfx`, `hook.sfx_volume`; scaled by `sfx.speech_gain` = clip speech RMS vs `REF_SPEECH_DB` -18 dBFS, the level the user approved), audio fades, watermark, `ass` burn-in, then NVENC if available else libx264/x265. `pipeline.render` also snaps clip edges to scene cuts (`media.snap_to_cuts`, so a question-card frame doesn't leak in) and trims faceless/speechless edges (`reframe.dead_edges`).
- **`speakercheck.py`**: ground-truth tooling for 2-person speaker detection. `label-pembicara.bat` (`clipper label-speaker`) writes `clips/label-pembicara.html` (plays the source video; user presses A/L/S; output text `clip01: kiri 631.2-640.5; kanan ...` in source seconds, pasted into chat). `clipper check-speaker --labels f.txt --reframe *.reframe.json` reports accuracy of the saved choice and of a replay with the current code, so heuristics can be tuned on some clips and validated on others (works from `reframe.json` alone, no video).
- **`diarize.py`**: voice diarization via `sherpa-onnx` (no PyTorch). `Voice.choose(abs_times, mouth, seen, min_shot)` returns per-sample 0/1 (left/right) or None; `reframe._plan_switch` prefers it over `pick_speakers` when a `voice` callable is passed (`Project._voice_at` builds it; `reframe.use_voice` toggles). Only the needed range is analysed: each 2-person clip/teaser piece becomes a "window" (range ± `WINDOW_PAD` 5 s) clustered with exactly 2 speakers, ids namespaced `k*ID_STRIDE+local`, cached in `diarization.json` (`windows`, `segments`, `stats`; an old full-video file without `windows` is ignored and replaced; `clipper diarize` is diagnostic only and writes `diarization-full.json`). `MIN_LEFT_MOUTH` 0.05 floors the left-mouth reference so a window holding only the right person (split into 2 clusters) is not forced to "left". Full-video analysis of the 50-min podcast took 26 min and split voices into 48 clusters; a 13 s window takes ~2 s. Cluster id → side uses the left face's MediaPipe mouth mean (right face is usually "dead"). Measured 99% vs 87% for mouth-only on the user's labels with the old full-video method; the window method is not yet validated against labels (see HANDOFF).
- **`subtitles/`**: engine slot (only `ass` today; a Remotion engine is planned for v2). `placement.py` maps detected faces to output coordinates and `ass.py` places every subtitle phrase and the title in a face-free band; an explicit `margin_v` disables this. The title is a headline (`hook.font="Anton"`, size 165 at 1080 wide, ~85% width, 2–4 lines) and `hook.hide_subtitles` (default on) drops subtitle words while the title shows. The burned-in `.ass` is written to `clips/_ass/<clip>.ass`, **never next to the `.mp4`**: players (VLC/MPC) auto-load a same-named `.ass` and stack it on the burned text with fallback fonts.
- **Teasers** (`select/hooks.py`): judge score threshold `hook.min_score` = 5; `hook.always_teaser` (default on) forces the best candidate that has teaser pieces when none passes (`hook_note` says "teaser dipaksa"). The generator also offers a title-only candidate; the judge sometimes rates it highest, which is why teasers can be missing even when pieces exist.
- **`config.py`**: pydantic `Settings` saved to `data/settings.json` **storing only values the user changed** plus a `version`; an unversioned old file keeps only `api_keys` and `llm`. Change defaults freely — they propagate. Bump `SETTINGS_VERSION` if a default change must override saved values.

## Conventions worth knowing

- Reframe/overlay positions are normalized (0–1) in *output* coordinates; subtitle sizes scale with output **width / 1080**.
- Face analysis writes `clips/<id>.reframe.json` and each render writes `clips/<id>.json` (hook, trims, shots, warnings); `clipper bundle` zips these for debugging without videos.
- Tests that need FFmpeg skip if it is missing; LLM calls are always faked by monkeypatching `complete_json` in the module under test.
- Bundled assets (fonts under OFL, YuNet MIT, MediaPipe face landmarker) live in `clipper/assets/`; keep license files next to them.
- Work on branch `claude/magical-fermat-wsq4xo` directly in the user's laptop folder (it is a git repo; no ZIP/copy-paste workflow any more). Never overwrite the whole `backend` (holds `.venv`) or touch `data/`, `tools/`, videos.
- `_latest_project()` (used by `render`, `reselect`, `compare-transitions`, `bundle`) picks the newest project folder; an empty newer project hides older ones. `label-speaker`, `check-speaker` and `diarize` use `_pick_project` (`--project` or a numbered menu). Speaker detection only has real MediaPipe signal for one of the two people in the user's videos (the right face reads ~0), so mouth movement is unreliable: voice diarization is the primary signal and `reframe.merge_signals` pixel-motion fallback is secondary; changes must be validated with `check-speaker` against manual labels, not by eye (note 86% of the current labels are "kiri", so compare against the "always left" baseline).
- **Long steps must report progress with an ETA** (the user waits on silent console windows and asked for ETAs): e.g. `diarize.py` prints `Analisis suara: N%, sisa sekitar M menit` (full video) or `Analisis suara 13 dtk audio (perkiraan 5 dtk)... selesai 2 dtk` (per window). When reporting on a running step in chat, also give elapsed, expected total and finish clock time.
