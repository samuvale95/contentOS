"""FFmpeg probe + constant-frame-rate (CFR) normalization.

Fix G (v7, still critical in v8): raw footage is frequently variable frame
rate (VFR). VFR breaks the temporal-continuity assumption optical flow
depends on, and makes beat-synced cuts drift — a desynced cut is obvious
immediately. Every file must be normalized to CFR before any other ingest
stage touches it.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProbeResult:
    path: Path
    duration_s: float
    width: int
    height: int
    fps: float
    is_vfr: bool
    codec: str
    has_audio: bool


def _parse_rate(rate: str) -> float:
    num, _, den = rate.partition("/")
    den = den or "1"
    try:
        denom = float(den)
        return float(num) / denom if denom else 0.0
    except ValueError:
        return 0.0


def probe(path: Path) -> ProbeResult:
    """Run ffprobe and detect whether the source is variable frame rate."""
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)

    streams = data.get("streams", [])
    video_stream = next(s for s in streams if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in streams)

    avg_fps = _parse_rate(video_stream.get("avg_frame_rate", "0/0"))
    r_fps = _parse_rate(video_stream.get("r_frame_rate", "0/0"))
    fps = r_fps or avg_fps
    # avg_frame_rate and r_frame_rate diverge on VFR sources (avg reflects the
    # true average, r is the stream's nominal/max rate).
    is_vfr = bool(avg_fps and r_fps and abs(avg_fps - r_fps) > 0.05)

    duration_s = float(data.get("format", {}).get("duration") or video_stream.get("duration") or 0.0)

    return ProbeResult(
        path=path,
        duration_s=duration_s,
        width=int(video_stream["width"]),
        height=int(video_stream["height"]),
        fps=fps,
        is_vfr=is_vfr,
        codec=video_stream.get("codec_name", "unknown"),
        has_audio=has_audio,
    )


def to_cfr(path: Path, out_path: Path, fps: float | None = None) -> Path:
    """Re-encode to constant frame rate.

    Defaults to the source's own detected fps (rounded) rather than forcing
    a fixed rate here — the 320x180/24fps normalization is the analysis
    proxy's job (see downsample.py), not the ingest master's.
    """
    if fps is None:
        fps = probe(path).fps or 30.0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(path),
        "-vsync", "cfr", "-r", f"{fps:.6f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_path


def ensure_cfr(path: Path, work_dir: Path) -> tuple[Path, ProbeResult]:
    """Probe a source; re-encode to CFR only if it's actually VFR.

    Returns the path to use downstream (original if already CFR, else the
    re-encoded copy) and the probe result for the *original* file.
    """
    result = probe(path)
    if not result.is_vfr:
        return path, result

    out_path = work_dir / f"{path.stem}.cfr.mp4"
    to_cfr(path, out_path, fps=result.fps)
    return out_path, result
