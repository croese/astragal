"""A worked example of writing a pack: one operator of each kind.

This file doubles as documentation for plugin authors. The pack adds:

    adv d20             prefix   roll the die twice, keep the higher (advantage)
    3d6!                postfix  each die showing its highest face adds another die
    1d20+5 vs 1d20+3    infix    an opposed roll: the margin, and who won

Everything an operator needs comes in through its arguments: the roll context (for
rolling more dice) and the values of its operands. Values are either a `Pool` (dice that
are still dice) or a `Result` (counters); `as_result` turns a pool into counters.
"""

from dataclasses import replace

import pytest

from astragal import Pack, Precedence, Result, Roller, RollError
from astragal.context import RollContext
from astragal.values import Pool, Value, as_result
from fixed_rng import FixedRng

demo = Pack("demo")


# Prefix: `adv d20`. Precedence PREFIX is below DICE, so `adv 1d20+5` reads as
# `(adv 1d20) + 5`: advantage applies to the die, then the bonus is added.
@demo.prefix("adv", precedence=Precedence.PREFIX)
def advantage(ctx: RollContext, operand: Value) -> Value:
    if not isinstance(operand, Pool) or len(operand.dice) != 1:
        raise RollError("'adv' needs a single die, like 'adv d20'")
    (rolled,) = operand.dice
    (again,) = ctx.roll(rolled.die, 1).dice  # rolling through ctx counts toward the limit
    if rolled.face.value is None or again.face.value is None:
        raise RollError("'adv' needs a die with numbered faces")
    # Keep both dice in the pool, the lower one marked as dropped: the record shows both.
    if again.face.value > rolled.face.value:
        return Pool((rolled.drop("adv"), again), operand.rolled_from)
    return Pool((rolled, again.drop("adv")), operand.rolled_from)


# Postfix with no argument: `3d6!`. Precedence MODIFIER (like kh) applies it to the whole
# dice term, so `3d6!+1` is `(3d6!) + 1`.
@demo.postfix("!", precedence=Precedence.MODIFIER)
def explode(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'!' needs dice on its left")
    dice = list(operand.dice)
    i = 0
    while i < len(dice):  # dice added during the loop are checked too: they can explode
        rolled = dice[i]
        if rolled.kept and rolled.index == len(rolled.die.faces) - 1:
            # `1d1!` would explode forever; ctx.roll raises RollError at the dice limit.
            dice.extend(ctx.roll(rolled.die, 1).dice)
        i += 1
    return replace(operand, dice=tuple(dice))  # keeps operand's other fields


# Infix: `1d20+5 vs 1d20+3`. Precedence just below SUM, so each side's arithmetic
# happens first. Pack-specific counters are namespaced with the pack's name.
@demo.infix("vs", precedence=Precedence.SUM - 5)
def versus(ctx: RollContext, left: Value, right: Value) -> Value:
    margin = int(as_result(left)) - int(as_result(right))
    return Result({"total": margin, "demo.won": 1 if margin > 0 else 0})


demo.seal()


def roller(*faces: int) -> Roller:
    return Roller([demo], rng=FixedRng.faces(*faces))


def test_advantage_keeps_the_higher_die() -> None:
    assert roller(7, 15).roll("adv d20+5") == 20
    assert roller(15, 7).roll("adv d20+5") == 20


def test_explode_adds_dice_for_max_faces() -> None:
    # 6 explodes into a 6, which explodes into a 2: 6 + 6 + 2 + 3 = 17
    assert roller(6, 3, 6, 2).roll("2d6!") == 17


def test_explode_hits_the_dice_limit_instead_of_looping() -> None:
    with pytest.raises(RollError, match="more than 1000 dice"):
        Roller([demo]).roll("1d1!")


def test_versus_reports_margin_and_winner() -> None:
    result = roller(12, 9).roll("1d20+5 vs 1d20+3")
    assert result == {"total": 5, "demo.won": 1}
    assert result["demo.won"] == 1


def test_all_three_together() -> None:
    # (adv d20: 4 and 17 -> 17) + 2  vs  (2d6!: 6, 1, then 6 explodes into 3 -> 10)
    result = roller(4, 17, 6, 1, 3).roll("adv d20 + 2 vs 2d6!")
    assert dict(result) == {"total": 9, "demo.won": 1}
