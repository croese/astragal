"""Saving and loading roll records: the astragal-record/1 format."""

import json
from typing import Any

import pytest

from astragal import (
    DieRecord,
    RecordFormatError,
    Roller,
    RollRecord,
    __version__,
    load_records,
)
from astragal.packs import load_shipped
from fixed_rng import FixedRng

SHIPPED = (load_shipped("pbta"), load_shipped("fitd"))


def good() -> dict[str, Any]:
    """A valid record's data, for tests that break one piece of it."""
    return Roller(SHIPPED).roll_record("4d6kh3 fitd", seed="astragal").to_dict()


def test_the_format_written_out() -> None:
    # 3d6 with seed "astragal" is the example in docs/randomness.md: 5, 4, 1.
    record = Roller().roll_record("3d6", seed="astragal")
    assert record.to_dict() == {
        "format": "astragal-record/1",
        "formula": "3d6",
        "result": {"counters": {"total": 10}, "outcomes": {}},
        "dice": [
            {"die": "d6", "index": 4, "face": "5", "dropped_by": None},
            {"die": "d6", "index": 3, "face": "4", "dropped_by": None},
            {"die": "d6", "index": 0, "face": "1", "dropped_by": None},
        ],
        "seed": "astragal",
        "generator": "sha256-ctr/1",
        "library_version": __version__,
        "packs": {"core": __version__},
    }


@pytest.mark.parametrize(
    "formula", ["4d6kh3+2", "2d6+1 pbta", "4d6kh3 fitd", "0d6 fitd", "3d10>=8", "2*3"]
)
def test_round_trip(formula: str) -> None:
    record = Roller(SHIPPED).roll_record(formula, seed="round-trip")
    assert RollRecord.from_json(record.to_json()) == record
    assert RollRecord.from_dict(record.to_dict()) == record


def test_round_trip_keeps_dropped_dice_and_outcomes() -> None:
    record = Roller(SHIPPED).roll_record("4d6kh3 fitd", seed="astragal")
    loaded = RollRecord.from_json(record.to_json(indent=2))
    # kh3 drops the 1; then fitd reads only the highest die and marks the other kept ones.
    assert [(d.face, d.dropped_by) for d in loaded.dice] == [
        ("5", None),
        ("4", "fitd"),
        ("1", "kh"),  # dropped by kh first, so fitd leaves it alone
        ("3", "fitd"),
    ]
    assert loaded.result.outcomes == record.result.outcomes


def test_round_trip_without_a_seed() -> None:
    record = Roller(rng=FixedRng.faces(3, 5)).roll_record("2d6")
    loaded = RollRecord.from_json(record.to_json())
    assert loaded == record
    assert loaded.seed is None and loaded.generator is None


def test_round_trip_pack_without_a_version() -> None:
    # Third-party packs may have no version; the record says so with null.
    record = RollRecord("1", Roller().roll("1"), (), packs={"plain": None})
    assert RollRecord.from_json(record.to_json()).packs == {"plain": None}


def test_json_keeps_unicode_readable() -> None:
    record = Roller().roll_record("1d6", seed="🎲")
    assert '"seed": "🎲"' in record.to_json()


def test_die_record_kept() -> None:
    assert DieRecord("d6", 0, "1").kept
    assert not DieRecord("d6", 0, "1", dropped_by="kh").kept


def without(data: dict[str, Any], key: str) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k != key}


def changed(path: str, value: Any) -> dict[str, Any]:
    """good() with the value at a dotted path, like "dice.0.index", replaced."""
    data = good()
    *parents, last = path.split(".")
    target: Any = data
    for part in parents:
        target = target[int(part)] if isinstance(target, list) else target[part]
    target[int(last) if isinstance(target, list) else last] = value
    return data


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "record must be an object, got a list"),
        (changed("format", "astragal-record/2"), "unsupported record format 'astragal-record/2'"),
        (without(good(), "seed"), "record is missing 'seed'"),
        ({**good(), "time": "now"}, "record has an unexpected key 'time'"),
        (changed("formula", ""), "formula must be a non-empty string, got an empty string"),
        (changed("dice", {}), "dice must be a list, got an object"),
        (changed("dice.0", 5), r"dice\[0\] must be an object, got a number"),
        (changed("dice.1.index", True), r"dice\[1\].index must be an integer, got a boolean"),
        (changed("dice.1.index", 1.0), r"dice\[1\].index must be an integer, got a number"),
        (changed("dice.1.index", -1), r"dice\[1\].index must not be negative"),
        (changed("dice.2.dropped_by", ""), r"dice\[2\].dropped_by must be a non-empty string"),
        (changed("seed", None), "needs both 'seed' and 'generator', or neither"),
        (changed("result.counters.total", "12"), r"result.counters\['total'\] must be an int"),
        (changed("result.counters", {"bad name": 1}), "invalid counter name 'bad name'"),
        (changed("result.outcomes", {"total": 1}), "can't be both a counter and an outcome"),
        (changed("packs.core", 1), r"packs\['core'\] must be a non-empty string, got a number"),
        (changed("library_version", None), "library_version must be a non-empty string"),
    ],
)
def test_loading_rejects(data: Any, message: str) -> None:
    with pytest.raises(RecordFormatError, match=message):
        RollRecord.from_dict(data)


def test_outcome_names_with_dots_are_one_key() -> None:
    # changed() splits its path on dots, so this one is built by hand.
    data = good()
    data["result"]["outcomes"]["fitd.tier"] = ["not", "a", "label"]
    with pytest.raises(RecordFormatError, match=r"result.outcomes\['fitd.tier'\]"):
        RollRecord.from_dict(data)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "not valid JSON"),
        ('{"format": 1, "format": 2}', "duplicate key 'format'"),
        ('{"n": NaN}', "NaN is not allowed"),
        ('{"n": -Infinity}', "-Infinity is not allowed"),
    ],
)
def test_loading_rejects_bad_json(text: str, message: str) -> None:
    with pytest.raises(RecordFormatError, match=message):
        RollRecord.from_json(text)


@pytest.mark.parametrize(
    "text",
    [
        "[" * 100_000 + "]" * 100_000,
        '{"format": ' + "[" * 100_000 + "]" * 100_000 + "}",
    ],
)
def test_loading_rejects_deeply_nested_json(text: str) -> None:
    # Which error depends on Python: up to 3.13 the json parser overflows the stack (a
    # RecursionError, reported as "not valid JSON"); 3.14's parser copes, and validation
    # rejects the result instead. Either way it's a RecordFormatError, not a crash.
    with pytest.raises(RecordFormatError):
        RollRecord.from_json(text)
    with pytest.raises(RecordFormatError):
        load_records(text)


def test_loading_accepts_bytes() -> None:
    record = Roller().roll_record("2d6", seed="bytes")
    assert RollRecord.from_json(record.to_json().encode()) == record


def test_errors_are_value_errors() -> None:
    # So code that loads user input can catch ValueError for everything.
    with pytest.raises(ValueError):
        RollRecord.from_json(json.dumps({"format": "nope"}))


# load_records: several records in one text.


def test_load_records_reads_json_lines_and_pretty_records() -> None:
    roller = Roller(seed="many")
    first, second = roller.roll_record("3d6"), roller.roll_record("4d6kh3")
    text = f"{first.to_json()}\n{second.to_json(indent=2)}\n\n"
    assert load_records(text) == [first, second]


def test_load_records_of_nothing() -> None:
    assert load_records("") == []
    assert load_records(" \n\t\r\n") == []


@pytest.mark.parametrize(
    ("tail", "message"),
    [
        (" {", "record 2: not valid JSON"),
        (" [1]", "record 2: record must be an object, got a list"),
        (' {"format": 1, "format": 1}', "record 2: duplicate key 'format'"),
        (" NaN", "record 2: not valid JSON: NaN is not allowed"),
        (" nope", "record 2: not valid JSON"),
    ],
)
def test_load_records_names_the_bad_record(tail: str, message: str) -> None:
    text = Roller().roll_record("3d6").to_json() + tail
    with pytest.raises(RecordFormatError, match=message):
        load_records(text)
