"""Exceptions raised by astragal."""


class FormulaSyntaxError(ValueError):
    """A formula string could not be tokenized or parsed.

    ``str(error)`` shows the message, the formula and a caret under the problem::

        unexpected character '#'
          3d6 # 2
              ^
    """

    def __init__(self, message: str, formula: str, position: int) -> None:
        super().__init__(message)
        self.message = message
        self.formula = formula
        self.position = position

    def __str__(self) -> str:
        return f"{self.message}\n  {self.formula}\n  {' ' * self.position}^"


class FormulaCheckError(FormulaSyntaxError):
    """A formula parsed, but its parts don't fit together: an operator needs a value its
    operand doesn't have, or would discard an outcome. Found before any dice are rolled.

    A subclass of FormulaSyntaxError, so code that catches that catches this too.
    """


class UnknownNameError(KeyError):
    """A result was asked for a value it doesn't have. Subclasses say which kind."""

    kind = "value"

    def __init__(self, name: str, available: list[str]) -> None:
        super().__init__(name)
        self.name = name
        self.available = available

    def __str__(self) -> str:
        # KeyError's own __str__ shows repr(args[0]); give a readable message instead.
        names = ", ".join(repr(n) for n in self.available) or "none"
        return f"result has no {self.kind} {self.name!r} (it has: {names})"


class UnknownCounterError(UnknownNameError):
    kind = "counter"


class UnknownOutcomeError(UnknownNameError):
    kind = "outcome"


class RollError(ValueError):
    """A formula parsed but can't be rolled: a 0-sided die, too many dice, `/ 0`, `kh`
    applied to a number instead of dice, and so on."""


class RecordFormatError(ValueError):
    """Saved roll-record data isn't a valid record: bad JSON, a missing or unexpected
    key, a wrong type, or a format this version doesn't read."""


class PackConflictError(ValueError):
    """Packs loaded into one roller define clashing syntax. Raised when the roller is built."""
