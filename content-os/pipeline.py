"""V0.5 craft-layer pipeline entry point.

Wires ingest -> quality gate -> beat-synced assembly -> grade into one CLI
run against a fixed, manually ordered scene list (no Claude/director call —
that's out of scope for V0.5, see design.md Non-Goals). Every kept scene is
logged to `decisions` as a backend-authored "kept" action.

Usage:
    python pipeline.py --source io/input/clip.mp4 --track library/music/track.wav \
        --output io/output/final.mp4 [--lut library/luts/warm_sunset.cube]
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from core import assemble, audio_analysis, config as config_module
from core import decisions as decisions_module
from core import downsample, frames, grade, probe, quality_gate

ROOT = Path(__file__).resolve().parent


def run(
    source: Path,
    track: Path,
    output: Path,
    lut: Path | None,
    video_id: str,
    config_path: Path | None = None,
) -> Path:
    config_path = config_path or ROOT / "config.yaml"
    base_dir = config_path.parent
    cfg = config_module.load_config(config_path)
    work_dir = base_dir / cfg["paths"]["io_work"] / video_id
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # 1. Ingest
    cfr_source, _ = probe.ensure_cfr(source, work_dir)
    proxy_path = downsample.generate_proxy(cfr_source, work_dir / "proxy.mp4")
    proxy_frames = downsample.load_frames(proxy_path)
    scenes = frames.detect_scenes(proxy_path)
    if not scenes:
        raise RuntimeError(f"no scenes detected in {source}")

    proxy_fps = cfg["general"]["proxy_fps"]

    # 2. Quality gate
    thresholds = quality_gate.QualityThresholds.from_config(cfg)
    metrics = quality_gate.run_quality_gate(scenes, proxy_frames, proxy_fps, thresholds)
    passed_ids = {m.scene_id for m in metrics if m.passed}
    kept_scenes = [s for s in scenes if s.scene_id in passed_ids]
    if not kept_scenes:
        raise RuntimeError(
            "every scene failed the quality gate: "
            + "; ".join(f"{m.scene_id}={m.fail_reasons}" for m in metrics)
        )

    # 3. Key frames (for grading stats; also the Claude-vision input in V1+)
    frames_dir = work_dir / "frames"
    scene_frames = {
        s.scene_id: frames.extract_key_frames(cfr_source, s, frames_dir)
        for s in kept_scenes
    }

    # 4. Beat-synced assembly
    track_analysis = audio_analysis.analyze_track(track)
    assembly_thresholds = assemble.AssemblyThresholds(
        duration_tolerance_s=cfg["beat_sync"]["duration_tolerance_s"],
        max_stretch_factor=cfg["beat_sync"]["max_stretch_factor"],
    )
    cuts = assemble.build_timeline(kept_scenes, track_analysis, assembly_thresholds)
    if not any(not c.dropped for c in cuts):
        raise RuntimeError("every scene was dropped during beat quantization")

    # 5. Grade
    grade_fn = None
    if cfg["grade"]["normalize"]:
        clip_stats = {
            scene_id: grade.compute_clip_stats(scene_id, sf.mid_frame)
            for scene_id, sf in scene_frames.items()
        }
        target = grade.compute_batch_target(list(clip_stats.values()))

        def grade_fn(scene_id: str) -> str | None:  # noqa: E306
            return grade.build_grade_filter(scene_id, clip_stats, target, lut_path=lut)

    # 6. Render
    source_lookup = {s.scene_id: cfr_source for s in kept_scenes}
    output.parent.mkdir(parents=True, exist_ok=True)
    assemble.render_timeline(
        source_lookup, cuts, track, output, work_dir / "render", grade_filter_fn=grade_fn
    )

    # 7. Decision logging (zero-cost, from day one — decision 9/10)
    db_path = base_dir / cfg["paths"]["db"]
    decisions_module.init_db(db_path)
    con = decisions_module.get_connection(db_path)
    try:
        for scene in kept_scenes:
            decisions_module.log_decision(
                con, video_id=video_id, scene_id=scene.scene_id, azione_utente="kept",
            )
        con.commit()
    finally:
        con.close()

    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--track", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--lut", type=Path, default=None)
    parser.add_argument("--video-id", default="video_001")
    args = parser.parse_args()

    out_path = run(args.source, args.track, args.output, args.lut, args.video_id)
    print(f"Rendered: {out_path}")


if __name__ == "__main__":
    main()
