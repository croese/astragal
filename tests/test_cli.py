import pytest

from astragal import Roller
from astragal.__main__ import format_record, main
from fixed_rng import FixedRng


def test_format_record_shows_result_and_dice() -> None:
    record = Roller(rng=FixedRng.faces(3, 1, 6, 5)).roll_record("4d6kh3+2")
    assert format_record(record) == "4d6kh3+2 → 16\n  d6: 3 (1) 6 5"


def test_format_groups_runs_of_the_same_die() -> None:
    record = Roller(rng=FixedRng.faces(2, 6, 1)).roll_record("(1d4)d6")
    assert format_record(record) == "(1d4)d6 → 7\n  d4: 2  d6: 6 1"


def test_format_counters_and_no_dice() -> None:
    record = Roller(rng=FixedRng.faces(9, 2, 8)).roll_record("3d10>=8")
    assert format_record(record).splitlines()[0] == "3d10>=8 → successes=2"
    assert format_record(Roller().roll_record("2*3")) == "2*3 → 6"


def test_main_rolls_each_formula(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--seed", "1", "3d6", "d20+5"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("3d6 → ")
    assert lines[2].startswith("d20+5 → ")


def test_main_seed_repeats(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--seed", "42", "4d6kh3"])
    first = capsys.readouterr().out
    main(["--seed", "42", "4d6kh3"])
    assert capsys.readouterr().out == first


def test_main_reports_errors_and_keeps_going(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["3d6 nope", "3d0", "1+1"]) == 1
    out, err = capsys.readouterr()
    assert out == "1+1 → 2\n"
    assert err == (
        "error: unknown operator 'nope'\n  3d6 nope\n      ^\n"
        "error: 3d0: a die needs at least 1 side, got d0\n"
    )


def test_shipped_packs_load_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--seed", "1", "2d6+1 pbta", "3d6 fitd"]) == 0
    out = capsys.readouterr().out
    assert "pbta.tier: " in out
    assert "fitd.tier: " in out


def test_pack_option_restricts(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--pack", "pbta", "2d6 pbta", "3d6 fitd"]) == 1
    out, err = capsys.readouterr()
    assert "pbta.tier" in out
    assert "unknown operator 'fitd'" in err


def test_pack_option_loads_your_own(capsys: pytest.CaptureFixture[str]) -> None:
    # Any importable module works; here, a test module that defines a pack.
    assert main(["--pack", "test_example_pack:demo", "--seed", "3", "adv d20"]) == 0
    assert capsys.readouterr().out.startswith("adv d20 → ")


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("nope", "no shipped pack called 'nope'; choose from pbta, fitd"),
        ("no_such_module:pack", "can't load pack 'no_such_module:pack'"),
        ("astragal:nothing", "can't load pack 'astragal:nothing'"),
        ("astragal:Roller", "'astragal:Roller' is a type, not a Pack"),
        ("core", "no shipped pack called 'core'"),
        ("astragal.packs.core:core", "'core' is loaded twice (core is always loaded)"),
    ],
)
def test_bad_pack_option_is_a_usage_error(
    spec: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--pack", spec, "1"])
    assert info.value.code == 2
    assert message in capsys.readouterr().err
