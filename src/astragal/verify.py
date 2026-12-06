"""Checking a roll record by rolling it again.

A record names everything that decided its dice: the formula, the seed, the generator
and the packs. `verify` builds a roller with exactly those packs, rolls the formula with
that generator and seed, and compares the new record with the old one. A record whose
dice, result or packs were edited, or invented, won't match.

    >>> check = verify(RollRecord.from_json(text))
    >>> check.ok
    True

Version differences (the record was made with another astragal or pack version) are
warnings, not failures: the generator is pinned by name, so a newer astragal should
roll the same dice. If the replay *doesn't* match, the warnings suggest why.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from astragal._packs.core import core
from astragal.errors import FormulaSyntaxError, PackConflictError, RollError
from astragal.pack import Pack
from astragal.packs import SHIPPED, load_shipped
from astragal.record import DieRecord, RollRecord
from astragal.rng import generator
from astragal.roller import DEFAULT_MAX_DICE, Roller
from astragal.version import __version__


@dataclass(frozen=True)
class Verification:
    """What `verify` found.

    `ok` is True only when the replay matched the record exactly. `problems` says why
    not; `warnings` lists version differences, which don't affect `ok`. `replay` is the
    new record, or None if the roll couldn't be repeated at all.
    """

    ok: bool
    problems: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    replay: RollRecord | None = None


def verify(
    record: RollRecord, *, packs: Iterable[Pack] = (), max_dice: int = DEFAULT_MAX_DICE
) -> Verification:
    """Roll `record` again and check it matches.

    The packs the record lists are loaded by name: shipped packs automatically, others
    from `packs` (which also wins over a shipped pack of the same name, e.g. to try a
    newer version). Packs in `packs` that the record doesn't list are not loaded, since
    an extra pack could change how the formula parses.

    `max_dice` must be at least what the original roller allowed, or a big roll that
    was fine then fails now.
    """
    if record.seed is None or record.generator is None:
        return _failed(
            "the record has no seed: it was rolled with a custom rng, so it can't be repeated"
        )
    try:
        rng = generator(record.generator, record.seed)
    except ValueError as error:
        return _failed(str(error))

    given = {pack.name: pack for pack in packs}
    loaded: list[Pack] = []
    for name in record.packs:
        if name == core.name:
            continue  # every roller has core
        if name in given:
            loaded.append(given[name])
        elif name in SHIPPED:
            loaded.append(load_shipped(name))
        else:
            # Worded for any caller: the library passes packs=, the CLI --pack.
            return _failed(f"the record needs the pack {name!r}, which isn't shipped with astragal")
    try:
        roller = Roller(loaded, max_dice=max_dice)
    except PackConflictError as error:
        return _failed(str(error))

    warnings = _version_warnings(record, roller)
    try:
        replay = roller._record(record.formula, rng, record.seed, record.generator)
    except (FormulaSyntaxError, RollError) as error:
        message = error.message if isinstance(error, FormulaSyntaxError) else str(error)
        return _failed(f"the formula can't be rolled again: {message}", warnings)

    problems = _differences(record, replay)
    return Verification(not problems, problems, warnings, replay)


def _failed(problem: str, warnings: tuple[str, ...] = ()) -> Verification:
    return Verification(False, (problem,), warnings)


def _version_warnings(record: RollRecord, roller: Roller) -> tuple[str, ...]:
    warnings = []
    if record.library_version != __version__:
        warnings.append(
            f"recorded with astragal {record.library_version}, verified with {__version__}"
        )
    now = {pack.name: pack.version for pack in roller.packs}
    for name, then in record.packs.items():
        if name in now and now[name] != then:
            warnings.append(
                f"pack {name!r} was version {_version(then)}, now {_version(now[name])}"
            )
    return tuple(warnings)


def _version(version: str | None) -> str:
    return "(none)" if version is None else version


def _differences(record: RollRecord, replay: RollRecord) -> tuple[str, ...]:
    """What differs between a record and its replay, one line per field."""
    problems = []
    if record.result != replay.result:
        problems.append(f"result: recorded {record.result}, replay gives {replay.result}")
    dice = _dice_difference(record.dice, replay.dice)
    if dice:
        problems.append(dice)
    if set(record.packs) != set(replay.packs):
        recorded, used = ", ".join(sorted(record.packs)), ", ".join(sorted(replay.packs))
        problems.append(f"packs: recorded {recorded or 'none'}, the formula uses {used}")
    return tuple(problems)


def _dice_difference(recorded: tuple[DieRecord, ...], replayed: tuple[DieRecord, ...]) -> str:
    """The first difference between two lists of dice, or "" if they're the same."""
    for i, (then, now) in enumerate(zip(recorded, replayed, strict=False)):
        if then != now:
            return f"die {i}: recorded {_die(then)}, replay gives {_die(now)}"
    if len(recorded) != len(replayed):
        return f"dice: recorded {len(recorded)}, replay rolls {len(replayed)}"
    return ""


def _die(die: DieRecord) -> str:
    dropped = "" if die.kept else f", dropped by {die.dropped_by}"
    return f"{die.die} face {die.face!r} (index {die.index}{dropped})"
