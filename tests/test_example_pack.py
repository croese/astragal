"""A worked example of writing a pack: one operator of each kind.

This file doubles as documentation for plugin authors. The pack adds:

    adv d20             prefix   roll the die twice, keep the higher (advantage)
    2d6 doubles         postfix  adds demo.doubles: 1 if two kept dice match
    1d20+5 vs 1d20+3    infix    an opposed roll: the margin, and who won

Everything an operator needs comes in through its arguments: the roll context (for
rolling more dice) and the values of its operands. Values are either a `Pool` (dice that
are still dice) or a `Result` (counters); `as_result` turns a pool into counters.
"""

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


# Postfix with no argument: `2d6 doubles`. Precedence MODIFIER (like kh) applies it to the
# dice term, so `2d6 doubles + 1` is `(2d6 doubles) + 1`.
@demo.postfix("doubles", precedence=Precedence.MODIFIER)
def doubles(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'doubles' needs dice on its left")
    faces = [rolled.index for rolled in operand.kept]
    # The pool's own counters, plus one of ours. Pack counters start with the pack's name.
    counters = dict(operand.to_result())
    counters["demo.doubles"] = 1 if len(faces) != len(set(faces)) else 0
    return Result(counters)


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


def test_doubles_adds_a_counter() -> None:
    assert roller(3, 3).roll("2d6 doubles") == {"total": 6, "demo.doubles": 1}
    assert roller(3, 4).roll("2d6 doubles") == {"total": 7, "demo.doubles": 0}
    # Arithmetic keeps other counters, so the bonus applies and doubles survives.
    assert roller(3, 3).roll("2d6 doubles + 1") == {"total": 7, "demo.doubles": 1}


def test_versus_reports_margin_and_winner() -> None:
    result = roller(12, 9).roll("1d20+5 vs 1d20+3")
    assert result == {"total": 5, "demo.won": 1}
    assert result["demo.won"] == 1


def test_all_three_together() -> None:
    # (adv d20: 4 and 17 -> 17) + 2  vs  (2d6 doubles: 6 and 1 -> 7)
    result = roller(4, 17, 6, 1).roll("adv d20 + 2 vs 2d6 doubles")
    assert dict(result) == {"total": 12, "demo.won": 1}
