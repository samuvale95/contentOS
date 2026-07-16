from datetime import datetime
from pathlib import Path

import pytest

from core.decisions import get_connection, init_db, log_decision, log_outcome


def test_init_db_creates_empty_tables(tmp_path: Path):
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)

    con = get_connection(db_path)
    try:
        decisions = con.execute("SELECT * FROM decisions").fetchall()
        outcomes = con.execute("SELECT * FROM outcomes").fetchall()
    finally:
        con.close()

    assert decisions == []
    assert outcomes == []


def test_init_db_is_idempotent(tmp_path: Path):
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)
    init_db(db_path)  # should not raise or wipe existing rows

    con = get_connection(db_path)
    try:
        log_decision(con, "vid_1", "scn_1", "kept")
        con.commit()
    finally:
        con.close()

    init_db(db_path)  # re-init again after a row exists

    con = get_connection(db_path)
    try:
        rows = con.execute("SELECT * FROM decisions").fetchall()
    finally:
        con.close()
    assert len(rows) == 1


def test_log_decision_writes_expected_row(tmp_path: Path):
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)
    con = get_connection(db_path)
    try:
        decision_id = log_decision(
            con, video_id="vid_1", scene_id="scn_1", azione_utente="replaced",
            proposta_da_claude="keep", features={"motion_score": 0.8},
        )
        con.commit()
        row = con.execute(
            "SELECT decision_id, video_id, scene_id, proposta_da_claude, azione_utente "
            "FROM decisions WHERE decision_id = ?", [decision_id]
        ).fetchone()
    finally:
        con.close()

    assert row == (decision_id, "vid_1", "scn_1", "keep", "replaced")


def test_log_decision_rejects_invalid_action(tmp_path: Path):
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)
    con = get_connection(db_path)
    try:
        with pytest.raises(ValueError):
            log_decision(con, "vid_1", "scn_1", azione_utente="deleted")
    finally:
        con.close()


def test_log_outcome_writes_expected_row(tmp_path: Path):
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)
    con = get_connection(db_path)
    try:
        outcome_id = log_outcome(
            con, video_id="vid_1", platform="tiktok", completion_rate=0.42,
            retention_curve=[1.0, 0.9, 0.8], published_at=datetime(2026, 7, 16),
            variante_scelta="1",
        )
        con.commit()
        row = con.execute(
            "SELECT video_id, platform, completion_rate, variante_scelta "
            "FROM outcomes WHERE outcome_id = ?", [outcome_id]
        ).fetchone()
    finally:
        con.close()

    assert row == ("vid_1", "tiktok", 0.42, "1")


def test_decisions_accumulate_without_any_downstream_consumer(tmp_path: Path):
    """Task 6.4 / spec scenario: rows stay valid, queryable history even
    though no distillation job exists yet in V0.5."""
    db_path = tmp_path / "content_os.duckdb"
    init_db(db_path)
    con = get_connection(db_path)
    try:
        for i in range(5):
            log_decision(con, "vid_1", f"scn_{i}", "kept")
        con.commit()
        count = con.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
    finally:
        con.close()
    assert count == 5
