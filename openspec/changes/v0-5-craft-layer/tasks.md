## 1. Project setup

- [x] 1.1 Create `content-os/` project structure: `pipeline.py`, `config.yaml`, `editor_agent.md`, `.env`, `requirements.txt`, `core/`, `library/music/`, `library/luts/`, `tests/`, `io/{input,work,output}/`, `db/`
- [x] 1.2 Add V0.5 dependencies to `requirements.txt`: `ffmpeg-python`, `scenedetect[opencv]`, `opencv-python`, `librosa`, `anthropic`, `python-dotenv`, `duckdb`
- [x] 1.3 Verify FFmpeg system binary is available; document install step if not
- [x] 1.4 Add baseline `config.yaml` with placeholders for quality-gate thresholds, beat-quantization tolerance, and grade/LUT settings (used by later tasks instead of hardcoded constants)

## 2. Video ingest (`core/probe.py`, `core/downsample.py`, `core/frames.py`)

- [x] 2.1 Implement `probe.py`: FFmpeg probe of an input file + CFR re-encode
- [x] 2.2 Implement `downsample.py`: 320×180 grayscale proxy generation at 24fps with no frame skipping
- [x] 2.3 Implement `frames.py`: scene detection via PySceneDetect on the proxy, assigning a stable scene ID per detected scene
- [x] 2.4 Extend `frames.py` to extract and persist 3 frames (start/mid/end) per scene
- [x] 2.5 Write a small ingest test fixture (short sample clip) and verify CFR + proxy + scene/frame output on it — synthetic fixture (`tests/conftest.py`), since no real V0 footage exists in this repo; see task 7.1 for real-footage validation

## 3. Quality gate (`core/quality_gate.py`)

- [x] 3.1 Implement baseline metrics: sharpness, brightness, motion_score, stability (optical flow variance)
- [x] 3.2 Implement optical flow computation shared by jerk/oscillation/stability metrics (Farneback on the downsampled proxy)
- [x] 3.3 Implement jerk metric (2nd derivative of global optical flow) and configurable threshold
- [x] 3.4 Implement oscillation detection (FFT on flow signal, 0.5–2Hz band) and configurable threshold
- [x] 3.5 Implement horizon roll detection (`goodFeaturesToTrack` + homography) and configurable threshold
- [x] 3.6 Implement automatic ~500ms start/end trim for detected camera movements
- [x] 3.7 Wire all metrics into a single gate function that takes a scene (from task 2) and returns pass/fail + per-metric values + failure reason
- [ ] 3.8 Run the gate against the footage that failed `would_publish` in V0 and tune thresholds in `config.yaml` — **blocked: no V0 footage present in this repo**, see task 7.1

## 4. Beat-synced assembly (`core/audio_analysis.py`, `core/assemble.py`)

- [x] 4.1 Implement `audio_analysis.py`: `librosa`-based beat grid, downbeat, BPM, and energy extraction for a given track file
- [ ] 4.2 Add 2-3 royalty-free tracks to `library/music/` for local testing — **needs user-supplied or user-sourced audio files**; tests use a synthetic click track instead (`tests/conftest.py`), see note below
- [x] 4.3 Implement `assemble.py` core: given an ordered fixed list of scene IDs (from task 2/3 output) and an analyzed track, produce a cut timeline
- [x] 4.4 Implement beat-quantization: snap each cut point to the nearest beat boundary from the track's grid
- [x] 4.5 Implement duration-mismatch handling: stretch via `setpts` within configured tolerance, else discard/skip the scene at that position
- [x] 4.6 Verify assembly runs end-to-end on a fixed scene list without any Claude/director call — `tests/test_assemble.py::test_render_timeline_end_to_end`

## 5. Color grade (`core/grade.py`)

- [x] 5.1 Implement per-clip histogram analysis (luma/chroma) and exposure/contrast normalization (`eq`, `colorbalance`, `colortemperature`)
- [x] 5.2 Implement optional creative LUT application (`lut3d`) driven by a Channel Profile field
- [x] 5.3 Add 2-3 `.cube` LUT files to `library/luts/` (e.g. `teal_orange_outdoor`, `warm_sunset`) — generated programmatically (`scripts/generate_luts.py`), authored transforms rather than sourced assets
- [x] 5.4 Wire grade as a step in `assemble.py`: normalization always runs, LUT runs only if configured — via `render_timeline`'s `grade_filter_fn` hook
- [x] 5.5 Verify output on clips with mismatched exposure/color temperature shows visibly consistent grading — `tests/test_grade_integration.py`

## 6. Decision logging (DuckDB)

- [x] 6.1 Define and create `decisions` table schema (`video_id`, `scene_id`, `proposta_da_claude`, `azione_utente`, scene features) in `db/content_os.duckdb`
- [x] 6.2 Define and create `outcomes` table schema (`video_id`, `platform`, `completion_rate`, `retention_curve` JSON, `published_at`, `variante_scelta`)
- [x] 6.3 Add backend logging hook(s) that write a `decisions` row for each review action (kept/replaced/trimmed/reordered) — no Claude involvement in writing these rows
- [x] 6.4 Verify tables exist and log correctly even with no distillation/consumer job present yet — `tests/test_decisions.py`

## 7. End-to-end validation

- [x] 7.1 Run the full chain (ingest → quality gate → beat-synced assemble → grade) — wired end-to-end in `pipeline.py`, smoke-tested against synthetic footage (`tests/test_pipeline_e2e.py`) since **no V0 footage exists in this repo**; running it against the actual footage that failed in V0 needs the user to supply those files
- [ ] 7.2 Re-apply the `would_publish` criterion to the output and compare against the V0 result — **blocked on 7.1's real-footage run**
- [ ] 7.3 If still failing, document whether the remaining gap is in scene selection/continuity (pointing back to editorial intelligence) rather than craft — **blocked on 7.2**
- [ ] 7.4 Record initial tuned thresholds and open questions (quantization tolerance, jerk/oscillation/roll defaults) back into `design.md` open questions if they changed materially during validation — **blocked on 7.2**; current `config.yaml` thresholds are untuned initial guesses (see design.md Risks)
