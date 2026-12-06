from collections import Counter

import pytest

from astragal.dice import Die, Face, NumberedFaces, RolledDie
from astragal.rng import Rng, StdlibRng
from fixed_rng import FixedRng

FATE = Die(
    "dF",
    (
        Face("-", -1, {"total": -1}),
        Face("0", 0, {"total": 0}),
        Face("+", 1, {"total": 1}),
    ),
)


def test_numbered_face() -> None:
    assert Face.number(4) == Face("4", 4, {"total": 4})


def test_face_counters_are_a_read_only_copy() -> None:
    counters = {"total": 1}
    face = Face("+", 1, counters)
    counters["total"] = 99
    assert face.counters["total"] == 1
    with pytest.raises(TypeError):
        face.counters["total"] = 2  # type: ignore[index]


@pytest.mark.parametrize("name", ["", "two words", "1st", "wod..ones"])
def test_face_rejects_bad_counter_names(name: str) -> None:
    with pytest.raises(ValueError, match="invalid counter name"):
        Face("x", None, {name: 1})


def test_symbol_face_has_no_value() -> None:
    face = Face("triumph", None, {"genesys.success": 1, "genesys.triumph": 1})
    assert face.value is None


def test_numbered_faces_behave_like_a_tuple() -> None:
    faces = NumberedFaces(6)
    assert len(faces) == 6
    assert faces[0] == Face.number(1)
    assert faces[-1] == Face.number(6)
    assert faces[1:3] == (Face.number(2), Face.number(3))
    assert list(faces) == [Face.number(n) for n in range(1, 7)]
    with pytest.raises(IndexError):
        faces[6]


def test_numbered_die() -> None:
    d20 = Die.numbered(20)
    assert d20.name == "d20"
    assert len(d20.faces) == 20
    assert Die.numbered(20) == d20


@pytest.mark.parametrize("sides", [0, -3])
def test_die_needs_sides(sides: int) -> None:
    with pytest.raises(ValueError, match="at least one side"):
        Die.numbered(sides)


def test_custom_die_needs_faces() -> None:
    with pytest.raises(ValueError, match="no faces"):
        Die("empty", ())


def test_roll_uses_rng_index() -> None:
    rolled = FATE.roll(FixedRng(2))
    assert rolled == RolledDie(FATE, 2)
    assert rolled.face.label == "+"
    assert rolled.kept


def test_drop_marks_a_copy() -> None:
    rolled = Die.numbered(6).roll(FixedRng(0))
    dropped = rolled.drop("kh")
    assert rolled.kept
    assert not dropped.kept
    assert dropped.dropped_by == "kh"
    assert dropped.face == rolled.face


def test_stdlib_rng_is_seedable_and_in_range() -> None:
    first: Rng = StdlibRng(seed=42)
    second: Rng = StdlibRng(seed=42)
    rolls = [first.randbelow(6) for _ in range(1000)]
    assert rolls == [second.randbelow(6) for _ in range(1000)]
    assert set(Counter(rolls)) == set(range(6))  # every face shows up, none out of range
