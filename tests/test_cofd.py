"""The shipped Chronicles of Darkness pack: successes, agains, rote actions, chance dice.

FixedRng.faces(...) picks the faces each die shows, in roll order: the pool first, then
each die the keyword rolls (rote rerolls, then agains, or the chance die).
"""

import re

import pytest

from astragal import FormulaCheckError, Result, Roller, RollError, verify
from astragal.packs.cofd import cofd
from fixed_rng import FixedRng


def roll(formula: str, *faces: int) -> Result:
    return Roller([cofd], rng=FixedRng.faces(*faces)).roll(formula)


def shown(formula: str, *faces: int) -> list[str]:
    """The record's dice as the CLI shows them: dropped ones in parentheses."""
    record = Roller([cofd], rng=FixedRng.faces(*faces)).roll_record(formula)
    return [d.face if d.kept else f"({d.face})" for d in record.dice]


@pytest.mark.parametrize(
    ("formula", "faces", "successes", "tier"),
    [
        ("4d10 cofd", (8, 3, 9, 1), 2, "success"),
        ("3d10 cofd", (1, 2, 7), 0, "failure"),
        ("5d10 cofd", (8, 8, 9, 9, 8), 5, "exceptional success"),
        ("6d10 cofd", (8, 8, 9, 9, 1, 2), 4, "success"),
        # 10-again by default: the 10 rolls an 8, another success.
        ("2d10 cofd", (10, 3, 8), 2, "success"),
        ("2d10 cofd", (10, 3, 10, 2), 2, "success"),  # and again
        ("2d10 cofd 10", (10, 3, 8), 2, "success"),
        ("2d10 cofd 9", (9, 3, 4), 1, "success"),  # 9-again: the 9 rolls a 4
        ("2d10 cofd 8", (8, 3, 8, 2), 2, "success"),  # 8-again
        ("2d10 cofd 11", (10, 3), 1, "success"),  # no-again: nothing more is rolled
        # Only kept dice count, and only kept dice roll again.
        ("3d10kh1 cofd", (8, 9, 2), 1, "success"),
        ("3d10kl1 cofd", (10, 9, 2), 0, "failure"),
        # A joined pool is one pool.
        ("(2d10+1d10) cofd", (8, 9, 2), 2, "success"),
    ],
)
def test_successes(formula: str, faces: tuple[int, ...], successes: int, tier: str) -> None:
    result = roll(formula, *faces)
    assert result == {"successes": successes}
    assert dict(result.outcomes) == {"cofd.tier": tier, "cofd.chance": False}


def test_agains_are_in_the_record() -> None:
    assert shown("2d10 cofd", 10, 3, 10, 2) == ["10", "3", "10", "2"]


# Chance dice


@pytest.mark.parametrize(
    ("formula", "face", "successes", "tier"),
    [
        ("0d10 cofd", 10, 1, "success"),  # one face given: a 10 doesn't roll again
        ("0d10 cofd", 1, 0, "dramatic failure"),
        ("0d10 cofd", 7, 0, "failure"),
        ("0d10 cofd", 8, 0, "failure"),  # only a 10 succeeds on a chance die
        ("0d10 cofd 8", 9, 0, "failure"),  # agains don't change that
        ("0d10 cofd.rote", 5, 0, "failure"),  # and rote doesn't reroll it
    ],
)
def test_chance_die(formula: str, face: int, successes: int, tier: str) -> None:
    result = roll(formula, face)
    assert result == {"successes": successes}
    assert dict(result.outcomes) == {"cofd.tier": tier, "cofd.chance": True}


def test_no_kept_dice_is_a_chance_die() -> None:
    result = roll("2d10kh0 cofd", 9, 9, 10)
    assert result.outcomes["cofd.chance"] is True
    assert shown("2d10kh0 cofd", 9, 9, 10) == ["(9)", "(9)", "10"]


# Rote actions


@pytest.mark.parametrize(
    ("formula", "faces", "successes"),
    [
        ("3d10 cofd.rote", (8, 3, 1, 9, 2), 2),  # the 3 becomes a 9, the 1 a 2
        ("1d10 cofd.rote", (2, 3), 0),  # a failed reroll isn't rerolled again
        ("1d10 cofd.rote", (2, 10, 8), 2),  # a reroll rolls again like any die
        ("1d10 cofd.rote 9", (2, 9, 1), 1),  # with 9-again
        ("2d10 cofd.rote", (8, 9), 2),  # nothing failed: nothing to reroll
    ],
)
def test_rote(formula: str, faces: tuple[int, ...], successes: int) -> None:
    assert roll(formula, *faces) == {"successes": successes}


def test_rote_rerolls_stay_in_the_record_dropped() -> None:
    record = Roller([cofd], rng=FixedRng.faces(8, 3, 1, 9, 2)).roll_record("3d10 cofd.rote")
    assert [(d.face, d.dropped_by) for d in record.dice] == [
        ("8", None),
        ("3", "cofd.rote"),
        ("1", "cofd.rote"),
        ("9", None),
        ("2", None),
    ]


def test_rote_only_rerolls_kept_dice() -> None:
    # kh1 drops the 3; rote leaves dropped dice alone.
    assert shown("2d10kh1 cofd.rote", 9, 3) == ["9", "(3)"]


# Mistakes


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("4d10 cofd 7", "'cofd 7': agains go from 8 (8-again) to 10, or 11 for no-again"),
        ("4d10 cofd 12", "'cofd 12': agains go from 8"),
        ("4d10 cofd.rote 7", "'cofd.rote 7': agains go from 8"),
        ("4d6 cofd", "'cofd' reads d10s, like '8d10 cofd'"),
    ],
)
def test_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=re.escape(message)):
        Roller([cofd], seed="x").roll(formula)


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("3 cofd", "'cofd' needs dice, but its operand is a number"),
        ("(4d10+1) cofd", "'cofd' needs dice, but its operand (from '+') isn't dice any more"),
        ("3 cofd.rote", "'cofd.rote' needs dice, but its operand is a number"),
    ],
)
def test_keywords_need_dice(formula: str, message: str) -> None:
    with pytest.raises(FormulaCheckError, match=re.escape(message)):
        Roller([cofd]).parse(formula)


def test_arithmetic_after_the_keyword_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'\+' needs 'total'"):
        Roller([cofd]).parse("8d10 cofd + 1")


def test_records_verify() -> None:
    for formula in ["8d10 cofd", "8d10 cofd.rote 9", "0d10 cofd"]:
        assert verify(Roller([cofd]).roll_record(formula, seed="cofd")).ok
