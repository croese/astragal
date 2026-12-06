import pytest

from astragal import Pack, PackConflictError, Precedence, Roller
from astragal.context import RollContext
from astragal.packs.core import core
from astragal.rng import StdlibRng
from astragal.values import Value


def first(ctx: RollContext, left: Value, right: Value) -> Value:
    return left


def same(ctx: RollContext, operand: Value) -> Value:
    return operand


def same_post(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    return operand


def test_core_is_always_loaded_and_sealed() -> None:
    assert Roller().packs == (core,)
    assert core.sealed


def test_loading_seals_packs() -> None:
    pack = Pack("mine")
    Roller([pack])
    assert pack.sealed


def test_conflict_between_packs_names_both() -> None:
    clash = Pack("clash")
    clash.infix("kh", precedence=Precedence.MODIFIER)(first)
    with pytest.raises(PackConflictError, match=r"'kh'.*pack 'core'.*pack 'clash'"):
        Roller([clash])


def test_prefix_and_infix_from_different_packs_coexist() -> None:
    plus = Pack("plus")
    plus.prefix("+", precedence=Precedence.PREFIX)(same)
    assert str(Roller([plus]).parse("+3+2")) == "(+ (+ 3) 2)"


def test_same_pack_twice() -> None:
    with pytest.raises(PackConflictError, match="'twin' is loaded twice"):
        Roller([Pack("twin"), Pack("twin")])


def test_core_passed_explicitly() -> None:
    with pytest.raises(PackConflictError, match="core is always loaded"):
        Roller([core])


def test_rollers_are_independent() -> None:
    fitd = Pack("fitd")
    fitd.postfix("fitd", precedence=Precedence.OUTCOME)(same_post)
    with_fitd, without = Roller([fitd]), Roller()
    assert str(with_fitd.parse("3d6 fitd")) == "(fitd (d 3 6))"
    with pytest.raises(ValueError, match="unknown operator 'fitd'"):
        without.parse("3d6 fitd")


def test_seeded_rollers_repeat() -> None:
    first_roll = Roller(rng=StdlibRng(7)).roll("4d6kh3+2d8")
    second_roll = Roller(rng=StdlibRng(7)).roll("4d6kh3+2d8")
    assert first_roll == second_roll
