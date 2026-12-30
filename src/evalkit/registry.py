from evalkit.utils import normalize_grader_name


class GraderRegistry:
    def __init__(self):
        self._graders = {}

    def register(self, name, grader):
        normalized_name = normalize_grader_name(name)
        if normalized_name in self._graders:
            raise ValueError(f"{normalized_name} is already registered")

        if not callable(grader):
            raise TypeError("grader must be callable")

        self._graders[normalized_name] = grader

    def resolve(self, name):
        normalized_name = normalize_grader_name(name)
        if normalized_name not in self._graders:
            raise KeyError(f"Unknown grader: {normalized_name}")

        return self._graders[normalized_name]
