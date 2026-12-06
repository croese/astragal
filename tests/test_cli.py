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
    assert main(["3d6 fitd", "3d0", "1+1"]) == 1
    out, err = capsys.readouterr()
    assert out == "1+1 → 2\n"
    assert err == (
        "error: unknown operator 'fitd'\n  3d6 fitd\n      ^\n"
        "error: 3d0: a die needs at least 1 side, got d0\n"
    )
