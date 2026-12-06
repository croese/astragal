"""The core pack: arithmetic, dice, keep highest/lowest and success counting.

Every roller loads it. It is written exactly like any other pack, with no special
access to the parser or evaluator.

Arithmetic rule: the operator applies to `total`, and every other counter from both
sides is added together, so `{"total": 5, "crit": 1} * 2` is `{"total": 10, "crit": 1}`.
"""

import operator
from collections.abc import Callable
from dataclasses import replace

from astragal.context import RollContext
from astragal.dice import Die
from astragal.errors import RollError
from astragal.operators import Arg, Precedence
from astragal.pack import Pack
from astragal.result import TOTAL, Result
from astragal.values import Pool, Value, as_result

core = Pack("core")


# Helpers


def _number(value: Value, role: str) -> int:
    """The total of a value used as a plain number, e.g. a dice count."""
    result = as_result(value)
    if TOTAL not in result:
        raise RollError(f"{role} must be a number, but got {result}")
    return result[TOTAL]


def _pool(value: Value, symbol: str) -> Pool:
    if not isinstance(value, Pool):
        raise RollError(f"{symbol!r} needs dice on its left, but got the number {value}")
    return value


def _face_value(pool: Pool, index: int, symbol: str) -> int:
    value = pool.dice[index].face.value
    if value is None:
        face = pool.dice[index].face.label
        raise RollError(f"{symbol!r} needs numbered faces, but rolled {face!r}")
    return value


def _arithmetic(left: Value, right: Value, symbol: str, apply: Callable[[int, int], int]) -> Result:
    left_result, right_result = as_result(left), as_result(right)
    for side in (left_result, right_result):
        if TOTAL not in side:
            raise RollError(f"{symbol!r} needs a total on both sides, but got {side}")
    counters = {TOTAL: apply(left_result[TOTAL], right_result[TOTAL])}
    for side in (left_result, right_result):
        for name, amount in side.items():
            if name != TOTAL:
                counters[name] = counters.get(name, 0) + amount
    return Result(counters)


# Arithmetic


@core.infix("+", precedence=Precedence.SUM)
def add(ctx: RollContext, left: Value, right: Value) -> Value:
    return _arithmetic(left, right, "+", operator.add)


@core.infix("-", precedence=Precedence.SUM)
def subtract(ctx: RollContext, left: Value, right: Value) -> Value:
    return _arithmetic(left, right, "-", operator.sub)


@core.infix("*", precedence=Precedence.PRODUCT)
def multiply(ctx: RollContext, left: Value, right: Value) -> Value:
    return _arithmetic(left, right, "*", operator.mul)


@core.infix("/", precedence=Precedence.PRODUCT)
def divide(ctx: RollContext, left: Value, right: Value) -> Value:
    """Rounds down, towards negative infinity: 7/2 is 3, -7/2 is -4."""
    if _number(right, "the divisor") == 0:
        raise RollError("division by zero")
    return _arithmetic(left, right, "/", operator.floordiv)


@core.prefix("-", precedence=Precedence.PREFIX)
def negate(ctx: RollContext, operand: Value) -> Value:
    result = as_result(operand)
    return Result({**result, TOTAL: -_number(result, "the value after '-'")})


# Dice


def _roll(ctx: RollContext, count: Value, sides: Value) -> Pool:
    number_of_sides = _number(sides, "the number of sides")
    if number_of_sides < 1:
        raise RollError(f"a die needs at least 1 side, got d{number_of_sides}")
    return ctx.roll(Die.numbered(number_of_sides), _number(count, "the number of dice"))


@core.prefix("d", precedence=Precedence.DICE)  # d20
def roll_one(ctx: RollContext, sides: Value) -> Value:
    return _roll(ctx, Result({TOTAL: 1}), sides)


@core.infix("d", precedence=Precedence.DICE)  # 3d6
def roll_many(ctx: RollContext, count: Value, sides: Value) -> Value:
    return _roll(ctx, count, sides)


# Keep highest / lowest


def _keep(pool: Pool, count: int, symbol: str, *, highest: bool) -> Pool:
    """Keep `count` of the pool's kept dice; mark the rest dropped. Ties keep earlier dice."""
    candidates = [i for i, rolled in enumerate(pool.dice) if rolled.kept]
    # sorted() is stable even with reverse=True, so equal faces stay in roll order.
    ranked = sorted(candidates, key=lambda i: _face_value(pool, i, symbol), reverse=highest)
    keep = set(ranked[:count])
    # replace() copies the pool with new dice, keeping its other fields (rolled_from).
    return replace(
        pool,
        dice=tuple(
            rolled.drop(symbol) if rolled.kept and i not in keep else rolled
            for i, rolled in enumerate(pool.dice)
        ),
    )


@core.postfix("kh", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
def keep_highest(ctx: RollContext, operand: Value, count: int | None) -> Value:
    return _keep(_pool(operand, "kh"), 1 if count is None else count, "kh", highest=True)


@core.postfix("kl", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
def keep_lowest(ctx: RollContext, operand: Value, count: int | None) -> Value:
    return _keep(_pool(operand, "kl"), 1 if count is None else count, "kl", highest=False)


# Success counting


def _successes(left: Value, right: Value, symbol: str, test: Callable[[int, int], bool]) -> Result:
    pool = _pool(left, symbol)
    target = _number(right, f"the target of {symbol!r}")
    hits = sum(
        1
        for i, rolled in enumerate(pool.dice)
        if rolled.kept and test(_face_value(pool, i, symbol), target)
    )
    return Result({"successes": hits})


@core.infix(">=", precedence=Precedence.MODIFIER)  # 8d10>=8: each die showing 8+ is a success
def at_least(ctx: RollContext, left: Value, right: Value) -> Value:
    return _successes(left, right, ">=", operator.ge)


@core.infix("<=", precedence=Precedence.MODIFIER)  # roll-under systems
def at_most(ctx: RollContext, left: Value, right: Value) -> Value:
    return _successes(left, right, "<=", operator.le)


core.seal()
