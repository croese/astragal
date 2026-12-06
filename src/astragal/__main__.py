"""Command-line dice roller: ``python -m astragal "4d6kh3+2" "8d10>=8"``.

Also an example of using the public API: everything here goes through `Roller`.
"""

import argparse
import sys
from collections.abc import Sequence
from itertools import groupby

from astragal import FormulaSyntaxError, Roller, RollError, RollRecord, StdlibRng, __version__
from astragal.dice import RolledDie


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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m astragal",
        description="Roll dice formulas. Dropped dice are shown in parentheses.",
        epilog='examples: "3d6+2"  "d20+5"  "4d6kh3"  "2d20kl1"  "8d10>=8"',
    )
    parser.add_argument("formulas", nargs="+", metavar="FORMULA", help="a dice formula")
    parser.add_argument("--seed", type=int, help="seed the dice, to repeat a roll exactly")
    parser.add_argument("--version", action="version", version=f"astragal {__version__}")
    args = parser.parse_args(argv)

    roller = Roller(rng=StdlibRng(args.seed))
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
