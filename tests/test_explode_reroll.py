"""Exploding (!) and rerolling (r, ro) in the core pack.

FixedRng.faces(...) picks the faces each die shows, in roll order: the first dice of the
formula, then each new die as it is rolled.
"""

import pytest

from astragal import FormulaSyntaxError, Result, Roller, RollError, RollRecord
from astragal.context import RollContext
from astragal.dice import Die, Face
from astragal.packs.core import explode, reroll
from astragal.values import Pool
from fixed_rng import FixedRng


def roll(formula: str, *faces: int) -> Result:
    return Roller(rng=FixedRng.faces(*faces)).roll(formula)


def record(formula: str, *faces: int) -> RollRecord:
    return Roller(rng=FixedRng.faces(*faces)).roll_record(formula)


def shown(formula: str, *faces: int) -> list[str]:
    """The record's dice as the CLI shows them: dropped ones in parentheses."""
    return [d.face if d.kept else f"({d.face})" for d in record(formula, *faces).dice]


# Exploding


@pytest.mark.parametrize(
    ("formula", "faces", "total"),
    [
        ("2d6!", (3, 4), 7),  # nothing explodes
        ("2d6!", (6, 3, 2), 11),  # the 6 adds a die
        ("2d6!", (6, 3, 6, 2), 17),  # which can explode again
        ("1d6!+1", (6, 1), 8),  # ! binds to the dice term, then + 1
        ("4d10!9", (9, 10, 3, 1, 2, 4), 29),  # 9-again: 9 and 10 explode
        ("3d6!kh2", (6, 1, 2, 5), 11),  # explode first, then keep the best 2 of 4
    ],
)
def test_explode_totals(formula: str, faces: tuple[int, ...], total: int) -> None:
    assert roll(formula, *faces) == total


def test_exploded_dice_are_in_the_record() -> None:
    assert shown("2d6!", 6, 3, 6, 2) == ["6", "3", "6", "2"]


def test_explode_then_count_successes() -> None:
    # CofD: 10-again, each 8+ succeeds. The 10 explodes into a 9: 10, 9, 8 are successes.
    assert roll("4d10!>=8", 10, 8, 3, 1, 9) == {"successes": 3}


def test_dropped_dice_dont_explode() -> None:
    # kl1 keeps the 2; the dropped 6 would otherwise explode.
    assert roll("2d6kl1!", 6, 2) == 2


def test_explode_uses_the_last_face_of_any_die() -> None:
    blank, star = Face("blank", None, {}), Face("star", None, {"demo.stars": 1})
    die = Die("demo.star", (blank, star))
    ctx = RollContext(FixedRng(1, 1, 0), max_dice=10)
    pool = explode(ctx, ctx.roll(die, 1), None)
    assert isinstance(pool, Pool)
    assert [rolled.face.label for rolled in pool.dice] == ["star", "star", "blank"]


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("1d1!", "'!' would explode every face of d1 forever"),
        ("2d6!1", "'!1' would explode every face of d6 forever"),
        ("2d6!0", "'!0' would explode every face of d6 forever"),
        ("3!", "'!' needs dice on its left"),
    ],
)
def test_explode_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=message):
        Roller(seed="x").roll(formula)


def test_explode_at_a_threshold_needs_numbered_faces() -> None:
    blank, star = Face("blank", None, {}), Face("star", None, {"demo.stars": 1})
    ctx = RollContext(FixedRng(1), max_dice=10)
    with pytest.raises(RollError, match="'!2' needs numbered faces, but rolled 'star'"):
        explode(ctx, ctx.roll(Die("demo.star", (blank, star)), 1), 2)


def test_long_explosion_chains_hit_the_dice_limit() -> None:
    # A d2 explodes half the time, so this chain is unlikely but possible; the limit holds.
    with pytest.raises(RollError, match="more than 3 dice"):
        Roller(rng=FixedRng.faces(2, 2, 2, 2), max_dice=3).roll("1d2!")


def test_explode_is_reproducible_from_a_seed() -> None:
    first = Roller().roll_record("20d6!", seed="boom")
    assert len(first.dice) > 20  # this seed explodes at least once
    assert Roller().roll_record("20d6!", seed="boom") == first


# Rerolling


@pytest.mark.parametrize(
    ("formula", "faces", "total"),
    [
        ("2d6r1", (3, 4), 7),  # nothing to reroll
        ("2d6r1", (1, 4, 5), 9),  # the 1 becomes a 5
        ("2d6r1", (1, 4, 1, 1, 3), 7),  # r keeps rerolling until it isn't a 1
        ("2d6r2", (2, 1, 4, 1, 6), 10),  # r2 rerolls 1s and 2s
        ("2d6ro1", (1, 4, 1), 5),  # ro rerolls once and keeps the new 1
        ("2d6ro2", (2, 1, 3, 2), 5),  # each die gets its one reroll
        ("4d6r1kh3", (1, 2, 3, 4, 6), 13),  # reroll first, then keep: 6 4 3
    ],
)
def test_reroll_totals(formula: str, faces: tuple[int, ...], total: int) -> None:
    assert roll(formula, *faces) == total


def test_rerolled_dice_stay_in_the_record_dropped() -> None:
    rolled = record("2d6r1", 1, 4, 1, 5)
    assert [(d.face, d.dropped_by) for d in rolled.dice] == [
        ("1", "r"),
        ("4", None),
        ("1", "r"),
        ("5", None),
    ]


def test_reroll_once_drops_with_ro() -> None:
    assert [d.dropped_by for d in record("1d6ro1", 1, 1).dice] == ["ro", None]


def test_replacement_sits_after_the_die_it_replaced() -> None:
    # The pool is (1) 5 4, not (1) 4 5, so ties and order-sensitive operators see the
    # replacement where the original was. The record lists dice in roll order instead.
    ctx = RollContext(FixedRng.faces(1, 4, 5), max_dice=10)
    pool = reroll(ctx, ctx.roll(Die.numbered(6), 2), 1)
    assert isinstance(pool, Pool)
    assert [(r.face.label, r.kept) for r in pool.dice] == [("1", False), ("5", True), ("4", True)]


def test_dropped_dice_arent_rerolled() -> None:
    assert roll("2d6kh1r1", 6, 1) == 6  # the dropped 1 stays as it is, no new die


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("1d6r6", "'r6' would reroll every face of d6 forever"),
        ("1d1r1", "'r1' would reroll every face of d1 forever"),
        ("3r1", "'r' needs dice on its left"),
    ],
)
def test_reroll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=message):
        Roller(seed="x").roll(formula)


def test_reroll_once_everything_is_fine() -> None:
    # ro can't loop, so rerolling every face once is allowed.
    assert roll("1d6ro6", 2, 3) == 3


@pytest.mark.parametrize("formula", ["2d6r", "2d6ro", "2d6r+1"])
def test_reroll_needs_a_number(formula: str) -> None:
    with pytest.raises(FormulaSyntaxError, match="needs a number after it"):
        Roller().parse(formula)


def test_explode_and_reroll_together() -> None:
    # r1 first: the 1 becomes a 6. Then ! : that 6 explodes into a 2.
    assert shown("2d6r1!", 1, 3, 6, 2) == ["(1)", "3", "6", "2"]
    assert roll("2d6r1!", 1, 3, 6, 2) == 11
