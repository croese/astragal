"""Walk an expression tree, calling each operator's implementation."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import assert_never

from astragal.context import RollContext
from astragal.operators import Operator
from astragal.pack import InfixImpl, PostfixImpl, PrefixImpl, TermImpl
from astragal.result import TOTAL, Result
from astragal.tree import Expr, Infix, Number, Postfix, Prefix, Term
from astragal.values import Value


@dataclass(frozen=True)
class Implementations:
    """Every loaded operator's function, by kind. Built once per roller."""

    prefix: Mapping[Operator, PrefixImpl]
    infix: Mapping[Operator, InfixImpl]
    postfix: Mapping[Operator, PostfixImpl]
    term: Mapping[Operator, TermImpl]


def evaluate(node: Expr, ctx: RollContext, impls: Implementations) -> Value:
    """Operands are evaluated first (left before right), then passed to the operator.

    Every value is shown to `ctx.observe`, so the roll's trace has each die's final state.
    """
    value = _evaluate(node, ctx, impls)
    ctx.observe(value)
    return value


def _evaluate(node: Expr, ctx: RollContext, impls: Implementations) -> Value:
    match node:
        case Number(value):
            return Result({TOTAL: value})
        case Term(op):
            return impls.term[op](ctx)
        case Prefix(op, operand):
            return impls.prefix[op](ctx, evaluate(operand, ctx, impls))
        case Infix(op, left, right):
            left_value = evaluate(left, ctx, impls)
            right_value = evaluate(right, ctx, impls)
            return impls.infix[op](ctx, left_value, right_value)
        case Postfix(op, operand, arg):
            return impls.postfix[op](ctx, evaluate(operand, ctx, impls), arg)
        case _:
            assert_never(node)
