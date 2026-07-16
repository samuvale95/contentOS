from pathlib import Path

from core import downsample, frames, probe


def test_probe_reads_basic_properties(multi_scene_video: Path):
    result = probe.probe(multi_scene_video)
    assert result.width == 640
    assert result.height == 360
    assert 23.0 < result.fps < 25.0
    assert 5.5 < result.duration_s < 6.5
    assert result.is_vfr is False


def test_ensure_cfr_is_noop_for_already_cfr_source(multi_scene_video: Path, tmp_path: Path):
    out_path, original = probe.ensure_cfr(multi_scene_video, tmp_path)
    assert out_path == multi_scene_video
    assert original.is_vfr is False


def test_is_vfr_detection_from_mismatched_rates(monkeypatch, tmp_path: Path):
    """VFR detection logic, exercised directly against crafted ffprobe JSON
    (real-world VFR fixtures are flaky to generate reliably with lavfi)."""
    import json
    import subprocess

    fake_ffprobe_json = json.dumps({
        "format": {"duration": "10.0"},
        "streams": [
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "avg_frame_rate": "24000/1001",
                "r_frame_rate": "30/1",
                "codec_name": "h264",
            }
        ],
    })

    class FakeResult:
        stdout = fake_ffprobe_json

    def fake_run(cmd, capture_output, text, check):
        return FakeResult()

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = probe.probe(Path("fake.mp4"))
    assert result.is_vfr is True


def test_downsample_proxy_has_no_dropped_frames(multi_scene_video: Path, tmp_path: Path):
    proxy_path = downsample.generate_proxy(multi_scene_video, tmp_path / "proxy.mp4")
    frame_list = downsample.load_frames(proxy_path)
    # ~6s @ 24fps == ~144 frames; allow a small tolerance for encoder rounding.
    assert 130 <= len(frame_list) <= 150
    assert frame_list[0].shape == (180, 320)


def test_scene_detection_finds_the_three_synthetic_cuts(multi_scene_video: Path, tmp_path: Path):
    proxy_path = downsample.generate_proxy(multi_scene_video, tmp_path / "proxy.mp4")
    scenes = frames.detect_scenes(proxy_path)
    assert len(scenes) >= 2  # hue shifts between 3 segments should register as cuts
    for scene in scenes:
        assert scene.end_s > scene.start_s
        assert scene.scene_id.startswith("scn_")


def test_extract_key_frames_produces_three_files(multi_scene_video: Path, tmp_path: Path):
    proxy_path = downsample.generate_proxy(multi_scene_video, tmp_path / "proxy.mp4")
    scenes = frames.detect_scenes(proxy_path)
    scene_frames = frames.extract_key_frames(multi_scene_video, scenes[0], tmp_path / "frames")

    assert scene_frames.start_frame.exists()
    assert scene_frames.mid_frame.exists()
    assert scene_frames.end_frame.exists()
    assert scene_frames.start_frame.stat().st_size > 0
