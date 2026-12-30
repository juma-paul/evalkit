import json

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
