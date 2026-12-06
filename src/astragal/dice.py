"""Dice with arbitrary faces, and the record of one die after it was rolled."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import overload

from astragal.names import is_value_name
from astragal.rng import Rng


@dataclass(frozen=True)
class Face:
    """One side of a die.

    ``label`` is how the face is shown. ``value`` is its number, if it has one: success
    counting and keep-highest compare it. Symbol faces (Genesys) have no value.
    ``counters`` is what the face adds to the result when the die is kept.
    """

    label: str
    value: int | None
    counters: Mapping[str, int] = field(hash=False)

    def __post_init__(self) -> None:
        if not self.label:
            raise ValueError("face label must not be empty")
        for name in self.counters:
            if not is_value_name(name):
                raise ValueError(f"face {self.label!r}: invalid counter name {name!r}")
        # Copy into a read-only view, so changing the caller's dict can't change the face.
        # The dataclass is frozen, so assigning needs object.__setattr__.
        object.__setattr__(self, "counters", MappingProxyType(dict(self.counters)))

    @classmethod
    def number(cls, value: int) -> "Face":
        """An ordinary numbered face: shows `value` and adds it to `total`."""
        return cls(str(value), value, {"total": value})


@dataclass(frozen=True)
class NumberedFaces(Sequence[Face]):
    """The faces 1..sides of an ordinary die, made on demand instead of stored.

    A d1000 doesn't need 1000 Face objects in memory, only the ones that get rolled.
    """

    sides: int

    def __post_init__(self) -> None:
        if self.sides < 1:
            raise ValueError(f"a die needs at least one side, got {self.sides}")

    def __len__(self) -> int:
        return self.sides

    @overload
    def __getitem__(self, index: int) -> Face: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[Face]: ...
    def __getitem__(self, index: int | slice) -> Face | Sequence[Face]:
        # range() does the index arithmetic (negatives, bounds, slices) for us.
        numbers = range(1, self.sides + 1)[index]
        if isinstance(numbers, int):
            return Face.number(numbers)
        return tuple(Face.number(n) for n in numbers)


@dataclass(frozen=True)
class Die:
    """A die: a name for display and records, and its faces (any non-empty sequence)."""

    name: str
    faces: Sequence[Face]

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("die name must not be empty")
        if len(self.faces) == 0:
            raise ValueError(f"die {self.name!r} has no faces")

    @classmethod
    def numbered(cls, sides: int) -> "Die":
        """An ordinary d`sides` with faces 1..sides."""
        return cls(f"d{sides}", NumberedFaces(sides))

    @property
    def counter_names(self) -> tuple[str, ...]:
        """Every counter any face of this die can add to, in first-seen order."""
        if isinstance(self.faces, NumberedFaces):
            return ("total",)  # without making every face of a d1000000
        names = (name for face in self.faces for name in face.counters)
        return tuple(dict.fromkeys(names))  # dict.fromkeys de-duplicates, keeping order

    def roll(self, rng: Rng) -> "RolledDie":
        return RolledDie(self, rng.randbelow(len(self.faces)))


@dataclass(frozen=True)
class RolledDie:
    """One die after rolling. Dropped dice are kept in the pool, marked, for the audit trail."""

    die: Die
    index: int  # which face; an index rather than the Face, so records stay small and exact
    # Position in roll order, set by RollContext.roll. Copies made by drop() keep it, which
    # is how a roll's trace finds each die's final state.
    serial: int = 0
    dropped_by: str | None = None  # the operator symbol that dropped it, e.g. "kh"

    @property
    def face(self) -> Face:
        return self.die.faces[self.index]

    @property
    def kept(self) -> bool:
        return self.dropped_by is None

    def drop(self, by: str) -> "RolledDie":
        """A copy of this die marked as dropped by operator `by`.

        A die that is already dropped is returned unchanged: the record should show the
        operator that actually dropped it, not a later one that also passed it over.
        """
        if not self.kept:
            return self
        return replace(self, dropped_by=by)
