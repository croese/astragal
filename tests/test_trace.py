"""Roll records: every die rolled, in roll order, in its final (kept or dropped) state."""

from astragal import Roller
from astragal.context import RollContext
from astragal.dice import Die
from astragal.values import Pool
from fixed_rng import FixedRng


def record_dice(formula: str, *faces: int) -> list[tuple[str, str, bool]]:
    record = Roller(rng=FixedRng.faces(*faces)).roll_record(formula)
    return [(d.die, d.face, d.kept) for d in record.dice]


def test_record_has_formula_result_and_dice() -> None:
    record = Roller(rng=FixedRng.faces(3, 5)).roll_record("2d6+1")
    assert record.formula == "2d6+1"
    assert record.result == 9
    assert [(d.die, d.index, d.face) for d in record.dice] == [("d6", 2, "3"), ("d6", 4, "5")]


def test_dropped_dice_appear_dropped() -> None:
    assert record_dice("4d6kh3+2", 3, 1, 6, 5) == [
        ("d6", "3", True),
        ("d6", "1", False),
        ("d6", "6", True),
        ("d6", "5", True),
    ]


def test_drops_from_chained_operators_are_all_seen() -> None:
    # kh3 drops the 1, then kl1 drops the 6 and the 5.
    kept = [k for _, _, k in record_dice("4d6kh3kl1", 3, 1, 6, 5)]
    assert kept == [True, False, False, False]


def test_dice_used_as_numbers_are_recorded() -> None:
    # The d4 decided how many d6 to roll; it still appears, in roll order.
    assert record_dice("(1d4)d6", 2, 6, 1) == [
        ("d4", "2", True),
        ("d6", "6", True),
        ("d6", "1", True),
    ]


def test_success_pools_are_recorded() -> None:
    assert len(record_dice("3d10>=8", 9, 2, 8)) == 3


def test_number_only_formula_has_no_dice() -> None:
    assert Roller().roll_record("1+2").dice == ()


def test_observe_ignores_dice_it_did_not_roll() -> None:
    ctx = RollContext(FixedRng.faces(4), max_dice=10)
    ours = ctx.roll(Die.numbered(6), 1)
    stranger = Die.numbered(8).roll(FixedRng.faces(4)).drop("x")  # serial 0, but not ours
    ctx.observe(Pool((stranger,)))
    assert ctx.dice == ours.dice
