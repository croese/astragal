"""Packs: named bundles of syntax and behaviour that a roller can load.

There are no global registries. Each pack keeps its own, so two packs (or two test
cases) can define the same names without interfering, and a roller only sees the
packs it was given.
"""

from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Protocol, TypedDict, Unpack

from astragal.context import RollContext
from astragal.dice import Die
from astragal.errors import RollError, UnknownNameError
from astragal.names import is_value_name
from astragal.operators import Arg, Keeps, Kind, Operator, Pooled, Precedence
from astragal.result import TOTAL
from astragal.rules import Rule, RuleInput, rule_requires
from astragal.values import Pool, Value, as_result

# What each kind of operator does at roll time. Parameters are positional-only (`/`),
# so implementations can name them however they like.


class PrefixImpl(Protocol):
    def __call__(self, ctx: RollContext, operand: Value, /) -> Value: ...


class InfixImpl(Protocol):
    def __call__(self, ctx: RollContext, left: Value, right: Value, /) -> Value: ...


class PostfixImpl(Protocol):
    def __call__(self, ctx: RollContext, operand: Value, arg: int | None, /) -> Value: ...


class TermImpl(Protocol):
    def __call__(self, ctx: RollContext, /) -> Value: ...


class Contract(TypedDict, total=False):
    """What an operator may declare for checking at parse time (all optional).

    About the operands:

    requires:      names each operand must have, e.g. {"total"}
    requires_pool: whether the operand must be dice, as for `kh` (for an infix
                   operator, its left side: `8d10>=8`)

    About the result:

    provides:      counters the result has, e.g. {"successes"}
    outcomes:      outcome names the result has; must start with the pack's name
    keeps:         what passes through from operands (Keeps.NOTHING, COUNTERS or ALL)
    pooled:        whether the result is still a pool of dice (Pooled.NO, YES or JOIN)

    An operator that declares none of provides/outcomes/keeps/pooled has an *unknown* result,
    and checks that depend on it are skipped. See check.py.
    """

    requires: Collection[str]
    provides: Collection[str]
    outcomes: Collection[str]
    keeps: Keeps
    pooled: Pooled
    requires_pool: bool


class Pack:
    def __init__(self, name: str, *, version: str | None = None) -> None:
        """`version` is stored in the records of rolls that use this pack, so `verify`
        can report when a record was made with a different version."""
        if not name.isidentifier():
            # Pack names become namespaces for result values (`wod.successes`).
            raise ValueError(f"pack name must be a Python identifier, got {name!r}")
        self.name = name
        self.version = version
        self._order: list[Operator] = []
        self._prefix: dict[Operator, PrefixImpl] = {}
        self._infix: dict[Operator, InfixImpl] = {}
        self._postfix: dict[Operator, PostfixImpl] = {}
        self._term: dict[Operator, TermImpl] = {}
        self._sealed = False

    def __repr__(self) -> str:
        if self.version is None:
            return f"Pack({self.name!r})"
        return f"Pack({self.name!r}, version={self.version!r})"

    # Reading

    @property
    def operators(self) -> tuple[Operator, ...]:
        """This pack's operators, in registration order."""
        return tuple(self._order)

    @property
    def prefix_impls(self) -> Mapping[Operator, PrefixImpl]:
        return MappingProxyType(self._prefix)

    @property
    def infix_impls(self) -> Mapping[Operator, InfixImpl]:
        return MappingProxyType(self._infix)

    @property
    def postfix_impls(self) -> Mapping[Operator, PostfixImpl]:
        return MappingProxyType(self._postfix)

    @property
    def term_impls(self) -> Mapping[Operator, TermImpl]:
        return MappingProxyType(self._term)

    # Sealing

    @property
    def sealed(self) -> bool:
        return self._sealed

    def seal(self) -> None:
        """Refuse any further registrations.

        Shipped packs seal themselves at the end of their module, so a module-level pack
        object shared by everyone (and every test) can't be changed by any of them.
        Rollers seal the packs they load, since they only read a pack's contents once.
        """
        self._sealed = True

    # Registering. Each decorator builds (and so validates) the Operator when the
    # decorator line runs, and returns the function unchanged.

    def prefix[F: PrefixImpl](
        self, symbol: str, *, precedence: int, **contract: Unpack[Contract]
    ) -> Callable[[F], F]:
        """Register an operator that comes before its operand: `-x`, `d20`.

        The function gets the roll context and the operand's value::

            @pack.prefix("adv", precedence=Precedence.PREFIX)  # `adv d20`
            def advantage(ctx: RollContext, operand: Value) -> Value:
                ...  # roll the die again with ctx.roll(...) and keep the higher one
        """
        op = self._operator(symbol, Kind.PREFIX, precedence, contract)

        def register(func: F) -> F:
            self._claim(op)
            self._prefix[op] = func
            return func

        return register

    def infix[F: InfixImpl](
        self,
        symbol: str,
        *,
        precedence: int,
        right_assoc: bool = False,
        **contract: Unpack[Contract],
    ) -> Callable[[F], F]:
        """Register an operator between two operands: `x + y`, `3d6`.

        The function gets the roll context and both values, left first::

            @pack.infix("vs", precedence=Precedence.SUM - 5)  # `1d20+5 vs 1d20+3`
            def versus(ctx: RollContext, left: Value, right: Value) -> Value:
                ...  # compare the two totals

        With ``right_assoc=True``, ``a op b op c`` groups as ``a op (b op c)``.
        """
        op = self._operator(symbol, Kind.INFIX, precedence, contract, right_assoc=right_assoc)

        def register(func: F) -> F:
            self._claim(op)
            self._infix[op] = func
            return func

        return register

    def postfix[F: PostfixImpl](
        self,
        symbol: str,
        *,
        precedence: int,
        arg: Arg = Arg.NONE,
        **contract: Unpack[Contract],
    ) -> Callable[[F], F]:
        """Register an operator after its operand, optionally taking a number: `4d6kh3`.

        The function gets the roll context, the operand's value, and the number written
        after the symbol (None if there is none, which only ``Arg.OPTIONAL`` allows)::

            @pack.postfix("!", precedence=Precedence.MODIFIER)  # `3d6!`
            def explode(ctx: RollContext, operand: Value, arg: int | None) -> Value:
                ...  # roll an extra die for each die showing its highest face

            @pack.postfix("kh", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
            def keep_highest(ctx: RollContext, operand: Value, count: int | None) -> Value:
                ...  # `4d6kh3` gives count=3, `2d20kh` gives count=None
        """
        op = self._operator(symbol, Kind.POSTFIX, precedence, contract, arg=arg)

        def register(func: F) -> F:
            self._claim(op)
            self._postfix[op] = func
            return func

        return register

    def term[F: TermImpl](self, symbol: str, **contract: Unpack[Contract]) -> Callable[[F], F]:
        """Register an operator that stands alone as a value, with no operands: `dF`.

        The function gets only the roll context::

            @pack.term("dF", provides={"total"})  # one Fate die
            def one_fate_die(ctx: RollContext) -> Value:
                return ctx.roll(FATE, 1)

        A term has no operands, so it has no precedence, and can't declare `requires`.
        A symbol can be a term and a postfix operator (`dF` and `4dF`), but not a term and
        a prefix operator, since both start an expression. `Pack.die` registers both forms.
        """
        # Never consulted, since a term has no operands to bind; Operator needs some value.
        op = self._operator(symbol, Kind.TERM, Precedence.DICE, contract)

        def register(func: F) -> F:
            self._claim(op)
            self._term[op] = func
            return func

        return register

    def die(self, name: str, die: Die) -> None:
        """Make `die` rollable as `d<name>`, like an ordinary die: `4dF`, `dF`, `(1d4)dF`.

            fate.die("F", Die("dF", faces))

        `name` is what people type, so it's usually short; it must be letters and `_`,
        starting with a letter (no digits: `4dF2` would be ambiguous). Several names can
        roll the same die (`A` and `ability`). Records show the die's own name (`die.name`).
        Two loaded packs with the same die name clash when the roller is built.
        """
        if not name or not name[0].isalpha() or not all(c.isalpha() or c == "_" for c in name):
            raise ValueError(
                f"die name must be letters and '_', starting with a letter, got {name!r}"
            )
        symbol = f"d{name}"
        counters = die.counter_names  # what a pool of this die adds up to

        def roll_many(ctx: RollContext, count: Value, arg: int | None) -> Value:
            return ctx.roll(die, _dice_count(count, symbol))

        def roll_one(ctx: RollContext) -> Value:
            return ctx.roll(die, 1)

        roll_many.__qualname__ = roll_many.__name__ = f"roll_d{name}"
        roll_one.__qualname__ = roll_one.__name__ = f"roll_one_d{name}"
        # DICE, like core's `d`: `2*4dF` is `2*(4dF)`, and `4dFkh2` keeps from the 4.
        self.postfix(
            symbol,
            precedence=Precedence.DICE,
            requires={TOTAL},
            provides=counters,
            pooled=Pooled.YES,
        )(roll_many)
        self.term(symbol, provides=counters, pooled=Pooled.YES)(roll_one)

    def outcome(
        self,
        keyword: str,
        *,
        rules: Mapping[str, Rule],
        optional: Collection[str] = (),
        precedence: int = Precedence.OUTCOME,
    ) -> PostfixImpl:
        """Register a postfix keyword that reads the roll and sets named outcomes::

            pbta.outcome("pbta", rules={
                "pbta.tier": range_table({"10+": "strong hit", "7-9": "weak hit", "..6": "miss"}),
            })

        `2d6+1 pbta` then keeps the counters (total 9) and adds the outcome
        `pbta.tier: "weak hit"`. Rules run in order, and each sees the outcomes set
        before it, so one keyword can build several related outcomes::

            sr.outcome("sr", rules={"sr.glitch": glitch, "sr.critical_glitch": critical})

        Outcome names must start with this pack's name. A rule returning None is a
        RollError, unless its name is in `optional`: then the outcome is just left unset.

        For systems that must roll or aggregate differently while reading the dice
        (FitD: highest die, or 2d6 lowest with zero dice), write a `@pack.postfix`
        operator instead and return a Result with outcomes. Returns the generated
        operator function, which can be called directly in tests.
        """
        if not rules:
            raise ValueError(f"outcome {keyword!r} needs at least one rule")
        prefix = f"{self.name}."
        for name in rules:
            if not name.startswith(prefix) or not is_value_name(name):
                raise ValueError(
                    f"outcome names in pack {self.name!r} must look like "
                    f"'{prefix}something', got {name!r}"
                )
        unknown = set(optional) - rules.keys()
        if unknown:
            raise ValueError(f"optional names {sorted(unknown)} have no rule in {keyword!r}")
        named_rules = dict(rules)  # a copy: changing the caller's dict later has no effect
        may_be_unset = frozenset(optional)

        def interpret(ctx: RollContext, operand: Value, arg: int | None) -> Value:
            result = as_result(operand)
            dice = operand.dice if isinstance(operand, Pool) else ()
            for name, rule in named_rules.items():
                if name in result.outcomes:
                    raise RollError(f"{name!r} is already set; is {keyword!r} used twice?")
                roll = RuleInput(dict(result), outcomes=dict(result.outcomes), dice=dice)
                try:
                    value = rule(roll)
                except UnknownNameError as error:
                    # The formula doesn't fit the keyword (`3dW pbta`): a roll error, not a
                    # crash. Rules that declare `requires` are caught when parsing instead.
                    raise RollError(f"{keyword!r} can't read this roll: {error}") from None
                if value is None:
                    if name in may_be_unset:
                        continue
                    raise RollError(f"{keyword!r}: {rule!r} gave no {name!r} for {roll!r}")
                result = result.with_outcomes({name: value})
            return result

        interpret.__qualname__ = interpret.__name__ = f"outcome_{keyword}"
        contract = Contract(
            # Optional outcomes may be absent, so only the others are promised.
            outcomes=named_rules.keys() - may_be_unset,
            provides=(),
            keeps=Keeps.ALL,
        )
        needs: set[str] = set()
        for rule in named_rules.values():
            needed = rule_requires(rule)
            if needed is None:
                break  # a rule that doesn't declare: leave requires unchecked
            needs |= needed
        else:  # runs only if the loop didn't break: every rule declared
            # Leave out this keyword's own outcomes: later rules may read earlier ones.
            contract["requires"] = needs - named_rules.keys()
        self.postfix(keyword, precedence=precedence, **contract)(interpret)
        return interpret

    def _operator(
        self,
        symbol: str,
        kind: Kind,
        precedence: int,
        contract: Contract,
        *,
        arg: Arg = Arg.NONE,
        right_assoc: bool = False,
    ) -> Operator:
        requires = contract.get("requires")
        outcomes = frozenset(contract.get("outcomes", ()))
        for name in outcomes:
            if not name.startswith(f"{self.name}."):
                raise ValueError(
                    f"outcome names in pack {self.name!r} must look like "
                    f"'{self.name}.something', got {name!r}"
                )
        declares_result = contract.keys() & {"provides", "outcomes", "keeps", "pooled"}
        return Operator(
            symbol=symbol,
            kind=kind,
            precedence=precedence,
            pack=self.name,
            arg=arg,
            right_assoc=right_assoc,
            requires=None if requires is None else frozenset(requires),
            provides=frozenset(contract.get("provides", ())) if declares_result else None,
            outcomes=outcomes,
            keeps=contract.get("keeps", Keeps.NOTHING),
            pooled=contract.get("pooled", Pooled.NO),
            requires_pool=contract.get("requires_pool", False),
        )

    def _claim(self, op: Operator) -> None:
        """Check that `op` can be added, then record it in registration order."""
        if self._sealed:
            raise RuntimeError(f"pack {self.name!r} is sealed; it can't take new operators")
        for existing in self._order:
            if (existing.symbol, existing.follows_operand) == (op.symbol, op.follows_operand):
                raise ValueError(
                    f"pack {self.name!r} already has {existing.kind} operator "
                    f"{existing.symbol!r}; it can't also have a {op.kind} one"
                )
        self._order.append(op)


def _dice_count(value: Value, symbol: str) -> int:
    """How many dice `4dF` rolls: the total of the value on its left."""
    result = as_result(value)
    if result.outcomes:
        raise RollError(f"{symbol!r} would discard the outcomes of its dice count")
    if TOTAL not in result:
        raise RollError(f"the number of dice for {symbol!r} must be a number, but got {result}")
    return result[TOTAL]
