"""Quality-gate metrics, exercised against synthetic frame sequences built
by cropping a moving window over a fixed textured canvas — this gives
deterministic, controllable motion (clean pan / oscillation / shake / roll)
without depending on real footage, which doesn't exist in this repo yet.
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from core.frames import Scene
from core.quality_gate import (
    QualityThresholds,
    compute_jerk,
    compute_oscillation_energy,
    compute_roll_deg,
    evaluate_scene,
    trim_movement,
)

CANVAS_SIZE = (700, 1000)  # h, w
CROP = (180, 320)  # h, w
FPS = 24.0


def _canvas(seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 255, CANVAS_SIZE, dtype=np.uint8)
    return cv2.GaussianBlur(noise, (0, 0), 2.5)


def _crop(canvas: np.ndarray, x: float, y: float) -> np.ndarray:
    h, w = CROP
    x, y = int(round(x)), int(round(y))
    return canvas[y:y + h, x:x + w]


def make_pan_frames(n: int = 30, dx: float = 2.0, dy: float = 0.0) -> list[np.ndarray]:
    canvas = _canvas()
    return [_crop(canvas, 60 + i * dx, 60 + i * dy) for i in range(n)]


def make_shaky_frames(n: int = 30, seed: int = 7) -> list[np.ndarray]:
    canvas = _canvas()
    rng = np.random.default_rng(seed)
    return [_crop(canvas, 200 + rng.uniform(-12, 12), 200 + rng.uniform(-12, 12)) for _ in range(n)]


def make_oscillating_frames(n: int = 48, amplitude: float = 10.0, freq_hz: float = 1.0) -> list[np.ndarray]:
    canvas = _canvas()
    frames = []
    for i in range(n):
        t = i / FPS
        dx = amplitude * np.sin(2 * np.pi * freq_hz * t)
        frames.append(_crop(canvas, 300 + dx, 300))
    return frames


def make_rotating_frames(n: int = 20, total_deg: float = 15.0) -> list[np.ndarray]:
    canvas = _canvas()
    h, w = CROP
    frames = []
    base = _crop(canvas, 250, 250)
    center = (w / 2, h / 2)
    for i in range(n):
        angle = total_deg * (i / max(n - 1, 1))
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        frames.append(cv2.warpAffine(base, matrix, (w, h)))
    return frames


class TestJerk:
    def test_clean_pan_has_low_jerk(self):
        magnitude_series = np.full(20, 2.0)  # constant velocity == zero acceleration
        assert compute_jerk(magnitude_series) == pytest.approx(0.0, abs=1e-6)

    def test_sudden_spike_has_high_jerk(self):
        magnitude_series = np.concatenate([np.full(10, 2.0), [20.0], np.full(9, 2.0)])
        assert compute_jerk(magnitude_series) > 5.0


class TestOscillation:
    def test_flat_signal_has_no_band_energy(self):
        magnitude_series = np.full(48, 3.0)
        energy = compute_oscillation_energy(magnitude_series, FPS, (0.5, 2.0))
        assert energy == pytest.approx(0.0, abs=1e-6)

    def test_1hz_signal_concentrates_energy_in_band(self):
        t = np.arange(48) / FPS
        magnitude_series = 5.0 + 3.0 * np.sin(2 * np.pi * 1.0 * t)
        energy = compute_oscillation_energy(magnitude_series, FPS, (0.5, 2.0))
        assert energy > 0.8

    def test_high_frequency_signal_falls_outside_band(self):
        t = np.arange(48) / FPS
        magnitude_series = 5.0 + 3.0 * np.sin(2 * np.pi * 8.0 * t)
        energy = compute_oscillation_energy(magnitude_series, FPS, (0.5, 2.0))
        assert energy < 0.2


class TestRoll:
    def test_static_crop_has_near_zero_roll(self):
        frames = make_pan_frames(n=2, dx=0.0)
        roll = compute_roll_deg(frames[0], frames[-1])
        assert abs(roll) < 1.0

    def test_rotated_frames_detect_roll(self):
        frames = make_rotating_frames(total_deg=15.0)
        roll = compute_roll_deg(frames[0], frames[-1])
        assert abs(roll) > 3.0


class TestTrimMovement:
    def test_trims_500ms_from_each_end(self):
        scene = Scene(scene_id="scn_x", start_s=0.0, end_s=4.0)
        trimmed = trim_movement(scene, trim_ms=500.0)
        assert trimmed.start_s == pytest.approx(0.5)
        assert trimmed.end_s == pytest.approx(3.5)

    def test_short_scene_falls_back_to_proportional_trim(self):
        scene = Scene(scene_id="scn_y", start_s=0.0, end_s=0.6)
        trimmed = trim_movement(scene, trim_ms=500.0)
        assert trimmed.end_s > trimmed.start_s


class TestEvaluateScene:
    def _scene_for(self, n_frames: int) -> Scene:
        return Scene(scene_id="scn_test", start_s=0.0, end_s=n_frames / FPS)

    def test_clean_pan_passes(self):
        # Small total displacement keeps tracked features in-frame for the
        # roll check; sharpness is gated off since this fixture's blurred
        # synthetic texture isn't representative of real footage sharpness —
        # this test isolates the motion-quality metrics, not sharpness.
        frames = make_pan_frames(n=30, dx=1.0)
        scene = self._scene_for(len(frames))
        thresholds = QualityThresholds(movement_trim_ms=50.0, sharpness_min=0.0)
        metrics = evaluate_scene(scene, frames, FPS, thresholds)
        assert metrics.passed, metrics.fail_reasons

    def test_shaky_footage_fails_on_stability_or_jerk(self):
        frames = make_shaky_frames(n=40)
        scene = self._scene_for(len(frames))
        thresholds = QualityThresholds(movement_trim_ms=100.0)
        metrics = evaluate_scene(scene, frames, FPS, thresholds)
        assert not metrics.passed
        assert {"stability", "jerk"} & set(metrics.fail_reasons)

    def test_oscillating_footage_fails_on_oscillation(self):
        # Flow *magnitude* is rectified (always non-negative), so a position
        # oscillating at f Hz shows up around 2f Hz in the magnitude signal;
        # 0.7Hz position lands safely inside the 0.5-2Hz detection band.
        frames = make_oscillating_frames(n=48, amplitude=12.0, freq_hz=0.7)
        scene = self._scene_for(len(frames))
        thresholds = QualityThresholds(movement_trim_ms=50.0, sharpness_min=0.0)
        metrics = evaluate_scene(scene, frames, FPS, thresholds)
        assert "oscillation" in metrics.fail_reasons

    def test_rotating_horizon_fails_on_roll(self):
        frames = make_rotating_frames(n=20, total_deg=20.0)
        scene = self._scene_for(len(frames))
        thresholds = QualityThresholds(movement_trim_ms=0.0)
        metrics = evaluate_scene(scene, frames, FPS, thresholds)
        assert "roll" in metrics.fail_reasons

    def test_too_short_scene_fails_with_explicit_reason(self):
        frames = make_pan_frames(n=1)
        scene = self._scene_for(len(frames))
        metrics = evaluate_scene(scene, frames, FPS)
        assert not metrics.passed
        assert metrics.fail_reasons == ["insufficient_frames_after_trim"]
