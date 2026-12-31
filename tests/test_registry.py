import pytest

from evalkit.graders import contains, text_match
from evalkit.registry import GraderRegistry


def test_registry_resolves_the_registered_function():
    registry = GraderRegistry()
    registry.register("text_match", text_match)

    assert registry.resolve("text_match") is text_match


def test_duplicate_registration_preserves_the_original_grader():
    """Replacing a grader silently could change the verdict of an unchanged case."""
    registry = GraderRegistry()
    registry.register("check", text_match)

    with pytest.raises(ValueError, match="already registered"):
        registry.register("check", contains)

    assert registry.resolve("check") is text_match


def test_register_normalizes_grader_name():
    registry = GraderRegistry()
    registry.register(" TEXT_MATCH ", text_match)

    assert registry.resolve("text_match") is text_match


def test_resolve_normalizes_grader_name():
    registry = GraderRegistry()
    registry.register("text_match", text_match)

    assert registry.resolve(" TEXT_MATCH ") is text_match


def test_registry_rejects_non_callable_grader():
    registry = GraderRegistry()

    with pytest.raises(TypeError, match="callable"):
        registry.register("text_match", 123)


def test_registry_rejects_unknown_grader():
    registry = GraderRegistry()

    with pytest.raises(KeyError, match="Unknown grader"):
        registry.resolve("nonexistent")
