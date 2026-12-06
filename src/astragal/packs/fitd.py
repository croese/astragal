"""Forged in the Dark: roll a pool of d6s and read the highest die.

    3d6 fitd  →  5 (fitd.tier: partial success, fitd.crit: False)
    0d6 fitd  →  rolls 2d6 and reads the *lowest*; no critical possible

6 is a full success, 4-5 a partial success, 1-3 a failure, and two or more 6s a
critical. The total is the die that was read; the dice that weren't read are marked as
dropped in the roll's record.

This pack needs to roll extra dice and aggregate differently (highest, not the sum), so
it's a full `@pack.postfix` operator rather than `Pack.outcome`, the pattern to copy for
systems like it.
"""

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


@fitd.postfix(
    "fitd",
    precedence=Precedence.OUTCOME,
    # Its own total (the die it read), two outcomes, and nothing passed through.
    provides={"total"},
    outcomes={"fitd.tier", "fitd.crit"},
    keeps=Keeps.NOTHING,
)
def action(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'fitd' needs dice, like '3d6 fitd'")
    if any(rolled.die != D6 for rolled in operand.dice):
        raise RollError("'fitd' reads d6s, like '3d6 fitd'")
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
    ctx.observe(Pool(tuple(d if i == chosen else d.drop("fitd") for i, d in enumerate(pool.dice))))

    crit = not zero_dice and list(values.values()).count(6) >= 2
    result = Result({"total": values[chosen]})
    # Rules are plain callables, so a full operator can reuse them too.
    tier = first_match(lambda _: "critical" if crit else None, TIERS)(RuleInput.from_value(result))
    # Any rule may return None, so the types make us handle it. TIERS covers 1-6, so it
    # can't happen here; Pack.outcome makes the same choice (a RollError) for you.
    if tier is None:
        raise RollError(f"'fitd' has no tier for {result}")
    return result.with_outcomes({"fitd.tier": tier, "fitd.crit": crit})


fitd.seal()
