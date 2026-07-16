"""Low-resolution analysis proxy generation.

Fix A (v7, now also feeds the quality gate): all optical-flow-based metrics
run on a 320x180 grayscale, 24fps proxy — never on full-res footage. Two
reasons: (1) Farneback optical flow needs temporal continuity, so the proxy
must never drop frames once it's been generated, and (2) full-res analysis
would be far too slow to run per-scene across GB of footage.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class ProxySpec:
    width: int = 320
    height: int = 180
    fps: int = 24


def generate_proxy(path: Path, out_path: Path, spec: ProxySpec = ProxySpec()) -> Path:
    """Generate the grayscale analysis proxy for a CFR source video."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={spec.width}:{spec.height},fps={spec.fps},format=gray"
    cmd = [
        "ffmpeg", "-y", "-i", str(path),
        "-vf", vf,
        "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_path


def iter_frames(path: Path):
    """Yield (frame_index, grayscale ndarray) for every frame of a proxy file.

    Raises if the proxy's actual frame count deviates from what its reported
    duration/fps implies by more than a couple of frames — a symptom of
    frame drops that would corrupt optical-flow continuity.
    """
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise IOError(f"could not open proxy video: {path}")

    reported_fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    reported_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0

    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame.ndim == 3:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            yield idx, frame
            idx += 1
    finally:
        cap.release()

    if reported_count and abs(idx - reported_count) > 2:
        raise ValueError(
            f"proxy frame drop detected in {path}: read {idx} frames, "
            f"container reports {reported_count} (fps={reported_fps})"
        )


def load_frames(path: Path) -> list[np.ndarray]:
    """Materialize all proxy frames into memory. Fine at 320x180; not meant
    for full-res footage."""
    return [frame for _, frame in iter_frames(path)]
