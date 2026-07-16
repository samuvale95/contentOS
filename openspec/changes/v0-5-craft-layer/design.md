## Context

Content OS turns raw footage into publishable social clips through a "curative, not generative" pipeline: the creator approves an AI-proposed edit rather than assembling one by hand. V0 was executed against this design and failed — not because the editorial intelligence (Claude choosing which scenes to keep and in what order) was wrong, but because nothing enforced basic technical craft before Claude ever saw the footage: no beat sync, no color consistency, no filtering of shaky/broken shots. The v8 pivot's diagnosis is that for music-driven outdoor/drone montage (the real use case, as opposed to the talking-head case v7 was tuned for), craft-layer quality — cuts on the beat, motion continuity, color consistency, clean shot selection — dominates perceived quality more than editorial cleverness does.

This repo is currently empty of implementation (doc + OpenSpec scaffolding only), so V0.5 is greenfield: it must stand up the minimum ingest pipeline plus the three craft components called out in the roadmap (quality gate, beat sync, grade), in an order where each stage's output is consumable by the next.

## Goals / Non-Goals

**Goals:**
- Produce a pipeline that takes raw footage + a music track and yields scene candidates that are already beat-quantized, color-normalized, and pre-filtered for motion/stability defects — before any Claude call.
- Make `assemble.py` able to render a full video end-to-end from a fixed scene list (no Claude/director loop required to validate the craft layer in isolation).
- Start capturing `decisions`/`outcomes` data from day one at near-zero cost, even though nothing consumes it until V3.
- Re-run the "would I publish this without redoing it?" check against the same footage that failed in V0, to confirm the craft layer — not the editorial intelligence — was the bottleneck.

**Non-Goals:**
- No library/index architecture, DuckDB scene index, or CLIP/SigLIP embeddings (V1).
- No multiple timeline variants or review UI (V1).
- No speed ramping, text overlays, or whip-pan motion matching (V0.75/V2).
- No speech/subtitle module (conditional, not core to v8).
- No Resolve/OTIO export branch (V0.75, optional).
- No Claude director integration is required to be functional for this change to be considered done — the craft layer must be independently verifiable on a fixed scene list, though wiring a minimal director call is not precluded if convenient.

## Decisions

### 1. Build ingest as a real prerequisite stage, not assumed infrastructure
The proposal document treats `probe.py`/`downsample.py`/`frames.py` as "fix tecnici v7 — ancora validi," implying they're carried over from prior work. In this repo none of that code exists yet. Quality gate, beat sync, and grade all need frames and scene boundaries to operate on, so V0.5 must build minimal ingest first: FFmpeg probe + CFR normalization, 320×180 grayscale downsample at 24fps (constant frame rate — no dropped frames, since Farneback optical flow requires temporal continuity), and scene detection via PySceneDetect producing 3 frames (start/mid/end) per scene.
**Alternative considered:** skip formal ingest and let each component do its own ad hoc frame extraction. Rejected — quality gate and grade would then run on inconsistent sampling, defeating the point of a shared, reliable frame basis for numeric metrics.

### 2. Quality gate runs on downsampled footage, before Claude, with hard numeric thresholds
Claude cannot reliably judge motion quality from static frames — the source doc calls this the "vision gap" on outdoor footage. So filtering must be numeric and mechanical: jerk (2nd derivative of optical flow), oscillation (FFT band 0.5–2Hz, matching manual drone stick correction frequency), horizon roll (feature tracking + homography), and trim of the first/last ~500ms of each detected movement. These run alongside existing sharpness/brightness/motion_score/stability metrics.
**Alternative considered:** let Claude flag bad shots during scene selection. Rejected per the source doc's explicit reasoning — vision-based judgment of motion defects from sparse frames is unreliable; numeric gating upstream is cheaper and more precise.

### 3. Music track drives cut timing; scene selection and cut timing are decoupled
`librosa` extracts a beat grid/downbeat/BPM/energy from the chosen track once, independent of footage. `assemble.py` snaps every cut point to the nearest beat boundary. Which scenes to use and in what order remains a separate decision (the director's job, out of scope for making the craft layer itself work) — but the assembly mechanics (timing) are now driven by audio, not by arbitrary scene duration.
**Alternative considered:** derive rhythm from the footage's own motion energy instead of an external track. Rejected — the source doc frames music as the primary input specifically because it's the more reliable and controllable rhythm source, and this project already commits to a local pre-analyzed music library rather than dynamic tempo detection from video.

### 4. Grade is two independent, composable steps in `assemble.py`
Per-clip histogram normalization (auto exposure/contrast leveling across clips shot at different times) is unconditional. Creative LUT application (`lut3d`) is a separate, optional pass selected from the Channel Profile. Keeping them separate means normalization alone still improves footage even without a LUT chosen, and LUTs can be swapped without touching normalization logic.
**Alternative considered:** rely on the LUT alone for consistency. Rejected — LUTs assume a roughly-consistent starting exposure; without per-clip normalization first, a single LUT will not correct for a clip shot in different light than its neighbors.

### 5. Decision logging ships now with empty consumers
`decisions` and `outcomes` DuckDB tables are created and populated by logging hooks in this change, even though no distillation job or memory-layer prompt injection exists until V3. This is explicitly called out in the source doc as a near-zero-cost, high-future-value task ("due CREATE TABLE e tre righe di logging").
**Alternative considered:** defer logging until the memory layer is actually built (V3). Rejected per the source doc's own reasoning — the dataset needs months of accumulated review decisions to be useful, so the cost of starting late is lost historical data, not lost effort now.

## Risks / Trade-offs

- **[Risk]** Numeric thresholds for jerk/oscillation/roll are unvalidated guesses until run against real footage → **Mitigation**: treat initial thresholds as tunable constants in `config.yaml`, not hardcoded; validate against the same footage that failed in V0 and adjust.
- **[Risk]** Beat quantization can conflict with a scene's natural duration (e.g., a good 2.1s scene forced to a 2.4s beat boundary) → **Mitigation**: this is called out as an open question in the source doc (stretch via `setpts` vs. discard); V0.5 should pick one behavior (prefer stretch within a small tolerance, discard beyond it) and revisit after measuring.
- **[Risk]** "Blind" grading (no per-shot correction for backlit/skin-tone problem footage) may still leave some clips unpublishable → **Mitigation**: explicitly out of scope per source doc; the optional Resolve/OTIO export branch exists for those cases in V0.75+, not V0.5.
- **[Risk]** Without the director/library stages, validating the craft layer end-to-end requires a manually fixed scene list and manually chosen track → **Mitigation**: acceptable for V0.5; the goal is to isolate and prove the craft layer, not to ship a complete user-facing flow yet.

## Migration Plan

Not applicable — greenfield addition, no existing deployed system or data to migrate.

## Open Questions

- Quantization vs. minimum clip duration: exact tolerance for stretch-via-`setpts` before falling back to discarding a scene — decide by trying against real footage (per source doc).
- Initial numeric thresholds for jerk/oscillation/roll — no validated defaults yet; must be tuned against the footage that failed in V0.
- Whether a minimal director stub (fixed prompt, single call) is worth wiring in V0.5 to test the full flow, or whether a hardcoded scene list is sufficient to validate the craft layer alone.
