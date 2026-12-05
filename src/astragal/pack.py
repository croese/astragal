"""Packs: named bundles of syntax and behaviour that a roller can load.

There are no global registries. Each pack keeps its own, so two packs (or two test
cases) can define the same names without interfering, and a roller only sees the
packs it was given.
"""

from collections.abc import Callable

from astragal.operators import Arg, Kind, Operator

# What an operator does at roll time. Step 2 replaces this with a precise Protocol;
# for now any callable is accepted.
type OperatorImpl = Callable[..., object]


class Pack:
    def __init__(self, name: str) -> None:
        if not name.isidentifier():
            # Pack names become namespaces for result values (`wod.successes`).
            raise ValueError(f"pack name must be a Python identifier, got {name!r}")
        self.name = name
        self._impls: dict[Operator, OperatorImpl] = {}  # dicts keep insertion order
        self._sealed = False

    def __repr__(self) -> str:
        return f"Pack({self.name!r})"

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

    @property
    def operators(self) -> tuple[Operator, ...]:
        """This pack's operators, in registration order."""
        return tuple(self._impls)

    def implementation(self, op: Operator) -> OperatorImpl:
        """The function registered for one of this pack's operators."""
        return self._impls[op]

    def operator[F: OperatorImpl](
        self,
        symbol: str,
        *,
        kind: Kind,
        precedence: int,
        arg: Arg = Arg.NONE,
        right_assoc: bool = False,
    ) -> Callable[[F], F]:
        """Register the decorated function as the implementation of a new operator.

        The function is returned unchanged, so it can still be called and tested directly::

            dice = Pack("dice")

            @dice.operator("kh", kind=Kind.POSTFIX, precedence=Precedence.MODIFIER,
                           arg=Arg.OPTIONAL)
            def keep_highest(...): ...
        """
        # Build (and so validate) the Operator now, when the decorator line runs, so a bad
        # declaration fails at import time even if the function is never decorated.
        op = Operator(
            symbol=symbol,
            kind=kind,
            precedence=precedence,
            pack=self.name,
            arg=arg,
            right_assoc=right_assoc,
        )

        def register(func: F) -> F:
            if self._sealed:
                raise RuntimeError(f"pack {self.name!r} is sealed; it can't take new operators")
            self._check_free(op)
            self._impls[op] = func
            return func

        return register

    def _check_free(self, new: Operator) -> None:
        for existing in self._impls:
            if (existing.symbol, existing.follows_operand) == (new.symbol, new.follows_operand):
                raise ValueError(
                    f"pack {self.name!r} already has {existing.kind} operator "
                    f"{existing.symbol!r}; it can't also have a {new.kind} one"
                )
