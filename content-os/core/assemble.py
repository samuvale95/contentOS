"""Beat-synced timeline assembly.

Decision 2/3 (design.md): scene selection (which scenes, in what order) is
decoupled from cut timing (when each cut lands) — timing is driven
entirely by the music track's beat grid, quantized here. This module can
render a complete video from a manually fixed scene list with no
Claude/director call involved (task 4.6) — editorial selection is a
separate concern from the assembly mechanics.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.audio_analysis import TrackAnalysis, nearest_beat
from core.frames import Scene


@dataclass(frozen=True)
class AssemblyThresholds:
    duration_tolerance_s: float = 0.15
    max_stretch_factor: float = 1.25


@dataclass
class TimelineCut:
    scene_id: str
    source_start_s: float
    source_end_s: float
    timeline_start_s: float
    timeline_end_s: float
    speed: float
    dropped: bool = False
    drop_reason: str | None = None

    @property
    def output_duration_s(self) -> float:
        return self.timeline_end_s - self.timeline_start_s


def build_timeline(
    scenes: list[Scene],
    track: TrackAnalysis,
    thresholds: AssemblyThresholds = AssemblyThresholds(),
) -> list[TimelineCut]:
    """Snap each scene's cut points to the track's beat grid, in the given
    scene order, starting at the track's first beat.

    Duration mismatch handling (task 4.5): within `duration_tolerance_s`,
    play the scene at its natural speed even if that's not exactly the beat
    boundary (imperceptible drift); beyond tolerance but within
    `max_stretch_factor`, retime via setpts; beyond that, drop the scene at
    that position rather than producing an obviously sped-up/slowed clip.
    """
    beats = track.beat_times_s
    if not beats:
        raise ValueError("track has no detected beats to quantize against")

    cuts: list[TimelineCut] = []
    cursor_s = beats[0]

    for scene in scenes:
        target_end = nearest_beat(beats, cursor_s + scene.duration_s)
        beat_duration = target_end - cursor_s

        if beat_duration <= 0:
            cuts.append(TimelineCut(
                scene_id=scene.scene_id,
                source_start_s=scene.start_s, source_end_s=scene.end_s,
                timeline_start_s=cursor_s, timeline_end_s=cursor_s,
                speed=1.0, dropped=True, drop_reason="degenerate_beat_interval",
            ))
            continue

        mismatch = abs(beat_duration - scene.duration_s)
        if mismatch <= thresholds.duration_tolerance_s:
            speed = 1.0
        else:
            speed = scene.duration_s / beat_duration
            stretch_ok = (
                1.0 / thresholds.max_stretch_factor <= speed <= thresholds.max_stretch_factor
            )
            if not stretch_ok:
                cuts.append(TimelineCut(
                    scene_id=scene.scene_id,
                    source_start_s=scene.start_s, source_end_s=scene.end_s,
                    timeline_start_s=cursor_s, timeline_end_s=target_end,
                    speed=1.0, dropped=True,
                    drop_reason="duration_mismatch_exceeds_tolerance",
                ))
                cursor_s = target_end
                continue

        cuts.append(TimelineCut(
            scene_id=scene.scene_id,
            source_start_s=scene.start_s,
            source_end_s=scene.end_s,
            timeline_start_s=cursor_s,
            timeline_end_s=target_end,
            speed=speed,
        ))
        cursor_s = target_end

    return cuts


def render_cut(
    source_path: Path,
    cut: TimelineCut,
    out_path: Path,
    extra_vf: str | None = None,
    fps: int = 30,
) -> Path:
    """Render one timeline cut's source subclip, applying speed retiming
    (setpts) and any grading filter (task 5.4's hook)."""
    if cut.dropped:
        raise ValueError(f"cannot render a dropped cut: {cut.scene_id} ({cut.drop_reason})")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf_parts = []
    if cut.speed != 1.0:
        vf_parts.append(f"setpts={1.0 / cut.speed:.6f}*PTS")
    if extra_vf:
        vf_parts.append(extra_vf)
    vf_parts.append(f"fps={fps}")

    duration = cut.source_end_s - cut.source_start_s
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{cut.source_start_s:.3f}",
        "-i", str(source_path),
        "-t", f"{duration:.3f}",
        "-vf", ",".join(vf_parts),
        "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_path


def render_timeline(
    source_lookup: dict[str, Path],
    cuts: list[TimelineCut],
    track_path: Path,
    out_path: Path,
    work_dir: Path,
    grade_filter_fn: Callable[[str], str | None] | None = None,
    fps: int = 30,
) -> Path:
    """Render every active (non-dropped) cut, concatenate them, and mux the
    result against the chosen music track. `grade_filter_fn` maps a
    scene_id to an optional extra `-vf` fragment — the hook color-grade
    normalization/LUT plug into (task 5.4); pass None to skip grading.
    """
    active_cuts = [c for c in cuts if not c.dropped]
    if not active_cuts:
        raise ValueError("no active cuts to render — every scene was dropped")

    work_dir.mkdir(parents=True, exist_ok=True)
    segment_paths = []
    for i, cut in enumerate(active_cuts):
        source_path = source_lookup[cut.scene_id]
        extra_vf = grade_filter_fn(cut.scene_id) if grade_filter_fn else None
        seg_path = work_dir / f"seg_{i:03d}_{cut.scene_id}.mp4"
        render_cut(source_path, cut, seg_path, extra_vf=extra_vf, fps=fps)
        segment_paths.append(seg_path)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("".join(f"file '{p}'\n" for p in segment_paths))

    silent_video = work_dir / "video_only.mp4"
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(silent_video),
    ], capture_output=True, text=True, check=True)

    total_duration_s = sum(c.output_duration_s for c in active_cuts)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(silent_video),
        "-i", str(track_path),
        "-t", f"{total_duration_s:.3f}",
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-shortest",
        str(out_path),
    ], capture_output=True, text=True, check=True)

    return out_path
