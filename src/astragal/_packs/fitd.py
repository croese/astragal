"""Forged in the Dark: roll a pool of d6s and read the highest die.

    3d6 fitd         →  5 (fitd.tier: partial success, fitd.critical: False)
    0d6 fitd         →  rolls 2d6 and reads the *lowest*; no critical possible
    2d6 fitd.resist  →  4 (fitd.stress: 2, fitd.critical: False)

6 is a full success, 4-5 a partial success, 1-3 a failure, and two or more 6s a
critical. The total is the die that was read; the dice that weren't read are marked as
dropped in the roll's record.

A resistance roll (`fitd.resist`) reads the dice the same way, but its result is the
stress it costs: 6 minus the die read, or -1 on a critical (it clears 1 stress).

This pack needs to roll extra dice and aggregate differently (highest, not the sum), so
it's a full `@pack.postfix` operator rather than `Pack.outcome`, the pattern to copy for
systems like it.
"""

from dataclasses import dataclass

from astragal.context import RollContext
from astragal.dice import Die
from astragal.errors import RollError
from astragal.operators import Keeps, Precedence
from astragal.pack import Pack
from astragal.result import Result
from astragal.rules import RuleInput, first_match, range_table
from astragal.values import Pool, Value
from astragal.version import __version__

fitd = Pack("fitd", version=__version__)  # shipped packs share the library's

D6 = Die.numbered(6)
TIERS = range_table({"6": "full success", "4-5": "partial success", "..3": "failure"})


@dataclass(frozen=True)
class _Reading:
    die: int  # the value of the die that was read
    crit: bool  # two or more 6s among the kept dice


def _read(ctx: RollContext, operand: Value, symbol: str) -> _Reading:
    """Read a FitD pool: the highest kept die, or with no kept dice the lowest of 2d6."""
    if not isinstance(operand, Pool):
        raise RollError(f"{symbol!r} needs dice, like '3d6 {symbol}'")
    if any(rolled.die != D6 for rolled in operand.dice):
        raise RollError(f"{symbol!r} reads d6s, like '3d6 {symbol}'")
    # Only kept dice count: in `4d6kl2 fitd`, the two dice kl dropped aren't read. With no
    # kept dice at all, FitD's zero-dice rule applies.
    zero_dice = not operand.kept
    pool = ctx.roll(D6, 2) if zero_dice else operand
    readable = [i for i, rolled in enumerate(pool.dice) if rolled.kept]
    values = {i: pool.dice[i].index + 1 for i in readable}  # d6 face index 0..5 is 1..6
    # min/max return the first of equal values, so ties read the earlier die.
    chosen = (min if zero_dice else max)(readable, key=values.__getitem__)

    # Mark the dice that weren't read. We return a Result, so the evaluator never sees
    # this pool: observe it ourselves so the roll's record shows which die counted.
    ctx.observe(Pool(tuple(d if i == chosen else d.drop(symbol) for i, d in enumerate(pool.dice))))
    crit = not zero_dice and list(values.values()).count(6) >= 2
    return _Reading(values[chosen], crit)


@fitd.postfix(
    "fitd",
    precedence=Precedence.OUTCOME,
    # Its own total (the die it read), two outcomes, and nothing passed through.
    provides={"total"},
    outcomes={"fitd.tier", "fitd.critical"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)
def action(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    reading = _read(ctx, operand, "fitd")
    result = Result({"total": reading.die})
    # Rules are plain callables, so a full operator can reuse them too.
    crit = reading.crit
    tier = first_match(lambda _: "critical" if crit else None, TIERS)(RuleInput.from_value(result))
    # Any rule may return None, so the types make us handle it. TIERS covers 1-6, so it
    # can't happen here; Pack.outcome makes the same choice (a RollError) for you.
    if tier is None:
        raise RollError(f"'fitd' has no tier for {result}")
    return result.with_outcomes({"fitd.tier": tier, "fitd.critical": crit})


@fitd.postfix(
    "fitd.resist",
    precedence=Precedence.OUTCOME,
    provides={"total", "fitd.stress"},
    outcomes={"fitd.critical"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)
def resist(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    """A resistance roll: the stress it costs is 6 minus the die read, and a critical
    clears 1 stress instead (`fitd.stress` is -1)."""
    reading = _read(ctx, operand, "fitd.resist")
    stress = -1 if reading.crit else 6 - reading.die
    return Result({"total": reading.die, "fitd.stress": stress}).with_outcomes(
        {"fitd.critical": reading.crit}
    )


fitd.seal()
