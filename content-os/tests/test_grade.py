from pathlib import Path

import cv2
import numpy as np
import pytest

from core.grade import (
    ClipStats,
    build_grade_filter,
    compute_batch_target,
    compute_clip_stats,
    lut_filter,
    normalize_filter,
)


def _write_solid_frame(path: Path, bgr: tuple[int, int, int], size=(40, 40)):
    frame = np.zeros((*size, 3), dtype=np.uint8)
    frame[:, :] = bgr
    cv2.imwrite(str(path), frame)


def test_compute_clip_stats_reads_solid_color(tmp_path: Path):
    path = tmp_path / "frame.jpg"
    _write_solid_frame(path, (200, 100, 50))  # B, G, R
    stats = compute_clip_stats("scn_a", path)
    assert stats.mean_b == pytest.approx(200, abs=1)
    assert stats.mean_g == pytest.approx(100, abs=1)
    assert stats.mean_r == pytest.approx(50, abs=1)


def test_compute_batch_target_averages_across_clips():
    stats = [
        ClipStats("a", mean_luma=100, mean_b=100, mean_g=100, mean_r=100),
        ClipStats("b", mean_luma=200, mean_b=200, mean_g=200, mean_r=200),
    ]
    target = compute_batch_target(stats)
    assert target.mean_luma == pytest.approx(150)
    assert target.mean_b == pytest.approx(150)


def test_compute_batch_target_raises_on_empty():
    with pytest.raises(ValueError):
        compute_batch_target([])


def test_normalize_filter_is_none_when_already_matching_target():
    stats = ClipStats("a", mean_luma=128, mean_b=128, mean_g=128, mean_r=128)
    target = ClipStats("__target__", mean_luma=128, mean_b=128, mean_g=128, mean_r=128)
    assert normalize_filter(stats, target) is None


def test_normalize_filter_nudges_dark_clip_brighter():
    stats = ClipStats("a", mean_luma=80, mean_b=80, mean_g=80, mean_r=80)
    target = ClipStats("__target__", mean_luma=160, mean_b=160, mean_g=160, mean_r=160)
    filt = normalize_filter(stats, target)
    assert filt is not None
    assert "eq=brightness=" in filt
    assert "colorbalance=" in filt
    # Dark clip pulled toward a brighter target -> positive brightness shift.
    brightness_str = filt.split("brightness=")[1].split(":")[0]
    assert float(brightness_str) > 0


def test_normalize_filter_clamps_extreme_shift():
    stats = ClipStats("a", mean_luma=0, mean_b=0, mean_g=0, mean_r=0)
    target = ClipStats("__target__", mean_luma=255, mean_b=255, mean_g=255, mean_r=255)
    filt = normalize_filter(stats, target, max_brightness_shift=0.25)
    brightness_str = filt.split("brightness=")[1].split(":")[0]
    assert float(brightness_str) == pytest.approx(0.25, abs=1e-3)


def test_lut_filter_formats_path():
    result = lut_filter(Path("/library/luts/warm_sunset.cube"))
    assert result == "lut3d=file='/library/luts/warm_sunset.cube'"


def test_build_grade_filter_combines_normalization_and_lut():
    stats = {"scn_a": ClipStats("scn_a", mean_luma=80, mean_b=80, mean_g=80, mean_r=80)}
    target = ClipStats("__target__", mean_luma=160, mean_b=160, mean_g=160, mean_r=160)
    result = build_grade_filter("scn_a", stats, target, lut_path=Path("lut.cube"))
    assert "eq=brightness=" in result
    assert "lut3d=file='lut.cube'" in result


def test_build_grade_filter_skips_missing_clip_stats():
    result = build_grade_filter("scn_unknown", {}, ClipStats("t", 0, 0, 0, 0), lut_path=None)
    assert result is None
