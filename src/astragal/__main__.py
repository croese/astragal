"""Command-line dice roller: ``python -m astragal "4d6kh3+2" "8d10>=8"``.

Also an example of using the public API: everything here goes through `Roller`.
"""

import argparse
import sys
from collections.abc import Sequence
from importlib import import_module
from itertools import groupby

from astragal import (
    FormulaSyntaxError,
    Pack,
    PackConflictError,
    Roller,
    RollError,
    RollRecord,
    StdlibRng,
    __version__,
)
from astragal.dice import RolledDie
from astragal.packs import SHIPPED, load_shipped


def format_dice(dice: Sequence[RolledDie]) -> str:
    """`d6: 6 5 3 (1)`. Dropped dice are in parentheses; runs of the same die are grouped."""
    groups = []
    for die, run in groupby(dice, key=lambda rolled: rolled.die):
        faces = " ".join(
            rolled.face.label if rolled.kept else f"({rolled.face.label})" for rolled in run
        )
        groups.append(f"{die.name}: {faces}")
    return "  ".join(groups)


def format_record(record: RollRecord) -> str:
    line = f"{record.formula} → {record.result}"
    if record.dice:
        line += f"\n  {format_dice(record.dice)}"
    return line


def load_pack(spec: str) -> Pack:
    """A shipped pack by name (`pbta`), or your own as `module:attribute` (`mygame:pack`)."""
    if ":" in spec:
        module_name, _, attribute = spec.partition(":")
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m astragal",
        description="Roll dice formulas. Dropped dice are shown in parentheses.",
        epilog=(
            'examples: "3d6+2"  "d20+5"  "4d6kh3"  "2d20kl1"  "8d10>=8"  "2d6+1 pbta"  "3d6 fitd"'
        ),
    )
    parser.add_argument("formulas", nargs="+", metavar="FORMULA", help="a dice formula")
    parser.add_argument("--seed", type=int, help="seed the dice, to repeat a roll exactly")
    parser.add_argument(
        "--pack",
        action="append",
        metavar="NAME",
        help=(
            f"load only these packs (repeatable): {', '.join(SHIPPED)}, or your own as "
            "module:attribute. Default: all shipped packs. core is always loaded."
        ),
    )
    parser.add_argument("--version", action="version", version=f"astragal {__version__}")
    args = parser.parse_args(argv)

    try:
        packs = [load_pack(spec) for spec in args.pack or SHIPPED]
        roller = Roller(packs, rng=StdlibRng(args.seed))
    except (ValueError, PackConflictError) as error:
        parser.error(str(error))  # prints usage and the message, exits with status 2
    status = 0
    for formula in args.formulas:
        try:
            print(format_record(roller.roll_record(formula)))
        except (FormulaSyntaxError, RollError) as error:
            # FormulaSyntaxError's message already shows the formula with a caret.
            detail = str(error) if isinstance(error, FormulaSyntaxError) else f"{formula}: {error}"
            print(f"error: {detail}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
