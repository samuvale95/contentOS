## Why

V0 of Content OS was executed and produced footage that was not publishable. The v7 design optimized the editorial "director" intelligence (Claude choosing scenes/order) for talking-head content, but the real use case — music-driven montage of outdoor/drone footage — is judged on a different quality hierarchy: cuts on the beat, motion continuity, color consistency, and clean shot selection. None of that existed. The diagnosis (v8 pivot): the pipeline needs a numeric **craft layer** upstream of Claude before editorial intelligence can matter at all. V0.5 builds that layer so raw footage can survive a "would I publish this without redoing it?" check.

## What Changes

- Build the foundational ingest stage (probe/CFR, downsample, scene detection with 3-frame extraction) that every later stage consumes — nothing exists yet in this repo.
- Add a **numeric quality gate** that runs on downsampled (320×180) footage before any scene reaches Claude: motion jerk (2nd derivative of optical flow), oscillation detection (FFT on flow signal, 0.5–2Hz band), unintentional horizon roll (feature tracking + homography), automatic start/end trim of drone movements (~500ms), plus existing sharpness/brightness/motion_score/stability metrics.
- Add **beat-synced assembly**: extract beat grid, downbeat, BPM, and energy from a chosen music track via `librosa`, and quantize every cut in `assemble.py` to the beat grid (`snap_to_beat`) instead of arbitrary scene durations. This is called out in the source doc as the single largest quality jump.
- Add **color grade**: per-clip histogram-based exposure/contrast normalization, plus optional creative LUT application (`lut3d`) selected from the Channel Profile.
- Add **decision logging** (zero-cost, do-first): empty `decisions` / `outcomes` tables in DuckDB plus logging of every review action, so the memory-layer dataset (v3+) starts accumulating from day one even though nothing consumes it yet in V0.5.

Out of scope for this change (explicitly deferred per the source doc): library/index architecture with CLIP/SigLIP embeddings, multiple timeline variants, review UI, speed ramping / text overlays (V0.75), the conditional speech module (WhisperX/.ass), and the Resolve/OTIO export branch.

## Capabilities

### New Capabilities
- `video-ingest`: FFmpeg probe + CFR normalization, 320×180/24fps grayscale downsampling for optical-flow continuity, and scene detection producing 3 frames (start/mid/end) per scene.
- `quality-gate`: numeric, pre-Claude filtering of scenes using motion/stability metrics computed on downsampled footage; scenes that fail are discarded before reaching the director stage.
- `beat-sync-assembly`: music track analysis (beat grid/downbeat/BPM/energy) and beat-quantized cut assembly.
- `color-grade`: per-clip histogram normalization and creative LUT application during assembly.
- `decision-logging`: DuckDB schema and logging hooks for editorial review decisions and (later) publication outcomes.

### Modified Capabilities
None — this is a greenfield repo with no existing specs.

## Impact

- New project structure under `content-os/`: `pipeline.py`, `config.yaml`, `core/{probe,downsample,frames,quality_gate,audio_analysis,grade,assemble}.py`, `db/content_os.duckdb`.
- New Python dependencies: `ffmpeg-python`, `scenedetect[opencv]`, `opencv-python`, `librosa`, `anthropic`, `python-dotenv`, `duckdb`.
- New system dependency: FFmpeg binary.
- No changes to existing code (none exists yet).
