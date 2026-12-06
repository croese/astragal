"""Operator descriptions: the syntax a pack adds to the formula grammar."""

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum

from astragal.names import is_value_name


class Kind(StrEnum):
    """Where an operator sits relative to its operands."""

    PREFIX = "prefix"  # before one operand: `-x`, `d20`
    INFIX = "infix"  # between two operands: `x + y`, `3d6`
    POSTFIX = "postfix"  # after one operand: `4d6kh3`, `3d6 fitd`
    TERM = "term"  # no operands, a value on its own: `dF`, one Fate die


class Arg(StrEnum):
    """Whether a postfix operator takes a number right after it (`kh3`)."""

    NONE = "none"
    OPTIONAL = "optional"
    REQUIRED = "required"


class Precedence(IntEnum):
    """Named precedence levels. Higher binds tighter.

    Packs may use any int, e.g. ``Precedence.DICE - 5`` to slot between levels.
    """

    OUTCOME = 10  # whole-roll readers: `3d6 fitd` applies to everything before it
    SUM = 20  # + -
    PRODUCT = 30  # * /
    PREFIX = 40  # unary minus
    MODIFIER = 50  # kh, kl: apply to a dice term, so they sit below DICE
    DICE = 60  # d


class Keeps(StrEnum):
    """Which of an operand's values pass through to an operator's result."""

    NOTHING = "nothing"  # the result has only what the operator provides: `d`, `>=`
    COUNTERS = "counters"  # operands' counters merge in; outcomes would be lost: `+`
    ALL = "all"  # counters and outcomes pass through: `kh`, outcome keywords


class Pooled(StrEnum):
    """Whether an operator's result is still a pool of dice.

    The checker needs to know because `+` joins two pools (`2dA+1dP`) but adds totals
    otherwise, so only a pool can be added without a total.
    """

    NO = "no"  # counters: `*`, `>=`, outcome keywords
    YES = "yes"  # a pool: `d`, `kh`, `!`, named dice
    JOIN = "join"  # infix: two pools make one pool, so `requires` applies only otherwise


RESERVED_CHARS = frozenset("()")


@dataclass(frozen=True, kw_only=True)
class Operator:
    """One piece of syntax: a symbol in a given position, owned by a pack."""

    symbol: str
    kind: Kind
    precedence: int
    pack: str
    arg: Arg = Arg.NONE  # postfix only
    right_assoc: bool = False  # infix only

    # The contract checked when a formula is parsed (see check.py). All optional:
    # requires=None skips the operand check; provides=None means the result is unknown,
    # so checks that depend on it are skipped rather than failing.
    requires: frozenset[str] | None = None  # names each operand must have
    provides: frozenset[str] | None = None  # counters the result has
    outcomes: frozenset[str] = field(default=frozenset())  # outcome names the result has
    keeps: Keeps = Keeps.NOTHING  # what passes through from operands
    pooled: Pooled = Pooled.NO  # whether the result is a pool of dice
    requires_pool: bool = False  # the operand (an infix operator's left side) must be dice

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("operator symbol must not be empty")
        bad = [c for c in self.symbol if c.isspace() or c.isdigit() or c in RESERVED_CHARS]
        if bad:
            raise ValueError(
                f"operator symbol {self.symbol!r} may not contain whitespace, digits or "
                f"parentheses (found {bad[0]!r})"
            )
        if self.precedence < 1:
            # The parser starts every expression at binding power 0, so 0 or below never binds.
            raise ValueError(f"operator {self.symbol!r}: precedence must be at least 1")
        if self.arg is not Arg.NONE and self.kind is not Kind.POSTFIX:
            raise ValueError(f"operator {self.symbol!r}: only postfix operators take an arg")
        if self.right_assoc and self.kind is not Kind.INFIX:
            raise ValueError(f"operator {self.symbol!r}: only infix operators have associativity")
        if self.requires is not None and self.kind is Kind.TERM:
            raise ValueError(f"term {self.symbol!r} has no operands, so it can't require names")
        if self.requires_pool and self.kind is Kind.TERM:
            raise ValueError(f"term {self.symbol!r} has no operands, so it can't need a pool")
        for name in (*(self.requires or ()), *(self.provides or ()), *self.outcomes):
            if not is_value_name(name):
                raise ValueError(f"operator {self.symbol!r}: invalid value name {name!r}")
        if self.pooled is Pooled.JOIN and self.kind is not Kind.INFIX:
            raise ValueError(f"operator {self.symbol!r}: only infix operators join pools")
        describes_result = self.outcomes or self.keeps is not Keeps.NOTHING
        if self.provides is None and (describes_result or self.pooled is not Pooled.NO):
            raise ValueError(
                f"operator {self.symbol!r}: outcomes, keeps and pooled describe the result, "
                "so provides must be set too (an empty set is fine)"
            )
        both = (self.provides or frozenset()) & self.outcomes
        if both:
            raise ValueError(
                f"operator {self.symbol!r}: {sorted(both)[0]!r} can't be both a counter "
                "and an outcome"
            )

    @property
    def follows_operand(self) -> bool:
        """Infix and postfix operators come after an operand; prefix operators and terms
        start an expression.

        The parser looks operators up by (symbol, follows_operand), so two operators that
        agree on both can't coexist: `-` can be prefix and infix, and `dF` postfix and
        term, but `!` can't be both infix and postfix, nor `dF` both prefix and term.
        """
        return self.kind not in (Kind.PREFIX, Kind.TERM)
