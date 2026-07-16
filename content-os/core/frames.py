"""Scene detection + multi-frame extraction.

Fix C (v7 -> revised v8): 3 frames per scene (start/mid/end), not a single
centered frame. Claude uses these to reason about motion continuity between
scenes (flow_reason), which a single frame can't convey.

Decision 1 (design.md): scenes get a stable scene_id, not a raw timestamp.
Claude classifies against scene_id; assemble.py resolves real timestamps.
Scene boundaries are stored in seconds (not proxy frame numbers) so they
stay valid when mapped back onto the full-res source, whose fps may differ
from the 24fps analysis proxy.
"""

from __future__ import annotations

import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from scenedetect import SceneManager, open_video
from scenedetect.detectors import ContentDetector


@dataclass(frozen=True)
class Scene:
    scene_id: str
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


@dataclass(frozen=True)
class SceneFrames:
    scene_id: str
    start_frame: Path
    mid_frame: Path
    end_frame: Path


def detect_scenes(
    proxy_path: Path,
    threshold: float = 27.0,
    min_scene_len_s: float = 0.6,
) -> list[Scene]:
    """Detect scene boundaries on the analysis proxy."""
    video = open_video(str(proxy_path))
    proxy_fps = float(video.frame_rate or 24.0)
    min_scene_len = max(1, int(min_scene_len_s * proxy_fps))

    scene_manager = SceneManager()
    scene_manager.add_detector(
        ContentDetector(threshold=threshold, min_scene_len=min_scene_len)
    )
    scene_manager.detect_scenes(video)
    raw_scenes = scene_manager.get_scene_list()

    return [
        Scene(
            scene_id=f"scn_{uuid.uuid4().hex[:10]}",
            start_s=start_tc.seconds,
            end_s=end_tc.seconds,
        )
        for start_tc, end_tc in raw_scenes
    ]


def extract_key_frames(source_path: Path, scene: Scene, out_dir: Path) -> SceneFrames:
    """Extract start/mid/end frames for a scene from the full-res CFR source
    (not the grayscale proxy — these are for Claude's vision input).
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    # Nudge start/end slightly inward so we don't land exactly on a
    # scene-cut boundary frame, which is often a blend of both neighbors.
    edge_pad_s = min(0.05, scene.duration_s / 4)
    positions = {
        "start": scene.start_s + edge_pad_s,
        "mid": (scene.start_s + scene.end_s) / 2,
        "end": max(scene.start_s + edge_pad_s, scene.end_s - edge_pad_s),
    }

    paths = {}
    for label, ts in positions.items():
        out_path = out_dir / f"{scene.scene_id}_{label}.jpg"
        _extract_frame_at(source_path, ts, out_path)
        paths[label] = out_path

    return SceneFrames(
        scene_id=scene.scene_id,
        start_frame=paths["start"],
        mid_frame=paths["mid"],
        end_frame=paths["end"],
    )


def _extract_frame_at(source_path: Path, timestamp_s: float, out_path: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{max(timestamp_s, 0.0):.3f}",
        "-i", str(source_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
