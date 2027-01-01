"""Persist complete evaluation runs and replay their original measurements."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

from evalkit.schema import Output, Result, Run, Score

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
    """Initialize the schema, then commit or roll back the caller's writes together."""
    # SQLite ignores changes to foreign_keys during an active transaction.
    with closing(sqlite3.connect(db_path, autocommit=True)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        db.autocommit = False
        with db:
            yield db


def _encode_optional_json(value: object) -> str | None:
    """Preserve the distinction between an absent field and an empty list or object."""
    return None if value is None else json.dumps(value, allow_nan=False)


def _result_parameters(run_id: str, result: Result) -> dict[str, object]:
    """Prepare named SQL parameters and serialize only the nested values."""
    output = result.output
    return {
        "run_id": run_id,
        "case_id": result.case_id,
        "output_text": output.text,
        "error": output.error,
        "latency_ms": output.latency_ms,
        "tokens": output.tokens,
        "cost_usd": output.cost_usd,
        "fields_json": _encode_optional_json(output.fields),
        "tool_calls_json": _encode_optional_json(output.tool_calls),
        "trace_id": output.trace_id,
        "task_scores_json": json.dumps([asdict(score) for score in result.task_scores]),
        "operational_scores_json": json.dumps(
            [asdict(score) for score in result.operational_scores]
        ),
        "tags_json": json.dumps(result.tags),
    }


def save_run(db_path: str | Path, run: Run) -> None:
    """Save a complete run atomically. Reject duplicate IDs with sqlite3.IntegrityError."""
    with open_db(db_path) as db:
        db.execute(
            """
            INSERT INTO runs (run_id, dataset_fingerprint, policy_version)
            VALUES (?, ?, ?)
            """,
            (run.run_id, run.dataset_fingerprint, run.policy_version),
        )
        db.executemany(
            """
            INSERT INTO results (
                run_id, case_id, output_text, error, latency_ms, tokens,
                cost_usd, fields_json, tool_calls_json, trace_id,
                task_scores_json, operational_scores_json, tags_json
            ) VALUES (
                :run_id, :case_id, :output_text, :error, :latency_ms, :tokens,
                :cost_usd, :fields_json, :tool_calls_json, :trace_id,
                :task_scores_json, :operational_scores_json, :tags_json
            )
            """,
            (_result_parameters(run.run_id, result) for result in run.results.values()),
        )


def _decode_scores(data: str) -> list[Score]:
    return [Score(**item) for item in json.loads(data)]


def _result_from_row(row: sqlite3.Row) -> Result:
    fields = row["fields_json"]
    calls = row["tool_calls_json"]

    output = Output(
        text=row["output_text"],
        error=row["error"],
        latency_ms=row["latency_ms"],
        tokens=row["tokens"],
        cost_usd=row["cost_usd"],
        fields=json.loads(fields) if fields is not None else None,
        tool_calls=json.loads(calls) if calls is not None else None,
        trace_id=row["trace_id"],
    )

    return Result(
        case_id=row["case_id"],
        output=output,
        task_scores=_decode_scores(row["task_scores_json"]),
        operational_scores=_decode_scores(row["operational_scores_json"]),
        tags=json.loads(row["tags_json"]),
    )


def load_run(db_path: str | Path, run_id: str) -> Run:
    """Reconstruct one run from saved data. Raise KeyError for an unknown run ID."""
    # A misspelled path should fail without creating an empty database.
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, autocommit=False)) as db:
        db.row_factory = sqlite3.Row

        metadata = db.execute(
            "SELECT dataset_fingerprint, policy_version FROM runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()

        if metadata is None:
            raise KeyError(f"Unknown run ID: {run_id}")

        run = Run(run_id, metadata["dataset_fingerprint"], metadata["policy_version"])
        rows = db.execute(
            "SELECT * FROM results WHERE run_id = ? ORDER BY rowid",
            (run_id,),
        )
        for result_row in rows:
            run.add_result(_result_from_row(result_row))

        return run


def list_runs(db_path: str | Path) -> list[tuple[str, str]]:
    """Return run IDs and UTC timestamps, newest first."""
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as db:
        # Runs saved in the same second share a timestamp.
        return db.execute(
            "SELECT run_id, saved_at FROM runs ORDER BY saved_at DESC, rowid DESC"
        ).fetchall()
