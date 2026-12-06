"""Where randomness comes from.

Everything that rolls takes an `Rng`, so the source can be swapped: `HashRng` for real,
reproducible rolls, or a fixed sequence in tests.

`HashRng` is *version-stable*: a seed gives the same dice on every Python version and
every platform, forever, because the algorithm is fully specified below and pinned by
known-answer tests. Records store the generator's name, so if the algorithm ever has to
change, it gets a new name and old records still verify with the old one.

docs/randomness.md explains seeds, draws and the die-face rule with a worked example.
"""

import hashlib
import secrets
from collections.abc import Callable, Mapping
from typing import Protocol


class Rng(Protocol):
    def randbelow(self, n: int) -> int:
        """A uniformly random int with 0 <= result < n. `n` is at least 1."""
        ...


# sha256-ctr/1
#
#   seed      any non-empty str, encoded as UTF-8                 -> seed_bytes
#   draw i    message = b"astragal/sha256-ctr/1\x00"             (domain label)
#                     + len(seed_bytes) as 8-byte big-endian     (length prefix)
#                     + seed_bytes
#                     + i as 8-byte big-endian                   (counter, from 0)
#             x = SHA-256(message), read as a 256-bit big-endian integer
#   randbelow(n)
#             n == 1: return 0 without using a draw
#             else:   take draws until x < 2**256 - (2**256 % n), then return x % n
#
# Changing any of this changes every roll: give the result a new name instead.

SHA256_CTR_1 = "sha256-ctr/1"
_LABEL = b"astragal/sha256-ctr/1\x00"
_SPACE = 2**256  # how many values one draw can take


def accept(x: int, n: int, space: int = _SPACE) -> int | None:
    """x (uniform below `space`) as a uniform value below n, or None to draw again.

    Values at or above the largest multiple of n that fits in `space` are rejected:
    using them would make the low results slightly more likely (modulo bias).
    """
    limit = space - space % n
    return x % n if x < limit else None


class HashRng:
    """The sha256-ctr/1 generator (see the specification above).

    A seed defines an endless numbered sequence of *draws*: draw 0, draw 1, ... Each is
    a 256-bit number computed only from the seed and its number (the *counter*), so any
    draw can be recomputed on its own. ``randbelow`` turns draws into die faces, usually
    one draw per die; ``draws`` counts how many have been used.

    A HashRng is used up as it rolls: to repeat a roll, make a new one with the same
    seed rather than reusing the old one.
    """

    name = SHA256_CTR_1

    def __init__(self, seed: str) -> None:
        if not isinstance(seed, str) or not seed:
            raise ValueError(f"a seed must be a non-empty string, got {seed!r}")
        self.seed = seed
        seed_bytes = seed.encode("utf-8")
        self._prefix = _LABEL + len(seed_bytes).to_bytes(8, "big") + seed_bytes
        self.draws = 0
        """Draws used so far, which is also the counter of the next draw. A die normally
        uses one; a d1 uses none, and a rejected draw (about 1 in 10**77) adds one."""

    def draw(self) -> int:
        """The next draw: SHA-256 of the prefix and counter, as a 256-bit integer."""
        message = self._prefix + self.draws.to_bytes(8, "big")
        self.draws += 1
        return int.from_bytes(hashlib.sha256(message).digest(), "big")

    def randbelow(self, n: int) -> int:
        """A face index from 0 to n-1, each exactly equally likely.

        Takes draws until one falls below the largest multiple of n under 2**256 (see
        `accept`) and returns it mod n. n == 1 returns 0 without using a draw.
        """
        if n < 1:
            raise ValueError(f"randbelow needs n >= 1, got {n}")
        if n == 1:
            return 0
        while True:
            value = accept(self.draw(), n)
            if value is not None:
                return value


def new_seed() -> str:
    """A fresh, unguessable seed: 128 random bits as 32 hex characters."""
    return secrets.token_hex(16)


# Generators by the name records store. Old entries must stay forever, so old
# records keep verifying; a changed algorithm is added under a new name.
GENERATORS: Mapping[str, Callable[[str], Rng]] = {SHA256_CTR_1: HashRng}


def generator(name: str, seed: str) -> Rng:
    """The generator a record names, seeded. Raises ValueError for unknown names."""
    try:
        make = GENERATORS[name]
    except KeyError:
        known = ", ".join(GENERATORS)
        raise ValueError(f"unknown generator {name!r} (this version knows: {known})") from None
    return make(seed)
