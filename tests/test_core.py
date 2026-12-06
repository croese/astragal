"""Rolling with the core pack. FixedRng.faces(...) picks the faces each die shows, in order."""

import re
from collections.abc import Callable

import pytest

from astragal import Result, Roller, RollError
from astragal.context import RollContext
from astragal.dice import Die, Face
from astragal.packs import core as core_module
from astragal.rng import StdlibRng
from astragal.values import Pool
from fixed_rng import FixedRng


def roll(formula: str, *faces: int) -> Result:
    return Roller(rng=FixedRng.faces(*faces)).roll(formula)


@pytest.mark.parametrize(
    ("formula", "faces", "total"),
    [
        ("7", (), 7),
        ("3d6+2", (1, 4, 6), 13),
        ("d20+5", (12,), 17),
        ("2d6-1d4", (3, 5, 4), 4),
        ("(1d4)d6", (2, 6, 6), 12),  # the dice count can itself be rolled
        ("4d6kh3", (3, 1, 6, 5), 14),
        ("4d6kh", (3, 1, 6, 5), 6),  # no number means 1
        ("2d20kl1", (17, 4), 4),
        ("4d6kh3kl1", (3, 1, 6, 5), 3),  # keeps chain: kl only looks at kept dice
        ("3d6kh0", (1, 2, 3), 0),
        ("3d6kh9", (1, 2, 3), 6),
        ("7/2", (), 3),
        ("-7/2", (), -4),
        ("2*-1d6", (4,), -8),
        ("0d6", (), 0),
    ],
)
def test_totals(formula: str, faces: tuple[int, ...], total: int) -> None:
    assert roll(formula, *faces) == total


def test_successes() -> None:
    assert roll("6d10>=8", 8, 10, 1, 7, 9, 3) == {"successes": 3}
    assert roll("4d6<=2", 1, 2, 3, 6) == {"successes": 2}


def test_successes_skip_dropped_dice() -> None:
    assert roll("3d10kh2>=8", 9, 8, 10) == {"successes": 2}


def test_arithmetic_keeps_other_counters() -> None:
    ctx = RollContext(FixedRng(), max_dice=10)
    left = Result({"total": 5, "crit": 1})
    assert core_module.multiply(ctx, left, Result({"total": 2})) == {"total": 10, "crit": 1}
    assert core_module.negate(ctx, left) == {"total": -5, "crit": 1}


def test_keep_ties_keep_earlier_dice() -> None:
    ctx = RollContext(FixedRng.faces(5, 6, 5), max_dice=10)
    pool = ctx.roll(Die.numbered(6), 3)
    kept = core_module.keep_highest(ctx, pool, 2)
    assert isinstance(kept, Pool)
    assert [d.kept for d in kept.dice] == [True, True, False]
    assert kept.dice[2].dropped_by == "kh"


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("1/0", "division by zero"),
        ("1/(2-2)", "division by zero"),
        ("3d0", r"at least 1 side, got d0"),
        ("(0-2)d6", r"negative number of dice \(-2\)"),
        ("1001d6", "more than 1000 dice"),
        ("600d6+600d6", "more than 1000 dice"),  # the limit is per roll, not per term
        ("5kh1", "'kh' needs dice on its left, but got the number 5"),
        ("(2d6+1)kh1", "'kh' needs dice"),  # after arithmetic, it's no longer a pool
    ],
)
def test_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=message):
        Roller(rng=StdlibRng(1)).roll(formula)


def test_empty_pool_of_symbol_dice_has_zero_counters() -> None:
    ctx = RollContext(FixedRng(), max_dice=10)
    genesys = Die("boost", (Face("blank", None, {}), Face("adv", None, {"genesys.advantage": 1})))
    assert ctx.roll(genesys, 0).to_result() == {"genesys.advantage": 0}


def test_max_dice_is_configurable() -> None:
    with pytest.raises(RollError, match="more than 3 dice"):
        Roller(max_dice=3).roll("4d6")


TIERED = Result({"total": 9}, outcomes={"pbta.tier": "weak hit"})


@pytest.mark.parametrize(
    ("call", "symbol"),
    [
        (lambda ctx: core_module.add(ctx, TIERED, Result({"total": 1})), "+"),
        (lambda ctx: core_module.subtract(ctx, Result({"total": 1}), TIERED), "-"),
        (lambda ctx: core_module.negate(ctx, TIERED), "-"),
        (lambda ctx: core_module.roll_many(ctx, TIERED, Result({"total": 6})), "d"),
        (lambda ctx: core_module.divide(ctx, Result({"total": 1}), TIERED), "/"),
    ],
)
def test_core_refuses_to_discard_outcomes(
    call: Callable[[RollContext], object], symbol: str
) -> None:
    ctx = RollContext(FixedRng(), max_dice=10)
    with pytest.raises(
        RollError, match=f"'{re.escape(symbol)}' would discard the outcome 'pbta.tier'"
    ):
        call(ctx)
