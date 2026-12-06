"""The expression tree a formula parses into.

Nodes are immutable. ``str(node)`` gives a compact S-expression, e.g. ``3d6+2`` is
``(+ (d 3 6) 2)``, which makes parse results easy to read and to assert on in tests.

Each node records ``pos``, where it starts in the formula (for an operator node, where
its symbol is), so errors found after parsing can still point at the right place.
``pos`` is ignored by ``==``, so trees compare by shape and content only.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

from astragal.operators import Operator

# Declared first: `type` aliases are evaluated lazily, so the classes can refer to it.
type Expr = Number | Term | Prefix | Infix | Postfix


@dataclass(frozen=True)
class Number:
    value: int
    pos: int = field(default=0, compare=False)

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True)
class Term:
    """An operator with no operands, standing alone as a value: `dF`."""

    op: Operator
    pos: int = field(default=0, compare=False)

    def __str__(self) -> str:
        return self.op.symbol


@dataclass(frozen=True)
class Prefix:
    op: Operator
    operand: Expr
    pos: int = field(default=0, compare=False)

    def __str__(self) -> str:
        return f"({self.op.symbol} {self.operand})"


@dataclass(frozen=True)
class Infix:
    op: Operator
    left: Expr
    right: Expr
    pos: int = field(default=0, compare=False)

    def __str__(self) -> str:
        return f"({self.op.symbol} {self.left} {self.right})"


@dataclass(frozen=True)
class Postfix:
    op: Operator
    operand: Expr
    arg: int | None = None
    pos: int = field(default=0, compare=False)

    def __str__(self) -> str:
        if self.arg is None:
            return f"({self.op.symbol} {self.operand})"
        return f"({self.op.symbol} {self.operand} {self.arg})"


def operators(node: Expr) -> Iterator[Operator]:
    """Every operator in a tree, in evaluation order (operands before their operator)."""
    match node:
        case Number():
            pass
        case Term(op):
            yield op
        case Prefix(op, operand) | Postfix(op, operand):
            yield from operators(operand)
            yield op
        case Infix(op, left, right):
            yield from operators(left)
            yield from operators(right)
            yield op
