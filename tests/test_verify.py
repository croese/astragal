"""verify(): rolling a record again to check it."""

from dataclasses import replace

import pytest

from astragal import DieRecord, Result, Roller, RollRecord, __version__, verify
from astragal.packs import load_shipped
from fixed_rng import FixedRng
from test_example_pack import demo

SHIPPED = (load_shipped("pbta"), load_shipped("fitd"))


def rolled(formula: str, seed: str = "verify") -> RollRecord:
    return Roller(SHIPPED).roll_record(formula, seed=seed)


@pytest.mark.parametrize(
    "formula", ["3d6", "4d6kh3+2", "(1d4)d6", "2d6+1 pbta", "4d6kh3 fitd", "0d6 fitd", "2*3"]
)
def test_honest_records_verify(formula: str) -> None:
    record = RollRecord.from_json(rolled(formula).to_json())
    check = verify(record)
    assert check.ok, check.problems
    assert check.problems == () and check.warnings == ()
    assert check.replay == record


def test_fresh_seeds_verify() -> None:
    check = verify(Roller().roll_record("4d6kh3"))
    assert check.ok


# Tampering: each of these is a record someone edited after rolling.


def test_edited_result_fails() -> None:
    record = rolled("3d6", seed="astragal")  # 5 4 1 = 10
    check = verify(replace(record, result=Result({"total": 18})))
    assert not check.ok
    assert check.problems == ("result: recorded 18, replay gives 10",)


def test_edited_outcome_fails() -> None:
    record = rolled("4d6kh3 fitd", seed="astragal")  # a partial success
    better = Result(
        dict(record.result), outcomes={"fitd.tier": "full success", "fitd.critical": False}
    )
    check = verify(replace(record, result=better))
    assert not check.ok
    assert check.problems[0].startswith("result: recorded 5 (fitd.tier: full success")


def test_edited_die_fails() -> None:
    record = rolled("3d6", seed="astragal")
    dice = (DieRecord("d6", 5, "6"), *record.dice[1:])
    check = verify(replace(record, dice=dice))
    assert not check.ok
    assert check.problems == (
        "die 0: recorded d6 face '6' (index 5), replay gives d6 face '5' (index 4)",
    )


def test_edited_label_alone_fails() -> None:
    # The index is right but the label lies: the record must match exactly.
    record = rolled("3d6", seed="astragal")
    dice = (replace(record.dice[0], face="6"), *record.dice[1:])
    assert not verify(replace(record, dice=dice)).ok


def test_edited_drop_fails() -> None:
    record = rolled("4d6kh3", seed="astragal")  # 5 4 (1) 3
    dice = tuple(replace(d, dropped_by=None) for d in record.dice)
    check = verify(replace(record, dice=dice))
    assert check.problems == (
        "die 2: recorded d6 face '1' (index 0), replay gives d6 face '1' (index 0, dropped by kh)",
    )


def test_missing_die_fails() -> None:
    record = rolled("3d6")
    check = verify(replace(record, dice=record.dice[:2]))
    assert check.problems == ("dice: recorded 2, replay rolls 3",)


def test_dice_under_another_seed_fail() -> None:
    # Real dice from one seed, claimed under another: the replay uses the claimed seed.
    record = rolled("3d6", seed="lucky")
    check = verify(replace(record, seed="astragal"))
    assert not check.ok


def test_edited_pack_list_fails() -> None:
    record = rolled("3d6")
    check = verify(replace(record, packs={**record.packs, "fitd": __version__}))
    assert check.problems == ("packs: recorded core, fitd, the formula uses core",)


def test_formula_that_cant_be_rolled_fails() -> None:
    record = replace(rolled("3d6"), formula="3d6 nope")
    check = verify(record)
    assert not check.ok
    assert check.replay is None
    assert check.problems == ("the formula can't be rolled again: unknown operator 'nope'",)


# Records that can't be repeated at all.


def test_record_without_a_seed_cant_be_verified() -> None:
    record = Roller(rng=FixedRng.faces(6, 6, 6)).roll_record("3d6")
    check = verify(record)
    assert not check.ok
    assert check.replay is None
    assert "has no seed" in check.problems[0]


def test_unknown_generator() -> None:
    check = verify(replace(rolled("3d6"), generator="sha256-ctr/9"))
    assert check.problems == (
        "unknown generator 'sha256-ctr/9' (this version knows: sha256-ctr/1)",
    )


# Packs.


def test_shipped_packs_load_by_name() -> None:
    # The record says it used fitd; verify loads it without being told.
    record = rolled("3d6 fitd")
    assert verify(record).ok


def test_other_packs_must_be_passed() -> None:
    record = Roller([demo]).roll_record("adv d20", seed="adv")
    check = verify(record)
    assert check.problems == (
        "the record needs the pack 'demo', which isn't shipped with astragal",
    )
    assert verify(record, packs=[demo]).ok


def test_unlisted_packs_are_not_loaded() -> None:
    # demo is passed but the record doesn't list it, so the formula can't use it.
    record = replace(Roller([demo]).roll_record("adv d20", seed="adv"), packs={"core": __version__})
    check = verify(record, packs=[demo])
    assert check.problems[0].startswith("the formula can't be rolled again: unknown operator 'adv'")


def test_max_dice_must_be_big_enough() -> None:
    record = Roller(max_dice=2000).roll_record("1500d6", seed="big")
    assert verify(record).problems == (
        "the formula can't be rolled again: formula rolls more than 1000 dice",
    )
    assert verify(record, max_dice=2000).ok


# Versions: reported, but they don't fail a matching replay.


def test_other_library_version_warns() -> None:
    check = verify(replace(rolled("3d6"), library_version="0.0.0"))
    assert check.ok
    assert check.warnings == (f"recorded with astragal 0.0.0, verified with {__version__}",)


def test_other_pack_version_warns() -> None:
    record = rolled("3d6 fitd")
    check = verify(replace(record, packs={"core": __version__, "fitd": "0.0.0"}))
    assert check.ok
    assert check.warnings == (f"pack 'fitd' was version 0.0.0, now {__version__}",)


def test_warnings_come_with_failures_too() -> None:
    record = replace(rolled("3d6"), library_version="0.0.0", result=Result({"total": 99}))
    check = verify(record)
    assert not check.ok
    assert check.warnings  # a version difference may explain the mismatch
