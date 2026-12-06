"""The core pack: arithmetic, dice, keep highest/lowest, exploding and rerolling, and
success counting.

Every roller loads it. It is written exactly like any other pack, with no special
access to the parser or evaluator.

Arithmetic rule: the operator applies to `total`, and every other counter from both
sides is added together, so `{"total": 5, "crit": 1} * 2` is `{"total": 10, "crit": 1}`.
The exception is `+` between two pools of dice, which joins them into one pool.
"""

import operator
from collections.abc import Callable
from dataclasses import replace

from astragal.context import RollContext
from astragal.dice import Die, NumberedFaces, RolledDie
from astragal.errors import RollError
from astragal.operators import Arg, Keeps, Pooled, Precedence
from astragal.pack import Contract, Pack
from astragal.result import TOTAL, Result
from astragal.values import Pool, Value, as_result
from astragal.version import __version__

core = Pack("core", version=__version__)  # shipped packs share the library's

# Contracts checked at parse time (see check.py).
ARITHMETIC = Contract(requires={TOTAL}, provides={TOTAL}, keeps=Keeps.COUNTERS)
# `+` joins two pools, which needn't have totals (`2dA+1dP`); otherwise it's arithmetic.
JOIN = Contract(requires={TOTAL}, provides=(), keeps=Keeps.COUNTERS, pooled=Pooled.JOIN)
DICE = Contract(requires={TOTAL}, provides={TOTAL}, pooled=Pooled.YES)  # count and sides
KEEP = Contract(keeps=Keeps.ALL, provides=(), pooled=Pooled.YES, requires_pool=True)  # pool in, out
SUCCESSES = Contract(requires={TOTAL}, provides={"successes"}, requires_pool=True)


# Helpers


def _counters(value: Value, symbol: str) -> Result:
    """The value as counters, refusing one that carries outcomes: core operators build
    new results from counters, so they would silently drop the outcomes."""
    result = as_result(value)
    if result.outcomes:
        names = ", ".join(repr(name) for name in result.outcomes)
        raise RollError(
            f"{symbol!r} would discard the outcome {names}; "
            "outcome keywords go at the end of a formula"
        )
    return result


def _number(value: Value, role: str, symbol: str) -> int:
    """The total of a value used as a plain number, e.g. a dice count."""
    result = _counters(value, symbol)
    if TOTAL not in result:
        raise RollError(f"{role} must be a number, but got {result}")
    return result[TOTAL]


def _pool(value: Value, symbol: str) -> Pool:
    if not isinstance(value, Pool):
        raise RollError(f"{symbol!r} needs dice on its left, but got the number {value}")
    return value


def _face_value(pool: Pool, index: int, symbol: str) -> int:
    return _value(pool.dice[index], symbol)


def _value(rolled: RolledDie, symbol: str) -> int:
    value = rolled.face.value
    if value is None:
        raise RollError(f"{symbol!r} needs numbered faces, but rolled {rolled.face.label!r}")
    return value


def _arithmetic(left: Value, right: Value, symbol: str, apply: Callable[[int, int], int]) -> Result:
    left_result, right_result = _counters(left, symbol), _counters(right, symbol)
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


@core.infix("+", precedence=Precedence.SUM, **JOIN)
def add(ctx: RollContext, left: Value, right: Value) -> Value:
    """`3d6+2` adds totals. `2d6+1d8` joins the two pools into one, so the dice stay
    dice: `(2d6+1d8)kh1` keeps the best of all three, and symbol dice can be mixed."""
    if isinstance(left, Pool) and isinstance(right, Pool):
        return Pool(
            left.dice + right.dice,
            tuple(dict.fromkeys(left.rolled_from + right.rolled_from)),
        )
    return _arithmetic(left, right, "+", operator.add)


@core.infix("-", precedence=Precedence.SUM, **ARITHMETIC)
def subtract(ctx: RollContext, left: Value, right: Value) -> Value:
    return _arithmetic(left, right, "-", operator.sub)


@core.infix("*", precedence=Precedence.PRODUCT, **ARITHMETIC)
def multiply(ctx: RollContext, left: Value, right: Value) -> Value:
    return _arithmetic(left, right, "*", operator.mul)


@core.infix("/", precedence=Precedence.PRODUCT, **ARITHMETIC)
def divide(ctx: RollContext, left: Value, right: Value) -> Value:
    """Rounds down, towards negative infinity: 7/2 is 3, -7/2 is -4."""
    if _number(right, "the divisor", "/") == 0:
        raise RollError("division by zero")
    return _arithmetic(left, right, "/", operator.floordiv)


@core.prefix("-", precedence=Precedence.PREFIX, **ARITHMETIC)
def negate(ctx: RollContext, operand: Value) -> Value:
    result = _counters(operand, "-")
    return Result({**result, TOTAL: -_number(result, "the value after '-'", "-")})


# Dice


def _roll(ctx: RollContext, count: Value, sides: Value) -> Pool:
    number_of_sides = _number(sides, "the number of sides", "d")
    if number_of_sides < 1:
        raise RollError(f"a die needs at least 1 side, got d{number_of_sides}")
    return ctx.roll(Die.numbered(number_of_sides), _number(count, "the number of dice", "d"))


@core.prefix("d", precedence=Precedence.DICE, **DICE)  # d20
def roll_one(ctx: RollContext, sides: Value) -> Value:
    return _roll(ctx, Result({TOTAL: 1}), sides)


@core.infix("d", precedence=Precedence.DICE, **DICE)  # 3d6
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


@core.postfix("kh", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL, **KEEP)
def keep_highest(ctx: RollContext, operand: Value, count: int | None) -> Value:
    return _keep(_pool(operand, "kh"), 1 if count is None else count, "kh", highest=True)


@core.postfix("kl", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL, **KEEP)
def keep_lowest(ctx: RollContext, operand: Value, count: int | None) -> Value:
    return _keep(_pool(operand, "kl"), 1 if count is None else count, "kl", highest=False)


# Exploding and rerolling


def _every_face(die: Die, test: Callable[[int], bool]) -> bool:
    """Whether `test` holds for every face's value. Faces without a value fail it.

    `test` is a threshold (>= n or <= n), so for an ordinary die checking the lowest and
    highest face is enough: a d1000000 doesn't need a million faces made.
    """
    if isinstance(die.faces, NumberedFaces):
        return test(1) and test(die.faces.sides)
    return all(face.value is not None and test(face.value) for face in die.faces)


@core.postfix("!", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL, **KEEP)
def explode(ctx: RollContext, operand: Value, at_least: int | None) -> Value:
    """`3d6!`: each kept die showing its highest face adds another die, which can explode
    too. `10d10!9`: dice showing 9 or more explode (9-again)."""
    symbol = "!" if at_least is None else f"!{at_least}"
    pool = _pool(operand, symbol)

    def explodes(rolled: RolledDie) -> bool:
        if at_least is None:
            return rolled.index == len(rolled.die.faces) - 1  # the last face, any die
        return _value(rolled, symbol) >= at_least

    for die in dict.fromkeys(rolled.die for rolled in pool.kept):
        if at_least is None:
            forever = len(die.faces) == 1  # its only face is always its highest
        else:
            forever = _every_face(die, lambda value: value >= at_least)
        if forever:
            raise RollError(f"{symbol!r} would explode every face of {die.name} forever")
    dice = list(pool.dice)
    i = 0
    while i < len(dice):  # dice added during the loop are checked too: they can explode
        if dice[i].kept and explodes(dice[i]):
            dice.extend(ctx.roll(dice[i].die, 1).dice)  # through ctx: limited and recorded
        i += 1
    return replace(pool, dice=tuple(dice))


def _reroll(ctx: RollContext, operand: Value, at_most: int, symbol: str, *, once: bool) -> Pool:
    """Replace each kept die showing `at_most` or less with a new roll of the same die:
    until it shows more, or just once. Replaced dice stay in the pool, dropped."""
    pool = _pool(operand, symbol)
    if not once:
        for die in dict.fromkeys(rolled.die for rolled in pool.kept):
            if _every_face(die, lambda v: v <= at_most):
                raise RollError(
                    f"'{symbol}{at_most}' would reroll every face of {die.name} forever"
                )
    dice: list[RolledDie] = []
    for rolled in pool.dice:
        while rolled.kept and _value(rolled, symbol) <= at_most:
            dice.append(rolled.drop(symbol))
            (rolled,) = ctx.roll(rolled.die, 1).dice
            if once:
                break
        dice.append(rolled)  # the replacement sits right after the die it replaced
    return replace(pool, dice=tuple(dice))


@core.postfix("r", precedence=Precedence.MODIFIER, arg=Arg.REQUIRED, **KEEP)
def reroll(ctx: RollContext, operand: Value, at_most: int | None) -> Value:
    """`2d6r1`: reroll each die showing 1, again and again until it doesn't."""
    assert at_most is not None  # Arg.REQUIRED: the parser guarantees it
    return _reroll(ctx, operand, at_most, "r", once=False)


@core.postfix("ro", precedence=Precedence.MODIFIER, arg=Arg.REQUIRED, **KEEP)
def reroll_once(ctx: RollContext, operand: Value, at_most: int | None) -> Value:
    """`2d6ro2`: reroll each die showing 2 or less once, keeping the new roll."""
    assert at_most is not None
    return _reroll(ctx, operand, at_most, "ro", once=True)


# Success counting


def _successes(left: Value, right: Value, symbol: str, test: Callable[[int, int], bool]) -> Result:
    pool = _pool(left, symbol)
    target = _number(right, f"the target of {symbol!r}", symbol)
    hits = sum(
        1
        for i, rolled in enumerate(pool.dice)
        if rolled.kept and test(_face_value(pool, i, symbol), target)
    )
    return Result({"successes": hits})


@core.infix(
    ">=", precedence=Precedence.MODIFIER, **SUCCESSES
)  # 8d10>=8: each die showing 8+ is a success
def at_least(ctx: RollContext, left: Value, right: Value) -> Value:
    return _successes(left, right, ">=", operator.ge)


@core.infix("<=", precedence=Precedence.MODIFIER, **SUCCESSES)  # roll-under systems
def at_most(ctx: RollContext, left: Value, right: Value) -> Value:
    return _successes(left, right, "<=", operator.le)


core.seal()
