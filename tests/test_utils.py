import pytest

from evalkit.utils import normalize_grader_name


@pytest.mark.parametrize(
    "name, expected",
    [
        ("TEXT_MATCH", "text_match"),
        (" Text_Match ", "text_match"),
        ("field_match_F1", "field_match_f1"),
    ],
    ids=["uppercase", "padding", "mixed-case-with-digits"],
)
def test_grader_name_normalization_trims_and_lowercases(name, expected):
    assert normalize_grader_name(name) == expected


def test_grader_name_rejects_whitespace_only():
    with pytest.raises(ValueError, match="blank"):
        normalize_grader_name("   ")


def test_grader_name_requires_a_string():
    with pytest.raises(TypeError, match="string"):
        normalize_grader_name(123)
