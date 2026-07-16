"""Music track analysis: beat grid, downbeat, BPM, energy profile.

Decision 2 (design.md): the music track is analyzed once, independently of
footage. Its beat grid becomes the set of admissible cut points in
assembly (core/assemble.py) — scene selection and cut timing are decoupled.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np


@dataclass(frozen=True)
class TrackAnalysis:
    path: Path
    bpm: float
    beat_times_s: list[float]
    downbeat_times_s: list[float]
    energy_curve: list[float]
    energy_times_s: list[float]
    duration_s: float


def analyze_track(path: Path, beats_per_bar: int = 4) -> TrackAnalysis:
    y, sr = librosa.load(str(path), sr=None, mono=True)
    duration_s = float(librosa.get_duration(y=y, sr=sr))

    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    bpm = float(np.asarray(tempo).flatten()[0]) if np.size(tempo) else 0.0
    beat_times_s = librosa.frames_to_time(beat_frames, sr=sr).tolist()

    # librosa has no standalone downbeat tracker; approximate assuming a
    # constant time signature (default 4/4) — every Nth beat starting from
    # the first is treated as a downbeat. Good enough for V0.5's "quantize
    # cuts to the beat" use case; a proper downbeat model is not in scope.
    downbeat_times_s = beat_times_s[0::beats_per_bar]

    rms = librosa.feature.rms(y=y)[0]
    energy_times_s = librosa.frames_to_time(np.arange(len(rms)), sr=sr).tolist()

    return TrackAnalysis(
        path=path,
        bpm=bpm,
        beat_times_s=beat_times_s,
        downbeat_times_s=downbeat_times_s,
        energy_curve=rms.tolist(),
        energy_times_s=energy_times_s,
        duration_s=duration_s,
    )


def nearest_beat(beat_times_s: list[float], target_s: float) -> float:
    """Snap an arbitrary timestamp to the nearest beat in the grid."""
    if not beat_times_s:
        return target_s
    arr = np.asarray(beat_times_s)
    idx = int(np.argmin(np.abs(arr - target_s)))
    return float(arr[idx])
