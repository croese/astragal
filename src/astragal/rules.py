"""Interpret rules: callables that read a roll and return an outcome value.

A rule is any callable ``(RuleInput) -> OutcomeValue | None``. Returning None means
"this rule doesn't apply", which is what lets `first_match` try rules in order::

    crit = lambda roll: "critical" if sum(d.face.value == 6 for d in roll.kept) >= 2 else None
    tier = first_match(crit, range_table({"6": "full", "4-5": "partial", "..3": "failure"}))

`range_table` and `first_match` return small callable objects rather than closures,
so they have a readable repr and can report which counters they read (`requires`).
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Self

from astragal.dice import RolledDie
from astragal.names import is_value_name
from astragal.result import TOTAL, OutcomeValue, Result
from astragal.values import Pool, Value, as_result


class RuleInput(Result):
    """A roll as a rule sees it: a Result (counters, outcomes, int-like when it has a
    total) plus the dice behind it, for pool-aware rules (FitD crits, Shadowrun glitches).

    ``dice`` includes dropped dice; ``kept`` doesn't. Both are empty when the value
    being interpreted is no longer a pool, e.g. after arithmetic in ``2d6+1 pbta``.
    """

    __slots__ = ("_dice",)

    def __init__(
        self,
        counters: Mapping[str, int],
        *,
        outcomes: Mapping[str, OutcomeValue] | None = None,
        dice: tuple[RolledDie, ...] = (),
    ) -> None:
        super().__init__(counters, outcomes=outcomes)
        self._dice = dice

    @classmethod
    def from_value(cls, value: Value) -> Self:
        result = as_result(value)
        dice = value.dice if isinstance(value, Pool) else ()
        return cls(dict(result), outcomes=dict(result.outcomes), dice=dice)

    @property
    def dice(self) -> tuple[RolledDie, ...]:
        return self._dice

    @property
    def kept(self) -> tuple[RolledDie, ...]:
        return tuple(d for d in self._dice if d.kept)

    def __repr__(self) -> str:
        faces = " ".join(d.face.label if d.kept else f"({d.face.label})" for d in self._dice)
        return f"RuleInput({dict(self)!r}, dice=[{faces}])"


type Rule = Callable[[RuleInput], OutcomeValue | None]


def rule_requires(rule: Rule) -> frozenset[str] | None:
    """The counters a rule declares it reads, or None if it doesn't declare any.

    `range_table` and `first_match` declare theirs; a function declares with `@reads`.
    """
    needed = getattr(rule, "requires", None)
    return frozenset(needed) if needed is not None else None


# reads


@dataclass(frozen=True)
class DeclaredRule:
    """A rule function and the names it reads. Build it with `reads`."""

    func: Rule
    requires: frozenset[str]

    def __call__(self, roll: RuleInput) -> OutcomeValue | None:
        return self.func(roll)

    def __repr__(self) -> str:
        names = ", ".join(repr(name) for name in sorted(self.requires))
        return f"reads({names})({getattr(self.func, '__qualname__', self.func)!s})"


def reads(*names: str) -> Callable[[Rule], DeclaredRule]:
    """Declare the counters (or earlier outcomes) a rule function reads::

        @reads("total")
        def high(roll: RuleInput) -> bool:
            return roll["total"] >= 10

    A keyword whose rules all declare is checked when the formula is parsed, so
    `3dS mine` fails before rolling if the roll has no total. `@reads()` with no names is
    a rule that reads only the dice. The decorated rule can still be called directly.
    """
    bad = [name for name in names if not is_value_name(name)]
    if bad:
        raise ValueError(f"reads: invalid value name {bad[0]!r}")
    needed = frozenset(names)

    def declare(func: Rule) -> DeclaredRule:
        return DeclaredRule(func, needed)

    return declare


# range_table


_INT = r"(-?\d+)"
_RANGE_FORMS: list[tuple[re.Pattern[str], Callable[[re.Match[str]], tuple[float, float]]]] = [
    (re.compile(rf"{_INT}\+"), lambda m: (int(m[1]), float("inf"))),  # 10+
    (re.compile(rf"\.\.{_INT}"), lambda m: (float("-inf"), int(m[1]))),  # ..6
    (re.compile(rf"{_INT}\.\.{_INT}"), lambda m: (int(m[1]), int(m[2]))),  # -1..2
    (re.compile(rf"{_INT}-{_INT}"), lambda m: (int(m[1]), int(m[2]))),  # 7-9
    (re.compile(_INT), lambda m: (int(m[1]), int(m[1]))),  # 6
]


def parse_range(text: str) -> tuple[float, float]:
    """``"10+"``, ``"..6"``, ``"7-9"``, ``"7..9"`` or ``"6"`` → (low, high), inclusive.

    Open ends are ±infinity. Negative numbers work (``"-2..0"``, ``"-1"``), for
    systems like Fate.
    """
    compact = text.replace(" ", "")
    for pattern, bounds in _RANGE_FORMS:
        match = pattern.fullmatch(compact)
        if match:
            low, high = bounds(match)
            if low > high:
                raise ValueError(f"range {text!r} is empty: {low:g} is above {high:g}")
            return low, high
    raise ValueError(
        f"can't read range {text!r}; use forms like '10+', '..6', '7-9', '7..9' or '6'"
    )


@dataclass(frozen=True)
class RangeTable:
    """Maps a counter's value to an outcome by range. Build it with `range_table`."""

    rows: tuple[tuple[float, float, OutcomeValue], ...]  # sorted by low end
    counter: str
    source: Mapping[str, OutcomeValue]  # the table as written, for repr

    def __call__(self, roll: RuleInput) -> OutcomeValue | None:
        value = roll[self.counter]  # UnknownCounterError if the roll doesn't have it
        for low, high, outcome in self.rows:
            if low <= value <= high:
                return outcome
        return None  # a gap in the table: the rule doesn't apply

    @property
    def requires(self) -> frozenset[str]:
        return frozenset({self.counter})

    def __repr__(self) -> str:
        on = "" if self.counter == TOTAL else f", counter={self.counter!r}"
        return f"range_table({dict(self.source)!r}{on})"


def range_table(table: Mapping[str, OutcomeValue], *, counter: str = TOTAL) -> RangeTable:
    """A rule mapping ranges of one counter (default `total`) to outcomes::

        pbta = range_table({"10+": "strong hit", "7-9": "weak hit", "..6": "miss"})

    Overlapping ranges are an error when the table is built. Gaps are allowed: a value
    in a gap matches nothing, and the rule returns None (so `first_match` moves on).
    """
    if not table:
        raise ValueError("range_table needs at least one range")
    rows = sorted(
        ((*parse_range(text), outcome) for text, outcome in table.items()),
        key=lambda row: row[0],
    )
    for (_, high, first), (low, _, second) in pairwise(rows):
        if low <= high:
            raise ValueError(
                f"ranges for {first!r} and {second!r} overlap (at {low:g}); "
                "each value may match only one range"
            )
    return RangeTable(tuple(rows), counter, dict(table))


# first_match


@dataclass(frozen=True)
class FirstMatch:
    """Tries rules in order; the first that doesn't return None wins."""

    rules: tuple[Rule, ...]

    def __call__(self, roll: RuleInput) -> OutcomeValue | None:
        for rule in self.rules:
            outcome = rule(roll)
            if outcome is not None:
                return outcome
        return None

    @property
    def requires(self) -> frozenset[str] | None:
        """Every counter any of the rules reads, or None if one of them doesn't say."""
        names: set[str] = set()
        for rule in self.rules:
            needed = rule_requires(rule)
            if needed is None:
                return None
            names |= needed
        return frozenset(names)

    def __repr__(self) -> str:
        return f"first_match({', '.join(map(repr, self.rules))})"


def first_match(*rules: Rule) -> FirstMatch:
    """Combine rules: ``first_match(crit, range_table(...))`` checks for a crit first."""
    if not rules:
        raise ValueError("first_match needs at least one rule")
    return FirstMatch(rules)
