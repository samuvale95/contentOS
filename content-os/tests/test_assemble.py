from pathlib import Path

import pytest

from core import downsample, frames, probe
from core.assemble import AssemblyThresholds, build_timeline, render_timeline
from core.audio_analysis import TrackAnalysis, analyze_track
from core.frames import Scene


def _track(beat_times_s: list[float]) -> TrackAnalysis:
    return TrackAnalysis(
        path=Path("fake.wav"),
        bpm=120.0,
        beat_times_s=beat_times_s,
        downbeat_times_s=beat_times_s[0::4],
        energy_curve=[],
        energy_times_s=[],
        duration_s=beat_times_s[-1] if beat_times_s else 0.0,
    )


class TestBuildTimeline:
    def test_scene_matching_beat_interval_plays_at_natural_speed(self):
        # Beats every 0.5s; a 2.0s scene spans exactly 4 beats.
        beats = [i * 0.5 for i in range(20)]
        scenes = [Scene(scene_id="scn_a", start_s=10.0, end_s=12.0)]
        cuts = build_timeline(scenes, _track(beats))
        assert len(cuts) == 1
        assert cuts[0].speed == pytest.approx(1.0)
        assert not cuts[0].dropped

    def test_small_mismatch_stretches_within_tolerance(self):
        beats = [i * 0.5 for i in range(20)]
        # 2.1s scene vs nearest beat interval of 2.0s -> mismatch 0.1s,
        # within default tolerance (0.15s) -> natural speed, no stretch.
        scenes = [Scene(scene_id="scn_b", start_s=0.0, end_s=2.1)]
        cuts = build_timeline(scenes, _track(beats))
        assert not cuts[0].dropped
        assert cuts[0].speed == pytest.approx(1.0)

    def test_large_mismatch_beyond_stretch_factor_is_dropped(self):
        # Only one beat within reach of the scene: a 6s scene can only snap
        # to a 1s window -> speed=6x, way beyond max_stretch_factor (1.25).
        beats = [0.0, 1.0]
        scenes = [Scene(scene_id="scn_c", start_s=0.0, end_s=6.0)]
        cuts = build_timeline(scenes, _track(beats), AssemblyThresholds(duration_tolerance_s=0.05))
        assert cuts[0].dropped
        assert cuts[0].drop_reason == "duration_mismatch_exceeds_tolerance"

    def test_moderate_mismatch_within_stretch_factor_is_retimed(self):
        # 2.4s scene vs the only reachable 2.0s beat window -> mismatch 0.4s
        # > tolerance, but required speed (2.4/2.0=1.2) is within
        # max_stretch_factor (1.25).
        beats = [0.0, 2.0]
        scenes = [Scene(scene_id="scn_d", start_s=0.0, end_s=2.4)]
        cuts = build_timeline(scenes, _track(beats), AssemblyThresholds(duration_tolerance_s=0.05))
        assert not cuts[0].dropped
        assert cuts[0].speed == pytest.approx(1.2, abs=0.05)

    def test_cursor_advances_across_multiple_scenes(self):
        beats = [i * 0.5 for i in range(40)]
        scenes = [
            Scene(scene_id="scn_1", start_s=0.0, end_s=2.0),
            Scene(scene_id="scn_2", start_s=5.0, end_s=7.0),
        ]
        cuts = build_timeline(scenes, _track(beats))
        assert cuts[0].timeline_start_s == pytest.approx(beats[0])
        assert cuts[1].timeline_start_s == pytest.approx(cuts[0].timeline_end_s)

    def test_raises_without_any_beats(self):
        scenes = [Scene(scene_id="scn_e", start_s=0.0, end_s=2.0)]
        with pytest.raises(ValueError):
            build_timeline(scenes, _track([]))


def test_render_timeline_end_to_end(
    multi_scene_video: Path, click_track_wav: Path, tmp_path: Path
):
    proxy_path = downsample.generate_proxy(multi_scene_video, tmp_path / "proxy.mp4")
    scenes = frames.detect_scenes(proxy_path)
    assert len(scenes) >= 2

    track = analyze_track(click_track_wav)
    cuts = build_timeline(scenes, track, AssemblyThresholds(max_stretch_factor=2.0))
    assert any(not c.dropped for c in cuts)

    source_lookup = {c.scene_id: multi_scene_video for c in cuts}
    out_path = tmp_path / "output" / "final.mp4"
    render_timeline(
        source_lookup, cuts, click_track_wav, out_path, tmp_path / "work"
    )

    assert out_path.exists()
    result = probe.probe(out_path)
    assert result.width > 0 and result.height > 0
    assert result.has_audio
