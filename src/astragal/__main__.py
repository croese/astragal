"""The `astragal` command: ``astragal "4d6kh3+2" "8d10>=8"``.

    astragal --json "3d6" "4d6kh3" > rolls.json   save records, one per line
    astragal --verify rolls.json                   roll them again and check

Installed as `astragal`; `python -m astragal` runs the same thing. The text output is
for people and may change between versions; programs should read `--json` records.
Exit status: 0 if everything rolled (or verified), 1 if a formula failed or a record
didn't match, 2 for a usage error.

Also an example of using the public API: everything here goes through `Roller`,
`RollRecord` and `verify`.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from importlib import import_module
from itertools import groupby
from pathlib import Path

from astragal import (
    DieRecord,
    FormulaSyntaxError,
    Pack,
    PackConflictError,
    RecordFormatError,
    Roller,
    RollError,
    RollRecord,
    Verification,
    __version__,
    load_records,
    verify,
)
from astragal.packs import SHIPPED, load_shipped


def format_dice(dice: Sequence[DieRecord]) -> str:
    """`d6: 6 5 3 (1)`. Dropped dice are in parentheses; runs of the same die are grouped."""
    groups = []
    for die, run in groupby(dice, key=lambda rolled: rolled.die):
        faces = " ".join(rolled.face if rolled.kept else f"({rolled.face})" for rolled in run)
        groups.append(f"{die}: {faces}")
    return "  ".join(groups)


def format_record(record: RollRecord) -> str:
    line = f"{record.formula} → {record.result}"
    if record.dice:
        line += f"\n  {format_dice(record.dice)}"
        # Without --seed this is the only copy of a fresh seed: printing it is what
        # lets the roll be repeated later. A roll without dice needs no seed.
        if record.seed is not None:
            line += f"\n  seed: {record.seed}"
    return line


def format_verification(record: RollRecord, check: Verification, packs: Sequence[Pack] = ()) -> str:
    """`ok: 3d6 → 10 (seed demo/0)`, then any problems and warnings, indented."""
    seed = "" if record.seed is None else f" (seed {record.seed})"
    lines = [f"{'ok' if check.ok else 'FAILED'}: {record.formula} → {record.result}{seed}"]
    lines += [f"  {problem}" for problem in check.problems]
    loaded = {*SHIPPED, *(pack.name for pack in packs)}
    if any(name != "core" and name not in loaded for name in record.packs):
        lines.append("  (load your own packs with --pack module:attribute)")
    lines += [f"  warning: {warning}" for warning in check.warnings]
    return "\n".join(lines)


def verify_file(path: str, packs: Sequence[Pack]) -> int:
    """Verify every record in a file (or stdin, for "-"). 0 if all match, else 1."""
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        records = load_records(text)
    except OSError as error:
        print(f"error: {path}: {error.strerror}", file=sys.stderr)
        return 1
    except (UnicodeDecodeError, RecordFormatError) as error:
        print(f"error: {path}: {error}", file=sys.stderr)
        return 1
    if not records:
        print(f"error: {path}: no records in it", file=sys.stderr)
        return 1
    status = 0
    for record in records:
        check = verify(record, packs=packs)
        print(format_verification(record, check, packs))
        if not check.ok:
            status = 1
    return status


def load_pack(spec: str) -> Pack:
    """A shipped pack by name (`pbta`), or your own as `module:attribute` (`mygame:pack`)."""
    if ":" in spec:
        module_name, _, attribute = spec.partition(":")
        # `python -m astragal` can import from the current folder, but an installed command
        # can't: add it, so `--pack mygame:pack` finds mygame.py either way.
        if "" not in sys.path and os.getcwd() not in sys.path:
            sys.path.insert(0, os.getcwd())
        try:
            pack = getattr(import_module(module_name), attribute)
        except (ImportError, AttributeError) as error:
            raise ValueError(f"can't load pack {spec!r}: {error}") from None
        if not isinstance(pack, Pack):
            raise ValueError(f"{spec!r} is a {type(pack).__name__}, not a Pack")
        return pack
    try:
        return load_shipped(spec)
    except KeyError:
        raise ValueError(
            f"no shipped pack called {spec!r}; choose from {', '.join(SHIPPED)}, "
            "or load your own as module:attribute"
        ) from None


EXAMPLES = """\
examples:
  astragal "3d6+2" "d20+5"             add up dice
  astragal "4d6kh3" "2d20kl1"          keep the highest or lowest
  astragal "10d10!>=8" "2d6r1"         explode, reroll, count successes
  astragal "(2d6+1d8)kh1"              join pools of dice
  astragal "2d6+1 pbta" "3d6 fitd"     read a roll the way a game does
  astragal --seed demo "3d6"           repeatable rolls
  astragal --json "3d6" > rolls.json   save records, then: astragal --verify rolls.json
"""


def describe_packs() -> str:
    """The shipped packs and what each adds to formulas, for --help."""
    lines = ["shipped packs (all loaded unless --pack picks some):"]
    for name in SHIPPED:
        symbols = dict.fromkeys(op.symbol for op in load_shipped(name).operators)
        lines.append(f"  {name:<8} {'  '.join(symbols)}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="astragal",
        description=(
            "Roll dice formulas. Dropped dice are shown in parentheses.\n"
            "The text output is for people; programs should use --json."
        ),
        epilog=f"{EXAMPLES}\n{describe_packs()}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("formulas", nargs="*", metavar="FORMULA", help="a dice formula")
    parser.add_argument(
        "--seed",
        metavar="TEXT",
        help='seed the dice, to repeat rolls exactly; formula n uses the seed "TEXT/n"',
    )
    parser.add_argument(
        "--pack",
        action="append",
        metavar="NAME",
        help=(
            f"load only these packs (repeatable): {', '.join(SHIPPED)}, or your own as "
            "module:attribute, found from the current folder. Default: all shipped packs. "
            "core is always loaded. "
            "With --verify, give only your own packs; shipped ones load as records need them."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print each roll as a full JSON record, one per line, to save for --verify",
    )
    parser.add_argument(
        "--verify",
        metavar="FILE",
        help=(
            "instead of rolling, check saved records (from --json) by rolling them again; "
            "FILE may be - for stdin. Exits 1 if any don't match"
        ),
    )
    parser.add_argument("--version", action="version", version=f"astragal {__version__}")
    args = parser.parse_args(argv)

    if args.verify is not None:
        if args.formulas or args.seed is not None or args.json:
            parser.error("--verify can't be combined with formulas, --seed or --json")
        try:
            # Shipped packs load by name from each record; only others need --pack.
            packs = [load_pack(spec) for spec in args.pack or ()]
        except ValueError as error:
            parser.error(str(error))
        return verify_file(args.verify, packs)
    if not args.formulas:
        parser.error("give at least one formula, or --verify FILE")

    try:
        packs = [load_pack(spec) for spec in args.pack or SHIPPED]
        roller = Roller(packs, seed=args.seed)
    except (ValueError, PackConflictError) as error:
        parser.error(str(error))  # prints usage and the message, exits with status 2
    show = RollRecord.to_json if args.json else format_record
    status = 0
    for formula in args.formulas:
        try:
            print(show(roller.roll_record(formula)))
        except (FormulaSyntaxError, RollError) as error:
            # FormulaSyntaxError's message already shows the formula with a caret.
            detail = str(error) if isinstance(error, FormulaSyntaxError) else f"{formula}: {error}"
            print(f"error: {detail}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
