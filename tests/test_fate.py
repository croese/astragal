"""The shipped Fate pack: the dF die and the ladder."""

import pytest

from astragal import FormulaCheckError, Roller, verify
from astragal._packs.fate import DF
from astragal.packs import fate
from fixed_rng import FixedRng

MINUS, BLANK, PLUS = 0, 1, 2  # face indexes, for FixedRng


def roller(*indexes: int) -> Roller:
    return Roller([fate], rng=FixedRng(*indexes))


def test_the_die() -> None:
    assert DF.name == "dF"
    assert [(face.label, face.value) for face in DF.faces] == [("-", -1), ("0", 0), ("+", 1)]


@pytest.mark.parametrize(
    ("formula", "indexes", "total"),
    [
        ("4dF", (PLUS, MINUS, PLUS, BLANK), 1),
        ("4dF+2", (PLUS, PLUS, BLANK, BLANK), 4),
        ("dF", (MINUS,), -1),
        ("4dF kh2", (PLUS, MINUS, BLANK, PLUS), 2),  # Fate faces have values
    ],
)
def test_rolling(formula: str, indexes: tuple[int, ...], total: int) -> None:
    assert roller(*indexes).roll(formula) == total


@pytest.mark.parametrize(
    ("skill", "ladder"),
    [
        (-6, "terrible"),  # past the bottom: still terrible
        (-2, "terrible"),
        (-1, "poor"),
        (0, "mediocre"),
        (1, "average"),
        (2, "fair"),
        (3, "good"),
        (4, "great"),
        (5, "superb"),
        (6, "fantastic"),
        (7, "epic"),
        (8, "legendary"),
        (11, "legendary"),  # past the top: still legendary
    ],
)
def test_ladder(skill: int, ladder: str) -> None:
    # Four blanks, so the total is the skill.
    result = roller(BLANK, BLANK, BLANK, BLANK).roll(f"4dF+({skill}) fate")
    assert result == skill
    assert dict(result.outcomes) == {"fate.ladder": ladder}


def test_ladder_in_str() -> None:
    result = roller(PLUS, PLUS, BLANK, MINUS).roll("4dF+2 fate")
    assert str(result) == "3 (fate.ladder: good)"


def test_record_shows_fate_faces() -> None:
    record = roller(PLUS, MINUS, BLANK, PLUS).roll_record("4dF+1 fate")
    assert [(d.die, d.face) for d in record.dice] == [
        ("dF", "+"),
        ("dF", "-"),
        ("dF", "0"),
        ("dF", "+"),
    ]
    assert set(record.packs) == {"core", "fate"}


def test_records_verify_without_passing_the_pack() -> None:
    record = Roller([fate]).roll_record("4dF+2 fate", seed="ladder")
    assert verify(record).ok  # shipped, so verify loads it by name


def test_arithmetic_after_the_ladder_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'\+' would discard the outcome 'fate\.ladder'"):
        Roller([fate]).parse("4dF fate + 1")
