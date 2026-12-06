"""The shipped Shadowrun 5e pack: hits, limits and glitches."""

import re

import pytest

from astragal import FormulaCheckError, Result, Roller, RollError, verify
from astragal.packs.sr import sr
from fixed_rng import FixedRng


def roll(formula: str, *faces: int) -> Result:
    return Roller([sr], rng=FixedRng.faces(*faces)).roll(formula)


@pytest.mark.parametrize(
    ("formula", "faces", "successes", "glitch", "critical"),
    [
        ("6d6 sr", (5, 6, 1, 2, 3, 4), 2, False, False),
        ("4d6 sr", (1, 1, 1, 5), 1, True, False),  # 3 ones of 4: a glitch
        ("4d6 sr", (1, 1, 5, 2), 1, False, False),  # exactly half isn't more than half
        ("4d6 sr", (1, 1, 1, 2), 0, True, True),  # a glitch with no hits
        ("3d6 sr", (1, 1, 4), 0, True, True),
        ("0d6 sr", (), 0, False, False),
        # A limit caps the hits; the glitch still reads every die.
        ("6d6 sr 2", (5, 5, 6, 6, 1, 2), 2, False, False),
        ("6d6 sr 9", (5, 5, 6, 6, 1, 2), 4, False, False),
        ("4d6 sr 0", (1, 1, 1, 5), 0, True, False),  # a hit was rolled: not critical
        # Only kept dice are read.
        ("4d6kh2 sr", (1, 1, 1, 5), 1, False, False),  # kept: 5 and one 1
        # Edge's Rule of Six is core's `!`: the 6 adds a die, which counts.
        ("2d6! sr", (6, 1, 5), 2, False, False),
        ("(4d6+2d6) sr", (5, 1, 1, 1, 1, 6), 2, True, False),
    ],
)
def test_success_test(
    formula: str, faces: tuple[int, ...], successes: int, glitch: bool, critical: bool
) -> None:
    result = roll(formula, *faces)
    assert result == {"successes": successes}
    assert dict(result.outcomes) == {"sr.glitch": glitch, "sr.critical_glitch": critical}


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("4d10 sr", "'sr' reads d6s, like '12d6 sr'"),
    ],
)
def test_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=re.escape(message)):
        Roller([sr], seed="x").roll(formula)


def test_the_keyword_needs_dice() -> None:
    with pytest.raises(FormulaCheckError, match=re.escape("'sr' needs dice, but its operand")):
        Roller([sr]).parse("(12d6+1) sr")


def test_arithmetic_after_the_keyword_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'\+' needs 'total'"):
        Roller([sr]).parse("12d6 sr + 1")


def test_records_verify() -> None:
    assert verify(Roller([sr]).roll_record("12d6! sr 4", seed="sr")).ok
