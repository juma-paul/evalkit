import json

import pytest

from evalkit.schema import Case, load_dataset


def test_load_dataset_reads_one_case(tmp_path):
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


def test_load_dataset_rejects_malformed_json(tmp_path, valid_row):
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
