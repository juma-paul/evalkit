import pytest

from evalkit.registry import GraderRegistry


def test_registry_resolves_registered_grader():
    registry = GraderRegistry()

    def exact_match():
        return True

    registry.register("exact", exact_match)
    resolved_grader = registry.resolve("exact")

    assert resolved_grader is exact_match


def test_registry_rejects_duplicate_registration():
    registry = GraderRegistry()

    def func_a():
        return True

    def func_b():
        return True

    registry.register("exact", func_a)

    with pytest.raises(ValueError, match="already registered"):
        registry.register("exact", func_b)

    resolve_grader = registry.resolve("exact")
    assert resolve_grader is func_a


def test_register_normalizes_grader_name():
    registry = GraderRegistry()

    def dummy_func():
        return True

    registry.register(" EXACT ", dummy_func)
    resolved_grader = registry.resolve("exact")

    assert resolved_grader is dummy_func


def test_resolve_normalizes_grader_name():
    registry = GraderRegistry()

    def dummy_func():
        return True

    registry.register("exact", dummy_func)
    resolved_grader = registry.resolve(" EXACT ")

    assert resolved_grader is dummy_func


def test_registry_rejects_non_callable_grader():
    registry = GraderRegistry()

    with pytest.raises(TypeError, match="callable"):
        registry.register("exact", 123)


def test_registry_rejects_unknown_grader():
    registry = GraderRegistry()

    with pytest.raises(KeyError, match="Unknown grader"):
        registry.resolve("nonexistent")
