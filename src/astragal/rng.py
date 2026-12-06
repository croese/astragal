"""Where randomness comes from.

Everything that rolls takes an `Rng`, so the source can be swapped: seeded for tests,
and (in build step 4) a version-stable generator for reproducible, verifiable records.
"""

import random
from typing import Protocol


class Rng(Protocol):
    def randbelow(self, n: int) -> int:
        """A uniformly random int with 0 <= result < n. `n` is at least 1."""
        ...


class StdlibRng:
    """Python's `random.Random`, optionally seeded.

    Temporary default: the same seed gives the same rolls within one Python version,
    but `random` makes no promise across versions, so it can't back verifiable
    records. Step 4 replaces it as the default.
    """

    def __init__(self, seed: int | None = None) -> None:
        self._random = random.Random(seed)

    def randbelow(self, n: int) -> int:
        return self._random.randrange(n)
