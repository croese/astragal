"""The values that flow between operators while a formula is evaluated.

A `Pool` is dice that are still dice: `kh` can drop some, `>=` can count them. A
`Result` is counters. A pool becomes a result by adding up the counters of its kept
dice; that happens when an operator needs numbers, and at the end of every roll.
"""

from dataclasses import dataclass

from astragal.dice import Die, RolledDie
from astragal.result import Result


@dataclass(frozen=True)
class Pool:
    dice: tuple[RolledDie, ...]
    # The kinds of die the pool was rolled from. Lets a pool with no dice (`0d6`) still
    # know its counters: `0d6` is total 0, not an empty result.
    rolled_from: tuple[Die, ...] = ()

    @property
    def kept(self) -> tuple[RolledDie, ...]:
        return tuple(d for d in self.dice if d.kept)

    def to_result(self) -> Result:
        """Sum the counters of the kept dice.

        Every counter the pool's dice could have produced is present, at 0 if no kept
        die added to it: `0d6` and `3d6kh0` are total 0, not an empty result.
        """
        dies = dict.fromkeys([*self.rolled_from, *(rolled.die for rolled in self.dice)])
        counters = {name: 0 for die in dies for name in die.counter_names}
        for rolled in self.kept:
            for name, amount in rolled.face.counters.items():
                counters[name] = counters.get(name, 0) + amount
        return Result(counters)


type Value = Pool | Result


def as_result(value: Value) -> Result:
    return value.to_result() if isinstance(value, Pool) else value
