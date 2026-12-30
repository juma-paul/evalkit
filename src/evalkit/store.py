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
    with closing(sqlite3.connect(db_path, autocommit=True)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        db.autocommit = False
        with db:
            yield db


def _json_or_none(value: object) -> str | None:
    return None if value is None else json.dumps(value, allow_nan=False)


def save_run(db_path: str | Path, run: Run) -> None:
    with open_db(db_path) as db:
        db.execute(
            """
            INSERT INTO runs (run_id, dataset_fingerprint, policy_version)
            VALUES (?, ?, ?)
            """,
            (run.run_id, run.dataset_fingerprint, run.policy_version),
        )

        for result in run.results.values():
            output = result.output
            db.execute(
                """
                INSERT INTO results (
                    run_id, case_id, output_text, error, latency_ms, tokens,
                    cost_usd, fields_json, tool_calls_json, trace_id,
                    task_scores_json, operational_scores_json, tags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    result.case_id,
                    output.text,
                    output.error,
                    output.latency_ms,
                    output.tokens,
                    output.cost_usd,
                    _json_or_none(output.fields),
                    _json_or_none(output.tool_calls),
                    output.trace_id,
                    json.dumps([asdict(s) for s in result.task_scores]),
                    json.dumps([asdict(s) for s in result.operational_scores]),
                    json.dumps(result.tags),
                ),
            )


def _load_scores(data: str) -> list[Score]:
    return [Score(**item) for item in json.loads(data)]


def _load_result(row: sqlite3.Row) -> Result:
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
        task_scores=_load_scores(row["task_scores_json"]),
        operational_scores=_load_scores(row["operational_scores_json"]),
        tags=json.loads(row["tags_json"]),
    )


def load_run(db_path: str | Path, run_id: str) -> Run:
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, autocommit=False)) as db:
        db.row_factory = sqlite3.Row

        row = db.execute(
            "SELECT dataset_fingerprint, policy_version FROM runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()

        if row is None:
            raise KeyError(f"Unknown run ID: {run_id}")

        run = Run(run_id, row["dataset_fingerprint"], row["policy_version"])
        rows = db.execute(
            "SELECT * FROM results WHERE run_id = ? ORDER BY rowid",
            (run_id,),
        )
        for result_row in rows:
            run.add_result(_load_result(result_row))

        return run
