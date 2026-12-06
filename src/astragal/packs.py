"""The packs shipped with astragal, by name::

    from astragal import Roller
    from astragal.packs import fitd, pbta

    roller = Roller([fitd, pbta])

Each pack's module is imported only when the pack is first asked for, so listing the
catalog (`SHIPPED`) or loading one pack doesn't import the rest. It's a fixed catalog,
not a registry: nothing can add to it. Core is loaded by every Roller, so it isn't here.
"""

from importlib import import_module
from typing import TYPE_CHECKING

from astragal.pack import Pack

if TYPE_CHECKING:  # so type checkers know each name; at runtime, __getattr__ loads them
    from astragal._packs.cofd import cofd as cofd
    from astragal._packs.fate import fate as fate
    from astragal._packs.fitd import fitd as fitd
    from astragal._packs.genesys import genesys as genesys
    from astragal._packs.pbta import pbta as pbta
    from astragal._packs.sr import sr as sr
    from astragal._packs.wildsea import wildsea as wildsea

SHIPPED: tuple[str, ...] = ("pbta", "fitd", "fate", "cofd", "sr", "genesys", "wildsea")

__all__ = ["SHIPPED", "load_shipped", *SHIPPED]


def load_shipped(name: str) -> Pack:
    """The shipped pack called `name`, e.g. from a record or a command-line option."""
    if name not in SHIPPED:
        raise KeyError(f"no shipped pack called {name!r} (there are: {', '.join(SHIPPED)})")
    pack = getattr(import_module(f"astragal._packs.{name}"), name)
    assert isinstance(pack, Pack)
    return pack


if not TYPE_CHECKING:  # hidden from type checkers, so a misspelt pack name is an error

    def __getattr__(name: str) -> Pack:
        """`astragal.packs.fitd`: load a shipped pack the first time it's asked for."""
        if name in SHIPPED:
            return load_shipped(name)
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(__all__)
