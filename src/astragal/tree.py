"""The expression tree a formula parses into.

Nodes are immutable. ``str(node)`` gives a compact S-expression, e.g. ``3d6+2`` is
``(+ (d 3 6) 2)``, which makes parse results easy to read and to assert on in tests.
"""

from dataclasses import dataclass

from astragal.operators import Operator

# Declared first: `type` aliases are evaluated lazily, so the classes can refer to it.
type Expr = Number | Prefix | Infix | Postfix


@dataclass(frozen=True)
class Number:
    value: int

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True)
class Prefix:
    op: Operator
    operand: Expr

    def __str__(self) -> str:
        return f"({self.op.symbol} {self.operand})"


@dataclass(frozen=True)
class Infix:
    op: Operator
    left: Expr
    right: Expr

    def __str__(self) -> str:
        return f"({self.op.symbol} {self.left} {self.right})"


@dataclass(frozen=True)
class Postfix:
    op: Operator
    operand: Expr
    arg: int | None = None

    def __str__(self) -> str:
        if self.arg is None:
            return f"({self.op.symbol} {self.operand})"
        return f"({self.op.symbol} {self.operand} {self.arg})"
