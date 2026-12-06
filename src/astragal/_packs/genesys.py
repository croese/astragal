"""Genesys: pools of symbol dice, read by cancelling opposite symbols.

    2dA+dP+2dD+dC genesys
    →  genesys.success=1, genesys.advantage=-2, genesys.triumph=0, genesys.despair=0
       (genesys.succeeded: True)

Six dice, each typed as `d` plus a letter:

    dB  boost        d6    dS  setback      d6
    dA  ability      d8    dD  difficulty   d8
    dP  proficiency  d12   dC  challenge    d12

Their faces show success, advantage and triumph (the positive dice) or failure, threat
and despair (the negative ones). A triumph also counts as a success and a despair as a
failure, so those faces carry both.

Without the keyword, a pool adds up its symbols as they are: `2dA+dD` gives counts of
each symbol rolled. The `genesys` keyword cancels them: each failure cancels a success
and each threat an advantage, leaving signed counters (`genesys.success` is -2 for two
net failures, `genesys.advantage` is -1 for one net threat). Triumph and despair don't
cancel. The check succeeds with at least one net success.

This pack shows the two halves of a symbol-dice system: `Pack.die` for each die, whose
faces carry named counters, and a keyword that reads those counters. Upgrading dice
(ability to proficiency) and the Force die are out of scope.
"""

from astragal.context import RollContext
from astragal.dice import Die, Face
from astragal.errors import RollError
from astragal.operators import Keeps, Precedence
from astragal.pack import Pack
from astragal.result import Result
from astragal.values import Value, as_result
from astragal.version import __version__

genesys = Pack("genesys", version=__version__)  # shipped packs share the library's

SUCCESS, ADVANTAGE, TRIUMPH = "genesys.success", "genesys.advantage", "genesys.triumph"
FAILURE, THREAT, DESPAIR = "genesys.failure", "genesys.threat", "genesys.despair"
SYMBOLS = (SUCCESS, ADVANTAGE, TRIUMPH, FAILURE, THREAT, DESPAIR)


def _face(*symbols: str) -> Face:
    """A face showing these symbols, labelled like `success+advantage` (or `blank`)."""
    counters: dict[str, int] = {}
    for symbol in symbols:
        counters[symbol] = counters.get(symbol, 0) + 1
    if TRIUMPH in counters:
        counters[SUCCESS] = counters.get(SUCCESS, 0) + 1  # a triumph is also a success
    if DESPAIR in counters:
        counters[FAILURE] = counters.get(FAILURE, 0) + 1  # a despair is also a failure
    label = "+".join(symbol.removeprefix("genesys.") for symbol in symbols) or "blank"
    return Face(label, None, counters)


BLANK = _face()
S, A, F, T = _face(SUCCESS), _face(ADVANTAGE), _face(FAILURE), _face(THREAT)
SS, SA, AA = _face(SUCCESS, SUCCESS), _face(SUCCESS, ADVANTAGE), _face(ADVANTAGE, ADVANTAGE)
FF, FT, TT = _face(FAILURE, FAILURE), _face(FAILURE, THREAT), _face(THREAT, THREAT)

BOOST = Die("genesys.boost", (BLANK, BLANK, S, SA, AA, A))
ABILITY = Die("genesys.ability", (BLANK, S, S, SS, A, A, SA, AA))
PROFICIENCY = Die(
    "genesys.proficiency", (BLANK, S, S, SS, SS, A, SA, SA, SA, AA, AA, _face(TRIUMPH))
)
SETBACK = Die("genesys.setback", (BLANK, BLANK, F, F, T, T))
DIFFICULTY = Die("genesys.difficulty", (BLANK, F, FF, T, T, T, TT, FT))
CHALLENGE = Die("genesys.challenge", (BLANK, F, F, FF, FF, T, T, FT, FT, TT, TT, _face(DESPAIR)))

for letter, die in [
    ("B", BOOST),
    ("A", ABILITY),
    ("P", PROFICIENCY),
    ("S", SETBACK),
    ("D", DIFFICULTY),
    ("C", CHALLENGE),
]:
    genesys.die(letter, die)


@genesys.postfix(
    "genesys",
    precedence=Precedence.OUTCOME,
    provides={SUCCESS, ADVANTAGE, TRIUMPH, DESPAIR},
    outcomes={"genesys.succeeded"},
    keeps=Keeps.NOTHING,
)
def check(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    """Cancel opposite symbols and say whether the check succeeded."""
    rolled = as_result(operand)
    if not any(symbol in rolled for symbol in SYMBOLS):
        raise RollError("'genesys' reads Genesys dice, like '2dA+1dD genesys'")
    extra = sorted(name for name in rolled if name not in SYMBOLS)
    if extra:
        raise RollError(f"'genesys' reads only Genesys dice, but the roll also has {extra[0]!r}")
    count = {symbol: rolled.get(symbol, 0) for symbol in SYMBOLS}
    success = count[SUCCESS] - count[FAILURE]
    return Result(
        {
            SUCCESS: success,
            ADVANTAGE: count[ADVANTAGE] - count[THREAT],
            TRIUMPH: count[TRIUMPH],
            DESPAIR: count[DESPAIR],
        }
    ).with_outcomes({"genesys.succeeded": success >= 1})


genesys.seal()
