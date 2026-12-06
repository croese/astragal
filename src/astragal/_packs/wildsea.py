"""The Wildsea: roll up to six d6s and read the highest die.

    4d6 wildsea    →  5 (wildsea.tier: conflict, wildsea.twist: False, ...)
    5d6 wildsea 2  →  cut 2: the two highest dice are removed before reading
    0d6 wildsea    →  nothing to roll from: 1d6, where a 6 only counts as a conflict

6 is a triumph, 4-5 a conflict and 1-3 a disaster. Doubles give a twist as well: any two
dice showing the same number, among the dice that are read.

A cut (the number after the keyword) removes the highest results after the roll. Cut
dice don't count for anything, doubles included, and stay in the record dropped by
`wildsea`. Only kept dice are read, so `kh` and `kl` work as for any pack.

When there's nothing to read (no dice, or a cut that removes them all), the pack uses the
rule for having nothing to draw from: roll 1d6 and count a triumph as a conflict. That
die isn't cut, and one die can't roll doubles. `wildsea.fallback` says it happened.

Pools are 1 to 6 dice (0 uses the rule above); more is an error.
"""

from astragal.context import RollContext
from astragal.dice import Die, RolledDie
from astragal.errors import RollError
from astragal.operators import Arg, Keeps, Precedence
from astragal.pack import Pack
from astragal.result import Result
from astragal.rules import RuleInput, range_table
from astragal.values import Pool, Value
from astragal.version import __version__

wildsea = Pack("wildsea", version=__version__)  # shipped packs share the library's

D6 = Die.numbered(6)
MAX_POOL = 6
TIERS = range_table({"6": "triumph", "4-5": "conflict", "..3": "disaster"})


def _face(rolled: RolledDie) -> int:
    return rolled.index + 1  # d6 face index 0..5 is 1..6


def _tier(total: int) -> str:
    tier = TIERS(RuleInput.from_value(Result({"total": total})))
    assert isinstance(tier, str)  # TIERS covers 1-6
    return tier


@wildsea.postfix(
    "wildsea",
    precedence=Precedence.OUTCOME,
    arg=Arg.OPTIONAL,
    provides={"total"},
    outcomes={"wildsea.tier", "wildsea.twist", "wildsea.fallback"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)
def action(ctx: RollContext, operand: Value, cut: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'wildsea' needs dice, like '4d6 wildsea'")
    if any(rolled.die != D6 for rolled in operand.dice):
        raise RollError("'wildsea' reads d6s, like '4d6 wildsea'")
    kept = [i for i, rolled in enumerate(operand.dice) if rolled.kept]
    if len(kept) > MAX_POOL:
        raise RollError(f"'wildsea' pools are at most {MAX_POOL} dice, but got {len(kept)}")

    # Cut the highest results. sorted() is stable, so of equal dice the earlier is cut.
    ranked = sorted(kept, key=lambda i: _face(operand.dice[i]), reverse=True)
    cut_dice = set(ranked[: cut or 0])
    dice = tuple(
        rolled.drop("wildsea") if i in cut_dice else rolled for i, rolled in enumerate(operand.dice)
    )
    # We return a Result, so the evaluator never sees this pool: observe the cuts ourselves.
    ctx.observe(Pool(dice, operand.rolled_from))

    read = [_face(rolled) for rolled in dice if rolled.kept]
    if not read:
        (rolled,) = ctx.roll(D6, 1).dice
        total = _face(rolled)
        tier = "conflict" if total == 6 else _tier(total)  # a triumph counts as a conflict
        return Result({"total": total}).with_outcomes(
            {"wildsea.tier": tier, "wildsea.twist": False, "wildsea.fallback": True}
        )
    total = max(read)
    return Result({"total": total}).with_outcomes(
        {
            "wildsea.tier": _tier(total),
            "wildsea.twist": len(read) != len(set(read)),
            "wildsea.fallback": False,
        }
    )


wildsea.seal()
