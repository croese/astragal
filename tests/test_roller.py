import pytest

from astragal import Kind, Pack, PackConflictError, Precedence, Roller
from astragal.packs import core as core_module
from astragal.packs.core import core


def test_core_is_always_loaded_and_sealed() -> None:
    assert Roller().packs == (core,)
    assert core.sealed


def test_core_arithmetic_is_implemented() -> None:
    assert core_module.divide(7, 2) == 3
    assert core_module.divide(-7, 2) == -4
    assert core_module.negate(core_module.subtract(2, 5)) == 3


def test_core_dice_wait_for_step_2() -> None:
    with pytest.raises(NotImplementedError):
        core_module.roll_many(3, 6)


def test_loading_seals_packs() -> None:
    pack = Pack("mine")
    Roller([pack])
    assert pack.sealed


def test_conflict_between_packs_names_both() -> None:
    clash = Pack("clash")
    clash.operator("kh", kind=Kind.INFIX, precedence=Precedence.MODIFIER)(lambda: None)
    with pytest.raises(PackConflictError, match=r"'kh'.*pack 'core'.*pack 'clash'"):
        Roller([clash])


def test_prefix_and_infix_from_different_packs_coexist() -> None:
    plus = Pack("plus")
    plus.operator("+", kind=Kind.PREFIX, precedence=Precedence.PREFIX)(lambda: None)
    assert str(Roller([plus]).parse("+3+2")) == "(+ (+ 3) 2)"


def test_same_pack_twice() -> None:
    with pytest.raises(PackConflictError, match="'twin' is loaded twice"):
        Roller([Pack("twin"), Pack("twin")])


def test_core_passed_explicitly() -> None:
    with pytest.raises(PackConflictError, match="core is always loaded"):
        Roller([core])


def test_rollers_are_independent() -> None:
    fitd = Pack("fitd")
    fitd.operator("fitd", kind=Kind.POSTFIX, precedence=Precedence.OUTCOME)(lambda: None)
    with_fitd, without = Roller([fitd]), Roller()
    assert str(with_fitd.parse("3d6 fitd")) == "(fitd (d 3 6))"
    with pytest.raises(ValueError, match="unknown operator 'fitd'"):
        without.parse("3d6 fitd")
