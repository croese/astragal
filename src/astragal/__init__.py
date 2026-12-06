"""astragal: dice rolling with an extensible formula grammar.

Everything here is the public API: rolling (`Roller`, `Result`), records (`RollRecord`,
`verify`) and writing packs (`Pack`, `Die`, `RollContext`, `Pool`, `range_table`, ...).
Shipped packs load from `astragal.packs`. Other modules are internal and may change.
"""

from astragal.context import RollContext
from astragal.dice import Die, Face, RolledDie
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
from astragal.rules import DeclaredRule, Rule, RuleInput, first_match, range_table, reads
from astragal.values import Pool, Value, as_result
from astragal.verify import Verification, verify
from astragal.version import __version__

__all__ = [
    "Arg",
    "Contract",
    "DeclaredRule",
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
    "Pool",
    "Pooled",
    "Precedence",
    "RecordFormatError",
    "Result",
    "Rng",
    "RollContext",
    "RollError",
    "RollRecord",
    "RolledDie",
    "Roller",
    "Rule",
    "RuleInput",
    "UnknownCounterError",
    "UnknownNameError",
    "UnknownOutcomeError",
    "Value",
    "Verification",
    "__version__",
    "as_result",
    "first_match",
    "load_records",
    "new_seed",
    "range_table",
    "reads",
    "verify",
]
