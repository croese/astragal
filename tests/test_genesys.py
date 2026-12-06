"""The shipped Genesys pack: six symbol dice and the cancelling keyword.

FixedRng picks face indexes here, not numbers: the faces of each die, in order, are

    boost        blank blank S SA AA A
    ability      blank S S SS A A SA AA
    proficiency  blank S S SS SS A SA SA SA AA AA triumph
    setback      blank blank F F T T
    difficulty   blank F FF T T T TT FT
    challenge    blank F F FF FF T T FT FT TT TT despair
"""

import re

import pytest

from astragal import FormulaCheckError, Result, Roller, RollError, verify
from astragal._packs.genesys import (
    ABILITY,
    BOOST,
    CHALLENGE,
    DIFFICULTY,
    PROFICIENCY,
    SETBACK,
    genesys,
)
from astragal.dice import Die
from fixed_rng import FixedRng


def roll(formula: str, *indexes: int) -> Result:
    return Roller([genesys], rng=FixedRng(*indexes)).roll(formula)


# The dice


def symbols(die: Die) -> dict[str, int]:
    """How many of each symbol the die's faces show in all, without the 'genesys.'."""
    totals: dict[str, int] = {}
    for face in die.faces:
        for name, amount in face.counters.items():
            short = name.removeprefix("genesys.")
            totals[short] = totals.get(short, 0) + amount
    return totals


@pytest.mark.parametrize(
    ("die", "sides", "totals"),
    [
        # A triumph counts as a success too, and a despair as a failure.
        (BOOST, 6, {"success": 2, "advantage": 4}),
        (ABILITY, 8, {"success": 5, "advantage": 5}),
        (PROFICIENCY, 12, {"success": 10, "advantage": 8, "triumph": 1}),
        (SETBACK, 6, {"failure": 2, "threat": 2}),
        (DIFFICULTY, 8, {"failure": 4, "threat": 6}),
        (CHALLENGE, 12, {"failure": 9, "threat": 8, "despair": 1}),
    ],
)
def test_faces(die: Die, sides: int, totals: dict[str, int]) -> None:
    assert len(die.faces) == sides
    assert symbols(die) == totals


def test_face_labels() -> None:
    assert [face.label for face in BOOST.faces] == [
        "blank",
        "blank",
        "success",
        "success+advantage",
        "advantage+advantage",
        "advantage",
    ]
    assert PROFICIENCY.faces[-1].label == "triumph"
    assert CHALLENGE.faces[-1].label == "despair"


@pytest.mark.parametrize(
    ("formula", "tree"),
    [
        ("2dA+dP+2dD+dC", "(+ (+ (+ (dA 2) dP) (dD 2)) dC)"),
        ("dB+dS genesys", "(genesys (+ dB dS))"),
    ],
)
def test_parse(formula: str, tree: str) -> None:
    assert str(Roller([genesys]).parse(formula)) == tree


# Without the keyword: symbols as rolled


def test_a_pool_adds_up_its_symbols() -> None:
    result = roll("dA+dD", 6, 7)  # success+advantage, failure+threat
    assert result == {
        "genesys.success": 1,
        "genesys.advantage": 1,
        "genesys.failure": 1,
        "genesys.threat": 1,
    }
    assert roll("dP", 11) == {"genesys.success": 1, "genesys.advantage": 0, "genesys.triumph": 1}


# The keyword: cancelling


@pytest.mark.parametrize(
    ("formula", "indexes", "success", "advantage", "triumph", "despair"),
    [
        ("dA+dD genesys", (6, 7), 0, 0, 0, 0),  # each pair cancels
        ("2dA+dD genesys", (3, 1, 1), 2, 0, 0, 0),  # SS, S against F
        ("dA+dD genesys", (4, 6), 0, -1, 0, 0),  # A against TT: one net threat
        ("dA+2dD genesys", (0, 2, 7), -3, -1, 0, 0),  # blank against FF, FT
        ("dP+dC genesys", (11, 11), 0, 0, 1, 1),  # triumph and despair never cancel
        ("dP+dD genesys", (11, 1), 0, 0, 1, 0),  # the triumph's success cancels a failure
        ("2dA genesys", (1, 7), 1, 2, 0, 0),  # positive dice only
        ("dS genesys", (4,), 0, -1, 0, 0),  # negative dice only
        # SA, S, AA against F, TT, FT: two of each side, all cancelled.
        ("dB+dA+dP+dS+dD+dC genesys", (3, 2, 9, 2, 6, 8), 0, 0, 0, 0),
        ("dB+dA+dP+dS+dD+dC genesys", (3, 3, 11, 0, 0, 0), 4, 1, 1, 0),
    ],
)
def test_check(
    formula: str,
    indexes: tuple[int, ...],
    success: int,
    advantage: int,
    triumph: int,
    despair: int,
) -> None:
    result = roll(formula, *indexes)
    assert result == {
        "genesys.success": success,
        "genesys.advantage": advantage,
        "genesys.triumph": triumph,
        "genesys.despair": despair,
    }
    assert dict(result.outcomes) == {"genesys.succeeded": success >= 1}


def test_record_shows_each_die_and_face() -> None:
    record = Roller([genesys], rng=FixedRng(11, 0, 7)).roll_record("dP+dB+dD genesys")
    assert [(d.die, d.face) for d in record.dice] == [
        ("genesys.proficiency", "triumph"),
        ("genesys.boost", "blank"),
        ("genesys.difficulty", "failure+threat"),
    ]


def test_records_verify() -> None:
    record = Roller([genesys]).roll_record("2dA+dP+2dD+dC genesys", seed="genesys")
    assert verify(record).ok


# Mistakes


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("2d6 genesys", "'genesys' reads Genesys dice, like '2dA+1dD genesys'"),
        ("2dA+2d6 genesys", "'genesys' reads only Genesys dice, but the roll also has 'total'"),
        ("2dA kh1", "'kh' needs numbered faces"),
    ],
)
def test_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=re.escape(message)):
        Roller([genesys], seed="x").roll(formula)


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("2dA + 1", "'+' needs 'total', but its left side (from 'dA')"),
        ("2dA genesys + dA", "'+' needs 'total', but its left side (from 'genesys')"),
        ("2dA genesys genesys", "'genesys' would discard the outcome 'genesys.succeeded'"),
    ],
)
def test_parse_errors(formula: str, message: str) -> None:
    with pytest.raises(FormulaCheckError, match=re.escape(message)):
        Roller([genesys]).parse(formula)
