import pytest

from evalkit.runner import run_batch
from evalkit.schema import Case, Output


def test_bad_second_case_prevents_all_calls():
    first = Case(
        id="inv-1",
        input={"document": "a.pdf"},
        graders=["text_match"],
        expected={"text": "HOLD"},
    )
    second = Case(id="inv-2", input={"document": "b.pdf"}, graders=["text_match"])

    def router(payload):
        pytest.fail("The invoice router must not run")

    with pytest.raises(ValueError, match=r"inv-2.*expected\.text"):
        run_batch([first, second], router, required_text="document")


@pytest.mark.parametrize(
    "change, problem",
    [
        ({"id": "a"}, "Duplicate case ID"),
        ({"input": {"prompt": " "}}, "prompt"),
        ({"graders": ["text_match", "unknown"]}, "Unknown grader"),
        ({"expected": {"text": 42}}, r"expected\.text"),
        ({"grader_options": {"text_match": {"ignore_case": "no"}}}, "ignore_case"),
        ({"graders": ["contains"], "expected": {"text": " "}}, "nonblank"),
        (
            {"graders": ["contains"], "grader_options": {"contains": {"mode": "bad"}}},
            "mode",
        ),
    ],
)
def test_invalid_batch_makes_zero_calls(change, problem):
    data = {
        "id": "b",
        "input": {"prompt": "Capital of South Sudan?"},
        "graders": ["text_match"],
        "expected": {"text": "Juba"},
    }
    first = Case.model_validate(data | {"id": "a"})
    second = Case.model_validate(data | change)

    def system(payload):
        pytest.fail("The system must not run")

    with pytest.raises(ValueError, match=problem):
        run_batch([first, second], system)


def test_valid_batch_calls_each_case_once():
    cases = [
        Case(
            id=ref,
            input={"document": doc},
            graders=["text_match"],
            expected={"text": route},
        )
        for ref, doc, route in [("inv-1", "a.pdf", "HOLD"), ("inv-2", "b.pdf", "PAY")]
    ]
    calls = []

    def router(payload):
        calls.append(payload.copy())
        return "HOLD" if payload["document"] == "a.pdf" else "PAY"

    outputs = run_batch(cases, router, required_text="document")

    assert calls == [{"document": "a.pdf"}, {"document": "b.pdf"}]
    assert outputs == {"inv-1": Output(text="HOLD"), "inv-2": Output(text="PAY")}


def test_empty_batch_is_invalid():
    with pytest.raises(ValueError, match="empty"):
        run_batch([], lambda payload: "Juba")
