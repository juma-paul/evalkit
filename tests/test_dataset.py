import hashlib
import json

import pytest

from evalkit.report import compare_runs
from evalkit.runner import evaluate
from evalkit.schema import Case, fingerprint_dataset, load_dataset


def test_load_dataset_matches_an_in_memory_case(tmp_path):
    row = {
        "id": "cap-1",
        "input": {"prompt": "What is the capital of South Sudan?"},
        "graders": ["text_match"],
        "expected": {"text": "Juba"},
        "tags": ["critical"],
    }
    path = tmp_path / "dataset.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    cases = load_dataset(path)

    assert cases == [Case.model_validate(row)]


@pytest.fixture
def valid_row():
    return {
        "id": "cap-1",
        "input": {"prompt": "Capital of South Sudan?"},
        "graders": ["text_match"],
        "expected": {"text": "Juba"},
    }


def test_load_dataset_reports_the_malformed_json_line(tmp_path, valid_row):
    path = tmp_path / "dataset.jsonl"
    path.write_text(json.dumps(valid_row) + "\n{bad json}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=r"line 2\b.*Invalid JSON"):
        load_dataset(path)


def test_load_dataset_rejects_empty_file(tmp_path):
    path = tmp_path / "dataset.jsonl"
    path.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="empty"):
        load_dataset(path)


def test_load_dataset_rejects_duplicate_ids(tmp_path, valid_row):
    path = tmp_path / "dataset.jsonl"
    second = valid_row | {"tags": ["critical"]}
    lines = f"{json.dumps(valid_row)}\n{json.dumps(second)}\n"
    path.write_text(lines, encoding="utf-8")

    with pytest.raises(ValueError, match=r"line 2\b.*Duplicate case ID.*cap-1"):
        load_dataset(path)


def test_dataset_fingerprint_uses_original_bytes(tmp_path, valid_row):
    # Text mode could silently turn the CRLF line ending into LF.
    data = (json.dumps(valid_row) + "\r\n").encode("utf-8")
    original = tmp_path / "dataset.jsonl"
    copy = tmp_path / "copy.jsonl"
    original.write_bytes(data)
    copy.write_bytes(data)

    expected = hashlib.sha256(data).hexdigest()

    assert fingerprint_dataset(original) == expected
    assert fingerprint_dataset(copy) == expected


def test_changed_prompt_prevents_comparison(tmp_path, valid_row):
    """Matching answers cannot make runs comparable if the question changed."""
    path = tmp_path / "dataset.jsonl"

    def evaluate_row(run_id, row):
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        return evaluate(
            load_dataset(path),
            lambda payload: "Juba",
            run_id=run_id,
            dataset_fingerprint=fingerprint_dataset(path),
            policy_version="v1",
        )

    baseline = evaluate_row("baseline", valid_row)
    changed = valid_row | {"input": {"prompt": "What is the capital of South Sudan?"}}
    candidate = evaluate_row("candidate", changed)

    before = baseline.results["cap-1"]
    after = candidate.results["cap-1"]
    assert before.output.text == after.output.text == "Juba"
    assert before.task_scores == after.task_scores
    assert baseline.dataset_fingerprint != candidate.dataset_fingerprint

    with pytest.raises(ValueError, match="Dataset fingerprints differ"):
        compare_runs(baseline, candidate)
