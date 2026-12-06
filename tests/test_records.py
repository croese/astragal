"""Seeds and versions on roll records."""

from importlib.metadata import version

import pytest

from astragal import HashRng, Pack, Precedence, Roller, __version__
from astragal.context import RollContext
from astragal.packs.fitd import fitd
from astragal.packs.pbta import pbta
from astragal.values import Value
from fixed_rng import FixedRng


def faces(formula: str, **kwargs: str) -> list[str]:
    return [d.face for d in Roller([fitd, pbta]).roll_record(formula, **kwargs).dice]


# Seeds


def test_seed_matches_the_randomness_doc() -> None:
    # docs/randomness.md: seed "astragal" gives 5, 4, 1 for 3d6, and drops the 1 in 4d6kh3.
    assert faces("3d6", seed="astragal") == ["5", "4", "1"]
    record = Roller().roll_record("4d6kh3", seed="astragal")
    assert [(d.face, d.kept) for d in record.dice] == [
        ("5", True),
        ("4", True),
        ("1", False),
        ("3", True),
    ]


def test_record_has_seed_and_generator() -> None:
    record = Roller().roll_record("3d6", seed="astragal")
    assert record.seed == "astragal"
    assert record.generator == "sha256-ctr/1" == HashRng.name


def test_same_seed_same_record() -> None:
    assert Roller().roll_record("4d6kh3+2", seed="s") == Roller().roll_record("4d6kh3+2", seed="s")


def test_fresh_seed_per_roll() -> None:
    roller = Roller()
    seeds = {roller.roll_record("1d6").seed for _ in range(20)}
    assert len(seeds) == 20
    assert all(seed is not None and len(seed) == 32 for seed in seeds)


def test_roller_seed_derives_one_seed_per_roll() -> None:
    roller = Roller(seed="session")
    assert [roller.roll_record("1d6").seed for _ in range(3)] == [
        "session/0",
        "session/1",
        "session/2",
    ]


def test_roller_seed_is_repeatable() -> None:
    def rolls() -> list[int]:
        roller = Roller(seed="session")
        return [int(roller.roll("1d20")) for _ in range(10)]

    assert rolls() == rolls()


def test_explicit_seed_wins_and_does_not_use_up_a_derived_one() -> None:
    roller = Roller(seed="session")
    assert roller.roll_record("1d6", seed="mine").seed == "mine"
    assert roller.roll_record("1d6").seed == "session/0"


def test_a_derived_seed_replays_on_its_own() -> None:
    # The record stores the derived seed, so one roll can be repeated without the others.
    roller = Roller(seed="session")
    roller.roll("1d6")
    second = roller.roll_record("3d6")
    assert Roller().roll_record("3d6", seed=second.seed) == second


def test_fixed_rng_rolls_have_no_seed() -> None:
    record = Roller(rng=FixedRng.faces(3, 4)).roll_record("2d6")
    assert (record.seed, record.generator) == (None, None)


def test_seed_and_rng_together_are_refused() -> None:
    with pytest.raises(ValueError, match="a seed or an rng, not both"):
        Roller(seed="s", rng=FixedRng())
    with pytest.raises(ValueError, match="fixed rng, so it can't take a seed"):
        Roller(rng=FixedRng()).roll("1d6", seed="s")


def test_invalid_roller_seed_fails_at_once() -> None:
    with pytest.raises(ValueError, match="non-empty string"):
        Roller(seed="")


# Versions


def test_library_version_comes_from_the_package_metadata() -> None:
    assert __version__ == version("astragal")


def test_record_lists_only_the_packs_the_formula_used() -> None:
    roller = Roller([pbta, fitd])
    assert dict(roller.roll_record("2d6+1 pbta").packs) == {
        "core": __version__,
        "pbta": __version__,
    }
    assert dict(roller.roll_record("3d6 fitd").packs) == {"core": __version__, "fitd": __version__}
    assert dict(roller.roll_record("7").packs) == {}  # a bare number uses no operator


def test_record_has_the_library_version() -> None:
    assert Roller().roll_record("1d6").library_version == __version__


def test_pack_versions() -> None:
    def same(ctx: RollContext, operand: Value, arg: int | None) -> Value:
        return operand

    versioned = Pack("mine", version="2.1")
    versioned.postfix("same", precedence=Precedence.MODIFIER)(same)
    unversioned = Pack("theirs")
    unversioned.postfix("also", precedence=Precedence.MODIFIER)(same)
    record = Roller([versioned, unversioned]).roll_record("1d6 same also")
    assert dict(record.packs) == {"core": __version__, "mine": "2.1", "theirs": None}
    assert repr(versioned) == "Pack('mine', version='2.1')"
    assert repr(unversioned) == "Pack('theirs')"
