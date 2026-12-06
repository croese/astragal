"""Check that a parsed formula's parts fit together, before any dice are rolled.

Each operator may declare a contract (see `Operator`): what each operand must have
(`requires`), what its result has (`provides`, `outcomes`) and what passes through from
its operands (`keeps`). Walking the tree bottom-up, this works out the *shape* of every
value, meaning the counter and outcome names it will carry, and reports the first
operator whose contract doesn't fit:

    (4d6>=5)+1     '+' needs 'total', but its left side (from '>=') has only 'successes'
    3d6 fitd + 2   '+' would discard the outcome 'fitd.tier' (from 'fitd')

A shape also says whether the value is still a pool of dice, because `+` joins two
pools without needing totals (`2dA+1dP`), but needs a total on both sides otherwise, and
because operators like `kh` need dice (`requires_pool`): `(2d6+1)kh1` is a mistake.

Operators that don't declare a result make their shape *unknown* (None), and checks that
depend on an unknown shape are skipped: the checker only reports what it knows is wrong.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from astragal.errors import FormulaCheckError
from astragal.operators import Keeps, Operator, Pooled
from astragal.result import TOTAL
from astragal.tree import Expr, Infix, Number, Postfix, Prefix, Term


@dataclass(frozen=True)
class Shape:
    """The names a value will carry, and what produced it (for error messages)."""

    counters: frozenset[str]
    outcomes: frozenset[str]
    source: str  # "a number", or the operator symbol in quotes
    pool: bool = False  # still dice, not counters

    @property
    def names(self) -> frozenset[str]:
        return self.counters | self.outcomes


NUMBER = Shape(frozenset({TOTAL}), frozenset(), "a number")


def check(tree: Expr, formula: str) -> None:
    """Raise FormulaCheckError if the tree's operator contracts don't fit together."""
    _shape(tree, formula)


def _shape(node: Expr, formula: str) -> Shape | None:
    match node:
        case Number():
            return NUMBER
        case Term(op):
            return _apply(op, node.pos, [], formula)
        case Prefix(op, operand):
            return _apply(op, node.pos, [("operand", _shape(operand, formula))], formula)
        case Infix(op, left, right):
            sides = [("left side", _shape(left, formula)), ("right side", _shape(right, formula))]
            return _apply(op, node.pos, sides, formula)
        case Postfix(op, operand):
            return _apply(op, node.pos, [("operand", _shape(operand, formula))], formula)


def _apply(
    op: Operator, pos: int, operands: Sequence[tuple[str, Shape | None]], formula: str
) -> Shape | None:
    def fail(message: str) -> FormulaCheckError:
        return FormulaCheckError(message, formula, pos)

    # Pools that join needn't meet `requires`. An unknown side might be a pool, so it
    # doesn't rule joining out: the check only reports what it knows is wrong.
    joins = op.pooled is Pooled.JOIN and all(shape is None or shape.pool for _, shape in operands)
    if op.requires_pool and operands:
        where, shape = operands[0]  # the operand, or an infix operator's left side
        if shape is not None and not shape.pool:
            what = (
                "is a number" if shape is NUMBER else f"(from {shape.source}) isn't dice any more"
            )
            raise fail(f"{op.symbol!r} needs dice, but its {where} {what}")
    for where, shape in operands:
        if shape is None:
            continue  # unknown: nothing to check against
        if op.requires is not None and not joins:
            missing = op.requires - shape.names
            if missing:
                raise fail(
                    f"{op.symbol!r} needs {_names(missing)}, but its {where} "
                    f"(from {shape.source}) has {_only(shape.names)}"
                )
        if op.provides is not None:
            if op.keeps is not Keeps.ALL and shape.outcomes:
                noun = "outcome" if len(shape.outcomes) == 1 else "outcomes"
                raise fail(
                    f"{op.symbol!r} would discard the {noun} {_names(shape.outcomes)} "
                    f"(from {shape.source}); outcome keywords go at the end of a formula"
                )
            again = op.outcomes & shape.outcomes
            if again:
                raise fail(f"{_names(again)} is already set (by {shape.source})")

    if op.provides is None:
        return None  # the operator didn't say what its result has
    source = f"{op.symbol!r}"
    if op.keeps is Keeps.NOTHING:
        return Shape(op.provides, op.outcomes, source, op.pooled is Pooled.YES)
    known = [shape for _, shape in operands if shape is not None]
    if len(known) < len(operands):
        return None  # something passes through, but we don't know what
    counters = op.provides.union(*(shape.counters for shape in known))
    outcomes = op.outcomes
    if op.keeps is Keeps.ALL:
        outcomes = outcomes.union(*(shape.outcomes for shape in known))
    return Shape(counters, outcomes, source, op.pooled is Pooled.YES or joins)


def _names(names: Collection[str]) -> str:
    return " and ".join(repr(name) for name in sorted(names))


def _only(names: Collection[str]) -> str:
    return f"only {_names(names)}" if names else "nothing"
