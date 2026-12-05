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


class PackConflictError(ValueError):
    """Packs loaded into one roller define clashing syntax. Raised when the roller is built."""
