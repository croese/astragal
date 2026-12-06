"""Packs: named bundles of syntax and behaviour that a roller can load.

There are no global registries. Each pack keeps its own, so two packs (or two test
cases) can define the same names without interfering, and a roller only sees the
packs it was given.
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Protocol

from astragal.context import RollContext
from astragal.operators import Arg, Kind, Operator
from astragal.values import Value

# What each kind of operator does at roll time. Parameters are positional-only (`/`),
# so implementations can name them however they like.


class PrefixImpl(Protocol):
    def __call__(self, ctx: RollContext, operand: Value, /) -> Value: ...


class InfixImpl(Protocol):
    def __call__(self, ctx: RollContext, left: Value, right: Value, /) -> Value: ...


class PostfixImpl(Protocol):
    def __call__(self, ctx: RollContext, operand: Value, arg: int | None, /) -> Value: ...


class Pack:
    def __init__(self, name: str) -> None:
        if not name.isidentifier():
            # Pack names become namespaces for result values (`wod.successes`).
            raise ValueError(f"pack name must be a Python identifier, got {name!r}")
        self.name = name
        self._order: list[Operator] = []
        self._prefix: dict[Operator, PrefixImpl] = {}
        self._infix: dict[Operator, InfixImpl] = {}
        self._postfix: dict[Operator, PostfixImpl] = {}
        self._sealed = False

    def __repr__(self) -> str:
        return f"Pack({self.name!r})"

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

    def prefix[F: PrefixImpl](self, symbol: str, *, precedence: int) -> Callable[[F], F]:
        """Register an operator that comes before its operand: `-x`, `d20`.

        The function gets the roll context and the operand's value::

            @pack.prefix("adv", precedence=Precedence.PREFIX)  # `adv d20`
            def advantage(ctx: RollContext, operand: Value) -> Value:
                ...  # roll the die again with ctx.roll(...) and keep the higher one
        """
        op = self._operator(symbol, Kind.PREFIX, precedence)

        def register(func: F) -> F:
            self._claim(op)
            self._prefix[op] = func
            return func

        return register

    def infix[F: InfixImpl](
        self, symbol: str, *, precedence: int, right_assoc: bool = False
    ) -> Callable[[F], F]:
        """Register an operator between two operands: `x + y`, `3d6`.

        The function gets the roll context and both values, left first::

            @pack.infix("vs", precedence=Precedence.SUM - 5)  # `1d20+5 vs 1d20+3`
            def versus(ctx: RollContext, left: Value, right: Value) -> Value:
                ...  # compare the two totals

        With ``right_assoc=True``, ``a op b op c`` groups as ``a op (b op c)``.
        """
        op = self._operator(symbol, Kind.INFIX, precedence, right_assoc=right_assoc)

        def register(func: F) -> F:
            self._claim(op)
            self._infix[op] = func
            return func

        return register

    def postfix[F: PostfixImpl](
        self, symbol: str, *, precedence: int, arg: Arg = Arg.NONE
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
        op = self._operator(symbol, Kind.POSTFIX, precedence, arg=arg)

        def register(func: F) -> F:
            self._claim(op)
            self._postfix[op] = func
            return func

        return register

    def _operator(
        self,
        symbol: str,
        kind: Kind,
        precedence: int,
        *,
        arg: Arg = Arg.NONE,
        right_assoc: bool = False,
    ) -> Operator:
        return Operator(
            symbol=symbol,
            kind=kind,
            precedence=precedence,
            pack=self.name,
            arg=arg,
            right_assoc=right_assoc,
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
