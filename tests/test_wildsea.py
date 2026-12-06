"""The shipped Wildsea pack: the highest die, twists, cuts and the empty-pool rule.

FixedRng.faces(...) picks the faces each die shows, in roll order: the pool first, then
the fallback die if one is rolled.
"""

import re

import pytest

from astragal import FormulaCheckError, Result, Roller, RollError, verify
from astragal.packs.wildsea import wildsea
from fixed_rng import FixedRng


def roll(formula: str, *faces: int) -> Result:
    return Roller([wildsea], rng=FixedRng.faces(*faces)).roll(formula)


def shown(formula: str, *faces: int) -> list[str]:
    """The record's dice as the CLI shows them: dropped ones in parentheses."""
    record = Roller([wildsea], rng=FixedRng.faces(*faces)).roll_record(formula)
    return [d.face if d.kept else f"({d.face})" for d in record.dice]


@pytest.mark.parametrize(
    ("formula", "faces", "total", "tier", "twist"),
    [
        ("3d6 wildsea", (2, 6, 4), 6, "triumph", False),
        ("3d6 wildsea", (2, 5, 4), 5, "conflict", False),
        ("3d6 wildsea", (2, 1, 4), 4, "conflict", False),
        ("3d6 wildsea", (2, 1, 3), 3, "disaster", False),
        ("1d6 wildsea", (1,), 1, "disaster", False),
        # Doubles of any number are a twist, on top of the result.
        ("3d6 wildsea", (2, 2, 5), 5, "conflict", True),
        ("3d6 wildsea", (6, 6, 1), 6, "triumph", True),  # several 6s: still a triumph
        ("3d6 wildsea", (3, 3, 3), 3, "disaster", True),  # triples are just doubles
        ("6d6 wildsea", (1, 2, 3, 4, 5, 6), 6, "triumph", False),  # the largest pool
        # A cut removes the highest results; cut dice don't count, doubles included.
        ("5d6 wildsea 2", (6, 6, 3, 2, 1), 3, "disaster", False),
        ("5d6 wildsea 1", (6, 6, 3, 2, 1), 6, "triumph", False),  # one 6 is left
        ("4d6 wildsea 1", (5, 4, 4, 2), 4, "conflict", True),  # doubles left after a cut
        ("3d6 wildsea 0", (2, 6, 4), 6, "triumph", False),
        # Only kept dice are read, and kh/kl happen before the cut.
        ("4d6kl3 wildsea", (6, 1, 2, 3), 3, "disaster", False),
        ("8d6kh6 wildsea", (1, 1, 2, 3, 4, 5, 6, 6), 6, "triumph", True),  # 6 kept of 8
        ("(2d6+1d6) wildsea", (2, 5, 5), 5, "conflict", True),
    ],
)
def test_action(formula: str, faces: tuple[int, ...], total: int, tier: str, twist: bool) -> None:
    result = roll(formula, *faces)
    assert result == total
    assert dict(result.outcomes) == {
        "wildsea.tier": tier,
        "wildsea.twist": twist,
        "wildsea.fallback": False,
    }


def test_cut_dice_stay_in_the_record() -> None:
    assert shown("5d6 wildsea 2", 6, 3, 6, 2, 1) == ["(6)", "3", "(6)", "2", "1"]


def test_of_equal_dice_the_earlier_is_cut() -> None:
    assert shown("3d6 wildsea 1", 5, 5, 2) == ["(5)", "5", "2"]
    record = Roller([wildsea], rng=FixedRng.faces(5, 5, 2)).roll_record("3d6 wildsea 1")
    assert [d.dropped_by for d in record.dice] == ["wildsea", None, None]


# Nothing to read: roll 1d6, and a triumph counts as a conflict


@pytest.mark.parametrize(
    ("formula", "faces", "total", "tier"),
    [
        ("0d6 wildsea", (6,), 6, "conflict"),  # not a triumph
        ("0d6 wildsea", (5,), 5, "conflict"),
        ("0d6 wildsea", (2,), 2, "disaster"),
        ("2d6 wildsea 2", (6, 6, 4), 4, "conflict"),  # a cut that removes every die
        ("2d6 wildsea 5", (1, 2, 6), 6, "conflict"),  # a cut bigger than the pool
        ("0d6 wildsea 1", (6,), 6, "conflict"),  # the fallback die isn't cut
        ("2d6kl0 wildsea", (3, 3, 1), 1, "disaster"),  # no kept dice; their doubles don't count
    ],
)
def test_fallback(formula: str, faces: tuple[int, ...], total: int, tier: str) -> None:
    result = roll(formula, *faces)
    assert result == total
    assert dict(result.outcomes) == {
        "wildsea.tier": tier,
        "wildsea.twist": False,
        "wildsea.fallback": True,
    }


def test_fallback_die_is_in_the_record() -> None:
    assert shown("2d6 wildsea 2", 6, 6, 4) == ["(6)", "(6)", "4"]


# Mistakes


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("7d6 wildsea", "'wildsea' pools are at most 6 dice, but got 7"),
        ("4d8 wildsea", "'wildsea' reads d6s, like '4d6 wildsea'"),
    ],
)
def test_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=re.escape(message)):
        Roller([wildsea], seed="x").roll(formula)


def test_the_keyword_needs_dice() -> None:
    with pytest.raises(
        FormulaCheckError, match="'wildsea' needs dice, but its operand is a number"
    ):
        Roller([wildsea]).parse("3 wildsea")


def test_arithmetic_after_the_keyword_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'\+' would discard the outcomes"):
        Roller([wildsea]).parse("4d6 wildsea + 1")


def test_records_verify() -> None:
    for formula in ["5d6 wildsea 2", "0d6 wildsea", "2d6 wildsea 3"]:
        assert verify(Roller([wildsea]).roll_record(formula, seed="wildsea")).ok
