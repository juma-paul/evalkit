import pytest

from evalkit.utils import normalize_grader_name


@pytest.mark.parametrize(
    "name, expected",
    [
        ("EXACT", "exact"),
        (" Exact ", "exact"),
        ("field_match_F1", "field_match_f1"),
    ],
)
def test_normalize_grader_name(name, expected):
    assert normalize_grader_name(name) == expected


def test_normalize_rejects_blank_name():
    with pytest.raises(ValueError, match="blank"):
        normalize_grader_name("   ")


def test_normalize_rejects_non_string():
    with pytest.raises(TypeError, match="string"):
        normalize_grader_name(123)
