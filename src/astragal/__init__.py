"""astragal: dice rolling with an extensible formula grammar."""

from astragal.dice import Die, Face
from astragal.errors import (
    FormulaCheckError,
    FormulaSyntaxError,
    PackConflictError,
    RollError,
    UnknownCounterError,
    UnknownNameError,
    UnknownOutcomeError,
)
from astragal.operators import Arg, Keeps, Kind, Operator, Precedence
from astragal.pack import Contract, Pack
from astragal.result import Outcomes, OutcomeValue, Result
from astragal.rng import Rng, StdlibRng
from astragal.roller import Roller, RollRecord

__version__ = "0.0.1"

__all__ = [
    "Arg",
    "Contract",
    "Die",
    "Face",
    "FormulaCheckError",
    "FormulaSyntaxError",
    "Keeps",
    "Kind",
    "Operator",
    "OutcomeValue",
    "Outcomes",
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
    "UnknownNameError",
    "UnknownOutcomeError",
]
