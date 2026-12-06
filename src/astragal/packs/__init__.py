"""Packs shipped with astragal.

`core` is loaded by every Roller. The others are opt-in: ``Roller([pbta, fitd, fate])``.
`SHIPPED` lists them by name, so tools like the CLI can offer them without importing
every module up front. It's a fixed catalog, not a registry: nothing can add to it.
"""

from importlib import import_module

from astragal.pack import Pack

SHIPPED: tuple[str, ...] = ("pbta", "fitd", "fate", "cofd", "sr", "genesys", "wildsea")


def load_shipped(name: str) -> Pack:
    """The shipped pack called `name`. Each lives in `astragal.packs.<name>` as `<name>`."""
    if name not in SHIPPED:
        raise KeyError(f"no shipped pack called {name!r} (there are: {', '.join(SHIPPED)})")
    pack = getattr(import_module(f"astragal.packs.{name}"), name)
    assert isinstance(pack, Pack)
    return pack
