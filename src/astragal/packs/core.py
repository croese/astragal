"""The core pack: arithmetic, dice and keep-highest/lowest. Every roller loads it.

It is written exactly like any other pack, with no special access to the parser.
"""

from typing import NoReturn

from astragal.operators import Arg, Kind, Precedence
from astragal.pack import Pack

core = Pack("core")


@core.operator("+", kind=Kind.INFIX, precedence=Precedence.SUM)
def add(left: int, right: int) -> int:
    return left + right


@core.operator("-", kind=Kind.INFIX, precedence=Precedence.SUM)
def subtract(left: int, right: int) -> int:
    return left - right


@core.operator("*", kind=Kind.INFIX, precedence=Precedence.PRODUCT)
def multiply(left: int, right: int) -> int:
    return left * right


@core.operator("/", kind=Kind.INFIX, precedence=Precedence.PRODUCT)
def divide(left: int, right: int) -> int:
    """Rounds down, towards negative infinity: 7/2 is 3, -7/2 is -4."""
    return left // right


@core.operator("-", kind=Kind.PREFIX, precedence=Precedence.PREFIX)
def negate(operand: int) -> int:
    return -operand


# Dice operators parse now; what they do depends on the dice and result types of step 2.


@core.operator("d", kind=Kind.PREFIX, precedence=Precedence.DICE)  # d20
def roll_one(*args: object) -> NoReturn:
    raise NotImplementedError("rolling arrives in step 2")


@core.operator("d", kind=Kind.INFIX, precedence=Precedence.DICE)  # 3d6
def roll_many(*args: object) -> NoReturn:
    raise NotImplementedError("rolling arrives in step 2")


@core.operator("kh", kind=Kind.POSTFIX, precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
def keep_highest(*args: object) -> NoReturn:
    raise NotImplementedError("rolling arrives in step 2")


@core.operator("kl", kind=Kind.POSTFIX, precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
def keep_lowest(*args: object) -> NoReturn:
    raise NotImplementedError("rolling arrives in step 2")


core.seal()
