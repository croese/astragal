"""Fate: roll four Fate dice, add a skill, and read the result on the ladder.

    4dF+2 fate  →  3 (fate.ladder: good)

A Fate die (`dF`) shows `-`, `0` or `+`, worth -1, 0 and +1. Loading this
pack makes it rollable like any die: `4dF`, `dF`, `4dF kh2`. The `fate` keyword names the
total on the ladder, from terrible (-2) to legendary (+8). Results past either end keep
the end's name: the total still says how far past.

This is a pack that adds a die as well as a keyword: `Pack.die` for the die, and
`Pack.outcome` for the ladder.
"""

from astragal.dice import Die, Face
from astragal.pack import Pack
from astragal.result import TOTAL
from astragal.rules import range_table
from astragal.version import __version__

fate = Pack("fate", version=__version__)  # shipped packs share the library's

# A real Fate die has six sides, two of each symbol. Each symbol is equally likely, so
# three faces roll the same odds.
DF = Die(
    "dF",
    (
        Face("-", -1, {TOTAL: -1}),
        Face("0", 0, {TOTAL: 0}),
        Face("+", 1, {TOTAL: 1}),
    ),
)

LADDER = range_table(
    {
        "8+": "legendary",
        "7": "epic",
        "6": "fantastic",
        "5": "superb",
        "4": "great",
        "3": "good",
        "2": "fair",
        "1": "average",
        "0": "mediocre",
        "-1": "poor",
        "..-2": "terrible",
    }
)

fate.die("F", DF)
fate.outcome("fate", rules={"fate.ladder": LADDER})

fate.seal()
