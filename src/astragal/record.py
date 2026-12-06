"""Roll records: what happened in one roll, as plain data that can be saved and loaded.

A record holds no links to packs or dice objects, only names, numbers and labels, so it
can be written to JSON and read back exactly: ``RollRecord.from_json(r.to_json()) == r``.

Loading is strict, because a record may come from someone else (a play-by-post game,
a bot's log): anything that isn't exactly the `astragal-record/1` shape is rejected
with a RecordFormatError, rather than half-loaded. Loading only checks the shape; it
doesn't prove the dice are honest. That is `verify`'s job: it rolls the record again.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from astragal.dice import RolledDie
from astragal.errors import RecordFormatError
from astragal.result import OutcomeValue, Result
from astragal.version import __version__

FORMAT = "astragal-record/1"


@dataclass(frozen=True)
class DieRecord:
    """One die in a record, in its final state: kept, or dropped by some operator."""

    die: str  # the die's name, e.g. "d6"
    index: int  # which face, counted from 0; a d6 showing 1 has index 0
    face: str  # the face's label, e.g. "1"
    dropped_by: str | None = None  # the operator symbol that dropped it, e.g. "kh"

    @property
    def kept(self) -> bool:
        return self.dropped_by is None

    @classmethod
    def of(cls, rolled: RolledDie) -> "DieRecord":
        return cls(rolled.die.name, rolled.index, rolled.face.label, rolled.dropped_by)


@dataclass(frozen=True)
class RollRecord:
    """What happened in one roll, with what's needed to repeat it.

    `seed` and `generator` are None when the roll used a custom `Rng` (as tests do):
    such a roll can't be repeated from its record.
    """

    formula: str
    result: Result
    dice: tuple[DieRecord, ...]  # every die rolled, in roll order, dropped ones included
    seed: str | None = None
    generator: str | None = None  # the generator's name, e.g. "sha256-ctr/1"
    library_version: str = __version__
    # The packs whose operators the formula used, by name, with their versions.
    packs: Mapping[str, str | None] = MappingProxyType({})

    def to_dict(self) -> dict[str, Any]:
        """The record as JSON-ready data, in the `astragal-record/1` format."""
        return {
            "format": FORMAT,
            "formula": self.formula,
            "result": {
                "counters": dict(self.result),
                "outcomes": dict(self.result.outcomes),
            },
            "dice": [
                {"die": d.die, "index": d.index, "face": d.face, "dropped_by": d.dropped_by}
                for d in self.dice
            ],
            "seed": self.seed,
            "generator": self.generator,
            "library_version": self.library_version,
            "packs": dict(self.packs),
        }

    def to_json(self, *, indent: int | None = None) -> str:
        # ensure_ascii=False keeps seeds and labels like "🎲" readable in the file.
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: object) -> "RollRecord":
        """A record from `to_dict` data. Raises RecordFormatError unless it's exactly the
        `astragal-record/1` shape: no missing keys, no extra keys, no wrong types."""
        top = _object(data, "record", _KEYS)
        if top["format"] != FORMAT:
            raise RecordFormatError(
                f"unsupported record format {top['format']!r} (this version reads {FORMAT!r})"
            )
        seed = _optional_text(top["seed"], "seed")
        generator = _optional_text(top["generator"], "generator")
        if (seed is None) != (generator is None):
            raise RecordFormatError("a record needs both 'seed' and 'generator', or neither")
        packs = _object(top["packs"], "packs")
        return cls(
            formula=_text(top["formula"], "formula"),
            result=_result(top["result"]),
            dice=tuple(_die(item, f"dice[{i}]") for i, item in enumerate(_list(top["dice"]))),
            seed=seed,
            generator=generator,
            library_version=_text(top["library_version"], "library_version"),
            packs=MappingProxyType(
                {name: _optional_text(v, f"packs[{name!r}]") for name, v in packs.items()}
            ),
        )

    @classmethod
    def from_json(cls, text: str | bytes) -> "RollRecord":
        """A record from `to_json` text. Raises RecordFormatError if it isn't valid JSON
        or isn't exactly the `astragal-record/1` shape (see `from_dict`)."""
        try:
            data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_nan)
        except (ValueError, RecursionError) as error:
            # JSONDecodeError is a ValueError. RecordFormatError (from the hooks) is too,
            # so it is re-raised as is; RecursionError is deeply nested input.
            if isinstance(error, RecordFormatError):
                raise
            raise RecordFormatError(f"not valid JSON: {error}") from None
        return cls.from_dict(data)


def load_records(text: str) -> list[RollRecord]:
    """Every record in `text`: any number of JSON records separated by whitespace.

    That covers JSON Lines (one record per line, as the CLI's --json writes) and a single
    pretty-printed record (``to_json(indent=2)``). Raises RecordFormatError, naming the
    record by its number, if any of them isn't valid. Empty text gives no records.
    """
    decoder = json.JSONDecoder(object_pairs_hook=_no_duplicates, parse_constant=_no_nan)
    records: list[RollRecord] = []
    position = 0
    while True:
        while position < len(text) and text[position] in _JSON_WHITESPACE:
            position += 1
        if position == len(text):
            return records
        number = len(records) + 1
        try:
            data, position = decoder.raw_decode(text, position)
            records.append(RollRecord.from_dict(data))
        except RecordFormatError as error:
            raise RecordFormatError(f"record {number}: {error}") from None
        except (ValueError, RecursionError) as error:
            raise RecordFormatError(f"record {number}: not valid JSON: {error}") from None


_JSON_WHITESPACE = " \t\n\r"


# Loading. Each helper checks one piece and names it in the error, e.g. "dice[2].index".

_KEYS = ("format", "formula", "result", "dice", "seed", "generator", "library_version", "packs")
_DIE_KEYS = ("die", "index", "face", "dropped_by")


def _object(value: object, where: str, keys: tuple[str, ...] | None = None) -> dict[str, Any]:
    """`value` as a JSON object; with `keys`, it must have exactly those keys."""
    if not isinstance(value, dict):
        raise RecordFormatError(f"{where} must be an object, got {_kind(value)}")
    if keys is not None:
        missing = [key for key in keys if key not in value]
        extra = [key for key in value if key not in keys]
        if missing:
            raise RecordFormatError(f"{where} is missing {missing[0]!r}")
        if extra:
            raise RecordFormatError(f"{where} has an unexpected key {extra[0]!r}")
    return value


def _list(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise RecordFormatError(f"dice must be a list, got {_kind(value)}")
    return value


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise RecordFormatError(f"{where} must be a non-empty string, got {_kind(value)}")
    return value


def _optional_text(value: object, where: str) -> str | None:
    return None if value is None else _text(value, where)


def _int(value: object, where: str) -> int:
    # JSON true/false load as bool, which is a subclass of int: don't accept them as numbers.
    if not isinstance(value, int) or isinstance(value, bool):
        raise RecordFormatError(f"{where} must be an integer, got {_kind(value)}")
    return value


def _die(value: object, where: str) -> DieRecord:
    item = _object(value, where, _DIE_KEYS)
    index = _int(item["index"], f"{where}.index")
    if index < 0:
        raise RecordFormatError(f"{where}.index must not be negative, got {index}")
    return DieRecord(
        die=_text(item["die"], f"{where}.die"),
        index=index,
        face=_text(item["face"], f"{where}.face"),
        dropped_by=_optional_text(item["dropped_by"], f"{where}.dropped_by"),
    )


def _result(value: object) -> Result:
    item = _object(value, "result", ("counters", "outcomes"))
    counters = {
        name: _int(v, f"result.counters[{name!r}]")
        for name, v in _object(item["counters"], "result.counters").items()
    }
    outcomes: dict[str, OutcomeValue] = {}
    for name, v in _object(item["outcomes"], "result.outcomes").items():
        if not isinstance(v, str | bool | int):
            where = f"result.outcomes[{name!r}]"
            raise RecordFormatError(f"{where} must be a string, boolean or integer, got {_kind(v)}")
        outcomes[name] = v
    try:
        return Result(counters, outcomes=outcomes)  # checks the names
    except (ValueError, TypeError) as error:
        raise RecordFormatError(f"result: {error}") from None


def _kind(value: object) -> str:
    """How a JSON value is described in error messages."""
    names = {dict: "an object", list: "a list", str: "a string", bool: "a boolean"}
    if value is None:
        return "null"
    if isinstance(value, str) and not value:
        return "an empty string"
    return names.get(type(value), "a number")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # Plain json.loads keeps the last of two equal keys, so a record could show one value
    # to one reader and another to the next. Refuse instead.
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RecordFormatError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _no_nan(name: str) -> None:
    # json.loads accepts NaN and Infinity, which aren't JSON.
    raise RecordFormatError(f"not valid JSON: {name} is not allowed")
