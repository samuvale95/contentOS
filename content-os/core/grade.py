"""Color grade: per-clip histogram normalization + optional creative LUT.

Decision 5 (design.md): normalization runs on every clip in a timeline
regardless of whether a LUT is configured — it's what makes clips shot in
different light look consistent next to each other. The LUT is a separate,
optional pass on top, selected from the Channel Profile.

Known limit (design.md risks): this is "blind" grading — no per-shot
correction for backlit/skin-tone problem footage. Good enough for the 90%
of well-lit outdoor footage; the Resolve export branch (V0.75+) exists for
the rest.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class ClipStats:
    scene_id: str
    mean_luma: float
    mean_b: float
    mean_g: float
    mean_r: float


def compute_clip_stats(scene_id: str, sample_frame_path: Path) -> ClipStats:
    """Histogram stats from a representative frame (e.g. a scene's mid
    frame from core/frames.py) — full-res color, not the analysis proxy."""
    frame = cv2.imread(str(sample_frame_path))
    if frame is None:
        raise IOError(f"could not read frame: {sample_frame_path}")
    b, g, r = (float(frame[..., i].mean()) for i in range(3))
    luma = 0.114 * b + 0.587 * g + 0.299 * r  # BGR-ordered channels
    return ClipStats(scene_id=scene_id, mean_luma=luma, mean_b=b, mean_g=g, mean_r=r)


def compute_batch_target(stats: list[ClipStats]) -> ClipStats:
    """Average stats across every clip in a timeline — normalization pulls
    each individual clip toward this, not toward an absolute reference."""
    if not stats:
        raise ValueError("no clip stats to average")
    return ClipStats(
        scene_id="__target__",
        mean_luma=float(np.mean([s.mean_luma for s in stats])),
        mean_b=float(np.mean([s.mean_b for s in stats])),
        mean_g=float(np.mean([s.mean_g for s in stats])),
        mean_r=float(np.mean([s.mean_r for s in stats])),
    )


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _color_cast_negligible(stats: ClipStats, target: ClipStats, eps: float = 2.0) -> bool:
    return (
        abs(stats.mean_r - target.mean_r) < eps
        and abs(stats.mean_g - target.mean_g) < eps
        and abs(stats.mean_b - target.mean_b) < eps
    )


def normalize_filter(
    stats: ClipStats, target: ClipStats, max_brightness_shift: float = 0.25
) -> str | None:
    """Build an ffmpeg -vf fragment nudging this clip's exposure/color
    balance toward the batch target. Returns None if the clip is already
    close enough that adjustment would be imperceptible.
    """
    luma_diff = target.mean_luma - stats.mean_luma
    if abs(luma_diff) < 1.0 and _color_cast_negligible(stats, target):
        return None

    # eq's brightness is roughly additive on a 0-1 scale; clamp so a wildly
    # under/overexposed clip isn't blown out chasing an exact match.
    brightness = _clamp(luma_diff / 255.0, -max_brightness_shift, max_brightness_shift)

    # colorbalance nudges midtones per channel in [-1, 1]; approximate with
    # a single midtone correction from the channel deltas.
    r_shift = _clamp((target.mean_r - stats.mean_r) / 128.0, -0.3, 0.3)
    g_shift = _clamp((target.mean_g - stats.mean_g) / 128.0, -0.3, 0.3)
    b_shift = _clamp((target.mean_b - stats.mean_b) / 128.0, -0.3, 0.3)

    return (
        f"eq=brightness={brightness:.4f}:contrast=1.0,"
        f"colorbalance=rm={r_shift:.4f}:gm={g_shift:.4f}:bm={b_shift:.4f}"
    )


def lut_filter(lut_path: Path) -> str:
    return f"lut3d=file='{lut_path}'"


def build_grade_filter(
    scene_id: str,
    per_clip_stats: dict[str, ClipStats],
    target: ClipStats,
    lut_path: Path | None = None,
) -> str | None:
    """Full grading filter chain for one clip: normalization (if needed),
    then an optional creative LUT. This is the `grade_filter_fn` shape
    `core/assemble.py::render_timeline` expects (task 5.4)."""
    parts = []
    stats = per_clip_stats.get(scene_id)
    if stats is not None:
        norm = normalize_filter(stats, target)
        if norm:
            parts.append(norm)
    if lut_path is not None:
        parts.append(lut_filter(lut_path))
    return ",".join(parts) if parts else None
