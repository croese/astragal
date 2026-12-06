import io
import sys
from dataclasses import replace
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from astragal import Result, Roller, RollRecord
from astragal.__main__ import format_record, main
from astragal.packs import SHIPPED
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
    assert lines[2] == "  seed: 1/0"
    assert lines[3].startswith("d20+5 → ")
    assert lines[5] == "  seed: 1/1"


def test_format_shows_the_seed_after_the_dice() -> None:
    record = Roller().roll_record("3d6", seed="astragal")
    assert format_record(record) == "3d6 → 10\n  d6: 5 4 1\n  seed: astragal"


def test_format_shows_a_fresh_seed() -> None:
    record = Roller().roll_record("3d6")
    assert record.seed is not None
    assert format_record(record).endswith(f"\n  seed: {record.seed}")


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


def test_every_shipped_pack_loads_together(capsys: pytest.CaptureFixture[str]) -> None:
    # The default: no two shipped packs may define the same operator.
    formulas = [
        "2d6 pbta.adv",
        "2d6 fitd.resist",
        "4dF fate",
        "8d10 cofd",
        "12d6 sr",
        "2dA+dD genesys",
        "4d6 wildsea",
    ]
    assert main(["--seed", "all", *formulas]) == 0
    assert capsys.readouterr().out.count(" → ") == len(formulas)


def test_your_own_pack_is_found_in_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # An installed `astragal` command, unlike `python -m astragal`, doesn't put the
    # current folder on sys.path; --pack adds it, so mygame.py next to you is found.
    (tmp_path / "mygame_for_cli_test.py").write_text(
        "from astragal import Pack\n"
        "pack = Pack('mygame')\n"
        "pack.outcome('mygame', rules={'mygame.even': lambda roll: roll['total'] % 2 == 0})\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.path", [p for p in sys.path if p not in ("", str(tmp_path))])
    monkeypatch.delitem(sys.modules, "mygame_for_cli_test", raising=False)
    assert main(["--pack", "mygame_for_cli_test:pack", "--seed", "1", "2d6 mygame"]) == 0
    assert "mygame.even: " in capsys.readouterr().out


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("nope", "no shipped pack called 'nope'; choose from pbta, fitd"),
        ("no_such_module:pack", "can't load pack 'no_such_module:pack'"),
        ("astragal:nothing", "can't load pack 'astragal:nothing'"),
        ("astragal:Roller", "'astragal:Roller' is a type, not a Pack"),
        ("core", "no shipped pack called 'core'"),
        ("astragal._packs.core:core", "'core' is loaded twice (core is always loaded)"),
    ],
)
def test_bad_pack_option_is_a_usage_error(
    spec: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--pack", spec, "1"])
    assert info.value.code == 2
    assert message in capsys.readouterr().err


# --json and --verify


def saved(tmp_path: Path, capsys: pytest.CaptureFixture[str], *formulas: str) -> Path:
    """Roll `formulas` with --json and save the output to a file."""
    assert main(["--json", "--seed", "cli", *formulas]) == 0
    path = tmp_path / "rolls.json"
    path.write_text(capsys.readouterr().out, encoding="utf-8")
    return path


def test_json_prints_one_record_per_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--json", "--seed", "cli", "3d6", "2d6 pbta"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [RollRecord.from_json(line).formula for line in lines] == ["3d6", "2d6 pbta"]
    assert RollRecord.from_json(lines[1]).seed == "cli/1"


def test_json_errors_still_go_to_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--json", "3d0", "1+1"]) == 1
    out, err = capsys.readouterr()
    assert RollRecord.from_json(out).formula == "1+1"
    assert "a die needs at least 1 side" in err


def test_verify_saved_rolls(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = saved(tmp_path, capsys, "3d6", "4d6kh3 fitd")
    assert main(["--verify", str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("ok: 3d6 → ") and lines[0].endswith(" (seed cli/0)")
    assert lines[1].startswith("ok: 4d6kh3 fitd → ")


def test_verify_reports_an_edited_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = saved(tmp_path, capsys, "3d6")
    record = RollRecord.from_json(path.read_text(encoding="utf-8"))
    path.write_text(replace(record, result=Result({"total": 99})).to_json(), encoding="utf-8")
    assert main(["--verify", str(path)]) == 1
    out = capsys.readouterr().out
    assert out == (
        f"FAILED: 3d6 → 99 (seed cli/0)\n  result: recorded 99, replay gives {record.result}\n"
    )


def test_verify_shows_warnings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    record = replace(Roller().roll_record("3d6", seed="old"), library_version="0.0.0")
    path = tmp_path / "old.json"
    path.write_text(record.to_json(), encoding="utf-8")
    assert main(["--verify", str(path)]) == 0
    assert "  warning: recorded with astragal 0.0.0" in capsys.readouterr().out


def test_verify_reads_stdin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = saved(tmp_path, capsys, "3d6")
    monkeypatch.setattr("sys.stdin", io.StringIO(path.read_text(encoding="utf-8")))
    assert main(["--verify", "-"]) == 0
    assert capsys.readouterr().out.startswith("ok: 3d6 → ")


def test_verify_needs_pack_option_for_your_own_packs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--json", "--pack", "test_example_pack:demo", "adv d20"]) == 0
    path = tmp_path / "adv.json"
    path.write_text(capsys.readouterr().out, encoding="utf-8")
    assert main(["--verify", str(path)]) == 1
    out = capsys.readouterr().out
    assert "needs the pack 'demo', which isn't shipped with astragal" in out
    assert "(load your own packs with --pack module:attribute)" in out
    assert main(["--verify", str(path), "--pack", "test_example_pack:demo"]) == 0


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "error: {path}: No such file or directory"),
        ("", "error: {path}: no records in it"),
        ("{", "error: {path}: record 1: not valid JSON"),
        (b"\xff", "error: {path}: 'utf-8' codec can't decode"),
    ],
)
def test_verify_file_errors(
    content: str | bytes | None,
    message: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "rolls.json"
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    elif isinstance(content, bytes):
        path.write_bytes(content)
    assert main(["--verify", str(path)]) == 1
    assert capsys.readouterr().err.startswith(message.format(path=path))


@pytest.mark.parametrize(
    "args",
    [
        ["--verify", "x.json", "3d6"],
        ["--verify", "x.json", "--seed", "s"],
        ["--verify", "x.json", "--json"],
    ],
)
def test_verify_is_its_own_mode(args: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(args)
    assert info.value.code == 2
    assert "--verify can't be combined" in capsys.readouterr().err


def test_help_lists_examples_and_every_shipped_pack(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: astragal ")
    assert 'astragal "4d6kh3" "2d20kl1"' in out
    for name in SHIPPED:
        assert f"\n  {name} " in out
    assert "genesys  dB  dA  dP  dS  dD  dC  genesys" in out


def test_installed_as_the_astragal_command() -> None:
    (script,) = entry_points(group="console_scripts", name="astragal")
    assert script.value == "astragal.__main__:main"


def test_no_formulas_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main([])
    assert info.value.code == 2
    assert "give at least one formula, or --verify FILE" in capsys.readouterr().err
