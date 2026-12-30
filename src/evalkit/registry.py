from evalkit.schema import Case
from evalkit.utils import normalize_grader_name


class GraderRegistry:
    def __init__(self):
        self._graders = {}
        self._validators = {}

    def register(self, name, grader, *, validate=None):
        normalized_name = normalize_grader_name(name)
        if normalized_name in self._graders:
            raise ValueError(f"{normalized_name} is already registered")

        if not callable(grader):
            raise TypeError("grader must be callable")

        if validate is not None and not callable(validate):
            raise TypeError("validate must be callable")

        self._graders[normalized_name] = grader
        self._validators[normalized_name] = validate

    def resolve(self, name):
        normalized_name = normalize_grader_name(name)
        if normalized_name not in self._graders:
            raise KeyError(f"Unknown grader: {normalized_name}")

        return self._graders[normalized_name]

    def validate_case(self, case: Case) -> None:
        for name in case.graders:
            self.resolve(name)
            validate = self._validators.get(name)
            if validate is not None:
                validate(case)
