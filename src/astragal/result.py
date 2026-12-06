"""Roll results: named counters that act like an int when there is a `total`."""

from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import ClassVar

from astragal.dice import is_counter_name
from astragal.errors import UnknownCounterError

TOTAL = "total"


class Result(Mapping[str, int]):
    """A read-only mapping of counter name to int, e.g. ``{"successes": 3, "ones": 1}``.

    With a ``total`` counter it also acts like that int for reading::

        int(r), r >= 15, r == 13, f"{r:>3}", items[r]

    but has no arithmetic: ``r + 1`` is a TypeError, so a result is never silently
    turned into a bare int that has lost its other counters. Write ``int(r) + 1``.
    """

    __slots__ = ("_counters",)
    __hash__: ClassVar[None]  # type: ignore[assignment]  # mutable-looking, so unhashable

    def __init__(self, counters: Mapping[str, int]) -> None:
        for name, value in counters.items():
            if not is_counter_name(name):
                raise ValueError(f"invalid counter name {name!r}")
            # bool is a subclass of int; True as a count is almost certainly a bug.
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError(f"counter {name!r} must be an int, got {value!r}")
        self._counters = MappingProxyType(dict(counters))

    # Mapping: these three give us keys(), items(), values(), get(), `in` and ==.

    def __getitem__(self, name: str) -> int:
        try:
            return self._counters[name]
        except KeyError:
            raise UnknownCounterError(name, list(self._counters)) from None

    def __iter__(self) -> Iterator[str]:
        return iter(self._counters)

    def __len__(self) -> int:
        return len(self._counters)

    # Acting like an int

    @property
    def total(self) -> int:
        if TOTAL not in self._counters:
            have = ", ".join(self._counters) or "no counters"
            raise TypeError(
                f"this result has no {TOTAL!r} to use as a number (it has {have}); "
                "read a counter by name instead, e.g. result['successes']"
            )
        return self._counters[TOTAL]

    def __int__(self) -> int:
        return self.total

    def __index__(self) -> int:
        return self.total

    def __bool__(self) -> bool:
        # A Mapping is truthy when non-empty, an int when non-zero. A result with
        # total 0 would be truthy as one and falsy as the other, so refuse to guess.
        raise TypeError(
            "the truth value of a result is ambiguous; compare it (r > 0) or check len(r)"
        )

    def _other_total(self, other: object) -> int | None:
        if isinstance(other, Result):
            return other.total
        if isinstance(other, int) and not isinstance(other, bool):
            return other
        return None

    def __eq__(self, other: object) -> bool:
        if isinstance(other, int) and not isinstance(other, bool):
            return self.total == other
        if isinstance(other, Mapping):
            return dict(self.items()) == dict(other.items())
        return NotImplemented

    def __lt__(self, other: object) -> bool:
        theirs = self._other_total(other)
        return NotImplemented if theirs is None else self.total < theirs

    def __le__(self, other: object) -> bool:
        theirs = self._other_total(other)
        return NotImplemented if theirs is None else self.total <= theirs

    def __gt__(self, other: object) -> bool:
        theirs = self._other_total(other)
        return NotImplemented if theirs is None else self.total > theirs

    def __ge__(self, other: object) -> bool:
        theirs = self._other_total(other)
        return NotImplemented if theirs is None else self.total >= theirs

    # Display

    def __repr__(self) -> str:
        return f"Result({dict(self._counters)!r})"

    def __str__(self) -> str:
        if set(self._counters) == {TOTAL}:
            return str(self._counters[TOTAL])
        return ", ".join(f"{name}={value}" for name, value in self._counters.items())

    def __format__(self, spec: str) -> str:
        if not spec:
            return str(self)
        return format(self.total, spec)
