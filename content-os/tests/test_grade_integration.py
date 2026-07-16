"""End-to-end grading check (task 5.5): two synthetically mis-exposed clips
should look measurably more consistent after normalization than before.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from core.assemble import AssemblyThresholds, TimelineCut, render_timeline
from core.audio_analysis import TrackAnalysis
from core.grade import compute_batch_target, compute_clip_stats


def _make_clip(out_path: Path, brightness_offset: int, duration_s: float = 2.0, fps: int = 24):
    """A moving test pattern darkened/brightened by a fixed offset, so two
    clips built from the same source content differ only in exposure."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={duration_s}",
        "-vf", f"eq=brightness={brightness_offset / 255:.4f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
        str(out_path),
    ], capture_output=True, text=True, check=True)


def _mean_brightness(video_path: Path) -> float:
    cap = cv2.VideoCapture(str(video_path))
    means = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        means.append(frame.mean())
    cap.release()
    return float(np.mean(means))


def _extract_sample_frame(video_path: Path, out_path: Path):
    subprocess.run([
        "ffmpeg", "-y", "-i", str(video_path), "-frames:v", "1", str(out_path),
    ], capture_output=True, text=True, check=True)


def test_grading_reduces_exposure_mismatch_between_clips(tmp_path: Path):
    dark_clip = tmp_path / "dark.mp4"
    bright_clip = tmp_path / "bright.mp4"
    _make_clip(dark_clip, brightness_offset=-60)
    _make_clip(bright_clip, brightness_offset=60)

    audio_track = tmp_path / "track.wav"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
        str(audio_track),
    ], capture_output=True, text=True, check=True)

    dark_frame = tmp_path / "dark.jpg"
    bright_frame = tmp_path / "bright.jpg"
    _extract_sample_frame(dark_clip, dark_frame)
    _extract_sample_frame(bright_clip, bright_frame)

    stats = {
        "scn_dark": compute_clip_stats("scn_dark", dark_frame),
        "scn_bright": compute_clip_stats("scn_bright", bright_frame),
    }
    target = compute_batch_target(list(stats.values()))

    # Baseline mismatch before grading.
    baseline_gap = abs(_mean_brightness(dark_clip) - _mean_brightness(bright_clip))
    assert baseline_gap > 15  # the synthetic offset should be clearly visible

    beats = [i * 0.5 for i in range(20)]
    track = TrackAnalysis(
        path=Path("fake.wav"), bpm=120.0, beat_times_s=beats, downbeat_times_s=beats[0::4],
        energy_curve=[], energy_times_s=[], duration_s=beats[-1],
    )
    cuts = [
        TimelineCut("scn_dark", 0.0, 2.0, beats[0], beats[4], speed=1.0),
        TimelineCut("scn_bright", 0.0, 2.0, beats[4], beats[8], speed=1.0),
    ]
    source_lookup = {"scn_dark": dark_clip, "scn_bright": bright_clip}

    from core.grade import build_grade_filter

    def grade_fn(scene_id: str):
        return build_grade_filter(scene_id, stats, target)

    out_path = tmp_path / "output" / "graded.mp4"
    render_timeline(source_lookup, cuts, audio_track, out_path, tmp_path / "work", grade_filter_fn=grade_fn)

    # Re-render each source clip alone through the same grading filter to
    # measure post-grade brightness directly (rather than parsing the
    # concatenated/audio-muxed final output).
    graded_dark = tmp_path / "graded_dark.mp4"
    graded_bright = tmp_path / "graded_bright.mp4"
    from core.assemble import render_cut

    render_cut(dark_clip, cuts[0], graded_dark, extra_vf=grade_fn("scn_dark"))
    render_cut(bright_clip, cuts[1], graded_bright, extra_vf=grade_fn("scn_bright"))

    graded_gap = abs(_mean_brightness(graded_dark) - _mean_brightness(graded_bright))
    assert graded_gap < baseline_gap
