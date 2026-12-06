"""Shadowrun 5th edition: roll a pool of d6s and count the hits, the dice showing 5 or 6.

    12d6 sr    →  successes=4 (sr.glitch: False, sr.critical_glitch: False)
    12d6 sr 3  →  a limit of 3: no more than 3 hits count
    12d6! sr   →  Edge's Rule of Six: 6s roll again (core's `!`)

Shadowrun calls successes "hits"; the counter is `successes`, like core's `>=`, so code
can read any pack's successes the same way.

A glitch is more than half the dice showing 1. A critical glitch is a glitch with no
hits. The number after the keyword is the roll's limit (from gear or an attribute):
hits above it don't count, but a glitch still reads every die. Only kept dice are
read, so with the Rule of Six the extra dice count towards the glitch too.
"""

from astragal.context import RollContext
from astragal.dice import Die
from astragal.errors import RollError
from astragal.operators import Arg, Keeps, Precedence
from astragal.pack import Pack
from astragal.result import Result
from astragal.values import Pool, Value
from astragal.version import __version__

sr = Pack("sr", version=__version__)  # shipped packs share the library's

D6 = Die.numbered(6)
HIT = 5  # each die showing this or more is a hit


@sr.postfix(
    "sr",
    precedence=Precedence.OUTCOME,
    arg=Arg.OPTIONAL,
    provides={"successes"},
    outcomes={"sr.glitch", "sr.critical_glitch"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)
def success_test(ctx: RollContext, operand: Value, limit: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'sr' needs dice, like '12d6 sr'")
    if any(rolled.die != D6 for rolled in operand.dice):
        raise RollError("'sr' reads d6s, like '12d6 sr'")
    faces = [rolled.index + 1 for rolled in operand.kept]  # d6 face index 0..5 is 1..6
    hits = sum(1 for face in faces if face >= HIT)
    glitch = faces.count(1) > len(faces) / 2
    return Result({"successes": hits if limit is None else min(hits, limit)}).with_outcomes(
        {"sr.glitch": glitch, "sr.critical_glitch": glitch and hits == 0}
    )


sr.seal()
