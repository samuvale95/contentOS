"""Shared pytest fixtures.

No real footage exists in this repo yet, so tests exercise the pipeline
against synthetic clips generated with FFmpeg's `lavfi` sources. They are
enough to prove the mechanics (CFR, proxy generation, scene detection,
frame extraction, beat sync, grading) work end-to-end, but do not replace
tuning quality-gate thresholds against real footage (task 3.8 / 7.x).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, capture_output=True, text=True, check=True)


@pytest.fixture(scope="session")
def fixtures_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("fixtures")


@pytest.fixture(scope="session")
def multi_scene_video(fixtures_dir: Path) -> Path:
    """A ~6s, 24fps, 640x360 clip built from 3 visually distinct 2s segments
    so content-based scene detection has real cuts to find. Segments use
    different lavfi generators (not just a hue shift on one source) because
    detection runs on the grayscale analysis proxy, where hue differences on
    an otherwise-identical luma pattern are invisible.
    """
    sources = ["testsrc2=size=640x360:rate=24:duration=2",
               "mandelbrot=size=640x360:rate=24",
               "life=size=640x360:rate=24"]
    segments = []
    for i, source in enumerate(sources):
        seg = fixtures_dir / f"seg{i}.mp4"
        _run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", source,
            "-t", "2",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            str(seg),
        ])
        segments.append(seg)

    concat_list = fixtures_dir / "concat.txt"
    concat_list.write_text("".join(f"file '{seg}'\n" for seg in segments))

    out_path = fixtures_dir / "multi_scene.mp4"
    _run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy",
        str(out_path),
    ])
    return out_path


@pytest.fixture(scope="session")
def click_track_wav(fixtures_dir: Path) -> Path:
    """A ~6s, 120 BPM click track (2 beats/sec) for beat-sync tests — a
    deterministic ground truth `librosa.beat.beat_track` should recover
    cleanly, unlike an arbitrary music track.
    """
    out_path = fixtures_dir / "click_120bpm.wav"

    # Click track: a short blip repeated every 0.5s (120 BPM = 2 beats/sec).
    _run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", "sine=frequency=1000:duration=0.05",
        str(fixtures_dir / "click.wav"),
    ])
    click = fixtures_dir / "click.wav"
    n_clicks = 12  # 6s at 120bpm = 12 beats
    inputs: list[str] = []
    filter_parts = []
    for i in range(n_clicks):
        inputs += ["-i", str(click)]
        delay_ms = int(i * 500)
        filter_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[a{i}]")
    mix_inputs = "".join(f"[a{i}]" for i in range(n_clicks))
    filter_complex = ";".join(filter_parts) + f";{mix_inputs}amix=inputs={n_clicks}:duration=longest[out]"

    _run([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[out]",
        str(out_path),
    ])
    return out_path
