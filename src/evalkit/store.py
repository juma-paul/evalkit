import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    dataset_fingerprint TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE IF NOT EXISTS results (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    case_id TEXT NOT NULL,
    output_text TEXT,
    error TEXT,
    latency_ms REAL CHECK (latency_ms >= 0),
    tokens INTEGER CHECK (tokens >= 0),
    cost_usd REAL CHECK (cost_usd >= 0),
    fields_json TEXT,
    tool_calls_json TEXT,
    trace_id TEXT,
    task_scores_json TEXT NOT NULL,
    operational_scores_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    PRIMARY KEY (run_id, case_id)
) STRICT;
"""


@contextmanager
def open_db(db_path: str | Path) -> Generator[sqlite3.Connection]:
    with closing(sqlite3.connect(db_path, autocommit=True)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        db.autocommit = False
        with db:
            yield db
