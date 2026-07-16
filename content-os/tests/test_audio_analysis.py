from pathlib import Path

import pytest

from core.audio_analysis import analyze_track, nearest_beat


def test_analyze_track_recovers_bpm_from_click_track(click_track_wav: Path):
    analysis = analyze_track(click_track_wav)
    # 120 BPM click track; librosa's beat tracker can lock onto a half/double
    # tempo octave error, so accept 60/120/240 as all "correct".
    assert (
        analysis.bpm == pytest.approx(60.0, abs=5)
        or analysis.bpm == pytest.approx(120.0, abs=5)
        or analysis.bpm == pytest.approx(240.0, abs=5)
    )


def test_analyze_track_produces_beat_grid(click_track_wav: Path):
    analysis = analyze_track(click_track_wav)
    assert len(analysis.beat_times_s) >= 4
    assert all(b2 > b1 for b1, b2 in zip(analysis.beat_times_s, analysis.beat_times_s[1:]))


def test_downbeats_are_subset_of_beats(click_track_wav: Path):
    analysis = analyze_track(click_track_wav, beats_per_bar=4)
    assert set(analysis.downbeat_times_s).issubset(set(analysis.beat_times_s))
    assert len(analysis.downbeat_times_s) == pytest.approx(len(analysis.beat_times_s) / 4, abs=1)


def test_energy_curve_matches_time_axis_length(click_track_wav: Path):
    analysis = analyze_track(click_track_wav)
    assert len(analysis.energy_curve) == len(analysis.energy_times_s)
    assert len(analysis.energy_curve) > 0


def test_nearest_beat_snaps_to_closest_grid_point():
    grid = [0.0, 0.5, 1.0, 1.5, 2.0]
    assert nearest_beat(grid, 0.6) == pytest.approx(0.5)
    assert nearest_beat(grid, 0.76) == pytest.approx(1.0)


def test_nearest_beat_handles_empty_grid():
    assert nearest_beat([], 1.23) == 1.23
