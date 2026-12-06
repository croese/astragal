"""What an operator gets besides its operands: randomness, the roll's limits, and the
running list of dice rolled so far."""

from dataclasses import replace

from astragal.dice import Die, RolledDie
from astragal.errors import RollError
from astragal.rng import Rng
from astragal.values import Pool, Value


class RollContext:
    """One per roll. Operators roll dice through it, so every die counts towards the
    limit and appears in the roll's trace."""

    def __init__(self, rng: Rng, *, max_dice: int) -> None:
        self.rng = rng
        self.max_dice = max_dice
        self._dice: list[RolledDie] = []

    @property
    def dice_rolled(self) -> int:
        return len(self._dice)

    @property
    def dice(self) -> tuple[RolledDie, ...]:
        """Every die rolled so far, in roll order, in the latest state observed."""
        return tuple(self._dice)

    def roll(self, die: Die, count: int) -> Pool:
        if count < 0:
            raise RollError(f"can't roll a negative number of dice ({count})")
        # Check before rolling, so `999999999d6` fails at once instead of looping first.
        if self.dice_rolled + count > self.max_dice:
            raise RollError(f"formula rolls more than {self.max_dice} dice")
        start = len(self._dice)
        rolled = tuple(replace(die.roll(self.rng), serial=start + i) for i in range(count))
        self._dice.extend(rolled)
        return Pool(rolled, rolled_from=(die,))

    def observe(self, value: Value) -> None:
        """Record the newest state (e.g. dropped) of the dice in a value.

        The evaluator calls this for every value it computes. An operator that drops
        dice and then returns a Result (so the marked pool never reaches the evaluator)
        should call it itself, so the roll's record shows which dice counted.
        """
        if not isinstance(value, Pool):
            return
        for rolled in value.dice:
            serial = rolled.serial
            # Only update a die we rolled: same slot, same die, same face.
            if serial < len(self._dice):
                ours = self._dice[serial]
                if (ours.die, ours.index) == (rolled.die, rolled.index):
                    self._dice[serial] = rolled
