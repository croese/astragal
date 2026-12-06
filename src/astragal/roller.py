"""The Roller: the object end users talk to."""

from collections.abc import Iterable
from types import MappingProxyType

from astragal._packs.core import core
from astragal.check import check
from astragal.context import RollContext
from astragal.errors import PackConflictError
from astragal.evaluate import Implementations, evaluate
from astragal.pack import Pack
from astragal.packs import SHIPPED, load_shipped
from astragal.parser import Parser
from astragal.record import DieRecord, RollRecord
from astragal.result import Result
from astragal.rng import HashRng, Rng, new_seed
from astragal.tree import Expr, operators
from astragal.values import as_result

DEFAULT_MAX_DICE = 1000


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
        seed: str | None = None,
        rng: Rng | None = None,
        max_dice: int = DEFAULT_MAX_DICE,
    ) -> None:
        """`seed` makes the roller repeatable: its rolls use the seeds "<seed>/0",
        "<seed>/1", ... in order. Without it, every roll gets a fresh random seed.

        `rng` replaces the seeded generator for every roll, for tests that need
        particular dice; those rolls can't be repeated from their records.
        """
        if seed is not None and rng is not None:
            raise ValueError("give a roller a seed or an rng, not both")
        if seed is not None:
            HashRng(seed)  # fail now, not on the first roll, if the seed isn't valid
        self.seed = seed
        self._rng = rng
        self._rolls = 0  # how many seeds have been derived from self.seed
        self.packs: tuple[Pack, ...] = (core, *packs)
        seen: set[str] = set()
        for pack in self.packs:
            if pack.name in seen:
                hint = " (core is always loaded)" if pack.name == core.name else ""
                raise PackConflictError(f"pack {pack.name!r} is loaded twice{hint}")
            seen.add(pack.name)
        for pack in self.packs:
            pack.seal()
        self._parser = Parser(
            (op for pack in self.packs for op in pack.operators),
            unloaded=self._unloaded_operators,
        )
        self._unloaded: dict[str, str] | None = None  # filled on first use
        self._impls = Implementations(
            prefix={op: f for pack in self.packs for op, f in pack.prefix_impls.items()},
            infix={op: f for pack in self.packs for op, f in pack.infix_impls.items()},
            postfix={op: f for pack in self.packs for op, f in pack.postfix_impls.items()},
            term={op: f for pack in self.packs for op, f in pack.term_impls.items()},
        )
        self.max_dice = max_dice

    def _unloaded_operators(self) -> dict[str, str]:
        """{symbol: pack name} for operators of shipped packs this roller didn't load.

        Only needed for error messages, so it's worked out on first use and cached.
        """
        if self._unloaded is None:
            loaded_packs = {pack.name for pack in self.packs}
            loaded_symbols = set(self._parser.symbols)
            self._unloaded = {}
            for name in SHIPPED:
                if name in loaded_packs:
                    continue
                for op in load_shipped(name).operators:
                    if op.symbol not in loaded_symbols:
                        self._unloaded.setdefault(op.symbol, name)
        return self._unloaded

    def parse(self, formula: str) -> Expr:
        """Check a formula without rolling it: parse it and check that its operators'
        contracts fit. Raises FormulaSyntaxError, or its subclass FormulaCheckError.

        Returns the parsed formula. Its only public use is `str()`, which shows how it was
        read, e.g. ``(+ (d 3 6) 2)`` for ``3d6+2``; that form may change. The tree's types
        are internal."""
        tree = self._parser.parse(formula)
        check(tree, formula)
        return tree

    def roll(self, formula: str, *, seed: str | None = None) -> Result:
        """Parse and roll a formula. Raises FormulaSyntaxError or RollError.

        `seed` repeats a particular roll; see `roll_record`.
        """
        return self.roll_record(formula, seed=seed).result

    def roll_record(self, formula: str, *, seed: str | None = None) -> RollRecord:
        """Like `roll`, but returns the full record: dice, seed and versions.

        The roll's seed is `seed` if given; otherwise derived from the roller's seed
        ("<seed>/<n>", counting every roll that derives one); otherwise fresh.
        """
        rng, seed = self._rng_for(seed)
        generator = rng.name if isinstance(rng, HashRng) else None
        return self._record(formula, rng, seed, generator)

    def _record(
        self, formula: str, rng: Rng, seed: str | None, generator: str | None
    ) -> RollRecord:
        """Roll `formula` with `rng` and record it under `seed` and `generator`.

        `roll_record` passes a fresh or derived seed; `verify` passes the record's own
        seed and generator, so it can replay with whichever generator the record names.
        """
        tree = self.parse(formula)
        ctx = RollContext(rng, max_dice=self.max_dice)
        result = as_result(evaluate(tree, ctx, self._impls))
        versions = {pack.name: pack.version for pack in self.packs}
        used = sorted({op.pack for op in operators(tree)})
        return RollRecord(
            formula,
            result,
            tuple(DieRecord.of(rolled) for rolled in ctx.dice),
            seed=seed,
            generator=generator,
            packs=MappingProxyType({name: versions[name] for name in used}),
        )

    def _rng_for(self, seed: str | None) -> tuple[Rng, str | None]:
        """The generator for one roll, and the seed to record (None for a custom rng)."""
        if self._rng is not None:
            if seed is not None:
                raise ValueError("this roller uses a fixed rng, so it can't take a seed")
            return self._rng, None
        if seed is None and self.seed is not None:
            seed = f"{self.seed}/{self._rolls}"
            self._rolls += 1
        if seed is None:
            seed = new_seed()
        return HashRng(seed), seed
