from dataclasses import dataclass


@dataclass
class Case:
    id: str
    input: dict[str, object]
    graders: list[str]

    def __post_init__(self) -> None:
        if not isinstance(self.graders, list):
            raise TypeError("graders should contain a list of strings!")

        if not self.graders:
            raise ValueError("graders list is empty!")

        if not all(isinstance(grader, str) for grader in self.graders):
            raise TypeError("graders contain non-string elements!")

        self.graders = [grader.strip().lower() for grader in self.graders]

        if not all(self.graders):
            raise ValueError("graders contains blank name(s)!")

        if len(self.graders) != len(set(self.graders)):
            raise ValueError("graders contains duplicate entries!")

        if not isinstance(self.id, str):
            raise TypeError("'id' should be of type 'string'")

        if not self.id.strip():
            raise ValueError("id can not be blank")

        if not isinstance(self.input, dict):
            raise TypeError("input must be a dictionary")

        if not all(isinstance(key, str) for key in self.input):
            raise TypeError("input keys must be strings")
