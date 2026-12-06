"""The Roller: the object end users talk to."""

from collections.abc import Iterable
from dataclasses import dataclass

from astragal.check import check
from astragal.context import RollContext
from astragal.dice import RolledDie
from astragal.errors import PackConflictError
from astragal.evaluate import Implementations, evaluate
from astragal.pack import Pack
from astragal.packs.core import core
from astragal.parser import Parser
from astragal.result import Result
from astragal.rng import Rng, StdlibRng
from astragal.tree import Expr
from astragal.values import as_result

DEFAULT_MAX_DICE = 1000


@dataclass(frozen=True)
class RollRecord:
    """What happened in one roll. Minimal for now: build step 4 adds the seed, library
    and pack versions, serialization and `verify`."""

    formula: str
    result: Result
    dice: tuple[RolledDie, ...]  # every die rolled, in roll order, dropped ones included


class Roller:
    """Rolls formulas using the core pack plus the packs it is given.

    The syntax a roller accepts is fixed when it is built: that is when conflicts
    between packs are found, and the packs are sealed so the roller's view of them
    can't go stale. Different rollers can load different packs side by side.
    """

    def __init__(
        self,
        packs: Iterable[Pack] = (),
        *,
        rng: Rng | None = None,
        max_dice: int = DEFAULT_MAX_DICE,
    ) -> None:
        self.packs: tuple[Pack, ...] = (core, *packs)
        seen: set[str] = set()
        for pack in self.packs:
            if pack.name in seen:
                hint = " (core is always loaded)" if pack.name == core.name else ""
                raise PackConflictError(f"pack {pack.name!r} is loaded twice{hint}")
            seen.add(pack.name)
        for pack in self.packs:
            pack.seal()
        self._parser = Parser(op for pack in self.packs for op in pack.operators)
        self._impls = Implementations(
            prefix={op: f for pack in self.packs for op, f in pack.prefix_impls.items()},
            infix={op: f for pack in self.packs for op, f in pack.infix_impls.items()},
            postfix={op: f for pack in self.packs for op, f in pack.postfix_impls.items()},
        )
        self.rng: Rng = StdlibRng() if rng is None else rng
        self.max_dice = max_dice

    def parse(self, formula: str) -> Expr:
        """Parse a formula into an expression tree and check that its operators' declared
        contracts fit. Raises FormulaSyntaxError, or its subclass FormulaCheckError."""
        tree = self._parser.parse(formula)
        check(tree, formula)
        return tree

    def roll(self, formula: str) -> Result:
        """Parse and roll a formula. Raises FormulaSyntaxError or RollError."""
        return self.roll_record(formula).result

    def roll_record(self, formula: str) -> RollRecord:
        """Like `roll`, but also returns every die rolled."""
        tree = self.parse(formula)
        ctx = RollContext(self.rng, max_dice=self.max_dice)
        result = as_result(evaluate(tree, ctx, self._impls))
        return RollRecord(formula, result, ctx.dice)
