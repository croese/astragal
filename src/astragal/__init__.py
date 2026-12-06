"""astragal: dice rolling with an extensible formula grammar."""

from astragal.dice import Die, Face
from astragal.errors import (
    FormulaCheckError,
    FormulaSyntaxError,
    PackConflictError,
    RecordFormatError,
    RollError,
    UnknownCounterError,
    UnknownNameError,
    UnknownOutcomeError,
)
from astragal.operators import Arg, Keeps, Kind, Operator, Pooled, Precedence
from astragal.pack import Contract, Pack
from astragal.record import DieRecord, RollRecord, load_records
from astragal.result import Outcomes, OutcomeValue, Result
from astragal.rng import HashRng, Rng, new_seed
from astragal.roller import Roller
from astragal.verify import Verification, verify
from astragal.version import __version__

__all__ = [
    "Arg",
    "Contract",
    "Die",
    "DieRecord",
    "Face",
    "FormulaCheckError",
    "FormulaSyntaxError",
    "HashRng",
    "Keeps",
    "Kind",
    "Operator",
    "OutcomeValue",
    "Outcomes",
    "Pack",
    "PackConflictError",
    "Pooled",
    "Precedence",
    "RecordFormatError",
    "Result",
    "Rng",
    "RollError",
    "RollRecord",
    "Roller",
    "UnknownCounterError",
    "UnknownNameError",
    "UnknownOutcomeError",
    "Verification",
    "__version__",
    "load_records",
    "new_seed",
    "verify",
]
