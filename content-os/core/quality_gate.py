"""Numeric, pre-Claude quality gate for scene candidates.

Decision 3 (design.md): Claude can't reliably judge motion quality from
static frames — the vision gap is largest on outdoor/drone footage. So
filtering here is mechanical: it runs on the 320x180 grayscale analysis
proxy (core/downsample.py) and discards scenes with numeric thresholds
before any scene reaches editorial selection.

All flow-derived metrics (motion_score, stability, jerk, oscillation) are
computed from one shared set of Farneback optical-flow fields per scene
(task 3.2) rather than recomputing flow per metric.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from core.frames import Scene


@dataclass(frozen=True)
class QualityThresholds:
    sharpness_min: float = 50.0
    brightness_min: float = 25.0
    brightness_max: float = 230.0
    motion_score_min: float = 0.5
    stability_max: float = 12.0
    jerk_max: float = 8.0
    oscillation_band_hz: tuple[float, float] = (0.5, 2.0)
    oscillation_energy_max: float = 0.35
    roll_max_deg: float = 4.0
    movement_trim_ms: float = 500.0

    @classmethod
    def from_config(cls, config: dict) -> "QualityThresholds":
        qg = config.get("quality_gate", {})
        defaults = cls()
        band = qg.get("oscillation_band_hz", list(defaults.oscillation_band_hz))
        return cls(
            sharpness_min=qg.get("sharpness_min", defaults.sharpness_min),
            brightness_min=qg.get("brightness_min", defaults.brightness_min),
            brightness_max=qg.get("brightness_max", defaults.brightness_max),
            motion_score_min=qg.get("motion_score_min", defaults.motion_score_min),
            stability_max=qg.get("stability_max", defaults.stability_max),
            jerk_max=qg.get("jerk_max", defaults.jerk_max),
            oscillation_band_hz=tuple(band),
            oscillation_energy_max=qg.get(
                "oscillation_energy_max", defaults.oscillation_energy_max
            ),
            roll_max_deg=qg.get("roll_max_deg", defaults.roll_max_deg),
            movement_trim_ms=qg.get("movement_trim_ms", defaults.movement_trim_ms),
        )


@dataclass
class SceneMetrics:
    scene_id: str
    sharpness: float
    brightness: float
    motion_score: float
    stability: float
    jerk: float
    oscillation_energy: float
    roll_deg: float
    passed: bool
    fail_reasons: list[str] = field(default_factory=list)


def trim_movement(scene: Scene, trim_ms: float) -> Scene:
    """Drop the first/last ~trim_ms of a scene — acceleration/deceleration
    transients at the start/end of a camera movement are almost always
    unusable. Falls back to a smaller, proportional trim if the scene is too
    short to survive a full trim on both ends.
    """
    trim_s = trim_ms / 1000.0
    new_start = scene.start_s + trim_s
    new_end = scene.end_s - trim_s
    if new_end <= new_start:
        mid = (scene.start_s + scene.end_s) / 2
        pad = max(0.0, (scene.end_s - scene.start_s) / 2 - 0.01)
        new_start, new_end = mid - pad, mid + pad
    return Scene(scene_id=scene.scene_id, start_s=new_start, end_s=new_end)


def slice_scene_frames(
    proxy_frames: list[np.ndarray], scene: Scene, proxy_fps: float
) -> list[np.ndarray]:
    start_idx = max(0, int(round(scene.start_s * proxy_fps)))
    end_idx = min(len(proxy_frames), int(round(scene.end_s * proxy_fps)))
    return proxy_frames[start_idx:end_idx]


def compute_flow_fields(frames: list[np.ndarray]) -> list[np.ndarray]:
    """Dense Farneback optical flow between every consecutive frame pair."""
    flows = []
    for prev, curr in zip(frames, frames[1:]):
        flow = cv2.calcOpticalFlowFarneback(
            prev, curr, None, 0.5, 3, 15, 3, 5, 1.2, 0
        )
        flows.append(flow)
    return flows


def _flow_magnitude_series(flow_fields: list[np.ndarray]) -> np.ndarray:
    """Global mean flow magnitude per frame pair — the scene's motion signal."""
    return np.array(
        [float(np.mean(np.linalg.norm(flow, axis=-1))) for flow in flow_fields]
    )


def compute_jerk(magnitude_series: np.ndarray) -> float:
    """Peak of the 2nd derivative of the motion signal — a clean pan/orbit
    has near-constant acceleration; a corrective stick input spikes."""
    if len(magnitude_series) < 3:
        return 0.0
    accel = np.diff(magnitude_series, n=2)
    return float(np.max(np.abs(accel))) if len(accel) else 0.0


def compute_oscillation_energy(
    magnitude_series: np.ndarray, fps: float, band_hz: tuple[float, float]
) -> float:
    """Fraction of the motion signal's spectral energy in `band_hz`. Manual
    drone corrections produce 0.5-2Hz oscillation absent from intentional,
    smooth movement."""
    n = len(magnitude_series)
    if n < 4:
        return 0.0
    detrended = magnitude_series - np.mean(magnitude_series)
    if np.var(detrended) < 1e-4:
        # Effectively flat signal (e.g. a perfectly smooth pan) — nothing to
        # detect. Without this floor, a tiny total power lets numerical
        # noise dominate the energy ratio.
        return 0.0
    fft_vals = np.fft.rfft(detrended)
    freqs = np.fft.rfftfreq(n, d=1.0 / fps)
    power = np.abs(fft_vals) ** 2
    total_power = float(np.sum(power)) + 1e-9
    band_mask = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    band_power = float(np.sum(power[band_mask]))
    return band_power / total_power


def compute_roll_deg(start_frame: np.ndarray, end_frame: np.ndarray) -> float:
    """Estimate horizon rotation across a scene via feature tracking +
    homography between the first and last frame. Note: this measures roll
    magnitude, not intent — distinguishing an intentional Dutch angle from
    an accidental one is left to the threshold, same as the other metrics.
    """
    pts_start = cv2.goodFeaturesToTrack(
        start_frame, maxCorners=200, qualityLevel=0.01, minDistance=7
    )
    if pts_start is None or len(pts_start) < 8:
        return 0.0

    pts_end, status, _ = cv2.calcOpticalFlowPyrLK(start_frame, end_frame, pts_start, None)
    mask = status.flatten() == 1
    good_start, good_end = pts_start[mask], pts_end[mask]
    if len(good_start) < 8:
        return 0.0

    homography, _ = cv2.findHomography(good_start, good_end, cv2.RANSAC, 3.0)
    if homography is None:
        return 0.0

    a, b = homography[0, 0], homography[0, 1]
    c, d = homography[1, 0], homography[1, 1]
    angle_rad = np.arctan2(c - b, a + d)
    return float(np.degrees(angle_rad))


def evaluate_scene(
    scene: Scene,
    proxy_frames: list[np.ndarray],
    proxy_fps: float,
    thresholds: QualityThresholds = QualityThresholds(),
) -> SceneMetrics:
    """Trim, then compute and threshold every quality-gate metric for one
    scene. Returns metrics + pass/fail even when the scene fails, so failure
    reasons can be logged/inspected rather than silently dropped."""
    trimmed = trim_movement(scene, thresholds.movement_trim_ms)
    frames = slice_scene_frames(proxy_frames, trimmed, proxy_fps)

    if len(frames) < 3:
        return SceneMetrics(
            scene_id=scene.scene_id,
            sharpness=0.0, brightness=0.0, motion_score=0.0, stability=0.0,
            jerk=0.0, oscillation_energy=0.0, roll_deg=0.0,
            passed=False, fail_reasons=["insufficient_frames_after_trim"],
        )

    sharpness = float(np.mean([cv2.Laplacian(f, cv2.CV_64F).var() for f in frames]))
    brightness = float(np.mean([f.mean() for f in frames]))

    flow_fields = compute_flow_fields(frames)
    magnitude_series = _flow_magnitude_series(flow_fields)

    motion_score = float(np.mean(magnitude_series))
    # Temporal variance of the motion signal: a clean pan/orbit holds a
    # near-constant magnitude frame to frame; erratic handheld correction
    # keeps jumping, even without a single dominant jerk spike.
    stability = float(np.var(magnitude_series))
    jerk = compute_jerk(magnitude_series)
    oscillation_energy = compute_oscillation_energy(
        magnitude_series, proxy_fps, thresholds.oscillation_band_hz
    )
    roll_deg = compute_roll_deg(frames[0], frames[-1])

    fail_reasons = []
    if sharpness < thresholds.sharpness_min:
        fail_reasons.append("sharpness")
    if not (thresholds.brightness_min <= brightness <= thresholds.brightness_max):
        fail_reasons.append("brightness")
    if motion_score < thresholds.motion_score_min:
        fail_reasons.append("motion_score")
    if stability > thresholds.stability_max:
        fail_reasons.append("stability")
    if jerk > thresholds.jerk_max:
        fail_reasons.append("jerk")
    if oscillation_energy > thresholds.oscillation_energy_max:
        fail_reasons.append("oscillation")
    if abs(roll_deg) > thresholds.roll_max_deg:
        fail_reasons.append("roll")

    return SceneMetrics(
        scene_id=scene.scene_id,
        sharpness=sharpness,
        brightness=brightness,
        motion_score=motion_score,
        stability=stability,
        jerk=jerk,
        oscillation_energy=oscillation_energy,
        roll_deg=roll_deg,
        passed=not fail_reasons,
        fail_reasons=fail_reasons,
    )


def run_quality_gate(
    scenes: list[Scene],
    proxy_frames: list[np.ndarray],
    proxy_fps: float,
    thresholds: QualityThresholds = QualityThresholds(),
) -> list[SceneMetrics]:
    return [
        evaluate_scene(scene, proxy_frames, proxy_fps, thresholds)
        for scene in scenes
    ]
