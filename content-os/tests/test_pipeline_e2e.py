"""Full-chain smoke test (task 7.1): ingest -> quality gate -> beat-synced
assembly -> grade -> decision logging, run end to end via pipeline.run().

This proves the craft layer's mechanics work together, but it is NOT the
real validation the source doc asks for (task 7.2: re-apply `would_publish`
against the footage that failed in V0). No real V0 footage exists in this
repo — that comparison needs the user's actual footage and is out of reach
here. Thresholds below are deliberately loosened from config.yaml's
defaults because the synthetic lavfi fixtures aren't representative real
footage (see tests/conftest.py) and would otherwise fail the gate for
reasons that have nothing to do with the pipeline's correctness.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import pipeline
from core.decisions import get_connection


@pytest.fixture()
def lenient_config(tmp_path: Path) -> Path:
    config = {
        "general": {"proxy_width": 320, "proxy_height": 180, "proxy_fps": 24},
        "quality_gate": {
            "sharpness_min": 0.0,
            "brightness_min": 0.0,
            "brightness_max": 255.0,
            "motion_score_min": 0.0,
            "stability_max": 1e9,
            "jerk_max": 1e9,
            "oscillation_band_hz": [0.5, 2.0],
            "oscillation_energy_max": 1.0,
            "roll_max_deg": 1e9,
            "movement_trim_ms": 100.0,
        },
        "beat_sync": {"duration_tolerance_s": 0.5, "max_stretch_factor": 3.0},
        "grade": {"normalize": True, "lut": None},
        "paths": {
            "music_library": "library/music",
            "lut_library": "library/luts",
            "db": "db/content_os.duckdb",
            "io_input": "io/input",
            "io_work": "io/work",
            "io_output": "io/output",
        },
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config))
    return config_path


def test_pipeline_runs_end_to_end_on_synthetic_footage(
    multi_scene_video: Path, click_track_wav: Path, lenient_config: Path, tmp_path: Path
):
    output_path = tmp_path / "output" / "final.mp4"

    result_path = pipeline.run(
        source=multi_scene_video,
        track=click_track_wav,
        output=output_path,
        lut=None,
        video_id="smoke_test_video",
        config_path=lenient_config,
    )

    assert result_path == output_path
    assert output_path.exists()
    assert output_path.stat().st_size > 0

    db_path = lenient_config.parent / "db" / "content_os.duckdb"
    con = get_connection(db_path)
    try:
        rows = con.execute(
            "SELECT scene_id, azione_utente FROM decisions WHERE video_id = ?",
            ["smoke_test_video"],
        ).fetchall()
    finally:
        con.close()

    assert len(rows) >= 1
    assert all(action == "kept" for _, action in rows)
