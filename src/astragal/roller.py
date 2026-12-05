"""The Roller: the object end users talk to."""

from collections.abc import Iterable

from astragal.errors import PackConflictError
from astragal.pack import Pack
from astragal.packs.core import core
from astragal.parser import Parser
from astragal.tree import Expr


class Roller:
    """Rolls formulas using the core pack plus the packs it is given.

    The syntax a roller accepts is fixed when it is built: that is when conflicts
    between packs are found, and the packs are sealed so the roller's view of them
    can't go stale. Different rollers can load different packs side by side.
    """

    def __init__(self, packs: Iterable[Pack] = ()) -> None:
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

    def parse(self, formula: str) -> Expr:
        """Parse a formula into an expression tree. Raises FormulaSyntaxError."""
        return self._parser.parse(formula)
