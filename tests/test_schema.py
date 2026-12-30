import pytest

from evalkit.schema import Case


def test_case_stores_fields():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=["exact"],
    )
    assert case.id == "cap-1"
    assert case.input == {"prompt": "What is the capital of South Sudan?"}
    assert case.graders == ["exact"]


def test_case_requires_graders():
    with pytest.raises(TypeError, match="graders"):
        Case(id="cap-1", input={"prompt": "What is the capital of South Sudan?"})


def test_case_rejects_empty_graders():
    with pytest.raises(ValueError, match="graders"):
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=[],
        )


@pytest.mark.parametrize("invalid_graders", ["exact", 123, None, False, {}, (), ""])
def test_case_rejects_non_list_graders(invalid_graders):
    with pytest.raises(TypeError, match="graders"):
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=invalid_graders,
        )


@pytest.mark.parametrize(
    "non_string_graders",
    [
        [123],
        [None],
        [False],
        ["exact", 123],
        ["exact", None, "contains"],
    ],
)
def test_case_rejects_non_string_graders(non_string_graders):
    with pytest.raises(TypeError, match="graders"):
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=non_string_graders,
        )


@pytest.mark.parametrize(
    "blank_names",
    [
        [""],
        ["   "],
        ["\t"],
        ["\n"],
        ["exact", ""],
        ["exact", "   "],
    ],
)
def test_case_rejects_blank_grader_names(blank_names):
    with pytest.raises(ValueError, match="graders"):
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=blank_names,
        )


@pytest.mark.parametrize(
    "duplicate_graders",
    [
        ["exact", "exact"],
        ["exact", "contains", "exact"],
        ["judge", "judge", "judge"],
        ["exact", "contains", "contains"],
        ["exact", "EXACT"],
        ["exact", " exact "],
        [" EXACT ", "eXaCt"],
    ],
)
def test_case_rejects_duplicate_graders(duplicate_graders):
    with pytest.raises(ValueError, match="duplicate"):
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=duplicate_graders,
        )


def test_case_normalizes_grader_names():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=[" EXACT ", "Contains", "  Json_F1"],
    )

    assert case.graders == ["exact", "contains", "json_f1"]


@pytest.mark.parametrize("invalid_id", [None, 123])
def test_case_rejects_non_string_id(invalid_id):
    with pytest.raises(TypeError, match="id"):
        Case(
            id=invalid_id,
            input={"prompt": "What is the capital of South Sudan?"},
            graders=["exact"],
        )


@pytest.mark.parametrize("blank_id", ["", "   "])
def test_case_rejects_blank_id(blank_id):
    with pytest.raises(ValueError, match="id"):
        Case(
            id=blank_id,
            input={"prompt": "What is the capital of South Sudan?"},
            graders=["exact"],
        )


@pytest.mark.parametrize("invalid_input", [None, "prompt", [], {1: "value"}])
def test_case_rejects_invalid_input(invalid_input):
    with pytest.raises(TypeError, match="input"):
        Case(id="cap-1", input=invalid_input, graders=["exact"])


@pytest.mark.parametrize("valid_input", [{}, {"amount": 500}])
def test_case_accepts_valid_input(valid_input):
    case = Case(id="cap-1", input=valid_input, graders=["exact"])
    assert case.input == valid_input
