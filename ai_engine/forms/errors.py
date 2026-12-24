from typing import Literal

Problem = Literal["missing", "invalid", "ambiguous", "unsupported"]


class ParseError(ValueError):
    def __init__(self, state: Problem, message: str):
        super().__init__(message)
        self.state = state
