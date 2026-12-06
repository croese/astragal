"""Chronicles of Darkness: roll a pool of d10s and count the dice showing 8 or more.

    8d10 cofd       →  successes=3 (cofd.tier: success, cofd.chance: False)
    8d10 cofd 9     →  9-again: dice showing 9 or 10 roll again
    8d10 cofd.rote  →  a rote action: dice that failed are rerolled once
    0d10 cofd       →  no dice left: roll a chance die

Each die showing 8 or more is a success, and 5 or more successes is an exceptional
success. Dice showing 10 roll again and can add more successes (10-again); the number
after the keyword changes that: `cofd 9` is 9-again, `cofd 8` is 8-again and `cofd 11`
is no-again (no face is 11, so nothing rolls again).

A rote action rerolls each die of the first roll that failed, once. The rerolls count,
and roll again like any other die. Failed dice stay in the record, dropped by
`cofd.rote`.

With no dice (penalties took the pool to zero, written `0d10 cofd`), the keyword rolls
a chance die instead: one d10 where only a 10 succeeds and a 1 is a dramatic failure.
The chance die doesn't roll again, and rote doesn't apply to it.

Like FitD, this pack rolls dice of its own (agains, rote rerolls, the chance die), so
it's a full `@pack.postfix` operator. It reuses core's `explode` for the agains.
"""

from dataclasses import replace

from astragal._packs.core import explode
from astragal.context import RollContext
from astragal.dice import Die, RolledDie
from astragal.errors import RollError
from astragal.operators import Arg, Keeps, Precedence
from astragal.pack import Contract, Pack
from astragal.result import Result
from astragal.values import Pool, Value
from astragal.version import __version__

cofd = Pack("cofd", version=__version__)  # shipped packs share the library's

D10 = Die.numbered(10)
SUCCESS = 8  # each die showing this or more is a success
EXCEPTIONAL = 5  # this many successes is an exceptional success
NO_AGAIN = 11  # `cofd 11`: no face reaches it, so nothing rolls again

# Successes, the tier, whether a chance die was rolled; nothing passes through.
CONTRACT = Contract(
    provides={"successes"},
    outcomes={"cofd.tier", "cofd.chance"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)


def _face(rolled: RolledDie) -> int:
    return rolled.index + 1  # d10 face index 0..9 is 1..10


def _pool(operand: Value, symbol: str) -> Pool:
    if not isinstance(operand, Pool):
        raise RollError(f"{symbol!r} needs dice, like '8d10 {symbol}'")
    if any(rolled.die != D10 for rolled in operand.dice):
        raise RollError(f"{symbol!r} reads d10s, like '8d10 {symbol}'")
    return operand


def _again(again: int | None, symbol: str) -> int:
    again = 10 if again is None else again
    if not SUCCESS <= again <= NO_AGAIN:
        raise RollError(f"'{symbol} {again}': agains go from 8 (8-again) to 10, or 11 for no-again")
    return again


def _chance_die(ctx: RollContext) -> Result:
    (rolled,) = ctx.roll(D10, 1).dice
    face = _face(rolled)
    tier = "success" if face == 10 else "dramatic failure" if face == 1 else "failure"
    return Result({"successes": 1 if face == 10 else 0}).with_outcomes(
        {"cofd.tier": tier, "cofd.chance": True}
    )


def _roll(ctx: RollContext, pool: Pool, again: int) -> Result:
    """Roll again (`again` or more), then count successes and read the tier."""
    if again != NO_AGAIN:
        rolled = explode(ctx, pool, again)  # through ctx, so the new dice are recorded
        assert isinstance(rolled, Pool)
        pool = rolled
    successes = sum(1 for rolled in pool.kept if _face(rolled) >= SUCCESS)
    if successes >= EXCEPTIONAL:
        tier = "exceptional success"
    else:
        tier = "success" if successes else "failure"
    return Result({"successes": successes}).with_outcomes({"cofd.tier": tier, "cofd.chance": False})


@cofd.postfix("cofd", precedence=Precedence.OUTCOME, arg=Arg.OPTIONAL, **CONTRACT)
def action(ctx: RollContext, operand: Value, again: int | None) -> Value:
    pool = _pool(operand, "cofd")
    again = _again(again, "cofd")
    if not pool.kept:
        return _chance_die(ctx)
    return _roll(ctx, pool, again)


@cofd.postfix("cofd.rote", precedence=Precedence.OUTCOME, arg=Arg.OPTIONAL, **CONTRACT)
def rote(ctx: RollContext, operand: Value, again: int | None) -> Value:
    pool = _pool(operand, "cofd.rote")
    again = _again(again, "cofd.rote")
    if not pool.kept:
        return _chance_die(ctx)
    dice: list[RolledDie] = []
    for rolled in pool.dice:
        if rolled.kept and _face(rolled) < SUCCESS:
            dice.append(rolled.drop("cofd.rote"))
            (rolled,) = ctx.roll(D10, 1).dice
        dice.append(rolled)  # the reroll sits right after the die it replaced
    # We return a Result, so the evaluator never sees this pool: observe the drops ourselves.
    rerolled = replace(pool, dice=tuple(dice))
    ctx.observe(rerolled)
    return _roll(ctx, rerolled, again)


cofd.seal()
