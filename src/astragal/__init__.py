"""astragal: dice rolling with an extensible formula grammar."""

from astragal.dice import Die, Face
from astragal.errors import (
    FormulaSyntaxError,
    PackConflictError,
    RollError,
    UnknownCounterError,
)
from astragal.operators import Arg, Kind, Operator, Precedence
from astragal.pack import Pack
from astragal.result import Result
from astragal.rng import Rng, StdlibRng
from astragal.roller import Roller, RollRecord

__version__ = "0.0.1"

__all__ = [
    "Arg",
    "Die",
    "Face",
    "FormulaSyntaxError",
    "Kind",
    "Operator",
    "Pack",
    "PackConflictError",
    "Precedence",
    "Result",
    "Rng",
    "RollError",
    "RollRecord",
    "Roller",
    "StdlibRng",
    "UnknownCounterError",
]
